"""Outils de recherche exposés à l'agent LangChain.

Chaque outil renvoie (contenu texte pour le LLM, artefact structuré pour l'UI)
grâce à `response_format="content_and_artifact"` : l'interface peut ainsi
afficher les sources et les images sans re-parser la réponse.
"""
from __future__ import annotations

from contextvars import ContextVar

from langchain_core.tools import tool

from ingestion.vector_stores import list_documents
from retrieval import retriever
from retrieval.retriever import Hit, search_text


# Rôle de l'utilisateur pour la requête en cours. Il est fixé par le code (agent.ask), jamais
# par le LLM : le modèle ne peut pas élargir ses propres droits d'accès.
CURRENT_ROLE: ContextVar[str | None] = ContextVar("maintidoc_role", default=None)


def _render(hits: list[Hit], empty: str) -> str:
    if not hits:
        return empty
    out = []
    for h in hits:
        out.append(f"Source : ({h.reference}) | score={h.score:.3f}\n{h.text.strip()}")
    return "\n\n---\n\n".join(out)


def _artifact(hits: list[Hit]) -> list[dict]:
    return [{"text": h.text, "score": h.score, "metadata": h.metadata} for h in hits]


@tool(response_format="content_and_artifact")
def search_documents(query: str, k: int = 5) -> tuple[str, list[dict]]:
    """Recherche sémantique dans les passages TEXTE des documents techniques indexés.
    À utiliser pour les définitions, explications, procédures et descriptions.
    `query` : requête courte et précise (reformule la question si besoin).
    `k` : nombre de passages (1 à 10)."""
    hits = search_text(query, k=max(1, min(k, 10)), types=["text"], role=CURRENT_ROLE.get())
    return _render(hits, "Aucun passage trouvé."), _artifact(hits)


@tool(response_format="content_and_artifact")
def search_tables(query: str, k: int = 3) -> tuple[str, list[dict]]:
    """Recherche dans les TABLEAUX extraits des documents (valeurs numériques,
    résultats, paramètres, comparaisons, spécifications). Renvoie les tableaux en Markdown."""
    hits = search_text(query, k=max(1, min(k, 5)), types=["table"], role=CURRENT_ROLE.get())
    return _render(hits, "Aucun tableau trouvé."), _artifact(hits)


@tool(response_format="content_and_artifact")
def search_images(query: str, k: int = 2) -> tuple[str, list[dict]]:
    """Recherche de FIGURES / schémas / images (recherche CLIP texte->image fusionnée
    avec les descriptions générées par le VLM). À utiliser pour les questions sur
    un schéma, une architecture, un diagramme ou « que montre la figure … »."""
    hits = retriever.search_images(query, k=max(1, min(k, 4)), role=CURRENT_ROLE.get())
    return _render(hits, "Aucune figure trouvée."), _artifact(hits)


@tool
def list_indexed_documents() -> str:
    """Liste les documents disponibles dans la base documentaire, avec le nombre
    de passages texte, tableaux et figures de chacun."""
    from retrieval.access import allowed_levels

    docs = list_documents(allowed_levels(CURRENT_ROLE.get()))
    if not docs:
        return "Aucun document indexé."
    return "\n".join(
        f"- {d['source']} (titre : {d['title']}) : {d['n_text']} passages, "
        f"{d['n_table']} tableaux, {d['n_image']} figures"
        for d in docs
    )


ALL_TOOLS = [search_documents, search_tables, search_images, list_indexed_documents]
