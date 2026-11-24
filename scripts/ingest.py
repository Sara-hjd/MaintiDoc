"""Indexe un ou plusieurs PDF dans PGVector.

Usage :
    python -m scripts.ingest "attention is all you need.pdf"
    python -m scripts.ingest data/pdf/*.pdf --no-vlm
    python -m scripts.ingest --reset "attention is all you need.pdf"   # après changement de modèle
"""
from __future__ import annotations

import argparse
import logging
import shutil
from pathlib import Path

from config import settings
from ingestion.indexer import ingest_pdf


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdfs", nargs="+", help="Fichiers PDF à indexer")
    ap.add_argument("--no-vlm", action="store_true", help="Ne pas décrire les images avec le VLM")
    ap.add_argument("--reset", action="store_true",
                    help="Vide la base avant indexation (obligatoire après un changement de modèle d'embedding)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings.ensure_dirs()
    if args.reset:
        from ingestion.vector_stores import reset_tables
        reset_tables()
        print("Tables PGVector supprimées.")
    for pdf in args.pdfs:
        src = Path(pdf)
        dst = settings.pdf_dir / src.name
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)  # conserve une copie dans data/pdf
        report = ingest_pdf(dst, describe_images=not args.no_vlm)
        print(report)


if __name__ == "__main__":
    main()
