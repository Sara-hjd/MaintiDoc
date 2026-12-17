# Rapport comparatif des métriques — étape 2 (L2.5)

Jeu de test : **109 questions** (split par fait, aucun fait vu à l'entraînement), jeu `maintidoc_rerank_v0`. Embeddings : `/Users/hajdaoui/RAG_MULTIMODAL_AGENT/models/bge-m3`. Chaque configuration réordonne les mêmes 20 candidats denses (rappel@20 des candidats : 0.942, plafond commun aux trois configurations).

| Configuration | nDCG@5 | MRR@10 | Recall@5 | Latence reranking (ms/requête) |
|---|---|---|---|---|
| A. Dense seul (bge-m3) | 0.665 | 0.670 | 0.761 | 0 |
| B. + reranker initial | 0.747 | 0.780 | 0.816 | 172 |
| C. + reranker adapté (reranker-maintidoc-v1) | 0.942 | 0.959 | 0.937 | 163 |

## nDCG@5 par type de question

| Type | A. Dense seul (bge-m3) | B. + reranker initial | C. + reranker adapté (reranker-maintidoc-v1) |
|---|---|---|---|
| bulletin (1) | 1.000 | 1.000 | 1.000 |
| code (56) | 0.568 | 0.656 | 0.940 |
| led (5) | 0.762 | 0.749 | 0.882 |
| plan (12) | 0.406 | 0.693 | 0.948 |
| procedure (20) | 0.919 | 0.891 | 0.965 |
| spec (9) | 0.836 | 0.904 | 0.879 |
| step (6) | 0.855 | 0.939 | 1.000 |

## nDCG@5 par origine de la question

| Origine | A. Dense seul (bge-m3) | B. + reranker initial | C. + reranker adapté (reranker-maintidoc-v1) |
|---|---|---|---|
| gabarit (109) | 0.665 | 0.747 | 0.942 |

Ces résultats sont des observations sur un corpus fictif et un jeu de test de taille modeste : ils ne constituent pas une garantie de performance sur des documents réels.
