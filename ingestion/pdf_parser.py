"""Extraction multimodale d'un PDF : texte, tableaux et images.

PyMuPDF sert de moteur de lecture bas niveau ; le résultat est converti en
objets LlamaIndex (Document / TextNode) dans `ingestion/indexer.py`.

- Texte   : un bloc par page, avec numéro de page.
- Tableaux: détection native `page.find_tables()` -> Markdown.
- Images  : images matricielles intégrées + figures vectorielles (dessins)
            rendues en PNG ; la légende « Figure N: ... » est rattachée.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import fitz  # PyMuPDF

MIN_IMAGE_SIDE = 80          # px : ignore logos/puces
MIN_FIGURE_AREA_RATIO = 0.02  # part minimale de la page pour une figure vectorielle
RENDER_DPI = 150
MAX_FIGURE_ASPECT = 6         # au-delà : bandeau ou encadré de texte, pas une figure
MIN_FIGURE_STROKES = 6        # un simple cadre (4 traits) n'est pas une figure

CAPTION_RE = re.compile(r"^\s*(Figure|Fig\.|Table|Tableau)\s*\d+", re.IGNORECASE)


@dataclass
class PageText:
    page: int  # 1-indexé
    text: str


@dataclass
class ExtractedTable:
    page: int
    index: int
    markdown: str
    caption: str = ""
    csv_path: str = ""
    rows_text: str = ""  # lignes reconstruites par position (plus fiable pour les valeurs)


@dataclass
class ExtractedImage:
    page: int
    index: int
    path: str
    width: int
    height: int
    kind: str  # "raster" | "vector"
    caption: str = ""
    description: str = ""  # rempli par le VLM


@dataclass
class ParsedPDF:
    doc_id: str
    source: str
    title: str
    num_pages: int
    pages: list[PageText] = field(default_factory=list)
    tables: list[ExtractedTable] = field(default_factory=list)
    images: list[ExtractedImage] = field(default_factory=list)
    extra: dict = field(default_factory=dict)  # métadonnées du catalogue (famille, version, accès…)


def file_sha1(path: str | Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _find_caption(page: fitz.Page, bbox: fitz.Rect, prefixes=("figure", "fig")) -> str:
    """Cherche le bloc de texte de légende le plus proche (sous ou au-dessus du bbox)."""
    best, best_dist = "", float("inf")
    for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
        t = " ".join(text.split())
        if not t.lower().startswith(prefixes):
            continue
        # distance verticale au bbox (sous la figure en priorité)
        if y0 >= bbox.y1 - 5:
            dist = y0 - bbox.y1
        elif y1 <= bbox.y0 + 5:
            dist = (bbox.y0 - y1) * 1.5
        else:
            dist = 0
        if dist < best_dist and dist < 120:
            best, best_dist = t, dist
    return best


def _table_rows_text(page: fitz.Page, bbox: fitz.Rect, y_tol: float = 3.0) -> str:
    """Reconstruit les lignes du tableau à partir de la position des mots.

    `find_tables` fusionne parfois des cellules (en-têtes multi-lignes) ; regrouper
    les mots par ordonnée puis les trier par abscisse conserve l'alignement
    « libellé de ligne -> valeurs », essentiel pour répondre aux questions chiffrées.
    """
    words = page.get_text("words", clip=bbox)  # (x0, y0, x1, y1, mot, bloc, ligne, n)
    rows: list[list[tuple]] = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        yc = (w[1] + w[3]) / 2
        if rows and abs(((rows[-1][0][1] + rows[-1][0][3]) / 2) - yc) <= y_tol:
            rows[-1].append(w)
        else:
            rows.append([w])
    lines = []
    for row in rows:
        row.sort(key=lambda w: w[0])
        cells, prev_x1 = [], None
        for w in row:
            # un écart horizontal important = nouvelle cellule
            if prev_x1 is not None and w[0] - prev_x1 > 8:
                cells.append("|")
            cells.append(w[4])
            prev_x1 = w[2]
        lines.append(" ".join(cells))
    return "\n".join(lines)


def _extract_raster_images(page, page_no, out_dir, stem, start_idx) -> list[ExtractedImage]:
    images: list[ExtractedImage] = []
    seen: set[int] = set()
    for info in page.get_images(full=True):
        xref = info[0]
        if xref in seen:
            continue
        seen.add(xref)
        rects = page.get_image_rects(xref)
        if not rects:
            continue
        rect = rects[0]
        try:
            pix = page.get_pixmap(clip=rect, dpi=RENDER_DPI)
        except Exception:
            continue
        if min(pix.width, pix.height) < MIN_IMAGE_SIDE:
            continue
        idx = start_idx + len(images)
        path = out_dir / f"{stem}_p{page_no}_img{idx}.png"
        pix.save(path)
        images.append(
            ExtractedImage(page_no, idx, str(path), pix.width, pix.height, "raster",
                           caption=_find_caption(page, rect))
        )
    return images


def _extract_vector_figures(page, page_no, out_dir, stem, start_idx, avoid: list[fitz.Rect]) -> list[ExtractedImage]:
    """Rend les zones de dessins vectoriels (schémas, courbes) qui ne sont pas des tableaux."""
    figures: list[ExtractedImage] = []
    try:
        clusters = page.cluster_drawings()
    except Exception:
        return figures
    page_area = page.rect.width * page.rect.height
    drawings = page.get_drawings()
    for rect in clusters:
        if rect.width * rect.height < MIN_FIGURE_AREA_RATIO * page_area:
            continue
        # bandeaux / encadrés de texte : très allongés ou composés de quelques traits seulement
        if rect.width / max(rect.height, 1) > MAX_FIGURE_ASPECT:
            continue
        if sum(1 for d in drawings if fitz.Rect(d["rect"]).intersects(rect)) < MIN_FIGURE_STROKES:
            continue
        if any(rect.intersects(a) and (rect & a).get_area() > 0.5 * rect.get_area() for a in avoid):
            continue  # déjà couvert par un tableau ou une image
        clip = rect + (-4, -4, 4, 4)
        pix = page.get_pixmap(clip=clip, dpi=RENDER_DPI)
        if min(pix.width, pix.height) < MIN_IMAGE_SIDE:
            continue
        idx = start_idx + len(figures)
        path = out_dir / f"{stem}_p{page_no}_fig{idx}.png"
        pix.save(path)
        figures.append(
            ExtractedImage(page_no, idx, str(path), pix.width, pix.height, "vector",
                           caption=_find_caption(page, rect))
        )
    return figures


def parse_pdf(pdf_path: str | Path, image_dir: str | Path, table_dir: str | Path | None = None) -> ParsedPDF:
    pdf_path = Path(pdf_path)
    image_dir = Path(image_dir)
    image_dir.mkdir(parents=True, exist_ok=True)
    if table_dir:
        Path(table_dir).mkdir(parents=True, exist_ok=True)

    doc_id = file_sha1(pdf_path)
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", pdf_path.stem)[:40] + "_" + doc_id[:8]

    with fitz.open(pdf_path) as pdf:
        title = (pdf.metadata or {}).get("title") or pdf_path.stem
        parsed = ParsedPDF(doc_id=doc_id, source=pdf_path.name, title=title, num_pages=pdf.page_count)

        for page in pdf:
            page_no = page.number + 1
            text = page.get_text("text").strip()
            if text:
                parsed.pages.append(PageText(page_no, text))

            # --- Tableaux
            table_rects: list[fitz.Rect] = []
            try:
                found = page.find_tables()
                tables = found.tables
            except Exception:
                tables = []
            for t in tables:
                md = t.to_markdown().strip()
                if not md or t.row_count < 2 or t.col_count < 2:
                    continue
                rect = fitz.Rect(t.bbox)
                table_rects.append(rect)
                idx = len(parsed.tables)
                tbl = ExtractedTable(page_no, idx, md, caption=_find_caption(page, rect, ("table", "tableau")),
                                     rows_text=_table_rows_text(page, rect))
                if table_dir:
                    csv = Path(table_dir) / f"{stem}_p{page_no}_table{idx}.md"
                    csv.write_text(md, encoding="utf-8")
                    tbl.csv_path = str(csv)
                parsed.tables.append(tbl)

            # --- Images
            raster = _extract_raster_images(page, page_no, image_dir, stem, len(parsed.images))
            parsed.images.extend(raster)
            avoid = table_rects + [
                r for info in page.get_images(full=True) for r in page.get_image_rects(info[0])
            ]
            parsed.images.extend(
                _extract_vector_figures(page, page_no, image_dir, stem, len(parsed.images), avoid)
            )

    return parsed
