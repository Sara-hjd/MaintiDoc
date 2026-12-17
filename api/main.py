"""API FastAPI de MaintiDoc (L4.2 : backend intégré avec gestion des identités).

Authentification à deux niveaux :
1. le CLIENT (bot Telegram, autre front) s'authentifie par `X-API-Key` (secret de service) ;
2. l'UTILISATEUR FINAL est désigné par `X-External-User` (ex. « telegram:123456789 ») et doit être
   lié à un compte applicatif (`python -m api.store link ...`). Un compte non lié est refusé.
Les permissions sont ensuite vérifiées CÔTÉ SERVEUR à partir du rôle du compte applicatif.

Lancement : uvicorn api.main:app --port 8010
Documentation interactive : http://localhost:8010/docs
"""
from __future__ import annotations

import hmac
import os
import time
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api import guards, store
from config import settings
from gmao.security import ROLES_CAN_APPROVE, issue_user_token
from gmao.users import get_user

app = FastAPI(title="MaintiDoc API", version="4.0",
              description="Assistant documentaire de maintenance : questions sourcées, analyse de photos, "
                          "historique (MCP) et tickets soumis à validation humaine.")
limiter = guards.RateLimiter()
UPLOADS = settings.root_dir / "data" / "uploads"


# ------------------------------------------------------------------ authentification
def current_user(request: Request, x_api_key: str = Header(default=""),
                 x_external_user: str = Header(default="")) -> dict:
    expected = os.getenv("MAINTIDOC_API_KEY", "")
    if not expected or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(401, "client non authentifié (X-API-Key)")
    user_id = store.resolve(x_external_user) if x_external_user else None
    if not user_id:
        raise HTTPException(403, "compte de messagerie non lié à un utilisateur MaintiDoc. "
                                 "Demandez à l'administrateur de lier votre identifiant.")
    user = get_user(user_id)
    request.state.user_id = user_id
    return user


@app.exception_handler(guards.GuardError)
async def guard_error(request: Request, exc: guards.GuardError):
    guards.audit(getattr(request.state, "user_id", "?"), request.url.path, exc.status, 0.0, {"refus": str(exc)[:80]})
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


@app.middleware("http")
async def audit_mw(request: Request, call_next):
    t0 = time.time()
    resp = await call_next(request)
    if request.url.path.startswith("/v1"):
        guards.audit(getattr(request.state, "user_id", "?"), request.url.path, resp.status_code, time.time() - t0)
    return resp


async def _save_photo(photo: UploadFile | None) -> str | None:
    if photo is None or not photo.filename:
        return None
    data = await photo.read()
    guards.check_photo(data)
    UPLOADS.mkdir(parents=True, exist_ok=True)
    path = UPLOADS / f"{uuid.uuid4().hex}{Path(photo.filename).suffix.lower()[:5] or '.jpg'}"
    path.write_bytes(data)
    return str(path)


# ------------------------------------------------------------------ endpoints
@app.get("/health")
def health() -> dict:
    return {"status": "ok", "llm": settings.llm_model}


@app.get("/v1/me")
def me(user: dict = Depends(current_user)) -> dict:
    return {**user, "can_approve": user["role"] in ROLES_CAN_APPROVE}


@app.post("/v1/ask")
async def ask(question: str = Form(...), photo: UploadFile | None = File(default=None),
              user: dict = Depends(current_user)) -> dict:
    """Question documentaire (texte, avec photo optionnelle) — pipeline RAG multimodal V2."""
    limiter.check(user["user_id"], "llm")
    question = guards.check_question(question)
    photo_path = await _save_photo(photo)
    from llm.multimodal_rag import answer_v2
    from llm.photo_analyzer import summary

    r = answer_v2(question, photo_path=photo_path, role=user["role"])
    return {**r.answer.model_dump(), "family": r.family,
            "photo_summary": summary(r.analysis) if r.analysis else None,
            "sources": [{"source": h.metadata.get("source"), "page": h.metadata.get("page")} for h in r.sources]}


