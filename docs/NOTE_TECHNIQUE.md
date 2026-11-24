# MaintiDoc — Note technique, Partie I : RAG multimodal agentique

## 1. Objectif et périmètre

Application de questions-réponses sur des PDF techniques contenant du texte, des
figures et des tableaux. Le système indexe les trois modalités dans PGVector et
répond via un agent LangChain qui choisit ses outils de recherche, avec un LLM
open source exécuté localement (Qwen via Ollama). Chaque affirmation est
accompagnée d'une référence vérifiable (fichier, page).

Document de démonstration : *Attention Is All You Need* (Vaswani et al., 2017),
11 pages, 3 figures, 3 tableaux, comme le recommande l'énoncé. Le pipeline est
générique : tout PDF peut être chargé depuis l'interface (manuel de maintenance,
procédure, fiche technique).

Le système ne pilote aucun équipement et ne remplace pas un technicien habilité.

## 2. Architecture

```
 FLUX D'INDEXATION
 ┌─────┐   ┌──────────────────────────┐   ┌──────────────────────┐   ┌─────────────────────────┐
 │ PDF │──►│ PyMuPDF (extraction)     │──►│ Nœuds LlamaIndex     │──►│ bge (HuggingFace)       │──► PGVector
 └─────┘   │  · texte par page        │   │  · SentenceSplitter  │   │ embeddings texte        │    data_maintidoc_text
           │  · tableaux → Markdown   │   │    512 tok / 64 ovl  │   └─────────────────────────┘
           │  · images + légendes     │   │  · 1 nœud / tableau  │
           └──────────┬───────────────┘   │  · 1 nœud / figure   │
                      │                   └──────────▲───────────┘
                      ├──► Qwen3-VL (Ollama) : description textuelle de chaque figure
                      └──► CLIP ViT-B/32 (open_clip) : vecteur image ──────────────────────► PGVector
                                                                                             data_maintidoc_clip
 FLUX DE REQUÊTE
 ┌───────────┐   ┌──────────────────────────────────────┐   ┌──────────────────────────────────┐
 │ Streamlit │──►│ Agent LangChain (create_agent)       │──►│ Outils                           │
 │ (chat,    │   │  · LLM Qwen3-VL 8B via ChatOllama    │   │  search_documents (texte)        │
 │  upload)  │◄──│  · mémoire par thread (checkpointer) │◄──│  search_tables    (tableaux)     │
 └───────────┘   │  · résumé auto. de l'historique      │   │  search_images    (CLIP ⊕ VLM)   │
   réponse +     │  · limite d'appels modèle            │   │  list_indexed_documents          │
   sources +     └──────────────────────────────────────┘   └──────────────┬───────────────────┘
   figures                                                                 ▼
                                                                    PGVector (cosinus, HNSW)
```

Correspondance avec les tâches de l'énoncé :

| # | Tâche | Implémentation |
|---|---|---|
| 1 | Sélection du document | `attention is all you need.pdf` ; tout PDF via l'interface |
| 2 | Extraction et indexation | [ingestion/pdf_parser.py](../ingestion/pdf_parser.py), [ingestion/indexer.py](../ingestion/indexer.py), [ingestion/vector_stores.py](../ingestion/vector_stores.py) |
| 3 | Traitement des images | CLIP : [ingestion/embeddings.py](../ingestion/embeddings.py) ; descriptions VLM : [ingestion/image_captioner.py](../ingestion/image_captioner.py) |
| 4 | Question-réponse | [retrieval/retriever.py](../retrieval/retriever.py), [llm/rag.py](../llm/rag.py) |
| 5 | Interface | [ui/app.py](../ui/app.py) |
| 6 | Orchestration agentique | [agent/tools.py](../agent/tools.py), [agent/agent.py](../agent/agent.py) |

## 3. Choix des modèles et outils

