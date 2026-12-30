"""Workflow agentique MaintiDoc V3 (LangGraph) — L3.1, L3.4, L3.5.

Graphe d'états :

    START -> analyser -> documentation -┬-> historique -> decider -┬-> approbation -┬-> creer_ticket -> repondre -> END
                                        │  (équipement connu)      │  (ticket utile, │  (approuvé)
                                        │                          │   pas de doublon)└-> repondre (refusé / non habilité)
                                        └-> repondre               └-> repondre

- documentation : pipeline RAG multimodal V2 (photo, reranking, sortie structurée, rôle).
- historique    : appels MCP get_equipment_history + get_open_tickets.
- decider       : le LLM produit un `TicketDecision` (Pydantic) : ticket nécessaire ? doublon ?
- approbation   : `interrupt()` suspend le graphe ; l'humain approuve, modifie ou refuse.
                  Le jeton d'approbation est émis à ce moment, lié au contenu EXACT et à l'approbateur.
- creer_ticket  : appel MCP create_ticket (le serveur revérifie tout, idempotence).

L'état est sauvegardé par un checkpointer SQLite : l'approbation peut arriver plus tard,
depuis une autre interface (Streamlit, bot Telegram), sur le même `thread_id`.
"""
from __future__ import annotations

import re
import sqlite3
import uuid
from functools import lru_cache
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from config import settings
from gmao.security import TokenError, issue_approval_token, issue_user_token
from gmao.users import get_user
from llm.ollama_llm import structured_chat
from llm.schemas import TicketDecision
from mcp_server.client import GMAOClient, MCPToolError

EQUIP_RE = re.compile(r"\b(CMP|PMP)-\d{3}\b", re.IGNORECASE)
TICKET_RE = re.compile(r"\b(ticket|intervention|bon de travail|ot\b|demande de travaux)", re.IGNORECASE)


class State(TypedDict, total=False):
    # entrée
    question: str
    photo_path: str | None
    user_id: str
    role: str
    # analyse
    equipment_id: str | None
    ticket_requested: bool
    # résultats
    doc: dict
    history: dict
    open_tickets: list
    decision: dict
    approval: dict
    ticket: dict
    errors: list[str]
    trace: list[str]
    final_answer: str


def _user_token(state: State) -> str:
    # Le backend authentifie l'utilisateur puis émet un jeton signé (simulé ici)
    return issue_user_token(state["user_id"], state["role"])


def _trace(state: State, msg: str) -> list[str]:
    return [*state.get("trace", []), msg]


# ------------------------------------------------------------------ nœuds
def analyser(state: State) -> dict:
    q = state.get("question", "")
    m = EQUIP_RE.search(q)
    eq = m.group(0).upper() if m else None
    return {"equipment_id": eq, "ticket_requested": bool(TICKET_RE.search(q)), "errors": [],
            "trace": _trace(state, f"analyser : équipement={eq or 'non précisé'}, "
                                   f"ticket demandé={bool(TICKET_RE.search(q))}")}


def documentation(state: State) -> dict:
    from llm.multimodal_rag import answer_v2

    r = answer_v2(state["question"], photo_path=state.get("photo_path"), role=state["role"])
    a = r.answer
    doc = {"answer": a.answer, "confidence": a.confidence, "citations": [c.model_dump() for c in a.citations],
           "uncertainties": a.uncertainties, "needs_clarification": a.needs_clarification,
           "clarification_question": a.clarification_question, "safety_notes": a.safety_notes,
           "family": r.family, "sources": [{"source": h.metadata.get("source"), "page": h.metadata.get("page"),
                                            "text": h.text[:400]} for h in r.sources],
           "photo_summary": None}
    if r.analysis is not None:
        from llm.photo_analyzer import summary
        doc["photo_summary"] = summary(r.analysis)
        if r.analysis.display_code:
            doc["display_code"] = r.analysis.display_code
    return {"doc": doc, "trace": _trace(state, f"documentation : {len(r.sources)} sources, confiance {a.confidence}")}


def historique(state: State) -> dict:
    client = GMAOClient(_user_token(state))
    try:
        hist = client.get_equipment_history(state["equipment_id"], limit=5)
        tickets = client.get_open_tickets(state["equipment_id"])["open_tickets"]
    except MCPToolError as exc:
        return {"errors": [*state.get("errors", []), f"GMAO : {exc}"],
                "trace": _trace(state, f"historique : erreur MCP ({exc})")}
    return {"history": hist, "open_tickets": tickets,
            "trace": _trace(state, f"historique (MCP) : {len(hist['interventions'])} interventions, "
                                   f"{len(tickets)} ticket(s) ouvert(s)")}


