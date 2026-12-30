# MaintiDoc — Note technique, étape 2 : multimodalité et fine-tuning

## 1. Objectif

Étendre l'assistant aux photographies d'équipement (panneaux de commande, voyants,
afficheurs) et aux schémas, puis mesurer l'apport d'un reranker adapté au domaine.
Une photo doit donner lieu à une réponse documentaire sourcée, ou à une demande de
clarification explicite si elle est ambiguë.

| Livrable | Contenu | Fichiers |
|---|---|---|
| L2.1 Module d'analyse d'images avec VLM | Qwen3-VL produit une sortie `PhotoAnalysis` structurée (équipement, voyants, code affiché, ambiguïtés) | [llm/photo_analyzer.py](../llm/photo_analyzer.py), [llm/schemas.py](../llm/schemas.py) |
| L2.2 Pipeline RAG multimodal | Requêtes texte et photo, CLIP image→image, fusion RRF, reranking, sortie Pydantic | [llm/multimodal_rag.py](../llm/multimodal_rag.py), [retrieval/](../retrieval/) |
| L2.3 Jeu de données d'adaptation | Exemples vérifiés automatiquement, découpés par fait | [scripts/build_dataset.py](../scripts/build_dataset.py), `data/dataset/` |
| L2.4 Reranker adapté et versionné | mMiniLM multilingue fine-tuné, avec une fiche de version | [scripts/train_reranker.py](../scripts/train_reranker.py), `models/reranker-maintidoc-vN/` |
| L2.5 Rapport comparatif des métriques | Sans reranker / reranker initial / reranker adapté : nDCG@5, MRR@10 | [RAPPORT_METRIQUES_ETAPE2.md](RAPPORT_METRIQUES_ETAPE2.md) |
| L2.6 Application V2 texte + photo | Streamlit, mode « Questions et photos (V2) » ; évaluation sur des photos de test | [ui/app.py](../ui/app.py), [EXEMPLES_V2.md](EXEMPLES_V2.md) |

## 2. Corpus documentaire fictif

La feuille de route demande 30 à 50 documents autorisés couvrant deux familles
d'équipements. Faute de documentation constructeur libre de droits, nous avons
**généré** un corpus fictif, reproductible par `python -m corpus.build`. Chaque page
porte la mention « document fictif, usage pédagogique ».

| Famille | Équipement (fictif) | Parc | Documents |
|---|---|---|---|
| compresseur | AERIS CV-37, compresseur d'air à vis lubrifié 37 kW | CMP-101, CMP-102 | manuel, guide de dépannage (15 codes), plan de maintenance, nomenclature, schéma électrique, 8 procédures, bulletin de service |
| pompe | HYDRA PC-80, pompe centrifuge 80 m³/h | PMP-201 à PMP-203 | idem (12 codes) |
| général | — | — | règles de sécurité, glossaire |

Au total : 30 PDF (41 pages), 33 tableaux et 8 figures (schémas de principe,
panneaux à voyants, vues en coupe, schémas électriques). Les métadonnées viennent
de `catalog.json` : famille, modèle, type de document, **version** et **niveau
d'accès** (`operateur`, `technicien`, `electricien`).

Les données structurées de départ (codes, voyants, procédures…) sont exportées
dans `facts.json` (247 faits). Elles servent de **vérité terrain** pour le jeu de
données et l'évaluation.

Neuf « photos » de panneaux servent aux tests (`data/photos/`). Ce sont des rendus
transformés pour ressembler à des prises de vue au smartphone (perspective, flou,
bruit, éclairage). Huit montrent un état précis (voyant, code affiché). La neuvième
est volontairement **ambiguë** : recadrée, sans marque ni afficheur.

## 3. Pipeline multimodal V2

