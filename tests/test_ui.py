"""Tests de l'interface Streamlit (AppTest), sans LLM : les traitements sont remplacés par des stubs."""
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from pathlib import Path

APP = str(Path(__file__).resolve().parents[1] / "ui" / "app.py")


@pytest.fixture
def calls(monkeypatch):
    log = {}
    import ingestion.embeddings as emb
    monkeypatch.setattr(emb, "get_text_embed_model", lambda: None)

    from llm.schemas import MaintiDocAnswer

    def answer_v2(question, photo_path=None, role=None, rerank_model=None, progress=None, **kw):
        log["v2"] = dict(question=question, photo=photo_path, role=role, reranker=rerank_model)
        if progress:
            progress("Recherche dans la documentation")
        hit = SimpleNamespace(text="Code E02 — Température d'huile excessive", score=7.1,
                              metadata={"source": "DEP-CMP.pdf", "page": 4, "type": "text", "exact_match": "E02"})
        return SimpleNamespace(answer=MaintiDocAnswer(answer="E02 : huile > 110 °C [S1]", confidence="élevée",
                                                      needs_clarification=False),
                               sources=[hit], family="compresseur", family_evidence="code", queries=[question],
                               timings={"generation_s": 1.0}, analysis=None)

    def ask(question, thread_id="default", role=None):
        log["agent"] = role
        return SimpleNamespace(answer="Réponse de l'agent", sources=[], steps=[])

    def rag_answer(question, role=None, **kw):
        log["rag"] = role
        return SimpleNamespace(answer="Réponse RAG", sources=[])

    def start(question, user_id, photo_path=None, thread_id=None, on_step=None):
        log["start"] = dict(user=user_id, photo=photo_path)
        for n in ("analyser", "documentation", "historique", "decider"):
            if on_step:
                on_step(n)
        return {"thread_id": "T1", "state": {"doc": {"answer": "Code E02", "sources": []}, "trace": ["décider"]},
                "pending_approval": {"draft": {"equipment_id": "CMP-101", "title": "Vanne thermostatique",
                                               "description": "E02 récidivant", "priority": "haute",
                                               "reason": "récidive"}}}

    def resume(thread_id, user_id, action, on_step=None, **edits):
        log["resume"] = dict(user=user_id, action=action, edits=edits)
        return {"thread_id": thread_id, "pending_approval": None,
                "state": {"final_answer": f"Ticket traité ({action})", "trace": ["répondre"]}}

    import agent.agent as ag
    import llm.multimodal_rag as mr
    import llm.rag as rag
    import workflow.graph as wf
    monkeypatch.setattr(mr, "answer_v2", answer_v2)
    monkeypatch.setattr(ag, "ask", ask)
    monkeypatch.setattr(rag, "answer", rag_answer)
    monkeypatch.setattr(wf, "start", start)
    monkeypatch.setattr(wf, "resume", resume)
    return log


def app(mode="v3", user="tech.amine") -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.selectbox[0].set_value(user)
    at.sidebar.radio[0].set_value(mode)
    return at.run()


def click(at, label_part):
    next(b for b in at.button if label_part in b.label).click()
    return at.run()


def test_loads_with_examples_and_service_status(calls):
    at = app("v3")
    assert not at.exception
    assert at.header[0].value.startswith("🎫 Assistant complet")
    assert sum("Exemple de l'énoncé" in b.label for b in at.button) == 1
    assert any("État des services" in e.label for e in at.sidebar.expander)
    assert all("/Users/" not in c.value for c in at.sidebar.caption)  # aucun chemin local affiché


def test_v2_example_uses_connected_user_role_and_photo(calls):
    at = click(app("v2", user="op.yassine"), "défaut P01")
    assert not at.exception
    assert calls["v2"]["role"] == "operateur"
    assert calls["v2"]["photo"].endswith("pmp_trip_P01.jpg")
    assert "110 °C" in at.chat_message[-1].markdown[0].value


@pytest.mark.parametrize("mode,key", [("agent", "agent"), ("rag", "rag")])
def test_part1_modes_receive_the_role(calls, mode, key):
    at = app(mode, user="op.yassine")
    at.chat_input[0].set_value("Que signifie le code E02 ?").run()
    assert not at.exception and calls[key] == "operateur"


def test_v3_approval_is_done_by_the_connected_user(calls):
    at = click(app("v3", user="tech.amine"), "Exemple de l'énoncé")
    assert calls["start"]["user"] == "tech.amine" and calls["start"]["photo"].endswith("cmp_fault_E02.jpg")
    assert at.text_input[0].value == "Vanne thermostatique"          # panneau d'approbation affiché
    assert at.chat_input[0].disabled                                   # pas de nouvelle question en attente
    assert not any(s.label == "Approbateur" for s in at.selectbox)     # plus de choix libre de l'approbateur
    at = click(at, "Approuver")
    assert calls["resume"] == {"user": "tech.amine", "action": "approve", "edits": {}}
    assert "Ticket traité (approve)" in at.chat_message[-1].markdown[0].value


def test_operator_is_warned_before_approving(calls):
    at = click(app("v3", user="op.yassine"), "Exemple de l'énoncé")
    assert any("ne permet pas d'approuver" in w.value for w in at.warning)
    at = click(at, "Approuver")
    assert calls["resume"]["user"] == "op.yassine"                     # c'est le serveur qui refusera


def test_errors_are_readable(calls, monkeypatch):
    import llm.multimodal_rag as mr

    def boom(*a, **k):
        raise ConnectionError("HTTPConnectionPool(host='localhost', port=11434): Connection refused")
    monkeypatch.setattr(mr, "answer_v2", boom)
    at = app("v2")
    at.chat_input[0].set_value("E02 ?").run()
    assert any("Ollama" in e.value for e in at.error)
    assert not at.exception


@pytest.mark.parametrize("user,name,marker", [("tech.amine", "Amine", "Technicien de maintenance"),
                                              ("elec.sara", "Sara", "schémas électriques"),
                                              ("op.yassine", "Yassine", "validée par un technicien")])
def test_welcome_is_personalised_for_the_connected_user(calls, user, name, marker):
    at = app("v3", user=user)
    html = " ".join(m.value for m in at.markdown)
    assert not at.exception
    assert f"{name} 👋" in html and marker in html
    assert "CMP-101" in html and "Votre parc" in html          # parc lu dans la GMAO
    assert name in at.chat_input[0].placeholder
