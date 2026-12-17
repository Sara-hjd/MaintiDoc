"""Logique métier de la GMAO simulée, avec contrôles d'autorisation CÔTÉ SERVEUR.

Les trois opérations exposées par MCP :
- get_equipment_history(equipment_id)      lecture, tout utilisateur authentifié
- get_open_tickets(equipment_id)           lecture, tout utilisateur authentifié
- create_ticket(equipment_id, title, description, approval_token)
      écriture : jeton d'approbation valide, lié à l'utilisateur et au contenu exact,
      à usage unique ; idempotente (un même contenu ne crée jamais deux tickets).

Chaque appel est journalisé (table audit) : utilisateur, outil, équipement, résultat.
"""
from __future__ import annotations

import hashlib
from datetime import datetime

from gmao import db
from gmao.security import TokenError, content_hash, verify_approval, verify_user_token

PRIORITIES = {"basse", "normale", "haute", "urgente"}


class AccessDenied(PermissionError):
    pass


def _auth(user_token: str) -> dict:
    try:
        return verify_user_token(user_token)
    except TokenError as exc:
        raise AccessDenied(f"authentification refusée : {exc}") from None


def _equipment(conn, equipment_id: str) -> dict:
    row = conn.execute("SELECT * FROM equipment WHERE equipment_id = ?", (equipment_id.strip().upper(),)).fetchone()
    if row is None:
        raise ValueError(f"équipement inconnu : {equipment_id}")
    return dict(row)


def get_equipment_history(equipment_id: str, user_token: str, limit: int = 10) -> dict:
    user = _auth(user_token)
    with db.connect() as conn:
        eq = _equipment(conn, equipment_id)
        rows = conn.execute("SELECT date, type, code, summary, technician, procedure FROM interventions "
                            "WHERE equipment_id = ? ORDER BY date DESC LIMIT ?",
                            (eq["equipment_id"], max(1, min(limit, 50)))).fetchall()
        db.audit(conn, user["sub"], "get_equipment_history", eq["equipment_id"], f"{len(rows)} interventions")
    return {"equipment": eq, "interventions": [dict(r) for r in rows]}


def get_open_tickets(equipment_id: str, user_token: str) -> dict:
    user = _auth(user_token)
    with db.connect() as conn:
        eq = _equipment(conn, equipment_id)
        rows = conn.execute("SELECT ticket_id, title, description, priority, status, created_by, approved_by, "
                            "created_at FROM tickets WHERE equipment_id = ? AND status != 'clos' "
                            "ORDER BY created_at DESC", (eq["equipment_id"],)).fetchall()
        db.audit(conn, user["sub"], "get_open_tickets", eq["equipment_id"], f"{len(rows)} tickets")
    return {"equipment_id": eq["equipment_id"], "open_tickets": [dict(r) for r in rows]}


def create_ticket(equipment_id: str, title: str, description: str, approval_token: str,
                  user_token: str, priority: str = "normale") -> dict:
    user = _auth(user_token)
    priority = priority.strip().lower()
    if priority not in PRIORITIES:
        raise ValueError(f"priorité invalide : {priority}")
    if not title.strip() or not description.strip():
        raise ValueError("titre et description obligatoires")
    with db.connect() as conn:
        eq = _equipment(conn, equipment_id)
        try:
            ap = verify_approval(approval_token, user, eq["equipment_id"], title, description, priority)
        except TokenError as exc:
            db.audit(conn, user["sub"], "create_ticket", eq["equipment_id"], f"refusé : {exc}")
            raise AccessDenied(f"création refusée : {exc}") from None

        sha = content_hash(eq["equipment_id"], title, description, priority)
        ticket_id = "TCK-" + hashlib.sha256(sha.encode()).hexdigest()[:10].upper()

        # Idempotence : même contenu déjà enregistré -> on renvoie le ticket existant
        existing = conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
        if existing:
            db.audit(conn, user["sub"], "create_ticket", eq["equipment_id"], f"doublon : {ticket_id}")
            return {"created": False, "duplicate": True, "ticket": dict(existing)}

        # Jeton à usage unique (rejeu interdit)
        if conn.execute("SELECT 1 FROM used_approvals WHERE nonce = ?", (ap["nonce"],)).fetchone():
            db.audit(conn, user["sub"], "create_ticket", eq["equipment_id"], "refusé : jeton déjà utilisé")
            raise AccessDenied("création refusée : jeton d'approbation déjà utilisé")

        now = datetime.now().isoformat(timespec="seconds")
        conn.execute("INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (ticket_id, eq["equipment_id"], title.strip(), description.strip(), priority, "ouvert",
                      user["sub"], ap["sub"], sha, now))
        conn.execute("INSERT INTO used_approvals VALUES (?,?,?)", (ap["nonce"], ticket_id, now))
        db.audit(conn, user["sub"], "create_ticket", eq["equipment_id"], f"créé : {ticket_id}")
        ticket = dict(conn.execute("SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone())
    return {"created": True, "duplicate": False, "ticket": ticket}
