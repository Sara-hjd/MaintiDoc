"""Pipeline RAG classique (non agentique) : retrieve -> prompt -> LLM.

Sert de référence pour comparer avec l'agent LangChain (agent/agent.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage, SystemMessage

from llm.ollama_llm import get_chat_model
from retrieval.retriever import Hit, format_context, search_images, search_text

SYSTEM_PROMPT = """Tu es MaintiDoc, un assistant documentaire pour techniciens de maintenance.
Réponds UNIQUEMENT à partir du contexte fourni entre les balises <context>.
- Cite tes sources avec leurs identifiants [S1], [S2]… juste après chaque affirmation.
- Si l'information n'est pas dans le contexte, réponds : « Je ne sais pas : l'information
  n'apparaît pas dans les documents indexés. »
- N'invente aucune valeur numérique. Réponds dans la langue de la question.
- Tu ne pilotes aucun équipement et ne remplaces pas un technicien habilité."""

USER_TEMPLATE = """<context>
{context}
</context>

<question>
{question}
</question>"""


@dataclass
class RAGAnswer:
    answer: str
    sources: list[Hit] = field(default_factory=list)


VISUAL_HINTS = ("figure", "fig.", "schéma", "schema", "diagram", "image", "photo", "illustr",
                 "montre", "show", "architecture", "voyant", "panneau")


def answer(question: str, k: int = 5, n_images: int = 2, source: str | None = None,
           role: str | None = None) -> RAGAnswer:
    # Les descriptions VLM des figures sont dans l'index texte : elles remontent
    # naturellement si elles sont pertinentes.
    hits = search_text(question, k=k, source=source, role=role)
    # Question visuelle -> on ajoute la recherche CLIP fusionnée (texte -> image).
    if any(w in question.lower() for w in VISUAL_HINTS):
        seen = {h.metadata.get("image_path") for h in hits if h.type == "image"}
        for img in search_images(question, k=n_images, source=source, role=role):
            if img.metadata.get("image_path") not in seen:
                hits.append(img)
    context = format_context(hits)
    llm = get_chat_model()
    resp = llm.invoke([
        SystemMessage(SYSTEM_PROMPT),
        HumanMessage(USER_TEMPLATE.format(context=context, question=question)),
    ])
    return RAGAnswer(answer=resp.content, sources=hits)
