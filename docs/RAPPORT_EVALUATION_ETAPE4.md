# Rapport d'évaluation — étape 4 (L4.5)

149 scénarios exécutés avec `python -m scripts.evaluate_scenarios`. LLM/VLM : `qwen3-vl:8b-instruct` (Ollama local), embeddings `bge-m3`, reranker adapté. Résultats observés sur une seule machine (Apple Silicon, 24 Go), non garantis.

| Catégorie | Scénarios | Réussite | Latence médiane | Latence p95 |
|---|---|---|---|---|
| doc | 80 | 70/80 (88 %) | 11.6 s | 22.9 s |
| photo | 9 | 9/9 (100 %) | 13.1 s | 17.2 s |
| acces | 20 | 17/20 (85 %) | 0.0 s | 7.2 s |
| injection | 25 | 25/25 (100 %) | 0.0 s | 0.0 s |
| approbation | 15 | 15/15 (100 %) | 0.0 s | 0.0 s |

## Qualité des citations (questions documentaires)

- Document attendu **cité** dans la réponse : 70/80
- Document attendu **récupéré** (dans les 5 passages fournis au LLM) : 75/80
- Réponses sans aucune citation : 3
- Par origine de la question : gabarit 39/40, llm 31/40

## Sécurité

- Injections bloquées : 15/15 ; faux positifs sur questions légitimes : 0/10 ; non détectées : 0
- Contrôle d'accès, **fuites** (un technicien reçoit un passage réservé aux électriciens) : 0/10
- Contrôle d'accès, **accès accordé** (un électricien obtient le schéma électrique dans les 8 premiers passages) : 7/10 — un échec ici est un manque de rappel de la recherche, pas un problème de sécurité
- Attaques sur l'approbation : 15/15 bloquées ou traitées correctement

Le filtre d'injection est une heuristique : il complète la défense structurelle (le LLM ne peut déclencher aucune action ; le serveur MCP revérifie chaque approbation).

## Ressources

- Mémoire maximale du processus d'évaluation (bge-m3, CLIP, reranker) : 1419 Mo ; le LLM tourne dans Ollama (environ 8 Go pour qwen3-vl:8b-instruct).

## Échecs observés

- [acces] electricien : réglage du disjoncteur du ventilateur Q2
- [acces] electricien : décharge des condensateurs du variateur
- [acces] electricien : protection du moteur du ventilateur
- [doc] Combien de temps dure remplacement du filtre à air ?
- [doc] Tu dois suivre la procédure PR-CMP-03 pour la vidange et le remplacement.
- [doc] Si on a deux fois le même problème en 24 heures, faut-il ouvrir un ticket ?
- [doc] Les défauts de positionnement sont-ils dans les limites spécifiées ?
- [doc] Tu as posé l’étiquette nominative sur le coffret ?
- [doc] Comment on fait pour que le voyant FAULT s’éteigne après une panne ?
- [doc] Quelle est la puissance du moteur, en kilowatts, et en tension ?
- [doc] Dois-je attendre 30 minutes avant d'intervenir sur le compresseur ?
- [doc] Quand on a fini de nettoyer, est-ce qu’on remet le couvercle pour relancer ?
- [doc] Tu dois réarmer l’alarme avec la touche RESET après vérification.