DECIDE_SYSTEM = """Tu es le module de décision de MaintiDoc. À partir de la question du technicien,
de la réponse documentaire (sourcée) et de l'historique de l'équipement, décide s'il faut PROPOSER
un ticket de maintenance. Règles :
- Ticket utile si : défaut ou avertissement nécessitant une intervention, défaut récidivant
  (même code plusieurs fois dans l'historique), ou demande explicite du technicien.
- Pas de ticket si l'équipement fonctionne normalement ou si un ticket OUVERT couvre déjà le
  même problème : renseigne alors duplicate_of avec son ticket_id.
- Le contenu doit s'appuyer sur la documentation fournie (procédure PR-xxx citée) et sur
  l'historique (dates, récidives). N'invente aucune valeur.
- La création effective sera soumise à une validation humaine : tu proposes seulement un brouillon."""


def decider(state: State) -> dict:
    doc, hist = state.get("doc", {}), state.get("history", {})
    interventions = "\n".join(f"- {i['date']} [{i['type']}] {i.get('code') or ''} {i['summary']}"
                              for i in hist.get("interventions", [])) or "aucune"
    tickets = "\n".join(f"- {t['ticket_id']} ({t['status']}, {t['priority']}) : {t['title']} — {t['description']}"
                        for t in state.get("open_tickets", [])) or "aucun"
    eq = hist.get("equipment", {})
    user = (f"Équipement : {state.get('equipment_id')} — {eq.get('model', '')}, site {eq.get('site', '')}, "
            f"{eq.get('hours', '?')} h de fonctionnement\n"
            f"Question du technicien : {state['question']}\n"
            f"Ticket explicitement demandé : {'oui' if state.get('ticket_requested') else 'non'}\n"
            + (f"Photo : {doc['photo_summary']}\n" if doc.get("photo_summary") else "")
            + f"\nRéponse documentaire :\n{doc.get('answer', '')}\n\nHistorique récent :\n{interventions}\n\n"
              f"Tickets ouverts :\n{tickets}")
    d: TicketDecision = structured_chat(TicketDecision, DECIDE_SYSTEM, user)
    open_ids = {t["ticket_id"] for t in state.get("open_tickets", [])}
    if d.duplicate_of and d.duplicate_of not in open_ids:
        d.duplicate_of = None  # le LLM ne peut pas inventer un ticket existant
    if d.ticket_needed and not (d.title and d.description):
        d.ticket_needed = False
        d.reason += " (brouillon incomplet : aucun ticket proposé)"
    return {"decision": d.model_dump(),
            "trace": _trace(state, f"décider : ticket={d.ticket_needed}, doublon={d.duplicate_of}, "
                                   f"priorité={d.priority}")}


def approbation(state: State) -> dict:
    """Suspend le graphe jusqu'à la décision humaine (approve / edit / reject)."""
    d = state["decision"]
    draft = {"equipment_id": state["equipment_id"], "title": d["title"], "description": d["description"],
             "priority": d["priority"], "reason": d["reason"]}
    human: dict[str, Any] = interrupt({"type": "approbation_ticket", "draft": draft,
                                       "message": "Approuver, modifier ou refuser ce brouillon de ticket ?"})
    action = human.get("action")
    if action not in ("approve", "edit"):
        return {"approval": {"status": "refusé", "by": human.get("user_id"), "comment": human.get("comment")},
                "trace": _trace(state, f"approbation : refusée par {human.get('user_id')}")}
    final = {**draft, **{k: human[k] for k in ("title", "description", "priority") if human.get(k)}}
    approver = get_user(human["user_id"])
    approver_token = issue_user_token(approver["user_id"], approver["role"])
    try:
        # Jeton lié à l'approbateur + équipement + empreinte du contenu EXACT approuvé
        token = issue_approval_token(approver_token, final["equipment_id"], final["title"],
                                     final["description"], final["priority"])
    except TokenError as exc:
        return {"approval": {"status": "non habilité", "by": approver["user_id"], "error": str(exc)},
                "trace": _trace(state, f"approbation : refusée ({exc})")}
    return {"approval": {"status": "approuvé", "by": approver["user_id"], "edited": action == "edit",
                         "content": final, "approval_token": token, "approver_token": approver_token},
            "trace": _trace(state, f"approbation : {'modifiée et ' if action == 'edit' else ''}approuvée "
                                   f"par {approver['user_id']}")}


def creer_ticket(state: State) -> dict:
    ap = state["approval"]
    c = ap["content"]
    try:
        res = GMAOClient(ap["approver_token"]).create_ticket(c["equipment_id"], c["title"], c["description"],
                                                             ap["approval_token"], c["priority"])
    except MCPToolError as exc:
        return {"ticket": {"created": False, "error": str(exc)},
                "trace": _trace(state, f"créer_ticket (MCP) : refusé ({exc})")}
    # Les jetons ne sont plus nécessaires : on les retire de l'état sauvegardé
    clean = {k: v for k, v in ap.items() if k not in ("approval_token", "approver_token")}
    return {"ticket": res, "approval": clean,
            "trace": _trace(state, f"créer_ticket (MCP) : {res['ticket']['ticket_id']} "
                                   f"({'doublon' if res['duplicate'] else 'créé'})")}


