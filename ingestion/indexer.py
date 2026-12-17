"""Pipeline d'indexation : PDF -> nœuds LlamaIndex -> embeddings -> PGVector.

Étapes :
1. `parse_pdf` extrait texte (par page), tableaux (Markdown) et images (PNG).
2. Les images sont décrites par le VLM (Qwen-VL via Ollama).
3. Construction des nœuds LlamaIndex :
   - texte découpé avec `SentenceSplitter` (chunks de 512 tokens, recouvrement 64)
   - un nœud par tableau
   - un nœud par image (légende + description VLM)
   Chaque nœud porte ses métadonnées : doc_id, source, title, page, type, ...
4. Embeddings bge-m3 -> table `data_maintidoc_text`.
5. Embeddings CLIP des images -> table `data_maintidoc_clip`.

La ré-indexation d'un même fichier (même SHA-1) remplace l'ancienne version.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from llama_index.core import Document, StorageContext, VectorStoreIndex
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.schema import NodeRelationship, RelatedNodeInfo, TextNode

from config import settings
from ingestion.embeddings import clip_embed_images, get_text_embed_model
from ingestion.image_captioner import describe_image
from ingestion.pdf_parser import ParsedPDF, parse_pdf
from ingestion.vector_stores import get_clip_store, get_text_store

log = logging.getLogger(__name__)

# Métadonnées non injectées dans le texte embarqué / envoyé au LLM
_HIDDEN_KEYS = ["doc_id", "image_path", "table_path", "kind", "width", "height",
                "access_level", "version", "date", "file", "doc_type"]


@dataclass
class IngestionReport:
    doc_id: str
    source: str
    pages: int
    text_chunks: int
    tables: int
    images: int
    described_images: int


def _base_meta(parsed: ParsedPDF, page: int, type_: str) -> dict:
    return {"doc_id": parsed.doc_id, "source": parsed.source, "title": parsed.title,
            "page": page, "type": type_, **parsed.extra}


def _attach(node: TextNode, doc_id: str) -> TextNode:
    node.relationships[NodeRelationship.SOURCE] = RelatedNodeInfo(node_id=doc_id)
    node.excluded_embed_metadata_keys = _HIDDEN_KEYS
    node.excluded_llm_metadata_keys = _HIDDEN_KEYS
    return node


def build_nodes(parsed: ParsedPDF) -> list[TextNode]:
    # 1) Texte : un Document LlamaIndex par page puis découpage en passages.
    # Chaque page a un id unique (sinon LlamaIndex fusionne les métadonnées et
    # toutes les pages héritent du même numéro) ; `_attach` rattache ensuite
    # chaque nœud au PDF (ref_doc_id = SHA-1 du fichier) pour la suppression.
    page_docs = [
        Document(text=p.text, id_=f"{parsed.doc_id}_p{p.page}",
                 metadata=_base_meta(parsed, p.page, "text"))
        for p in parsed.pages
    ]
    splitter = SentenceSplitter(chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap)
    nodes = [_attach(n, parsed.doc_id) for n in splitter.get_nodes_from_documents(page_docs)]

    # 2) Tableaux
    for t in parsed.tables:
        parts = [t.caption] if t.caption else []
        if t.rows_text:
            parts.append("Lignes du tableau (une ligne par rangée, cellules séparées par |) :\n"
                         + t.rows_text)
        parts.append("Tableau (Markdown extrait automatiquement) :\n" + t.markdown)
        body = "\n\n".join(parts)
        meta = _base_meta(parsed, t.page, "table") | {"caption": t.caption, "table_path": t.csv_path}
        nodes.append(_attach(TextNode(text=body, metadata=meta), parsed.doc_id))

    # 3) Images (texte = légende + description VLM)
    for img in parsed.images:
        parts = [f"Figure (page {img.page})."]
        if img.caption:
            parts.append(f"Légende : {img.caption}")
        if img.description:
            parts.append(f"Description : {img.description}")
        meta = _base_meta(parsed, img.page, "image") | {
            "caption": img.caption, "image_path": img.path, "kind": img.kind,
            "width": img.width, "height": img.height,
        }
        nodes.append(_attach(TextNode(text="\n".join(parts), metadata=meta), parsed.doc_id))
    return nodes


def ingest_pdf(
    pdf_path: str | Path,
    describe_images: bool = True,
    progress: Callable[[str, float], None] | None = None,
    extra_metadata: dict | None = None,
) -> IngestionReport:
    settings.ensure_dirs()
    say = progress or (lambda msg, frac: log.info("[%3.0f%%] %s", frac * 100, msg))

    say("Extraction du PDF (texte, tableaux, images)…", 0.05)
    parsed = parse_pdf(pdf_path, settings.image_dir, settings.table_dir)
    parsed.extra = dict(extra_metadata or {})
    if parsed.extra.get("title"):
        parsed.title = parsed.extra.pop("title")

    described = 0
    if describe_images and parsed.images:
        for i, img in enumerate(parsed.images, 1):
            say(f"Description VLM de l'image {i}/{len(parsed.images)} (page {img.page})…",
                0.1 + 0.4 * i / len(parsed.images))
            img.description = describe_image(img.path, img.caption)
            described += bool(img.description)

    say("Construction des nœuds LlamaIndex…", 0.55)
    nodes = build_nodes(parsed)

    text_store, clip_store = get_text_store(), get_clip_store()
    # Idempotence : on supprime une éventuelle version précédente du même fichier
    for store in (text_store, clip_store):
        try:
            store.delete(parsed.doc_id)
        except Exception:
            pass

    say(f"Embeddings bge-m3 + insertion PGVector ({len(nodes)} nœuds)…", 0.6)
    VectorStoreIndex(
        nodes,
        storage_context=StorageContext.from_defaults(vector_store=text_store),
        embed_model=get_text_embed_model(),
        show_progress=False,
    )

    if parsed.images:
        say("Embeddings CLIP des images…", 0.9)
        vecs = clip_embed_images([img.path for img in parsed.images])
        clip_nodes = []
        for img, vec in zip(parsed.images, vecs):
            meta = _base_meta(parsed, img.page, "image") | {
                "caption": img.caption, "image_path": img.path, "kind": img.kind,
            }
            node = _attach(TextNode(text=img.caption or img.description[:500] or f"Image p.{img.page}",
                                    metadata=meta), parsed.doc_id)
            node.embedding = vec
            clip_nodes.append(node)
        clip_store.add(clip_nodes)

    say("Indexation terminée.", 1.0)
    return IngestionReport(
        doc_id=parsed.doc_id, source=parsed.source, pages=parsed.num_pages,
        text_chunks=sum(1 for n in nodes if n.metadata["type"] == "text"),
        tables=len(parsed.tables), images=len(parsed.images), described_images=described,
    )
