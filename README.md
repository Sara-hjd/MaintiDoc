# MaintiDoc — Assistant documentaire multimodal et agentique

Assistant de questions-réponses pour techniciens de maintenance : il indexe des PDF
techniques (texte, tableaux, figures) et répond avec des **références vérifiables**
(document + page). Le système ne pilote aucun équipement et ne remplace pas un
technicien habilité.

> Partie I — RAG multimodal agentique (LlamaIndex + PGVector + CLIP + Qwen/Ollama + LangChain + Streamlit).
> Document de démonstration : *Attention Is All You Need* (recommandé par l'énoncé).

## Architecture

```
Indexation :  PDF ─► PyMuPDF / LlamaIndex ─┬─ texte ─► SentenceSplitter ─┐
                                           ├─ tableaux (Markdown) ───────┼─► bge-m3 ─► PGVector  data_maintidoc_text
                                           └─ images ─► Qwen-VL (description)┘
                                                     └─► CLIP ViT-B/32 ───────► PGVector  data_maintidoc_clip

Requête :     Streamlit ─► Agent LangChain (create_agent + Qwen via Ollama)
                              ├─ search_documents  (bge-m3, type=text)
                              ├─ search_tables     (bge-m3, type=table)
                              ├─ search_images     (CLIP texte→image ⊕ descriptions VLM, fusion RRF)
                              └─ list_indexed_documents
                           ─► réponse sourcée (fichier, p. N) + figures affichées
```

| Dossier | Rôle |
|---|---|
| [config.py](config.py) | Paramètres (lus depuis `.env`) |
| [ingestion/pdf_parser.py](ingestion/pdf_parser.py) | Extraction texte / tableaux / images (+ légendes) |
| [ingestion/image_captioner.py](ingestion/image_captioner.py) | Description des figures par le VLM Qwen-VL |
| [ingestion/embeddings.py](ingestion/embeddings.py) | bge-m3 (texte) et CLIP (images, texte multilingue) |
| [ingestion/indexer.py](ingestion/indexer.py) | Nœuds LlamaIndex + insertion PGVector (idempotente) |
| [retrieval/retriever.py](retrieval/retriever.py) | Recherche texte filtrée, recherche d'images fusionnée |
| [llm/rag.py](llm/rag.py) | Pipeline RAG simple (référence) |
| [agent/](agent/) | Outils LangChain et agent (`create_agent`, mémoire, résumé) |
| [ui/app.py](ui/app.py) | Interface Streamlit |
| [scripts/](scripts/) | CLI d'indexation et de question |
| [docs/NOTE_TECHNIQUE.md](docs/NOTE_TECHNIQUE.md) | Note technique (modèles, outils, limites, exemples) |

## Installation

Prérequis : Python 3.11, Docker, [Ollama](https://ollama.com).

```bash
# 1. Environnement Python
python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. Configuration
cp .env.example .env

# 3. Base PGVector (port 5433)
docker compose up -d

# 4. Modèle Qwen (LLM + VLM)
ollama pull qwen3-vl:8b
```

Les modèles d'embeddings (bge-m3, CLIP) sont téléchargés depuis HuggingFace au premier lancement.

## Utilisation

```bash
# Indexer le PDF de démonstration (≈ 1 à 3 min, VLM inclus)
python -m scripts.ingest "attention is all you need.pdf"

# Interface web
streamlit run ui/app.py

# Ou en ligne de commande
python -m scripts.ask "Qu'est-ce que le multi-head attention ?"
python -m scripts.ask --rag "Quel score BLEU obtient le Transformer big en anglais-allemand ?"

# Tests
python -m pytest -q
```

## État du projet

- Étape 0 : initialisation ✅
- Partie I : RAG multimodal agentique ✅ (voir la note technique)
- Étape 2 : multimodalité avancée et fine-tuning du reranker — à faire
- Étape 3 : orchestration LangGraph + serveur MCP + validation humaine des tickets — à faire
- Étape 4 : bot Telegram/Discord, sécurité, Docker Compose complet — à faire
