"""Configuration centrale de MaintiDoc (lue depuis .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


def _model_path(name: str, default: str) -> str:
    """Nom HuggingFace (ex. BAAI/bge-m3) ou dossier local relatif à la racine (ex. models/bge-m3)."""
    value = _env(name, default)
    local = ROOT_DIR / value
    return str(local) if local.is_dir() else value


@dataclass(frozen=True)
class Settings:
    # Chemins
    root_dir: Path = ROOT_DIR
    pdf_dir: Path = ROOT_DIR / "data" / "pdf"
    image_dir: Path = ROOT_DIR / "data" / "images"
    table_dir: Path = ROOT_DIR / "data" / "tables"
    log_dir: Path = ROOT_DIR / "logs"

    # PostgreSQL / PGVector
    pg_host: str = _env("PG_HOST", "localhost")
    pg_port: int = int(_env("PG_PORT", "5433"))
    pg_user: str = _env("PG_USER", "maintidoc")
    pg_password: str = _env("PG_PASSWORD", "maintidoc")
    pg_db: str = _env("PG_DB", "maintidoc")
    # Tables PGVector (LlamaIndex préfixe le nom par "data_")
    text_table: str = "maintidoc_text"
    clip_table: str = "maintidoc_clip"

    # Ollama
    ollama_base_url: str = _env("OLLAMA_BASE_URL", "http://localhost:11434")
    llm_model: str = _env("LLM_MODEL", "qwen3-vl:8b-instruct")
    vlm_model: str = _env("VLM_MODEL", "qwen3-vl:8b-instruct")
    llm_temperature: float = float(_env("LLM_TEMPERATURE", "0.1"))

    # Embeddings
    text_embed_model: str = _model_path("TEXT_EMBED_MODEL", "BAAI/bge-m3")
    text_embed_dim: int = int(_env("TEXT_EMBED_DIM", "1024"))
    clip_model: str = _env("CLIP_MODEL", "ViT-B-32")
    clip_pretrained: str = _env("CLIP_PRETRAINED", "laion2b_s34b_b79k")
    clip_dim: int = int(_env("CLIP_DIM", "512"))

    # Découpage
    chunk_size: int = int(_env("CHUNK_SIZE", "512"))
    chunk_overlap: int = int(_env("CHUNK_OVERLAP", "64"))

    # Recherche
    top_k: int = int(_env("TOP_K", "5"))

    def ensure_dirs(self) -> None:
        for d in (self.pdf_dir, self.image_dir, self.table_dir, self.log_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
