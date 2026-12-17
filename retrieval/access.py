"""Contrôle d'accès documentaire par rôle.

Chaque document porte un `access_level` (catalogue). Un rôle donne accès à un
ensemble de niveaux ; le filtre est appliqué DANS la requête PGVector, de sorte
qu'un passage non autorisé n'est jamais transmis au LLM.
"""
from __future__ import annotations

ROLE_LEVELS: dict[str, list[str]] = {
    "operateur": ["operateur"],
    "technicien": ["operateur", "technicien"],
    "electricien": ["operateur", "technicien", "electricien"],
    "responsable": ["operateur", "technicien", "electricien", "responsable"],
}
DEFAULT_ROLE = "technicien"


def allowed_levels(role: str | None) -> list[str] | None:
    """Niveaux autorisés pour un rôle. `None` = pas de filtrage (documents sans niveau, ex. Partie I)."""
    if role is None:
        return None
    if role not in ROLE_LEVELS:
        raise ValueError(f"Rôle inconnu : {role}. Rôles valides : {', '.join(ROLE_LEVELS)}")
    return ROLE_LEVELS[role]
