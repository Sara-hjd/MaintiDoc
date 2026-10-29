# MaintiDoc - Assistant Documentaire pour Techniciens de Maintenance

Projet RAG multimodal agentique pour l'assistance documentaire en maintenance.

## Architecture
- `ingestion/` : parsing PDF, extraction texte/images/tableaux
- `retrieval/` : recherche vectorielle dans PGVector
- `llm/` : intégration LLM (Qwen via Ollama)
- `agent/` : agent LangChain avec outils de recherche
- `ui/` : interface Streamlit
- `data/` : PDFs, images extraites, tableaux

## État du projet
- Étape 0 : Initialisation du projet ✅

## Installation
```bash
source venv/bin/activate
pip install -r requirements.txt
```

## Usage
(Détails à venir au fil des étapes)
