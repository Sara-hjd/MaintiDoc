"""Le rôle de l'utilisateur doit filtrer la recherche dans TOUS les modes (agent, RAG simple, V2)."""
import pytest
from langchain_core.messages import AIMessage


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def fake_search_text(query, k=None, types=None, source=None, role=None, family=None):
        calls.append(role)
        return []

    import agent.tools as tools
    import llm.rag as rag
    monkeypatch.setattr(tools, "search_text", fake_search_text)
    monkeypatch.setattr(rag, "search_text", fake_search_text)
    return calls


def test_agent_tools_receive_the_role_even_in_worker_threads(captured, monkeypatch):
    """Vrai chemin agent.ask() : deux appels d'outil parallèles (exécutés dans des threads)."""
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel

    import agent.agent as ag

    class FakeModel(GenericFakeChatModel):
        def bind_tools(self, tools, **kw):
            return self

    replies = iter([
        AIMessage(content="", tool_calls=[
            {"name": "search_documents", "args": {"query": "schéma électrique"}, "id": "1", "type": "tool_call"},
            {"name": "search_tables", "args": {"query": "codes"}, "id": "2", "type": "tool_call"}]),
        AIMessage(content="Réponse finale."),
    ])
    monkeypatch.setattr(ag, "get_chat_model", lambda: FakeModel(messages=replies))
    ag.build_agent.cache_clear()
    try:
        res = ag.ask("schéma électrique ?", thread_id="t-role", role="technicien")
    finally:
        ag.build_agent.cache_clear()
    assert res.answer == "Réponse finale."
    assert captured == ["technicien", "technicien"]


def test_role_is_not_leaked_between_requests(captured):
    from agent.tools import CURRENT_ROLE, search_documents

    assert CURRENT_ROLE.get() is None
    search_documents.invoke({"query": "x"})
    assert captured == [None]


def test_simple_rag_passes_the_role(captured, monkeypatch):
    import llm.rag as rag

    class FakeLLM:
        def invoke(self, messages):
            return AIMessage(content="ok")

    monkeypatch.setattr(rag, "get_chat_model", lambda: FakeLLM())
    rag.answer("Que signifie E02 ?", role="operateur")
    assert captured == ["operateur"]


def test_document_list_is_filtered_by_level(monkeypatch):
    import ingestion.vector_stores as vs

    rows = [{"source": "DEP-CMP.pdf", "access_level": "technicien"},
            {"source": "ELEC-CMP.pdf", "access_level": "electricien"},
            {"source": "attention.pdf", "access_level": None}]

    class Conn:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql):
            return [type("R", (), {"_mapping": r})() for r in rows]

    monkeypatch.setattr(vs, "get_engine", lambda: type("E", (), {"connect": lambda self: Conn()})())
    names = [d["source"] for d in vs.list_documents(["operateur", "technicien"])]
    assert names == ["DEP-CMP.pdf", "attention.pdf"]
