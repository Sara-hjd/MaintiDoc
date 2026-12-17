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


def structured_chat(schema, system: str, user: str, model: str | None = None, attempts: int = 3):
    """Appel Ollama avec sortie JSON contrainte par un schéma Pydantic, validée, avec reprises."""
    import time

    import ollama

    client = ollama.Client(host=settings.ollama_base_url, timeout=1200)
    last: Exception | None = None
    for i in range(attempts):
        if i:
            time.sleep(5 * i)
        try:
            resp = client.chat(model=model or settings.llm_model, format=schema.model_json_schema(),
                               messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                               options={"temperature": settings.llm_temperature, "num_predict": 4000,
                                        "num_ctx": 16384})
            return schema.model_validate_json(resp["message"]["content"])
        except Exception as exc:
            last = exc
    raise RuntimeError(f"Sortie structurée invalide après {attempts} tentatives : {last}")
