# Jeu de données MaintiDoc — reranker v1

- Exemples (question, passages pertinents) : **1082**
- Faits couverts : 239 ; faits rejetés (aucun passage source trouvé) : 0 {}
- Découpage par fait : train 810 (177 faits), val 71 (16), test 201 (46) — aucun fait partagé
- Origine des questions : {'gabarit': 610, 'llm': 472}
- Types : {'spec': 115, 'led': 98, 'code': 270, 'plan': 153, 'part': 85, 'procedure': 112, 'step': 223, 'bulletin': 26}
- Passages distincts référencés : 103

## Vérification

Chaque exemple est vérifié automatiquement : au moins un passage indexé du document source contient le fait (grade 2). Les passages d'autres documents qui contiennent le fait sont pertinents de grade 1. Les reformulations LLM ne sont pas relues une à une : un échantillon doit être contrôlé manuellement (voir `scripts/review_dataset.py`).

## Exemples

- (train, gabarit, plan) À quelle fréquence faut-il contrôler l'usure de la roue et des bagues d'usure sur le HYDRA PC-80 ?
- (train, llm, step) Est-ce qu’on doit vérifier que les ailettes ne sont pas tordues ou écrasées ?
- (train, llm, step) Le CV-37 avec firmware 2.1 ou supérieur est concerné par ce document, c’est ça ?
- (test, gabarit, plan) Quand doit-on remplacer les flexibles d'huile ?
- (train, gabarit, code) code e06 cv-37
- (test, gabarit, code) La pompe s'est arrêtée avec le code P08, quelles vérifications faire ?
- (train, gabarit, led) Sur le panneau de compresseur, le voyant orange est allumé fixe : qu'est-ce que ça veut dire ?
- (test, gabarit, procedure) Procédure PR-PMP-04
