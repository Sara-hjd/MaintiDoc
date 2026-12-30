"""Tests de l'étape 2 sans LLM ni base : accès, requêtes photo, validation des sorties."""
import pytest

from llm.photo_analyzer import is_ambiguous, real_ambiguities, to_queries
from llm.schemas import Citation, Indicator, MaintiDocAnswer, PhotoAnalysis
from retrieval.access import allowed_levels


def _photo(**kw) -> PhotoAnalysis:
    base = dict(equipment_type="compresseur", brand_model="AERIS CV-37", indicators=[], display_code=None,
                visible_text=[], observations="Panneau de commande.", image_quality="bonne", ambiguities=[])
    return PhotoAnalysis(**(base | kw))


def test_roles_are_hierarchical():
    assert allowed_levels("operateur") == ["operateur"]
    assert "electricien" not in allowed_levels("technicien")
    assert set(allowed_levels("technicien")) < set(allowed_levels("electricien"))
    assert allowed_levels(None) is None
    with pytest.raises(ValueError):
        allowed_levels("admin")


def test_queries_prioritise_display_code_and_warning_leds():
    a = _photo(display_code="E02", indicators=[Indicator(color="rouge", state="allumé fixe", label="FAULT"),
                                                Indicator(color="vert", state="allumé fixe", label="POWER")])
    qs = to_queries(a, "que faire ?")
    assert qs[0].startswith("Code E02 AERIS CV-37")
    assert any("rouge FAULT" in q for q in qs)
    assert not any("POWER" in q for q in qs)  # un voyant vert fixe n'est pas un signal utile


def test_ambiguity_detection():
    assert not is_ambiguous(_photo(display_code="A01"))
    assert is_ambiguous(_photo(equipment_type="inconnu", brand_model=None))
    # un code lisible suffit à lever l'ambiguïté (la famille est retrouvée via le guide de dépannage)
    assert not is_ambiguous(_photo(equipment_type="inconnu", brand_model=None, display_code="P01"))
    assert real_ambiguities(_photo(ambiguities=["Aucune ambiguïté détectée", "Afficheur flou"])) == ["Afficheur flou"]


def test_validate_drops_invalid_citations_and_forces_clarification():
    from llm.multimodal_rag import _validate

    ans = MaintiDocAnswer(answer="x [S1] [S9]", citations=[Citation(source_id="S1", quote="a"),
                                                         Citation(source_id="S9", quote="b")],
                          confidence="élevée", needs_clarification=False)
    out = _validate(ans, n_sources=3, analysis=_photo(equipment_type="inconnu", brand_model=None))
    assert [c.source_id for c in out.citations] == ["S1"]
    assert out.needs_clarification and out.clarification_question
    assert any("retirées" in u for u in out.uncertainties)


def test_validate_downgrades_confidence_without_citation():
    from llm.multimodal_rag import _validate

    ans = MaintiDocAnswer(answer="x", citations=[], confidence="élevée", needs_clarification=False)
    assert _validate(ans, 3, None).confidence == "moyenne"


def test_placeholder_values_are_normalised():
    from llm.photo_analyzer import _clean

    a = _clean(_photo(equipment_type="inconnu", brand_model="Inconnu", display_code="illisible",
                      indicators=[Indicator(color="orange", state="éteint", label="WARN")]))
    assert a.display_code is None and a.brand_model is None and a.indicators == []
    assert is_ambiguous(a)


def test_citations_rebuilt_from_markers_when_list_is_empty():
    from llm.multimodal_rag import _validate
    from retrieval.retriever import Hit

    hits = [Hit(text="Code E02 — Température d'huile excessive", score=1.0),
            Hit(text="PR-CMP-06 Nettoyage du refroidisseur", score=0.5)]
    ans = MaintiDocAnswer(answer="E02 : huile > 110 °C [S1]. Nettoyer [S2] puis [S1]. [S7]", citations=[],
                          confidence="élevée", needs_clarification=False)
    out = _validate(ans, len(hits), None, hits)
    assert [c.source_id for c in out.citations] == ["S1", "S2"]          # S7 n'existe pas : ignoré
    assert out.citations[0].quote.startswith("Code E02") and out.confidence == "élevée"
