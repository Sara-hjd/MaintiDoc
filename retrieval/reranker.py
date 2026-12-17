"""Reranking des passages candidats par un cross-encoder.

Le cross-encoder lit le couple (question, passage) en entier et produit un
score de pertinence plus fin que la similarité cosinus des embeddings.

Modèles :
- « base »   : cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (multilingue, 118 M paramètres)
- « adapté » : le même modèle fine-tuné sur le jeu MaintiDoc (scripts/train_reranker.py),
               versionné dans models/reranker-maintidoc-vN/
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from config import settings
from retrieval.retriever import Hit

MODELS_DIR = settings.root_dir / "models"
BASE_RERANKER = MODELS_DIR / "reranker-mminilm"


def latest_adapted() -> Path | None:
    """Dernière version du reranker adapté (models/reranker-maintidoc-vN)."""
    versions = sorted(MODELS_DIR.glob("reranker-maintidoc-v*"),
                      key=lambda p: int(p.name.rsplit("v", 1)[-1]) if p.name.rsplit("v", 1)[-1].isdigit() else 0)
    return versions[-1] if versions else None


def resolve(name: str | None) -> Path | None:
    """`none` | `base` | `adapted` | chemin explicite -> dossier du modèle (None = pas de reranking)."""
    if name in (None, "", "none"):
        return None
    if name == "base":
        return BASE_RERANKER
    if name == "adapted":
        p = latest_adapted()
        if p is None:
            raise FileNotFoundError("Aucun reranker adapté : lancer python -m scripts.train_reranker")
        return p
    return Path(name)


@lru_cache(maxsize=3)
def _load(path: str):
    from sentence_transformers import CrossEncoder

    from ingestion.embeddings import _device

    return CrossEncoder(path, device=_device(), max_length=384)


def rerank(query: str, hits: list[Hit], model: str | None = "adapted", top_n: int = 5) -> list[Hit]:
    """Réordonne `hits` par score du cross-encoder. `model=None/'none'` : ordre initial conservé."""
    path = resolve(model) if model != "adapted" or latest_adapted() else BASE_RERANKER
    if path is None or not hits:
        return hits[:top_n]
    scores = _load(str(path)).predict([(query, h.text) for h in hits], batch_size=16, show_progress_bar=False)
    ranked = sorted(zip(hits, scores), key=lambda x: float(x[1]), reverse=True)[:top_n]
    return [Hit(text=h.text, score=float(s), metadata=h.metadata | {"rerank_score": float(s),
                                                                   "retrieval_score": h.score})
            for h, s in ranked]


def model_card(path: Path) -> dict:
    card = path / "maintidoc_card.json"
    return json.loads(card.read_text()) if card.exists() else {"name": path.name}
