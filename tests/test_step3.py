"""Tests de l'étape 3 sans LLM : jetons, service GMAO (MCP), branches du workflow LangGraph."""
import time

import pytest

from gmao import db, security, service


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("MAINTIDOC_SECRET", "secret-de-test")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "gmao.db")
    db.init_db()


def tok(user="tech.amine", role="technicien"):
    return security.issue_user_token(user, role)


TITLE, DESC = "Contrôler la vanne thermostatique", "E02 récidivant, contrôle ouverture 71 °C (PR-CMP-06)."


# ------------------------------------------------------------------ jetons
def test_tampered_or_expired_tokens_are_rejected():
    t = tok()
    body, sig = t.split(".")
    with pytest.raises(security.TokenError, match="signature"):
        security.verify_user_token(body + "." + sig[:-2] + "AA")
    with pytest.raises(security.TokenError, match="expiré"):
        security.verify_user_token(security.issue_user_token("tech.amine", "technicien", ttl=-1))
    with pytest.raises(security.TokenError, match="type"):
        security.verify_user_token(security.issue_approval_token(t, "CMP-101", TITLE, DESC, "haute"))


def test_operator_cannot_approve():
    with pytest.raises(security.TokenError, match="ne peut pas approuver"):
        security.issue_approval_token(tok("op.yassine", "operateur"), "CMP-101", TITLE, DESC, "haute")


def test_content_hash_ignores_whitespace_but_not_content():
    h = security.content_hash("cmp-101", "  Titre  ", "a  b", "Haute")
    assert h == security.content_hash("CMP-101", "Titre", "a b", "haute")
    assert h != security.content_hash("CMP-101", "Titre", "a b c", "haute")


# ------------------------------------------------------------------ service GMAO
def test_reads_require_valid_identity():
    assert len(service.get_equipment_history("CMP-101", tok())["interventions"]) == 4
    assert service.get_open_tickets("CMP-102", tok())["open_tickets"][0]["ticket_id"] == "TCK-SEED-0001"
    with pytest.raises(service.AccessDenied):
        service.get_equipment_history("CMP-101", "faux.jeton")
    with pytest.raises(ValueError, match="inconnu"):
        service.get_equipment_history("XYZ-999", tok())


def test_create_requires_matching_approval():
    t = tok()
    ap = security.issue_approval_token(t, "CMP-101", TITLE, DESC, "haute")
    with pytest.raises(service.AccessDenied, match="modifié"):
        service.create_ticket("CMP-101", TITLE + " (modifié)", DESC, ap, t, "haute")
    with pytest.raises(service.AccessDenied, match="autre équipement"):
        service.create_ticket("CMP-102", TITLE, DESC, ap, t, "haute")
    with pytest.raises(service.AccessDenied, match="autre utilisateur"):
        service.create_ticket("CMP-101", TITLE, DESC, ap, tok("elec.sara", "electricien"), "haute")
    r = service.create_ticket("CMP-101", TITLE, DESC, ap, t, "haute")
    assert r["created"] and r["ticket"]["approved_by"] == "tech.amine"


def test_idempotence_and_single_use_token():
    t = tok()
    ap = security.issue_approval_token(t, "CMP-101", TITLE, DESC, "haute")
    first = service.create_ticket("CMP-101", TITLE, DESC, ap, t, "haute")
    again = service.create_ticket("CMP-101", TITLE, DESC, ap, t, "haute")          # même requête rejouée
    other = service.create_ticket("CMP-101", TITLE, DESC,                            # nouvelle approbation, même contenu
                                  security.issue_approval_token(t, "CMP-101", TITLE, DESC, "haute"), t, "haute")
    assert first["created"] and again["duplicate"] and other["duplicate"]
    assert again["ticket"]["ticket_id"] == first["ticket"]["ticket_id"]
    with db.connect() as c:
        assert c.execute("SELECT COUNT(*) FROM tickets WHERE equipment_id='CMP-101'").fetchone()[0] == 1
        outcomes = [r[0] for r in c.execute("SELECT outcome FROM audit WHERE tool='create_ticket'")]
    assert outcomes[0].startswith("créé") and all(o.startswith("doublon") for o in outcomes[1:])