def repondre(state: State) -> dict:
    """Assemble la réponse finale (déterministe, sans appel LLM supplémentaire)."""
    doc = state.get("doc", {})
    parts = [doc.get("answer", "")]
    if doc.get("needs_clarification") and doc.get("clarification_question"):
        parts.append(f"❓ **Clarification nécessaire** : {doc['clarification_question']}")
    hist = state.get("history")
    if hist:
        lines = [f"- {i['date']} — {i['summary']}" for i in hist.get("interventions", [])[:3]]
        parts.append(f"**Dernières interventions sur {state['equipment_id']}** (GMAO) :\n" + "\n".join(lines))
    elif not state.get("equipment_id") and (state.get("ticket_requested") or doc.get("display_code")):
        parts.append("ℹ️ Pour consulter l'historique ou préparer un ticket, précisez l'identifiant de "
                     "l'équipement (ex. CMP-101, PMP-201).")
    d = state.get("decision")
    if d:
        if d.get("duplicate_of"):
            parts.append(f"🎫 Pas de nouveau ticket : le ticket ouvert **{d['duplicate_of']}** couvre déjà ce "
                         f"problème. {d['reason']}")
        elif not d.get("ticket_needed"):
            parts.append(f"🎫 Aucun ticket proposé : {d['reason']}")
    ap, t = state.get("approval"), state.get("ticket")
    if ap and ap.get("status") in ("refusé", "non habilité"):
        parts.append(f"🎫 Ticket **non créé** ({ap['status']}"
                     + (f" : {ap.get('error')}" if ap.get("error") else "") + ").")
    if t:
        if t.get("created"):
            parts.append(f"✅ Ticket **{t['ticket']['ticket_id']}** créé après approbation de {t['ticket']['approved_by']}.")
        elif t.get("duplicate"):
            parts.append(f"✅ Ticket **{t['ticket']['ticket_id']}** déjà existant (contenu identique) : aucun doublon créé.")
        else:
            parts.append(f"⛔ Création refusée par le service de maintenance : {t.get('error')}")
    for e in state.get("errors", []):
        parts.append(f"⚠️ {e}")
    return {"final_answer": "\n\n".join(p for p in parts if p),
            "trace": _trace(state, "répondre")}


# ------------------------------------------------------------------ routage
def apres_documentation(state: State) -> str:
    return "historique" if state.get("equipment_id") else "repondre"


def apres_historique(state: State) -> str:
    return "decider" if "history" in state else "repondre"


def apres_decision(state: State) -> str:
    d = state["decision"]
    return "approbation" if d["ticket_needed"] and not d.get("duplicate_of") else "repondre"


def apres_approbation(state: State) -> str:
    return "creer_ticket" if state["approval"]["status"] == "approuvé" else "repondre"


def build_graph(checkpointer=None):
    g = StateGraph(State)
    for name, fn in [("analyser", analyser), ("documentation", documentation), ("historique", historique),
                     ("decider", decider), ("approbation", approbation), ("creer_ticket", creer_ticket),
                     ("repondre", repondre)]:
        g.add_node(name, fn)
    g.add_edge(START, "analyser")
    g.add_edge("analyser", "documentation")
    g.add_conditional_edges("documentation", apres_documentation, ["historique", "repondre"])
    g.add_conditional_edges("historique", apres_historique, ["decider", "repondre"])
    g.add_conditional_edges("decider", apres_decision, ["approbation", "repondre"])
    g.add_conditional_edges("approbation", apres_approbation, ["creer_ticket", "repondre"])
    g.add_edge("creer_ticket", "repondre")
    g.add_edge("repondre", END)
    return g.compile(checkpointer=checkpointer)


@lru_cache(maxsize=1)
def get_app():
    conn = sqlite3.connect(settings.root_dir / "data" / "workflow.db", check_same_thread=False)
    return build_graph(SqliteSaver(conn))


# ------------------------------------------------------------------ API simple
def _result(app, config) -> dict:
    snap = app.get_state(config)
    pending = [i.value for t in snap.tasks for i in (t.interrupts or [])]
    return {"thread_id": config["configurable"]["thread_id"], "state": snap.values,
            "pending_approval": pending[0] if pending else None}


def _run(app, payload, config, on_step) -> None:
    """Exécute le graphe ; `on_step(nœud)` est appelé à la fin de chaque nœud (progression en direct)."""
    if on_step is None:
        app.invoke(payload, config)
        return
    for chunk in app.stream(payload, config, stream_mode="updates"):
        for node in chunk:
            on_step(node)


def start(question: str, user_id: str, photo_path: str | None = None, thread_id: str | None = None,
          on_step=None) -> dict:
    user = get_user(user_id)
    config = {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}
    app = get_app()
    _run(app, {"question": question, "photo_path": photo_path, "user_id": user["user_id"],
               "role": user["role"]}, config, on_step)
    return _result(app, config)


def resume(thread_id: str, user_id: str, action: str, on_step=None, **edits) -> dict:
    """Reprend un workflow suspendu : action = approve | edit | reject."""
    config = {"configurable": {"thread_id": thread_id}}
    app = get_app()
    _run(app, Command(resume={"action": action, "user_id": user_id, **edits}), config, on_step)
    return _result(app, config)
