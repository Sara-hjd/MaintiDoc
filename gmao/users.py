"""Comptes applicatifs de démonstration (étape 4 : liaison avec les comptes Telegram/Discord)."""
from __future__ import annotations

USERS = {
    "op.yassine": {"name": "Yassine (opérateur)", "role": "operateur"},
    "tech.amine": {"name": "Amine (technicien de maintenance)", "role": "technicien"},
    "elec.sara": {"name": "Sara (électricienne habilitée)", "role": "electricien"},
    "resp.nadia": {"name": "Nadia (responsable maintenance)", "role": "responsable"},
}


def get_user(user_id: str) -> dict:
    if user_id not in USERS:
        raise KeyError(f"utilisateur inconnu : {user_id}")
    return {"user_id": user_id, **USERS[user_id]}
