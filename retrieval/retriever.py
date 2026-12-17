"""Recherche multimodale dans PGVector.

- `search_text`   : recherche sémantique bge-m3 (filtrable par type et document).
- `search_images` : fusion (RRF) de la recherche CLIP texte->image et de la
                    recherche sur les descriptions VLM des images.
- `format_context`: met en forme les passages avec des références [S1], [S2]…
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import text as sa_text

from llama_index.core.vector_stores.types import (
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
    VectorStoreQuery,
)

from config import settings
from ingestion.embeddings import clip_embed_text, get_text_embed_model
from ingestion.vector_stores import get_clip_store, get_engine, get_text_store
from retrieval.access import allowed_levels


@dataclass
class Hit:
    text: str
    score: float
    metadata: dict = field(default_factory=dict)

    @property
    def type(self) -> str:
        return self.metadata.get("type", "text")

    @property
    def reference(self) -> str:
        m = self.metadata
        label = {"table": "tableau", "image": "figure"}.get(self.type, "texte")
        return f"{m.get('source', '?')}, p. {m.get('page', '?')} ({label})"


def _filters(types: list[str] | None, source: str | None, role: str | None = None,
             family: str | None = None) -> MetadataFilters | None:
    fs = []
    levels = allowed_levels(role)
    if levels is not None:
        fs.append(MetadataFilter(key="access_level", value=levels, operator=FilterOperator.IN))
    if family:
        fs.append(MetadataFilter(key="family", value=[family, "general"], operator=FilterOperator.IN))
    if types:
        fs.append(MetadataFilter(key="type", value=types, operator=FilterOperator.IN))
    if source:
        fs.append(MetadataFilter(key="source", value=source, operator=FilterOperator.EQ))
    return MetadataFilters(filters=fs) if fs else None


def _query(store, embedding: list[float], k: int, filters=None) -> list[Hit]:
    res = store.query(VectorStoreQuery(query_embedding=embedding, similarity_top_k=k, filters=filters))
    hits = []
    for node, sim in zip(res.nodes or [], res.similarities or []):
        hits.append(Hit(text=node.get_content(), score=float(sim), metadata=dict(node.metadata)))
    return hits


def search_text(query: str, k: int | None = None, types: list[str] | None = None,
                source: str | None = None, role: str | None = None,
                family: str | None = None) -> list[Hit]:
    emb = get_text_embed_model().get_query_embedding(query)
    return _query(get_text_store(), emb, k or settings.top_k, _filters(types, source, role, family))


FIG_REF_RE = re.compile(r"\b(?:figure|fig\.?|schéma|schema)\s*(\d+)", re.IGNORECASE)


def _figures_by_number(numbers: list[str], source: str | None, role: str | None = None) -> list[Hit]:
    """Figures dont la légende commence par « Figure N » (référence explicite dans la question)."""
    conds = " OR ".join(f"metadata_->>'caption' ~* :p{i}" for i in range(len(numbers)))
    params = {f"p{i}": rf"^\s*(figure|fig\.?)\s*{n}\y" for i, n in enumerate(numbers)}
    sql = f"SELECT text, metadata_ FROM data_{settings.text_table} " \
          f"WHERE metadata_->>'type' = 'image' AND ({conds})"
    if source:
        sql += " AND metadata_->>'source' = :src"
        params["src"] = source
    levels = allowed_levels(role)
    if levels is not None:
        sql += " AND metadata_->>'access_level' = ANY(:levels)"
        params["levels"] = levels
    with get_engine().connect() as conn:
        rows = conn.execute(sa_text(sql), params).all()
    return [Hit(text=r[0], score=1.0, metadata=dict(r[1])) for r in rows]


def search_images(query: str, k: int = 3, source: str | None = None, role: str | None = None,
                  family: str | None = None) -> list[Hit]:
    """Fusion Reciprocal Rank Fusion entre CLIP et descriptions textuelles.

    Si la question cite explicitement « figure N », les figures dont la légende
    correspond sont placées en tête.
    """
    clip_hits = _query(get_clip_store(), clip_embed_text(query), k * 2, _filters(None, source, role, family))
    desc_hits = search_text(query, k * 2, types=["image"], source=source, role=role, family=family)
    numbers = FIG_REF_RE.findall(query)
    explicit = _figures_by_number(numbers, source, role) if numbers else []

    fused: dict[str, tuple[float, Hit]] = {}
    for h in explicit:
        fused[h.metadata.get("image_path", h.text)] = (1.0, h)  # >> score RRF max (~0.033)
    for hits in (clip_hits, desc_hits):
        for rank, h in enumerate(hits):
            key = h.metadata.get("image_path", h.text)
            score = 1.0 / (60 + rank)
            prev = fused.get(key)
            # on garde de préférence le nœud porteur de la description VLM
            best_hit = h if (prev is None or len(h.text) > len(prev[1].text)) else prev[1]
            fused[key] = ((prev[0] if prev else 0.0) + score, best_hit)
    ranked = sorted(fused.values(), key=lambda x: x[0], reverse=True)[:k]
    return [Hit(text=h.text, score=s, metadata=h.metadata) for s, h in ranked]


def search_similar_images(image_path: str, k: int = 3, role: str | None = None) -> list[Hit]:
    """Recherche image -> image (CLIP) : retrouve les figures du corpus qui ressemblent à une photo."""
    from ingestion.embeddings import clip_embed_images

    return _query(get_clip_store(), clip_embed_images([image_path])[0], k, _filters(None, None, role))


def format_context(hits: list[Hit], start: int = 1) -> str:
    blocks = []
    for i, h in enumerate(hits, start):
        blocks.append(f"[S{i}] Source : {h.reference}\n{h.text.strip()}")
    return "\n\n---\n\n".join(blocks)
