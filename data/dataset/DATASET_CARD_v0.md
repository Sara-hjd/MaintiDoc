# Jeu de données MaintiDoc — reranker v0

- Exemples (question, passages pertinents) : **610**
- Faits couverts : 159 ; faits rejetés (aucun passage source trouvé) : 0 {}
- Découpage par fait : train 462 (122 faits), val 39 (11), test 109 (26) — aucun fait partagé
- Origine des questions : {'gabarit': 610}
- Types : {'spec': 69, 'led': 70, 'code': 216, 'plan': 93, 'part': 51, 'procedure': 80, 'step': 25, 'bulletin': 6}
- Passages distincts référencés : 103

## Vérification

Chaque exemple est vérifié automatiquement : au moins un passage indexé du document source contient le fait (grade 2). Les passages d'autres documents qui contiennent le fait sont pertinents de grade 1. Les reformulations LLM ne sont pas relues une à une : un échantillon doit être contrôlé manuellement (voir `scripts/review_dataset.py`).

## Exemples

- (train, gabarit, code) La pompe s'est arrêtée avec le code W04, quelles vérifications faire ?
- (val, gabarit, part) Quelle est la référence de la pièce « capteur de pression 0-16 bar, 4-20 mA » ?
- (test, gabarit, procedure) Procédure PR-CMP-02
- (train, gabarit, code) code e06 cv-37
- (train, gabarit, code) Quelles sont les causes possibles de l'alarme « tension secteur faible » ?
- (val, gabarit, led) Le témoin TRIP est clignotant, est-ce grave ?
- (test, gabarit, led) voyant vert allumé fixe compresseur
- (test, gabarit, code) code p07 pc-80