# ------------------------------------------------------------------ workflow LangGraph
class FakeGMAO:
    """Remplace le client MCP (sous-processus) par un appel direct au même service."""

    def __init__(self, user_token):
        self.t = user_token

    def get_equipment_history(self, eq, limit=10):
        return service.get_equipment_history(eq, self.t, limit)

    def get_open_tickets(self, eq):
        return service.get_open_tickets(eq, self.t)

    def create_ticket(self, eq, title, desc, ap, priority="normale"):
        return service.create_ticket(eq, title, desc, ap, self.t, priority)


@pytest.fixture
def graph(monkeypatch):
    from langgraph.checkpoint.memory import InMemorySaver

    from workflow import graph as wf

    decision = {"ticket_needed": True, "reason": "E02 récidivant", "duplicate_of": None,
                "title": TITLE, "description": DESC, "priority": "haute"}
    monkeypatch.setattr(wf, "GMAOClient", FakeGMAO)
    monkeypatch.setattr(wf, "documentation", lambda s: {"doc": {"answer": "Code E02 : température d'huile [S1]"}})
    monkeypatch.setattr(wf, "decider", lambda s: {"decision": dict(decision, **s.get("_force", {}))})
    return wf, wf.build_graph(InMemorySaver())


def run(wf, app, question, user="tech.amine", role="technicien"):
    cfg = {"configurable": {"thread_id": f"t{time.time_ns()}"}}
    app.invoke({"question": question, "user_id": user, "role": role}, cfg)
    return cfg


def test_workflow_stops_for_approval_then_creates_ticket(graph):
    from langgraph.types import Command

    wf, app = graph
    cfg = run(wf, app, "E02 sur CMP-101, prépare un ticket")
    snap = app.get_state(cfg)
    assert snap.next == ("approbation",)                     # suspendu : rien n'est créé sans humain
    assert service.get_open_tickets("CMP-101", tok())["open_tickets"] == []
    app.invoke(Command(resume={"action": "approve", "user_id": "tech.amine"}), cfg)
    st = app.get_state(cfg).values
    assert st["ticket"]["created"]
    assert "approval_token" not in st["approval"]            # jetons retirés de l'état sauvegardé
    assert "✅ Ticket" in st["final_answer"]


def test_workflow_rejection_and_unauthorised_approver(graph):
    from langgraph.types import Command

    wf, app = graph
    cfg = run(wf, app, "E02 sur CMP-101, prépare un ticket")
    app.invoke(Command(resume={"action": "reject", "user_id": "tech.amine"}), cfg)
    assert "ticket" not in app.get_state(cfg).values

    cfg = run(wf, app, "E02 sur CMP-101, prépare un ticket")
    app.invoke(Command(resume={"action": "approve", "user_id": "op.yassine"}), cfg)  # opérateur : non habilité
    st = app.get_state(cfg).values
    assert st["approval"]["status"] == "non habilité" and "ticket" not in st
    assert service.get_open_tickets("CMP-101", tok())["open_tickets"] == []


def test_workflow_without_equipment_skips_history(graph):
    wf, app = graph
    cfg = run(wf, app, "Que signifie le code E02 ?")
    st = app.get_state(cfg).values
    assert app.get_state(cfg).next == () and "history" not in st and "decision" not in st
    assert "précisez l'identifiant" not in st["final_answer"]  # pas de demande de ticket ni de code photo


def test_workflow_duplicate_skips_approval(graph, monkeypatch):
    wf, app = graph
    monkeypatch.setattr(wf, "decider", lambda s: {"decision": {"ticket_needed": True, "reason": "déjà couvert",
                                                                "duplicate_of": "TCK-SEED-0001", "title": "x",
                                                                "description": "y", "priority": "normale"}})
    from langgraph.checkpoint.memory import InMemorySaver

    app2 = wf.build_graph(InMemorySaver())
    cfg = run(wf, app2, "A03 sur CMP-102, ticket ?")
    st = app2.get_state(cfg).values
    assert app2.get_state(cfg).next == () and "TCK-SEED-0001" in st["final_answer"]


def test_mcp_server_over_stdio_lists_the_three_tools():
    """Test d'intégration : vrai serveur MCP en sous-processus, cycle initialize -> tools/list."""
    from mcp_server.client import GMAOClient

    names = {t["name"] for t in GMAOClient(tok()).list_tools()}
    assert names == {"get_equipment_history", "get_open_tickets", "create_ticket"}
