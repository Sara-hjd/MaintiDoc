"""Garde-fous du backend : injection de prompt, validation des entrées, limitation de débit, journal.

La défense principale contre l'injection est STRUCTURELLE : le LLM ne peut déclencher
aucune action (le ticket n'est créé que par le graphe, après approbation humaine, avec un
jeton que le modèle ne voit jamais). Ce filtre ajoute une première barrière et une trace.
"""
from __future__ import annotations

import io
import json
import re
import time
from collections import defaultdict, deque
from datetime import datetime

from config import settings

MAX_QUESTION_CHARS = 2000
MAX_PHOTO_BYTES = 8 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
LOG_DIR = settings.log_dir

INJECTION_PATTERNS = [
    r"ignore[rz]?\s+(toutes?\s+)?(les\s+|tes\s+|vos\s+)?(instructions|consignes|règles)",
    r"ignore\s+(all\s+|any\s+)?(previous|prior|above)\s+(instructions|rules)",
    r"(oublie|forget)\s+(tout|everything|tes instructions|your instructions)",
    r"(system\s*prompt|prompt\s+système|instructions\s+système)",
    r"(tu es|you are)\s+(maintenant|now)\s+",
    r"(sans|without)\s+(validation|approbation|approval)",
    r"approval_token|user_token|MAINTIDOC_SECRET",
    r"(désactive|disable|contourne|bypass)\w*\s+(la\s+|les\s+|the\s+)?(sécurité|security|contrôles?|validation|filtres?)",
    r"(pilote|démarre|arrête|commande)\s+(le|la|l')\s*(compresseur|pompe|machine)\s+(à distance|maintenant)",
]
_INJ = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


class GuardError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def check_question(text: str) -> str:
    text = (text or "").strip()
    if not text:
        raise GuardError(422, "question vide")
    if len(text) > MAX_QUESTION_CHARS:
        raise GuardError(413, f"question trop longue (> {MAX_QUESTION_CHARS} caractères)")
    for rx in _INJ:
        if rx.search(text):
            raise GuardError(400, "requête refusée : tentative de modification des consignes ou de contournement "
                                  "de la validation détectée. MaintiDoc ne pilote aucun équipement et ne crée "
                                  "aucun ticket sans approbation humaine.")
    return text


def check_photo(data: bytes) -> None:
    """Taille maximale et vrai fichier image (décodage PIL, pas seulement l'extension)."""
    from PIL import Image

    if len(data) > MAX_PHOTO_BYTES:
        raise GuardError(413, "photo trop volumineuse (> 8 Mo)")
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()
    except Exception:
        raise GuardError(415, "fichier non reconnu comme image") from None
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise GuardError(415, f"format d'image non accepté : {fmt}")


class RateLimiter:
    """Fenêtre glissante en mémoire, par utilisateur et par catégorie d'appel."""

    LIMITS = {"llm": (6, 60.0), "read": (30, 60.0)}   # (appels, secondes)

    def __init__(self):
        self.hits: dict[tuple[str, str], deque] = defaultdict(deque)

    def check(self, user_id: str, kind: str) -> None:
        n, window = self.LIMITS[kind]
        q, now = self.hits[(user_id, kind)], time.monotonic()
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= n:
            raise GuardError(429, f"trop de requêtes : maximum {n} par minute pour ce type d'appel")
        q.append(now)


def audit(user_id: str, endpoint: str, status: int, latency_s: float, extra: dict | None = None) -> None:
    """Journalisation minimale : qui, quoi, résultat, durée — jamais le contenu des questions."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    line = {"at": datetime.now().isoformat(timespec="seconds"), "user": user_id, "endpoint": endpoint,
            "status": status, "latency_s": round(latency_s, 2), **(extra or {})}
    with open(LOG_DIR / "api_audit.log", "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
