# MaintiDoc — Assistant documentaire multimodal et agentique pour la maintenance

MaintiDoc aide les techniciens de maintenance à exploiter des **manuels, procédures, schémas et
photographies**. Il :
- répond à des questions techniques avec des **références vérifiables** (document et page) ;
- analyse une **photo de panneau de commande** (voyants, code affiché) ;
- consulte l'**historique des interventions** via un serveur **MCP** ;
- **prépare un ticket de maintenance**, qui n'est créé qu'après **validation humaine explicite**.

> ⚠️ MaintiDoc ne pilote aucun équipement et ne remplace pas un technicien habilité.
> Le corpus de démonstration (compresseur AERIS CV-37, pompe HYDRA PC-80) est **fictif** :
> marques, références et valeurs sont inventées, à usage pédagogique uniquement.

Projet intégrateur « IA générative multimodale et agentique » — ENSET Mohammedia (Pr. Mohamed Youssfi).

## Sommaire

1. [Fonctionnalités par étape](#1-fonctionnalités-par-étape)
2. [Architecture](#2-architecture)
3. [Technologies](#3-technologies)
4. [Structure du dépôt](#4-structure-du-dépôt)
5. [Installation](#5-installation)
6. [Démonstration rapide](#6-démonstration-rapide)
7. [Commandes par étape](#7-commandes-par-étape)
8. [Tests et résultats](#8-tests-et-résultats)
9. [Documentation](#9-documentation)
10. [Limites connues](#10-limites-connues)

## 1. Fonctionnalités par étape

| Étape | Version | Contenu |
|---|---|---|
| **1 — RAG multimodal agentique** | V1 | Extraction PDF (texte, tableaux, figures) avec LlamaIndex, embeddings bge-m3 dans PGVector, recherche d'images CLIP avec descriptions par VLM, RAG avec Qwen (Ollama), agent LangChain à outils, interface Streamlit |
| **2 — Multimodalité et fine-tuning** | V2 | Analyse de photo par VLM (sortie Pydantic), recherche hybride (dense + correspondance exacte du code), fusion RRF, reranker cross-encoder **fine-tuné** sur 1 082 exemples vérifiés, comparaison nDCG@5 / MRR@10, réponses avec citations, confiance, incertitudes et demande de clarification, contrôle d'accès par rôle |
| **3 — Orchestration agentique et MCP** | V3 | Graphe LangGraph avec `interrupt()` pour l'approbation humaine ; serveur MCP simulant la GMAO (`get_equipment_history`, `get_open_tickets`, `create_ticket`) ; jetons d'approbation signés, liés au contenu exact et à l'utilisateur ; idempotence ; journal d'audit |
| **4 — Client, sécurité, déploiement** | V4 | API FastAPI (identités, permissions côté serveur, garde-fous contre l'injection, limitation de débit), bot Telegram, Docker Compose, évaluation sur environ 150 scénarios |

## 2. Architecture

```
                 ┌───────────────────────── INDEXATION ─────────────────────────┐
  PDF ──► PyMuPDF/LlamaIndex ──► passages · tableaux · figures ──► bge-m3 ──► PGVector (texte)
                                              └─► Qwen3-VL (description) ┘
                                              └─► CLIP ViT-B/32 ────────────► PGVector (images)

                 ┌──────────────────────────── REQUÊTE ─────────────────────────────┐
  Telegram ─► bot ─► API FastAPI ─┐
  Streamlit ──────────────────────┼─► workflow LangGraph (V3)
                                  │     analyser → documentation → historique → décider
                                  │                    │              │          │
                                  │     pipeline V2 ◄──┘   client MCP ┘     interrupt()
                                  │     photo → VLM, recherche hybride,        │ approbation humaine
                                  │     reranker adapté, réponse Pydantic       ▼
                                  │                               créer_ticket (MCP)
                                  └────────────► serveur MCP « maintidoc-gmao » (SQLite)
                                                 contrôles d'accès revérifiés côté serveur
```

## 3. Technologies

| Rôle | Choix |
|---|---|
| LLM et VLM | `qwen3-vl:8b-instruct` via **Ollama** (local) |
| Embeddings texte | **BAAI/bge-m3** (multilingue, 1024 dimensions) |
| Images | **CLIP ViT-B/32** (open_clip, poids LAION-2B) |
| Reranker | cross-encoder `mmarco-mMiniLMv2-L12-H384-v1`, **fine-tuné** (`models/reranker-maintidoc-vN`) |
| Indexation | **LlamaIndex** + **PostgreSQL / pgvector** (Docker) |
| Agents | **LangChain 1.x** (`create_agent`), **LangGraph** (checkpointer SQLite, `interrupt`) |
| Outils externes | **MCP** (SDK Python, FastMCP, transport stdio ou HTTP) |
| Backend et clients | **FastAPI**, **python-telegram-bot**, **Streamlit** |
| Entraînement | PyTorch, sentence-transformers (`CrossEncoderTrainer`) |

## 4. Structure du dépôt

| Chemin | Rôle |
|---|---|
| [config.py](config.py) | Paramètres (lus depuis `.env`) |
| [ingestion/](ingestion/) | Extraction PDF, descriptions VLM, embeddings, indexation PGVector |
| [retrieval/](retrieval/) | Recherche texte et images, contrôle d'accès par rôle, reranker |
| [llm/](llm/) | RAG simple, pipeline multimodal V2, analyse de photo, schémas Pydantic |
| [agent/](agent/) | Agent LangChain de la Partie I (outils de recherche) |
| [workflow/](workflow/) | Graphe LangGraph V3 (historique, décision, approbation, ticket) |
| [mcp_server/](mcp_server/) | Serveur MCP « maintidoc-gmao » et client MCP |
| [gmao/](gmao/) | GMAO simulée : base SQLite, jetons signés, utilisateurs de démonstration |
| [api/](api/) | Backend FastAPI : identités, permissions, garde-fous |
| [bot/](bot/) | Bot Telegram |
| [ui/app.py](ui/app.py) | Interface Streamlit (modes V3, V2, agent, RAG simple) |
| [corpus/](corpus/) | Générateur du corpus fictif (PDF, figures, photos, faits de référence) |
| [scripts/](scripts/) | Indexation, jeu de données, entraînement, évaluations, démonstrations |
| [tests/](tests/) | Tests automatisés (pytest) |
| [docs/](docs/) | Notes techniques, rapports, guides |
| `data/` | Corpus, photos de test, jeux de données (bases SQLite non versionnées) |
| `models/` | Modèles téléchargés et reranker fine-tuné (non versionnés) |

## 5. Installation

Prérequis : Python 3.11, Docker, [Ollama](https://ollama.com), environ 15 Go de disque, 16 Go de RAM minimum.
Le guide détaillé, avec le déploiement Docker et le dépannage, est dans
[docs/GUIDE_INSTALLATION.md](docs/GUIDE_INSTALLATION.md).

```bash
# 1. Environnement Python
python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. Configuration : copier .env.example puis renseigner les deux secrets
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"       # -> MAINTIDOC_SECRET
python -c "import secrets; print(secrets.token_urlsafe(32))"   # -> MAINTIDOC_API_KEY

# 3. Modèles
ollama pull qwen3-vl:8b-instruct
bash scripts/download_models.sh        # bge-m3 + reranker initial dans ./models (curl, reprise automatique)

# 4. Base vectorielle (port 5433)
docker compose up -d pgvector

# 5. Corpus de démonstration + indexation
python -m corpus.build
python -m scripts.ingest_corpus --reset --with-demo

# 6. Reranker adapté (jeu de données -> entraînement -> métriques -> photos)
bash scripts/run_step2_pipeline.sh

# 7. Vérification
python -m pytest -q
```

## 6. Démonstration rapide

```bash
streamlit run ui/app.py          # http://localhost:8501
```

Dans la barre latérale, choisissez l'**utilisateur connecté** (le rôle en découle) puis le
**mode**. Chaque mode propose des **boutons d'exemples**, et l'encadré « 📷 Joindre une photo »
permet de choisir une photo de test. L'état des services (PGVector, Ollama, reranker) est affiché
dans la barre latérale.

| Scénario | Mode | Saisie | Résultat attendu |
|---|---|---|---|
| **Exemple de l'énoncé** | 🎫 Assistant complet (V3) | bouton « Exemple de l'énoncé : E02 sur CMP-101 » | Étapes affichées en direct, historique MCP, brouillon de ticket, **attente de validation**, puis ticket créé |
| Refus d'approbation | 🎫 Assistant complet (V3) | même exemple, utilisateur « Yassine (opérateur) » | Avertissement, puis création refusée |
| Doublon | 🎫 Assistant complet (V3) | bouton « A03 sur CMP-102 » | Pas de nouveau ticket : le ticket ouvert est signalé |
| Question sourcée | 📷 Questions et photos (V2) | bouton « Que signifie le code E02 ? » | Réponse citée (DEP-CMP, page 4), niveau de confiance |
| Photo de panneau | 📷 Questions et photos (V2) | bouton « Photo : défaut P01 sur la pompe » | Code lu, famille identifiée, réponse sourcée |
| Photo ambiguë | 📷 Questions et photos (V2) | bouton « Photo ambiguë » | Demande de clarification |
| Contrôle d'accès | 📷 Questions et photos (V2) | bouton « Schéma électrique », avec Amine (technicien) puis Sara (électricienne) | Schéma visible seulement pour l'électricienne |
| Effet du reranker | 📷 Questions et photos (V2) | même question, reranker « Aucun » puis « Adapté » | Sources différentes et mieux ordonnées |

Version terminal du scénario V3 : `python -m scripts.demo_v3`.

## 7. Commandes par étape

**Étape 1 — Partie I** (article *Attention Is All You Need*)

```bash
python -m scripts.ingest "attention is all you need.pdf"
python -m scripts.ask "Qu'est-ce que le multi-head attention ?"          # agent LangChain
python -m scripts.ask --rag "Quel score BLEU obtient le Transformer big ?" # RAG simple
```

**Étape 2 — jeu de données, reranker, évaluations**

```bash
python -m scripts.build_dataset --version 1              # 1 082 exemples vérifiés
python -m scripts.review_dataset --version 1 --n 30      # contrôle manuel d'un échantillon
python -m scripts.train_reranker --dataset-version 1     # -> models/reranker-maintidoc-vN
python -m scripts.evaluate_retrieval --dataset-version 1 # -> docs/RAPPORT_METRIQUES_ETAPE2.md
python -m scripts.evaluate_photos                        # -> docs/EXEMPLES_V2.md
```

**Étape 3 — LangGraph et MCP**

```bash
python -m scripts.demo_v3                                # scénario complet avec approbation au clavier
python -m mcp_server.server --http 8765                  # serveur MCP seul (test avec MCP Inspector)
```

**Étape 4 — API, bot, déploiement**

```bash
uvicorn api.main:app --port 8010                         # API, documentation : http://localhost:8010/docs
python -m api.store link telegram <id_telegram> tech.amine   # lier un compte Telegram
python -m bot.telegram_bot                               # bot (TELEGRAM_BOT_TOKEN dans .env)
docker compose --profile app up -d --build               # pgvector + api + web + bot
python -m scripts.evaluate_scenarios                     # évaluation sur environ 150 scénarios
```

Comptes de démonstration : `op.yassine` (opérateur), `tech.amine` (technicien),
`elec.sara` (électricienne), `resp.nadia` (responsable).

## 8. Tests et résultats

`python -m pytest -q` lance les tests sur l'extraction PDF, le pipeline V2, les jetons, le
service MCP, toutes les branches du workflow LangGraph, et la sécurité de l'API
(identités, injection, fichiers, débit, approbation).

| Mesure | Résultat observé |
|---|---|
| Reranking, nDCG@5 sur 201 questions de test : dense / reranker initial / **adapté** | 0,513 / 0,674 / **0,793** |
| Idem, sur les seules reformulations libres | 0,333 / 0,587 / 0,638 |
| Photos de test : réponse sourcée ou clarification | 8 à 9 sur 9 selon les exécutions |
| Questions documentaires de test : document attendu cité | 70/80 (88 %), 11,6 s médiane |
| Injections bloquées / faux positifs sur questions légitimes | 15/15 / 0 sur 10 |
| Contrôle d'accès : fuites vers un rôle non autorisé | 0/10 |
| Attaques sur l'approbation de ticket bloquées | 15/15 |

Ces mesures portent sur un corpus fictif et une seule machine. Ce sont des observations,
pas des garanties. Détails et lecture critique dans les rapports ci-dessous.

## 9. Documentation

| Document | Contenu |
|---|---|
| [docs/NOTE_TECHNIQUE.md](docs/NOTE_TECHNIQUE.md) | Étape 1 : modèles, outils, limites, anomalies corrigées |
| [docs/EXEMPLES_QR.md](docs/EXEMPLES_QR.md) | Étape 1 : exemples de questions et réponses de l'agent |
| [docs/NOTE_TECHNIQUE_ETAPE2.md](docs/NOTE_TECHNIQUE_ETAPE2.md) | Étape 2 : corpus, pipeline V2, jeu de données, reranker, résultats |
| [docs/RAPPORT_METRIQUES_ETAPE2.md](docs/RAPPORT_METRIQUES_ETAPE2.md) | Étape 2 : comparaison des rerankers (L2.5) |
| [docs/EXEMPLES_V2.md](docs/EXEMPLES_V2.md) | Étape 2 : réponses sur les photos de test (L2.6) |
| [docs/NOTE_TECHNIQUE_ETAPE3.md](docs/NOTE_TECHNIQUE_ETAPE3.md) | Étape 3 : graphe LangGraph, serveur MCP, modèle de sécurité |
| [docs/NOTE_TECHNIQUE_ETAPE4.md](docs/NOTE_TECHNIQUE_ETAPE4.md) | Étape 4 : identités, garde-fous, versionnement |
| [docs/RAPPORT_EVALUATION_ETAPE4.md](docs/RAPPORT_EVALUATION_ETAPE4.md) | Étape 4 : évaluation sur 149 scénarios (L4.5) |
| [docs/GUIDE_INSTALLATION.md](docs/GUIDE_INSTALLATION.md) | Installation, déploiement Docker, bot Telegram, dépannage |
| [docs/GUIDE_UTILISATEUR.md](docs/GUIDE_UTILISATEUR.md) | Utilisation : rôles, commandes Telegram, interface web |

## 10. Limites connues

- **Corpus et photos fictifs** : sur une documentation réelle, hétérogène et scannée,
  les performances seraient probablement plus faibles.
- **Gain du reranker adapté** : il est marqué sur les questions proches des gabarits
  d'entraînement, et modeste sur les formulations libres.
- **Latence** : 20 à 50 s par réponse avec photo, sur un LLM local (Apple Silicon).
- **Authentification simulée** : la liaison entre un compte Telegram et un utilisateur
  est faite par un administrateur ; le secret HMAC est partagé entre l'API et le
  serveur MCP.
- **Bot Telegram** : il demande un jeton personnel fourni par @BotFather.