```
 photo ──► Qwen3-VL ──► PhotoAnalysis (JSON contraint par le schéma Pydantic)
   │                      │ équipement, marque, voyants allumés, code affiché, ambiguïtés
   │                      ▼
   │              requêtes dérivées : « Code E02 AERIS CV-37 … », « voyant rouge FAULT … »
   └──► CLIP image→image (famille probable par ressemblance avec les figures du corpus)
                          │
 question ────────────────┤ + filtre famille + filtre rôle (niveau d'accès)
                          ▼
            bge-m3 / PGVector : 20 candidats par requête ──► fusion RRF
                          ▼
            cross-encoder (aucun | initial | adapté) ──► top 5
                          ▼
            Qwen3 + sortie structurée MaintiDocAnswer
            (réponse [Sx], citations, confiance, incertitudes, clarification, sécurité)
                          ▼
            validation : citations inexistantes retirées, confiance abaissée sans citation,
            clarification imposée si la photo est ambiguë
```

**Détermination de la famille**, par ordre de fiabilité :
1. mention explicite dans la question ;
2. équipement ou marque lus sur la photo ;
3. code affiché, recherché tel quel dans les guides de dépannage indexés ;
4. ressemblance CLIP image→image avec une figure du corpus (seuil 0,80), présentée
   comme « probable ».

**Contrôle d'accès** : le rôle (`operateur` < `technicien` < `electricien` <
`responsable`) se traduit par un filtre `access_level IN (...)` dans la requête
PGVector. Un passage non autorisé n'atteint jamais le LLM. Exemple : les schémas
électriques sont invisibles pour un technicien.

## 4. Jeu de données d'adaptation (L2.3)

Chaque fait de `facts.json` génère des questions de deux sortes :
- **gabarits** variés : 3 à 8 formulations par fait, avec ou sans nom de modèle ou
  identifiant d'équipement, en style écrit ou abrégé ;
- **reformulations LLM** : 2 questions par fait, au style oral, avec consigne
  d'utiliser des synonymes. C'est le cas le plus difficile pour la recherche.

**Vérification automatique** : un passage est positif s'il contient le fait
(texte normalisé). Le grade 2 s'applique au document source du fait, le grade 1 à
un autre document qui le mentionne. Un exemple sans positif de grade 2 est rejeté.
Les reformulations LLM ne sont pas relues une à une : `scripts/review_dataset.py`
affiche un échantillon pour un contrôle manuel.

**Découpage par fait** (hachage stable de son identifiant) : 70 % entraînement,
10 % validation, 20 % test. Aucun fait du test n'est vu à l'entraînement.
**Négatifs difficiles** : les passages les mieux classés par bge-m3 qui ne sont pas
positifs, 5 par question.

**Jeu obtenu (v1)** : **1 082 exemples vérifiés**, dans la fourchette de 800 à 1 500 demandée.
- 239 faits couverts, aucun rejeté.
- Origine : 610 questions par gabarits, 472 reformulations LLM.
- Découpage : train 810 (177 faits), validation 71 (16 faits), test 201 (46 faits).
- Fichiers : `data/dataset/maintidoc_rerank_v1.jsonl` et `DATASET_CARD_v1.md`.

## 5. Reranker adapté (L2.4)

| Élément | Valeur |
|---|---|
| Modèle de départ | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (multilingue, 118 M paramètres) |
| Données | paires (question, positif) → 1 et (question, négatif difficile) → 0 |
| Perte | entropie croisée binaire |
| Hyperparamètres | 2 époques, lot de 16, lr 2e-5, warmup 10 %, longueur maximale 384 |
| Sélection | meilleure perte de validation |
| Versionnement | `models/reranker-maintidoc-vN/` + `maintidoc_card.json` : modèle de base, chemin et empreinte SHA-256 du jeu, hyperparamètres, pertes, date |

## 6. Résultats

### Recherche : sans reranker / reranker initial / reranker adapté (L2.5)

Jeu de test : 201 questions. Chaque configuration réordonne les **mêmes** 20 candidats
denses (rappel@20 = 0,857, plafond commun).

| Configuration | nDCG@5 | MRR@10 | Recall@5 | Latence de reranking |
|---|---|---|---|---|
| A. Dense seul (bge-m3) | 0,513 | 0,525 | 0,589 | — |
| B. + reranker initial (mMiniLM mMARCO) | 0,674 | 0,700 | 0,734 | 154 ms |
| C. + reranker adapté (`reranker-maintidoc-v2`) | **0,793** | **0,812** | **0,816** | 157 ms |

