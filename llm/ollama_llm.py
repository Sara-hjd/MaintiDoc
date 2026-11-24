"""LLM open source servi localement par Ollama (Qwen par défaut)."""
from __future__ import annotations

from functools import lru_cache

from langchain_ollama import ChatOllama

from config import settings


@lru_cache(maxsize=4)
def get_chat_model(model: str | None = None, temperature: float | None = None) -> ChatOllama:
    return ChatOllama(
        model=model or settings.llm_model,
        base_url=settings.ollama_base_url,
        temperature=settings.llm_temperature if temperature is None else temperature,
        reasoning=False,   # désactive le mode « thinking » de Qwen3 pour des réponses directes
        num_ctx=16384,
    )