| Composant | Choix | Justification |
|---|---|---|
| Extraction PDF | **PyMuPDF** (`get_text`, `find_tables`, `get_images`, `cluster_drawings`) | Rapide, local, détecte les tableaux nativement et rend les figures vectorielles. C'est le moteur recommandé par la feuille de route (étape 1). |
| Structuration | **LlamaIndex** (`Document`, `TextNode`, `SentenceSplitter`, `VectorStoreIndex`, `PGVectorStore`) | Exigé par l'énoncé ; gère le découpage, les métadonnées et l'écriture dans PGVector. |
| Embeddings texte | **BAAI/bge-m3** (1024 dim, multilingue), recommandé par la feuille de route ; **BAAI/bge-small-en-v1.5** (384 dim) utilisé pour les tests | bge-m3 relie des questions en français à un corpus en anglais. bge-small est léger mais monolingue. Le modèle se change dans `.env`. |
| Image ↔ texte | **CLIP ViT-B/32, poids LAION-2B** (open_clip, 512 dim) | Encode images et requêtes texte dans le même espace, ce qui permet la recherche texte → image. |
| Description d'images | **Qwen3-VL 8B** (Ollama) | VLM à poids ouverts. Les descriptions (composants, libellés, flux) rendent les figures interrogeables par la recherche texte. Elles sont mises en cache. |
| Base vectorielle | **PostgreSQL 17 + pgvector** (Docker, port 5433) | Exigé par l'énoncé. Index HNSW cosinus ; métadonnées en JSONB, filtrables par type, page ou source. |
| LLM | **Qwen3-VL 8B** via `langchain-ollama` | Open source, local, supporte le *tool calling* nécessaire à l'agent. |
| Agent | **LangChain 1.x `create_agent`** + middleware | API vue en cours. `SummarizationMiddleware` gère le contexte, `ModelCallLimitMiddleware` sert de garde-fou, `InMemorySaver` assure la mémoire. |
| Interface | **Streamlit** | Upload et indexation, chat, choix agent ou RAG simple, affichage des sources, figures et étapes de l'agent. |

### Points de conception

- **Trois types de nœuds dans un même index** (`type` = `text` | `table` | `image`).
  Les outils filtrent sur ce champ. Une figure est indexée deux fois : par sa
  description VLM (index texte) et par son vecteur CLIP (index image).
- **Recherche d'images hybride** : les résultats CLIP et ceux des descriptions VLM
  sont fusionnés par *Reciprocal Rank Fusion* (k = 60). CLIP capte la similarité
  visuelle globale ; la description capte les libellés exacts (« Scaled
  Dot-Product Attention », « Add & Norm »).
- **Légendes** : les blocs « Figure N : » et « Table N : » proches de l'élément
  sont rattachés à ses métadonnées.
- **Références vérifiables** : chaque nœud porte `source` et `page`. Les outils
  renvoient « (fichier, p. N) » et le prompt impose de citer.
- **Idempotence** : `doc_id` = SHA-1 du fichier. Une ré-indexation supprime
  d'abord l'ancienne version (`ref_doc_id`).
- **Sécurité minimale** : le prompt système précise que le contenu des outils est
  une donnée, pas une instruction (première défense contre l'injection
  indirecte). Le nombre d'appels au modèle est limité à 8 par tour.

## 4. Agent : rôle de chaque mécanisme

| Exigence de l'énoncé | Mécanisme |
|---|---|
| Sélection d'outils de recherche | 4 outils décrits par leur docstring ; le LLM choisit et peut décomposer la question (exemple observé : 3 appels pour « explique le multi-head attention + figure + nombre de têtes »). |
| Interrogation de l'index | Les outils appellent `retrieval.retriever` (PGVector) et renvoient contenu + artefact structuré (`response_format="content_and_artifact"`). |
| Gestion du contexte | Mémoire conversationnelle par `thread_id` ; résumé automatique au-delà de 6 000 tokens (8 derniers messages conservés) ; `top-k` borné dans chaque outil. |
| Génération de la réponse | Prompt système : réponse fondée uniquement sur les outils, citations (fichier, p. N), « je ne sais pas » sinon. |

Le mode **RAG simple** ([llm/rag.py](../llm/rag.py)) reste disponible dans
l'interface pour comparer avec l'agent : un seul *retrieve* puis une génération,
avec les sources numérotées [S1], [S2]…

## 5. Résultats observés

Les mesures ci-dessous ont été relevées sur un MacBook (Apple Silicon, 24 Go),
avec Ollama local. Ce sont des observations, pas des garanties.

