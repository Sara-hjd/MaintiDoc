"""Indexe le corpus documentaire décrit par data/corpus/catalog.json.

Les métadonnées du catalogue (famille, modèle, type, version, niveau d'accès)
sont ajoutées à chaque passage, ce qui permet le filtrage par rôle et par famille.

Usage :
    python -m corpus.build                  # (re)génère le corpus fictif
    python -m scripts.ingest_corpus --reset # vide la base puis indexe tout
"""
from __future__ import annotations

import argparse
import json
import logging
import time

from config import settings
from ingestion.indexer import ingest_pdf

CORPUS = settings.root_dir / "data" / "corpus"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="Vide la base avant indexation")
    ap.add_argument("--no-vlm", action="store_true", help="Ne pas décrire les figures avec le VLM")
    ap.add_argument("--with-demo", action="store_true", help="Indexe aussi le PDF « Attention » de la Partie I")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)

    if args.reset:
        from ingestion.vector_stores import reset_tables
        reset_tables()

    catalog = json.loads((CORPUS / "catalog.json").read_text(encoding="utf-8"))
    t0 = time.time()
    for i, entry in enumerate(catalog, 1):
        meta = {k: entry[k] for k in ("title", "family", "model", "doc_type", "version", "date", "access_level")}
        rep = ingest_pdf(CORPUS / "pdf" / entry["file"], describe_images=not args.no_vlm,
                         progress=lambda *_: None, extra_metadata=meta)
        print(f"[{i:2d}/{len(catalog)}] {entry['file']:<22} {rep.text_chunks:3d} passages, "
              f"{rep.tables} tableaux, {rep.images} figures", flush=True)
    if args.with_demo:
        demo = settings.root_dir / "attention is all you need.pdf"
        ingest_pdf(demo, progress=lambda *_: None,
                   extra_metadata={"family": "demo", "doc_type": "article", "access_level": "operateur",
                                   "version": "NeurIPS 2017"})
        print(f"+ {demo.name}")
    print(f"Terminé en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