| nDCG@5 selon l'origine de la question | A | B | C |
|---|---|---|---|
| gabarits (109) | 0,665 | 0,747 | 0,924 |
| reformulations LLM (92) | 0,333 | 0,587 | 0,638 |

**Lecture critique.** Le reranker adapté gagne +0,28 de nDCG@5 sur la recherche dense
et +0,12 sur le reranker initial. Mais ce gain vient surtout des questions par
gabarits, dont la *forme* a été vue à l'entraînement (sur d'autres faits). Sur les
reformulations libres, plus proches d'un vrai technicien, le gain du fine-tuning
n'est que de +0,05 par rapport au reranker initial. Le reranking reste utile dans tous
les cas. Pour aller plus loin, il faudrait davantage de reformulations variées dans
l'entraînement.

Versions : `reranker-maintidoc-v1` (jeu v0, gabarits seuls) et `reranker-maintidoc-v2`
(jeu v1, perte d'entraînement 0,230, perte de validation 0,241). Sur le jeu v0, la v1
obtenait nDCG@5 = 0,942. Ce chiffre ne doit pas être comparé directement : le jeu de
test était différent et ne contenait que des gabarits.

### Application V2 sur photos (L2.6)

Critère de validation de l'étape, mesuré sur les 9 photos de test : **9/9**.
- 8 réponses sourcées : famille d'équipement correcte, code affiché cité, au moins une
  citation valide.
- 1 demande de clarification, pour la photo ambiguë.

Détail des réponses : [EXEMPLES_V2.md](EXEMPLES_V2.md).

Une première série n'obtenait que **1/9**. Deux défauts réels l'expliquaient, et ils ont
été corrigés :
1. **Recherche dense seule** : elle ne retrouvait pas le passage du guide de dépannage
   qui détaille le code. Le modèle a alors inventé une signification pour E02.
   Correction : une **recherche lexicale exacte** du code affiché (« Code E02 — ») est
   ajoutée à la recherche dense. C'est une recherche hybride. Le passage trouvé est
   placé en tête, et le reranking utilise la requête du code plutôt que la question
   générique.
2. **Citations** : le modèle `instruct` écrivait `[S5]` dans le texte mais laissait la
   liste `citations` vide. Correction : les citations sont reconstruites à partir des
   marqueurs. Si aucune n'est présente, la réponse est régénérée une fois avec un
   rappel explicite.

## 7. Limites et points de vigilance

1. **Corpus fictif et facile** : documents courts et homogènes, vocabulaire
   contrôlé. Les gains mesurés surestiment probablement ceux d'une documentation
   réelle, hétérogène et scannée.
2. **Biais des gabarits** : quand les questions d'entraînement et de test suivent
   les mêmes gabarits (sur des faits différents), le reranker peut apprendre leur
   forme. C'est pourquoi le rapport ventile les résultats selon l'origine
   (gabarit ou LLM).
3. **Photos synthétiques** : les panneaux sont des rendus, pas de vraies photos
   (reflets, salissures, angle extrême). Le VLM lit très bien un afficheur net. Sur
   une vraie photo, la lecture du code et l'état « clignotant » restent
   incertains, puisqu'une photo est instantanée.
4. **Latence** : le tag `qwen3-vl:8b` raisonne environ 2 700 tokens avant chaque
   réponse, soit environ 150 s par appel. Nous sommes passés à
   `qwen3-vl:8b-instruct` : une réponse V2 avec photo prend maintenant **20 à 50 s**,
   pour 2 à 3 appels (analyse, génération, éventuelle régénération).
5. **Lecture des voyants** : le VLM lit très bien l'afficheur, mais il omet souvent de
   lister les voyants allumés. Le code affiché reste le signal le plus fiable.
6. **Clarification** : la règle d'ambiguïté (équipement inconnu et aucun code
   lisible) est volontairement simple. Le LLM peut aussi demander une
   clarification de lui-même.
7. **Vérification du jeu de données** : elle est automatique par construction. La
   pertinence des reformulations LLM doit être contrôlée sur un échantillon par un
   humain avant de s'appuyer sur ces chiffres.
