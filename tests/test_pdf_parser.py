"""Tests de l'extraction PDF (sans base de données ni LLM)."""
from pathlib import Path

import pytest

from ingestion.indexer import build_nodes
from ingestion.pdf_parser import parse_pdf

PDF = Path(__file__).resolve().parents[1] / "attention is all you need.pdf"
pytestmark = pytest.mark.skipif(not PDF.exists(), reason="PDF de démonstration absent")


@pytest.fixture(scope="module")
def parsed(tmp_path_factory):
    out = tmp_path_factory.mktemp("extract")
    return parse_pdf(PDF, out / "img", out / "tbl")


def test_text_extracted_per_page(parsed):
    assert parsed.num_pages >= 10
    assert any("Multi-Head Attention" in p.text for p in parsed.pages)
    assert all(p.page >= 1 for p in parsed.pages)


def test_tables_extracted_with_caption(parsed):
    assert len(parsed.tables) >= 2
    assert any("BLEU" in t.markdown or "BLEU" in t.caption for t in parsed.tables)
    assert all(t.markdown.startswith("|") for t in parsed.tables)


def test_images_extracted_with_caption(parsed):
    assert len(parsed.images) >= 1
    assert all(Path(i.path).exists() for i in parsed.images)
    assert any("Figure 1" in i.caption for i in parsed.images)


def test_nodes_carry_metadata(parsed):
    nodes = build_nodes(parsed)
    types = {n.metadata["type"] for n in nodes}
    assert types == {"text", "table", "image"}
    for n in nodes:
        assert n.metadata["source"] == PDF.name
        assert n.metadata["page"] >= 1
        assert n.ref_doc_id == parsed.doc_id


def test_text_nodes_keep_their_own_page(parsed):
    """Régression : chaque passage doit garder le numéro de SA page (références vérifiables)."""
    nodes = [n for n in build_nodes(parsed) if n.metadata["type"] == "text"]
    pages = {n.metadata["page"] for n in nodes}
    assert len(pages) == len(parsed.pages)
    mh = next(n for n in nodes if "MultiHead(Q, K, V )" in n.text)
    assert mh.metadata["page"] == 5


def test_table_rows_keep_alignment(parsed):
    """Régression : la ligne « Transformer (big) » doit garder ses valeurs dans l'ordre des colonnes."""
    t2 = next(t for t in parsed.tables if t.caption.startswith("Table 2"))
    assert "Transformer (big) | 28.4 | 41.0 | 2.3 · 1019" in t2.rows_text


def test_pseudo_tool_calls_are_stripped():
    from agent.agent import _clean

    txt = 'Réponse.\n<function-call>\n{"name": "x", "arguments": {}}\n</function-call>'
    assert _clean(txt) == "Réponse."


CORPUS = Path(__file__).resolve().parents[1] / "data" / "corpus" / "pdf"


@pytest.mark.skipif(not (CORPUS / "DEP-CMP.pdf").exists(), reason="corpus fictif non généré")
def test_text_banner_is_not_a_figure(tmp_path):
    """Régression : l'encadré d'avertissement (bandeau rouge) ne doit pas être extrait comme figure."""
    p = parse_pdf(CORPUS / "DEP-CMP.pdf", tmp_path / "img", tmp_path / "tbl")
    assert p.images == []
    assert len(p.tables) >= 2


@pytest.mark.skipif(not (CORPUS / "MAN-CMP.pdf").exists(), reason="corpus fictif non généré")
def test_corpus_manual_figures_and_tables(tmp_path):
    p = parse_pdf(CORPUS / "MAN-CMP.pdf", tmp_path / "img", tmp_path / "tbl")
    assert len(p.images) == 2  # schéma de principe + panneau de commande
    assert any("Figure 2" in i.caption for i in p.images)
    assert any("37 kW" in t.markdown for t in p.tables)
