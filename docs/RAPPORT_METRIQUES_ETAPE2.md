# Rapport comparatif des métriques — étape 2 (L2.5)

Jeu de test : **201 questions** (split par fait, aucun fait vu à l'entraînement), jeu `maintidoc_rerank_v1`. Embeddings : `BAAI/bge-m3` (copie locale `models/bge-m3`). Chaque configuration réordonne les mêmes 20 candidats denses (rappel@20 des candidats : 0.857, plafond commun aux trois configurations).

| Configuration | nDCG@5 | MRR@10 | Recall@5 | Latence reranking (ms/requête) |
|---|---|---|---|---|
| A. Dense seul (bge-m3) | 0.513 | 0.525 | 0.589 | 0 |
| B. + reranker initial | 0.674 | 0.700 | 0.734 | 154 |
| C. + reranker adapté (reranker-maintidoc-v2) | 0.793 | 0.812 | 0.816 | 157 |

## nDCG@5 par type de question

| Type | A. Dense seul (bge-m3) | B. + reranker initial | C. + reranker adapté (reranker-maintidoc-v2) |
|---|---|---|---|
| bulletin (7) | 1.000 | 1.000 | 1.000 |
| code (70) | 0.463 | 0.577 | 0.799 |
| led (7) | 0.711 | 0.712 | 0.812 |
| plan (20) | 0.323 | 0.500 | 0.793 |
| procedure (28) | 0.797 | 0.827 | 0.854 |
| spec (15) | 0.736 | 0.828 | 0.828 |
| step (54) | 0.351 | 0.693 | 0.716 |

## nDCG@5 par origine de la question

| Origine | A. Dense seul (bge-m3) | B. + reranker initial | C. + reranker adapté (reranker-maintidoc-v2) |
|---|---|---|---|
| gabarit (109) | 0.665 | 0.747 | 0.924 |
| llm (92) | 0.333 | 0.587 | 0.638 |

Ces résultats sont des observations sur un corpus fictif et un jeu de test de taille modeste : ils ne constituent pas une garantie de performance sur des documents réels.