@app.get("/v1/equipment/{equipment_id}/history")
def history(equipment_id: str, limit: int = 5, user: dict = Depends(current_user)) -> dict:
    limiter.check(user["user_id"], "read")
    from mcp_server.client import GMAOClient, MCPToolError
    try:
        return GMAOClient(issue_user_token(user["user_id"], user["role"])).get_equipment_history(equipment_id, limit)
    except MCPToolError as exc:
        raise HTTPException(404 if "inconnu" in str(exc) else 403, str(exc)) from None


@app.get("/v1/equipment/{equipment_id}/tickets")
def tickets(equipment_id: str, user: dict = Depends(current_user)) -> dict:
    limiter.check(user["user_id"], "read")
    from mcp_server.client import GMAOClient, MCPToolError
    try:
        return GMAOClient(issue_user_token(user["user_id"], user["role"])).get_open_tickets(equipment_id)
    except MCPToolError as exc:
        raise HTTPException(404 if "inconnu" in str(exc) else 403, str(exc)) from None


def _workflow_view(r: dict) -> dict:
    s = r["state"]
    pending = r["pending_approval"]
    return {"thread_id": r["thread_id"], "status": "en_attente" if pending else "termine",
            "draft": pending["draft"] if pending else None, "answer": s.get("final_answer") or s.get("doc", {}).get("answer"),
            "trace": s.get("trace", []), "ticket": s.get("ticket")}


@app.post("/v1/workflows")
async def start_workflow(question: str = Form(...), photo: UploadFile | None = File(default=None),
                         user: dict = Depends(current_user)) -> dict:
    """Workflow V3 : documentation + historique MCP + brouillon de ticket (suspendu avant création)."""
    limiter.check(user["user_id"], "llm")
    question = guards.check_question(question)
    photo_path = await _save_photo(photo)
    from workflow.graph import start

    view = _workflow_view(start(question, user_id=user["user_id"], photo_path=photo_path))
    d = view["draft"] or {}
    store.save_workflow(view["thread_id"], user["user_id"], view["status"], d.get("equipment_id"), d.get("title"))
    return view


class Approval(BaseModel):
    title: str | None = None
    description: str | None = None
    priority: str | None = None


def _pending_for(thread_id: str, user: dict) -> dict:
    wf = store.get_workflow(thread_id) if thread_id != "latest" else store.latest_pending(user["user_id"])
    if not wf:
        raise HTTPException(404, "aucun workflow en attente")
    if wf["owner"] != user["user_id"] and user["role"] != "responsable":
        raise HTTPException(403, "ce workflow appartient à un autre utilisateur")
    if wf["status"] != "en_attente":
        raise HTTPException(409, f"workflow déjà traité ({wf['status']})")
    return wf


@app.post("/v1/workflows/{thread_id}/approve")
def approve(thread_id: str, body: Approval | None = None, user: dict = Depends(current_user)) -> dict:
    """Approbation humaine explicite (l'utilisateur doit avoir un rôle habilité)."""
    if user["role"] not in ROLES_CAN_APPROVE:
        raise HTTPException(403, f"le rôle « {user['role']} » ne peut pas approuver de ticket")
    wf = _pending_for(thread_id, user)
    edits = {k: v for k, v in (body.model_dump() if body else {}).items() if v}
    from workflow.graph import resume

    view = _workflow_view(resume(wf["thread_id"], user["user_id"], "edit" if edits else "approve", **edits))
    store.save_workflow(wf["thread_id"], wf["owner"], "approuve")
    return view


@app.post("/v1/workflows/{thread_id}/cancel")
def cancel(thread_id: str, user: dict = Depends(current_user)) -> dict:
    wf = _pending_for(thread_id, user)
    from workflow.graph import resume

    view = _workflow_view(resume(wf["thread_id"], user["user_id"], "reject"))
    store.save_workflow(wf["thread_id"], wf["owner"], "annule")
    return view
