"""Jetons signés HMAC-SHA256 partagés entre le backend MaintiDoc et le serveur MCP.

Deux types de jetons :
- **jeton utilisateur** : identité applicative (user_id, rôle) émise par le backend après
  authentification ; le serveur MCP la vérifie à chaque appel (contrôle d'accès côté serveur).
- **jeton d'approbation** : émis UNIQUEMENT quand un humain habilité approuve un brouillon.
  Il est lié à l'utilisateur, à l'équipement et à l'empreinte SHA-256 du CONTENU EXACT
  (titre, description, priorité). Toute modification du contenu l'invalide. Il expire et
  n'est utilisable qu'une fois (nonce).

Le LLM ne voit jamais ces jetons : ils sont injectés par le code du workflow.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import unicodedata

from config import ROOT_DIR  # noqa: F401  (charge le .env)

DEFAULT_TTL_USER = 8 * 3600       # 8 h
DEFAULT_TTL_APPROVAL = 15 * 60    # 15 min pour utiliser une approbation
ROLES_CAN_APPROVE = {"technicien", "electricien", "responsable"}


class TokenError(ValueError):
    """Jeton invalide, expiré, falsifié ou ne correspondant pas à la requête."""


def _secret() -> bytes:
    s = os.getenv("MAINTIDOC_SECRET")
    if not s:
        raise RuntimeError("MAINTIDOC_SECRET absent : définir un secret dans .env (voir .env.example)")
    return s.encode()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(payload: dict) -> str:
    body = _b64(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def _verify(token: str, kind: str) -> dict:
    try:
        body, sig = token.split(".")
    except (ValueError, AttributeError):
        raise TokenError("jeton mal formé") from None
    expected = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise TokenError("signature invalide")
    payload = json.loads(_unb64(body))
    if payload.get("kind") != kind:
        raise TokenError(f"type de jeton inattendu (attendu : {kind})")
    if payload.get("exp", 0) < time.time():
        raise TokenError("jeton expiré")
    return payload


# ---------------------------------------------------------------- contenu d'un ticket
def _norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFC", s).split())


def content_hash(equipment_id: str, title: str, description: str, priority: str) -> str:
    """Empreinte du contenu exact d'un ticket (espaces normalisés)."""
    canon = json.dumps([equipment_id.strip().upper(), _norm(title), _norm(description), priority.strip().lower()],
                       ensure_ascii=False)
    return hashlib.sha256(canon.encode()).hexdigest()


# ---------------------------------------------------------------- jetons
def issue_user_token(user_id: str, role: str, ttl: int = DEFAULT_TTL_USER) -> str:
    return _sign({"kind": "user", "sub": user_id, "role": role, "exp": int(time.time()) + ttl})


def verify_user_token(token: str) -> dict:
    return _verify(token, "user")


def issue_approval_token(user_token: str, equipment_id: str, title: str, description: str,
                         priority: str, ttl: int = DEFAULT_TTL_APPROVAL) -> str:
    """Émis au moment où l'humain approuve : l'approbateur doit avoir un rôle habilité."""
    user = verify_user_token(user_token)
    if user["role"] not in ROLES_CAN_APPROVE:
        raise TokenError(f"le rôle « {user['role']} » ne peut pas approuver de ticket")
    return _sign({"kind": "approval", "sub": user["sub"], "role": user["role"],
                  "equipment_id": equipment_id.strip().upper(),
                  "content_sha256": content_hash(equipment_id, title, description, priority),
                  "nonce": secrets.token_hex(12), "exp": int(time.time()) + ttl})


def verify_approval(token: str, user: dict, equipment_id: str, title: str, description: str,
                    priority: str) -> dict:
    """Vérifie que l'approbation correspond à CET utilisateur, CET équipement et CE contenu."""
    ap = _verify(token, "approval")
    if ap["sub"] != user["sub"]:
        raise TokenError("l'approbation a été donnée par un autre utilisateur")
    if ap["equipment_id"] != equipment_id.strip().upper():
        raise TokenError("l'approbation concerne un autre équipement")
    if not hmac.compare_digest(ap["content_sha256"], content_hash(equipment_id, title, description, priority)):
        raise TokenError("le contenu du ticket a été modifié après approbation")
    return ap
