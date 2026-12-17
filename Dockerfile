# Image commune de MaintiDoc : API FastAPI, bot Telegram, interface Streamlit.
# Le LLM/VLM (Ollama) tourne sur l'hôte ; les modèles HuggingFace sont montés depuis ./models.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false

WORKDIR /app

# PyTorch CPU (le GPU de l'hôte n'est pas accessible depuis le conteneur sur macOS)
COPY requirements.txt .
RUN pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

COPY config.py ./
COPY ingestion ingestion
COPY retrieval retrieval
COPY llm llm
COPY agent agent
COPY workflow workflow
COPY gmao gmao
COPY mcp_server mcp_server
COPY api api
COPY bot bot
COPY ui ui
COPY corpus corpus
COPY scripts scripts

# Utilisateur non privilégié
RUN useradd --create-home --uid 1000 maintidoc && mkdir -p /app/data /app/logs && chown -R maintidoc /app
USER maintidoc

EXPOSE 8010 8501
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8010"]
