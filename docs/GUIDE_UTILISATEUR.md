# MaintiDoc — Guide utilisateur

MaintiDoc répond à vos questions techniques à partir de la documentation de maintenance
(manuels, guides de dépannage, procédures, schémas). Il peut aussi analyser une photo de
panneau, consulter l'historique d'un équipement et préparer un ticket.

> MaintiDoc **ne pilote aucun équipement** et **ne remplace pas un technicien habilité**.
> Aucun ticket n'est créé sans votre approbation explicite. Vérifiez toujours les sources
> citées avant d'intervenir.

## 1. Comptes et rôles

| Rôle | Peut lire | Peut approuver un ticket |
|---|---|---|
| opérateur | documents de niveau opérateur, historique | non |
| technicien | + documentation technique (procédures, dépannage) | oui |
| électricien | + schémas électriques | oui |
| responsable | tout, et peut valider les workflows des autres | oui |

## 2. Telegram

| Commande | Exemple | Effet |
|---|---|---|
| `/start` | | Présente le bot et indique si votre compte est lié |
| `/ask` | `/ask Que signifie le code E02 sur le compresseur ?` | Réponse sourcée (documents et pages) |
| photo | 📷 + légende « que signifie ce voyant ? » | Analyse du panneau (code affiché, voyants), puis réponse sourcée |
| photo + ticket | 📷 + « CMP-101 : consulte l'historique et prépare un ticket » | Documentation, historique et brouillon de ticket |
| `/history` | `/history CMP-101` | Dernières interventions |
| `/tickets` | `/tickets CMP-102` | Tickets ouverts |
| `/create_ticket` | `/create_ticket PMP-201 palier chaud 85 °C` | Prépare un brouillon de ticket |
| `/approve` | (ou bouton ✅) | Approuve **le contenu exact affiché** |
| `/cancel` | (ou bouton ❌) | Annule le brouillon en attente |

Une réponse avec photo peut prendre une à deux minutes, car le modèle tourne localement.

## 3. Interface web (http://localhost:8501)

- **Assistant V3 (agentique + MCP)** : choisissez l'utilisateur connecté, posez la
  question, et joignez éventuellement une photo. Si un ticket est utile, un panneau
  s'affiche. Vous pouvez y modifier le titre, la description ou la priorité, puis
  approuver ou refuser.
- **Assistant V2 (texte + photo)** : questions documentaires avec photo, choix du rôle
  et du reranker.
- **Agent LangChain** et **RAG simple** : modes de la Partie I.

## 4. Bien lire une réponse

- **[S1], [S2]…** renvoient aux sources listées (document et page). Ouvrez-les pour vérifier.
- **Confiance** :
  - élevée : l'information figure explicitement dans les sources ;
  - moyenne : elle est déduite ;
  - faible : elle est partielle.
- **❓ Clarification** : la photo ou la question est ambiguë. Précisez l'équipement
  (ex. CMP-101) ou le code affiché.
- **🦺 Sécurité** : rappels issus de la documentation (consignation, habilitation). Ils
  sont toujours à respecter.

## 5. Bonnes pratiques

- Indiquez l'identifiant de l'équipement (`CMP-101`, `PMP-201`…) pour obtenir
  l'historique et un ticket.
- Prenez la photo de face, avec l'afficheur lisible.
- Un défaut qui réapparaît après deux réarmements ne doit plus être réarmé : ouvrez un ticket.
- Relisez le brouillon avant d'approuver. Toute modification ultérieure invalide l'approbation.
