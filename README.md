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
ollama pull qwen3-vl:8b-instruct   # version sans « raisonnement » : ~10× plus rapide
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

## Étape 2 — V2 : texte + photo, reranker adapté

Corpus **fictif** de démonstration (2 familles : compresseur AERIS CV-37, pompe HYDRA PC-80 ;
30 documents, schémas, panneaux à voyants, tableaux de codes), généré de façon reproductible.

```bash
# Modèles HuggingFace (bge-m3 + reranker) via curl, dans ./models
bash scripts/download_models.sh            # puis TEXT_EMBED_MODEL=models/bge-m3 dans .env

# Corpus fictif + indexation (métadonnées : famille, version, niveau d'accès)
python -m corpus.build
python -m scripts.ingest_corpus --reset --with-demo

# Jeu de données d'adaptation, entraînement et comparaison des rerankers
python -m scripts.build_dataset --version 1          # ~1 000 exemples vérifiés
python -m scripts.review_dataset --version 1 --n 30  # contrôle manuel d'un échantillon
python -m scripts.train_reranker --dataset-version 1 # -> models/reranker-maintidoc-vN
python -m scripts.evaluate_retrieval --dataset-version 1   # -> docs/RAPPORT_METRIQUES_ETAPE2.md

# Application V2 sur les photos de test (-> docs/EXEMPLES_V2.md)
python -m scripts.evaluate_photos
```

Dans l'interface, le mode **Assistant V2 (texte + photo)** accepte une photo du panneau, un rôle
(droits d'accès) et le choix du reranker ; la réponse affiche citations, confiance, incertitudes,
consignes de sécurité et, si la photo est ambiguë, une demande de clarification.

## Étape 3 — V3 : workflow LangGraph, serveur MCP, validation humaine

```bash
python -m mcp_server.server --http 8765   # (optionnel) serveur MCP seul, pour MCP Inspector
python -m scripts.demo_v3                 # scénario de bout en bout en terminal
streamlit run ui/app.py                   # mode « Assistant V3 (agentique + MCP) »
```

Le graphe consulte la documentation, puis l'historique de l'équipement via MCP, et propose un
brouillon de ticket. Il **s'interrompt** jusqu'à l'approbation humaine (approuver / modifier /
refuser). Le ticket n'est créé que si le serveur MCP valide le jeton d'approbation, qui est lié à
l'approbateur et au contenu exact. Détails : [docs/NOTE_TECHNIQUE_ETAPE3.md](docs/NOTE_TECHNIQUE_ETAPE3.md).

## Étape 4 — V4 : API, bot Telegram, sécurité, déploiement

```bash
uvicorn api.main:app --port 8010                      # API (documentation : http://localhost:8010/docs)
python -m api.store link telegram <id> tech.amine     # lier un compte Telegram à un utilisateur
python -m bot.telegram_bot                            # bot (TELEGRAM_BOT_TOKEN dans .env)
docker compose --profile app up -d --build            # déploiement complet
python -m scripts.evaluate_scenarios                  # évaluation sur ~150 scénarios
```

Documentation : [guide d'installation](docs/GUIDE_INSTALLATION.md),
[guide utilisateur](docs/GUIDE_UTILISATEUR.md),
[note technique de l'étape 4](docs/NOTE_TECHNIQUE_ETAPE4.md).

## État du projet

- Étape 0 : initialisation ✅
- Partie I : RAG multimodal agentique ✅ (voir la note technique)
- Étape 2 : multimodalité (photos), reranker adapté, sorties structurées ✅ (voir [docs/NOTE_TECHNIQUE_ETAPE2.md](docs/NOTE_TECHNIQUE_ETAPE2.md))
- Étape 3 : workflow LangGraph, serveur et client MCP, validation humaine, contrôles d'accès ✅
- Étape 4 : API FastAPI avec identités, bot Telegram, garde-fous, Docker Compose, évaluation ✅