| Étape | Observation |
|---|---|
| Extraction | 11 pages → 24 passages, 3 tableaux, 3 figures, en environ 1 s |
| Description VLM | 40 à 160 s par figure lors de la première indexation, puis instantané (cache) |
| Indexation complète (descriptions en cache) | environ 30 s |
| RAG simple | environ 1 à 2 min par question |
| Agent | environ 2 à 4 min par question (2 à 4 appels LLM) |

Exemples complets (questions, outils appelés, sources, réponses) :
[EXEMPLES_QR.md](EXEMPLES_QR.md).

Anomalies détectées en vérifiant les réponses contre le PDF, puis corrigées.
Chacune est couverte par un test de non-régression dans `tests/` :

| Anomalie observée | Cause | Correction |
|---|---|---|
| Tous les passages texte cités « p. 11 » | LlamaIndex fusionnait les métadonnées des `Document` de même `id_` | Un identifiant par page (`<sha1>_p<N>`) |
| BLEU EN-FR du Transformer (big) annoncé à 28.4 au lieu de 41.0 | `find_tables` fusionnait les colonnes de la Table 2 | Lignes reconstruites à partir de la position des mots (`Transformer (big) \| 28.4 \| 41.0 \| 2.3 · 10^19`), indexées avec le Markdown |
| « Que montre la figure 1 ? » renvoyait la figure 2 | Ni CLIP ni la similarité sémantique ne savent ce que vaut « 1 » | Une référence explicite « figure N » est appariée à la légende (regex SQL) et placée en tête |
| Pseudo-appel `<function-call>` affiché dans la réponse | Qwen écrit parfois un appel d'outil en texte | Nettoyage de la réponse finale |

## 6. Limites

1. **Latence** : le tag `qwen3-vl:8b` raisonne (« thinking ») même avec
   `think=False`. Chaque appel génère des centaines de tokens cachés. Un modèle
   *instruct* sans raisonnement (par exemple `qwen2.5:7b-instruct` ou
   `qwen3-vl:8b-instruct`) réduirait fortement la latence.
2. **Langue** : avec `bge-small-en`, une question en français sur un corpus
   anglais retrouve mal les passages. Le LLM peut alors répondre de mémoire avec
   une référence approximative. Remèdes : bge-m3 (multilingue), ou le prompt de
   l'agent, qui demande de reformuler les requêtes dans la langue du document.
3. **Tableaux complexes** : les lignes reconstruites par position conservent les
   valeurs, mais pas le rattachement des colonnes quand une cellule est vide
   (exemple : « ByteNet | 23.75 » sans colonne EN-FR) ni les en-têtes sur
   plusieurs niveaux. Le LLM peut alors se tromper de colonne.
4. **Figures vectorielles** : elles sont détectées par regroupement de dessins.
   Les très petits schémas (moins de 2 % de la page) sont ignorés, et un schéma
   éclaté peut être découpé en plusieurs images.
5. **Descriptions VLM** : globalement fidèles aux libellés, mais le VLM peut
   sur-interpréter. Par exemple, il présente « h » comme 8 têtes alors que la
   figure n'indique pas la valeur.
6. **Pas d'évaluation quantitative** à ce stade (nDCG, MRR, LLM-as-a-judge) :
   elle est prévue à l'étape 2 avec le reranker.
7. **Pas d'authentification ni de filtrage par droits d'accès** : prévus aux
   étapes 3 et 4.

## 7. Suite du projet (feuille de route)

| Étape | Contenu principal |
|---|---|
| 2 — Multimodalité et fine-tuning | Analyse de photos d'équipement par le VLM, fusion et reranking, jeu de 800 à 1 500 exemples, reranker adapté, métriques nDCG@5 / MRR@10, sorties Pydantic avec citations et incertitudes |
| 3 — Agentique et MCP | Graphe LangGraph, serveur MCP (`get_equipment_history`, `get_open_tickets`, `create_ticket`), brouillons de tickets, validation humaine (interrupt), idempotence |
| 4 — Bot et déploiement | Bot Telegram ou Discord relié à FastAPI, identités et permissions, Docker Compose complet, tests (injection, accès, approbation), évaluation sur environ 150 scénarios |
