"""Analyse d'une photo d'équipement par le VLM (L2.1).

Le VLM (Qwen3-VL via Ollama) produit une sortie structurée `PhotoAnalysis`
(sortie JSON contrainte par le schéma Pydantic). Cette analyse sert ensuite à :
- construire des requêtes de recherche documentaire (`to_queries`) ;
- détecter les ambiguïtés qui imposent une demande de clarification.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import ollama

from config import settings
from llm.schemas import PhotoAnalysis

log = logging.getLogger(__name__)

PROMPT = """Tu es un assistant pour techniciens de maintenance industrielle.
Analyse cette photo d'équipement de façon FACTUELLE.
- Identifie le type d'équipement (compresseur, pompe ou inconnu) uniquement à partir d'indices visibles.
- Recopie exactement la marque/modèle et le code de l'afficheur s'ils sont lisibles.
- Examine CHAQUE voyant rond du panneau un par un. Un voyant ALLUMÉ est de couleur vive (vert, orange,
  rouge) souvent entouré d'un halo lumineux ; un voyant ÉTEINT est gris foncé. Liste dans `indicators`
  tous les voyants allumés avec leur couleur et le libellé écrit sous le voyant (ex. POWER, FAULT).
- Un voyant n'est « clignotant » que si un indice visuel l'indique (ex. motif « ((( ))) » sous le voyant).
- Signale dans `ambiguities` tout ce qui est incertain (photo floue, marque absente, afficheur illisible…).
N'invente rien qui ne soit pas visible.{hint}"""


def _cache_file():
    return settings.image_dir / "photo_analysis_cache.json"


def analyze_photo(image_path: str, user_hint: str = "") -> PhotoAnalysis:
    """Analyse VLM (mise en cache par empreinte de l'image + contexte + modèle)."""
    key = hashlib.sha1(Path(image_path).read_bytes() + user_hint.encode() + settings.vlm_model.encode()).hexdigest()
    try:
        cache = json.loads(_cache_file().read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    if key in cache:
        return PhotoAnalysis.model_validate(cache[key])
    result = _analyze(image_path, user_hint)
    cache[key] = result.model_dump()
    settings.image_dir.mkdir(parents=True, exist_ok=True)
    _cache_file().write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def _analyze(image_path: str, user_hint: str) -> PhotoAnalysis:
    hint = f"\nContexte donné par le technicien : « {user_hint} »" if user_hint else ""
    client = ollama.Client(host=settings.ollama_base_url, timeout=900)
    resp = client.chat(
        model=settings.vlm_model,
        messages=[{"role": "user", "content": PROMPT.format(hint=hint), "images": [image_path]}],
        format=PhotoAnalysis.model_json_schema(),
        think=False,
        options={"temperature": 0.0, "num_predict": 3000, "num_ctx": 16384},
    )
    return _clean(PhotoAnalysis.model_validate_json(resp["message"]["content"]))


_PLACEHOLDERS = {"", "inconnu", "inconnue", "illisible", "aucun", "aucune", "n/a", "na", "none", "null",
                 "non visible", "non lisible", "absent", "-", "--", "?"}


def _clean(a: PhotoAnalysis) -> PhotoAnalysis:
    """Le VLM écrit parfois « inconnu » au lieu de laisser un champ vide : on normalise."""
    if a.display_code and a.display_code.strip().lower() in _PLACEHOLDERS:
        a.display_code = None
    if a.brand_model and a.brand_model.strip().lower() in _PLACEHOLDERS:
        a.brand_model = None
    a.indicators = [i for i in a.indicators if i.state != "éteint"]
    return a


def to_queries(a: PhotoAnalysis, question: str = "") -> list[str]:
    """Requêtes documentaires dérivées de l'analyse (le code affiché est le signal le plus fiable)."""
    equip = {"compresseur": "compresseur", "pompe": "pompe"}.get(a.equipment_type, "")
    model = a.brand_model or equip
    queries = []
    if a.display_code:
        queries.append(f"Code {a.display_code.strip()} {model} signification causes actions".strip())
    for ind in a.indicators:
        if ind.color in ("orange", "rouge") or ind.state == "clignotant":
            queries.append(f"voyant {ind.color} {ind.label or ''} {ind.state} {model} signification".strip())
    if question:
        queries.append(f"{question} {model}".strip())
    return list(dict.fromkeys(q for q in queries if q)) or [a.observations]


def is_ambiguous(a: PhotoAnalysis) -> bool:
    """Ambiguïté bloquante : équipement non identifié et aucun code lisible."""
    return (a.equipment_type == "inconnu" and not a.brand_model) and not a.display_code


def real_ambiguities(a: PhotoAnalysis) -> list[str]:
    """Le VLM écrit parfois « Aucune ambiguïté… » dans la liste : on l'ignore."""
    return [x for x in a.ambiguities if not x.strip().lower().startswith(("aucun", "none", "pas d'ambigu"))]


def summary(a: PhotoAnalysis) -> str:
    inds = ", ".join(f"{i.color} {i.state}{f' ({i.label})' if i.label else ''}" for i in a.indicators) or "aucun"
    amb = real_ambiguities(a)
    return (f"Équipement : {a.brand_model or a.equipment_type} · voyants allumés : {inds} · "
            f"afficheur : {a.display_code or 'illisible/absent'} · qualité : {a.image_quality}"
            + (f" · incertitudes : {'; '.join(amb)}" if amb else ""))
