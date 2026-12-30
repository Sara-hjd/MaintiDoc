"""Accès aux deux collections PGVector de MaintiDoc.

- `data_maintidoc_text` : passages texte, tableaux (Markdown) et descriptions
  d'images, encodés avec bge-m3 (1024 dim). Métadonnées en JSONB.
- `data_maintidoc_clip` : vecteurs CLIP des images (512 dim).
"""
from __future__ import annotations

from functools import lru_cache

from sqlalchemy import create_engine, text

from config import settings


def connection_url(driver: str = "postgresql+psycopg2") -> str:
    s = settings
    return f"{driver}://{s.pg_user}:{s.pg_password}@{s.pg_host}:{s.pg_port}/{s.pg_db}"


def _store(table: str, dim: int):
    from llama_index.vector_stores.postgres import PGVectorStore

    return PGVectorStore.from_params(
        host=settings.pg_host,
        port=str(settings.pg_port),
        database=settings.pg_db,
        user=settings.pg_user,
        password=settings.pg_password,
        table_name=table,
        embed_dim=dim,
        use_jsonb=True,
        hnsw_kwargs={"hnsw_m": 16, "hnsw_ef_construction": 64, "hnsw_ef_search": 40,
                     "hnsw_dist_method": "vector_cosine_ops"},
    )


@lru_cache(maxsize=1)
def get_text_store():
    return _store(settings.text_table, settings.text_embed_dim)


@lru_cache(maxsize=1)
def get_clip_store():
    return _store(settings.clip_table, settings.clip_dim)


@lru_cache(maxsize=1)
def get_engine():
    return create_engine(connection_url())


def reset_tables() -> None:
    """Supprime les deux tables (nécessaire si l'on change de modèle / de dimension)."""
    with get_engine().begin() as conn:
        for t in (settings.text_table, settings.clip_table):
            conn.execute(text(f"DROP TABLE IF EXISTS data_{t}"))
    get_text_store.cache_clear()
    get_clip_store.cache_clear()


def list_documents(levels: list[str] | None = None) -> list[dict]:
    """Documents indexés, avec le nombre de passages par type.
    `levels` : niveaux d'accès autorisés (None = tous les documents)."""
    sql = text(f"""
        SELECT metadata_->>'doc_id' AS doc_id, metadata_->>'source' AS source,
               metadata_->>'title' AS title, metadata_->>'family' AS family,
               metadata_->>'access_level' AS access_level,
               COUNT(*) FILTER (WHERE metadata_->>'type' = 'text')  AS n_text,
               COUNT(*) FILTER (WHERE metadata_->>'type' = 'table') AS n_table,
               COUNT(*) FILTER (WHERE metadata_->>'type' = 'image') AS n_image
        FROM data_{settings.text_table}
        GROUP BY 1, 2, 3, 4, 5 ORDER BY 4, 2
    """)
    try:
        with get_engine().connect() as conn:
            docs = [dict(r._mapping) for r in conn.execute(sql)]
    except Exception:
        return []  # table pas encore créée
    if levels is not None:
        docs = [d for d in docs if (d["access_level"] or "operateur") in levels]
    return docs
