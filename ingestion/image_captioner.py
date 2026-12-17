"""Génération de descriptions textuelles d'images avec un VLM open source (Qwen-VL via Ollama).

La description est ensuite indexée comme un passage texte : l'image devient
interrogeable par la recherche sémantique classique, en plus de CLIP.
Les descriptions sont mises en cache (clé = SHA-1 de l'image + modèle) pour
éviter de les régénérer à chaque ré-indexation.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import ollama

from config import settings

log = logging.getLogger(__name__)

CAPTION_PROMPT = """Tu es un assistant de documentation technique.
Décris précisément cette figure extraite d'un document technique, pour qu'elle
puisse être retrouvée par une recherche textuelle.
- Type de figure (schéma, diagramme d'architecture, courbe, photo, tableau...)
- Composants / blocs / étiquettes visibles (recopie les libellés exacts)
- Relations et flux entre les éléments
- Ce que la figure permet de comprendre
{caption_hint}
Réponds en français, en 5 à 10 phrases, sans inventer d'éléments non visibles."""


def _cache_path() -> Path:
    return settings.image_dir / "descriptions_cache.json"


def _load_cache() -> dict:
    try:
        return json.loads(_cache_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _cache_key(image_path: str) -> str:
    digest = hashlib.sha1(Path(image_path).read_bytes()).hexdigest()
    return f"{settings.vlm_model}:{digest}"


def describe_image(image_path: str, caption: str = "") -> str:
    cache = _load_cache()
    key = _cache_key(image_path)
    if key in cache:
        return cache[key]

    hint = f"Légende d'origine dans le document : « {caption} »" if caption else ""
    client = ollama.Client(host=settings.ollama_base_url, timeout=900)
    try:
        resp = client.chat(
            model=settings.vlm_model,
            messages=[{
                "role": "user",
                "content": CAPTION_PROMPT.format(caption_hint=hint),
                "images": [image_path],
            }],
            think=False,
            options={"temperature": 0.1, "num_predict": 3000, "num_ctx": 16384},
        )
        text = resp["message"]["content"].strip()
    except Exception as exc:  # le pipeline continue même sans VLM
        log.warning("Description VLM impossible pour %s : %s", image_path, exc)
        return ""

    if text:
        cache[key] = text
        _cache_path().write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    return text
