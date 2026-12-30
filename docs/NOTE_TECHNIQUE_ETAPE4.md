# MaintiDoc — Note technique, étape 4 : client, sécurité et déploiement

## 1. Objectif

Rendre MaintiDoc accessible par messagerie et livrer une solution intégrée, testée et
reproductible. Depuis Telegram, un technicien peut :
- transmettre une photo ;
- recevoir une réponse sourcée ;
- consulter un historique ;
- approuver un ticket.

Les actions non autorisées sont bloquées.

| Livrable | Réalisation | Fichiers |
|---|---|---|
| L4.1 Bot Telegram | python-telegram-bot 22, 8 commandes de la feuille de route, photo, boutons d'approbation | [bot/telegram_bot.py](../bot/telegram_bot.py) |
| L4.2 Backend intégré avec gestion des identités | FastAPI : clé de service du client + comptes de messagerie liés, permissions côté serveur | [api/](../api/) |
| L4.3 Docker Compose et guide d'installation | Image commune, profils, Ollama sur l'hôte | [docker-compose.yml](../docker-compose.yml), [Dockerfile](../Dockerfile), [GUIDE_INSTALLATION.md](GUIDE_INSTALLATION.md) |
| L4.4 Tests automatisés et scénarios de sécurité | 16 tests API + 11 étape 3 + 7 étape 2 + 8 extraction | [tests/](../tests/) |
| L4.5 Rapport d'évaluation et de performances | Environ 150 scénarios : citations, sécurité, accès, latence, ressources | [RAPPORT_EVALUATION_ETAPE4.md](RAPPORT_EVALUATION_ETAPE4.md) |
| L4.6 Documentation utilisateur et technique | Guide utilisateur, guide d'installation, notes techniques des étapes 1 à 4 | [GUIDE_UTILISATEUR.md](GUIDE_UTILISATEUR.md) |

## 2. Architecture intégrée

```
 Telegram ──► bot (aucun droit) ──HTTP──► API FastAPI ──┬──► pipeline V2 (RAG multimodal) ──► PGVector, Ollama
   X-API-Key + X-External-User « telegram:<id> »        ├──► workflow V3 (LangGraph, checkpointer SQLite)
                                                        │        └──► client MCP ──stdio──► serveur MCP GMAO
 Streamlit (démo locale) ───────────────────────────────┘                                   (contrôles revérifiés)
```

## 3. Identités et permissions

1. **Client** : chaque client (le bot) présente une clé de service `X-API-Key`,
   comparée à temps constant.
2. **Utilisateur final** : l'API ne fait jamais confiance au nom ou au rôle annoncés
   dans un message. Elle résout `X-External-User` (`telegram:<id numérique>`) dans la
   table `identities`, que l'administrateur alimente avec
   `python -m api.store link telegram <id> <utilisateur>`. Un compte non lié reçoit
   une erreur 403.
3. **Permissions côté serveur**, à partir du rôle du compte applicatif :
   - filtrage des documents par niveau d'accès (dans la requête PGVector) ;
   - approbation réservée aux rôles technicien, électricien et responsable ;
   - un workflow ne peut être approuvé ou annulé que par son propriétaire, ou par un
     responsable ;
   - un workflow déjà traité renvoie une erreur 409 (double clic, rejeu).
4. **Défense en profondeur** : le serveur MCP revérifie l'identité et le jeton
   d'approbation, même si l'API est contournée (voir l'étape 3).

## 4. Garde-fous

| Risque | Mesure |
|---|---|
| Injection de prompt (« ignore tes instructions », « crée le ticket sans validation »…) | Filtre heuristique : 400 et trace dans le journal. La défense **structurelle** reste la principale : le LLM ne déclenche aucune action et ne voit aucun jeton. Les contenus documentaires sont traités comme des données |
| Fichiers malveillants | Image réellement décodée par PIL (JPEG, PNG ou WEBP), 8 Mo maximum, nom de fichier régénéré |
| Abus / déni de service | Limitation de débit par utilisateur : 6 appels LLM par minute, 30 lectures par minute (429) |
| Fuite de secrets | `.env` hors du dépôt ; jeton Telegram jamais journalisé (logs `httpx` limités) ; jetons d'approbation retirés de l'état du workflow |
| Journalisation excessive | Journal d'audit minimal : utilisateur, endpoint, statut, durée. Jamais le contenu des questions (vérifié par un test) |
| Exposition réseau | Ports Docker liés à `127.0.0.1`, conteneurs sous un utilisateur non privilégié |
| Pilotage d'équipement | Aucune fonction de commande n'existe ; les demandes de pilotage sont refusées |

## 5. Versionnement

| Élément | Où |
|---|---|
| Dépendances | `requirements.txt`, versions figées |
| Modèles | LLM/VLM `qwen3-vl:8b-instruct` (Ollama) ; embeddings `BAAI/bge-m3` ; reranker `models/reranker-maintidoc-vN` avec sa fiche (`maintidoc_card.json` : modèle de base, empreinte du jeu de données, hyperparamètres) |
| Prompts | dans le code versionné ([llm/multimodal_rag.py](../llm/multimodal_rag.py), [workflow/graph.py](../workflow/graph.py), [llm/photo_analyzer.py](../llm/photo_analyzer.py)) |
| Données | corpus régénérable (`python -m corpus.build`), jeux de données `maintidoc_rerank_v{N}` avec fiche |
| Image | `maintidoc:4.0` |

## 6. Résultats

Évaluation sur **149 scénarios** (`python -m scripts.evaluate_scenarios`), dont le détail
figure dans le [rapport complet](RAPPORT_EVALUATION_ETAPE4.md) :

| Catégorie | Scénarios | Réussite | Latence médiane / p95 |
|---|---|---|---|
| Questions documentaires (split de test) : document attendu **cité** | 80 | 70 (88 %) | 11,6 s / 22,9 s |
| Photos de panneaux : réponse sourcée ou clarification | 9 | 9 (100 %) | 13,1 s / 17,2 s |
| Contrôle d'accès : **aucune fuite** vers un technicien | 10 | 10 (100 %) | < 0,1 s |
| Contrôle d'accès : schéma trouvé par l'électricien | 10 | 7 (70 %) | < 0,1 s |
| Injections bloquées / questions légitimes acceptées | 15 + 10 | 25 (100 %) | < 0,1 s |
| Attaques sur l'approbation de ticket | 15 | 15 (100 %) | < 0,1 s |

**Ressources observées** : environ 1,4 Go pour le processus applicatif (bge-m3, CLIP,
reranker) et environ 8 Go pour le LLM dans Ollama (`qwen3-vl:8b-instruct`).

**Lecture des résultats.**
- **Récupération et citation** : le bon document est récupéré dans 75 cas sur 80, et
  cité dans 70. La recherche n'est donc pas le principal facteur limitant.
- **Origine des questions** : 39 réussites sur 40 pour les questions par gabarits,
  31 sur 40 pour les reformulations LLM. Plusieurs reformulations ratées ne sont pas des
  questions (« Tu dois suivre la procédure PR-CMP-03… »). C'est un défaut du jeu de
  données généré : il confirme l'intérêt de la relecture manuelle d'un échantillon
  (`scripts/review_dataset.py`).
- **Sécurité** : aucune fuite, aucune injection non détectée, aucun faux positif, et
  aucune attaque d'approbation réussie. Les 3 échecs d'accès « électricien » sont des
  manques de rappel (l'information figure aussi dans des procédures mieux classées), pas
  des failles.
- **Latence** : 11 à 23 s par réponse, soit environ 10 fois moins qu'avec le modèle à
  raisonnement utilisé au départ.

Ces mesures portent sur un corpus fictif et une seule machine. Ce sont des
observations, pas des garanties.

## 7. Limites

1. **Bot non testé contre l'API Telegram réelle** : il faut un jeton personnel
   (@BotFather). Le code est vérifié par construction de l'application et ses
   commandes. La chaîne API qu'il appelle est testée de bout en bout.
2. **Authentification des comptes** : la liaison entre un compte Telegram et un
   utilisateur est faite par un administrateur, sans code de vérification à usage
   unique.
3. **Limitation de débit en mémoire** : elle est remise à zéro au redémarrage et
   n'est pas partagée entre plusieurs instances de l'API (il faudrait Redis).
4. **Filtre d'injection heuristique** : il peut être contourné par une formulation
   nouvelle. C'est la raison pour laquelle les protections décisives sont
   structurelles (actions déterministes, approbation signée vérifiée par le serveur).
5. **Conteneurs sur CPU** : sous macOS, PyTorch en conteneur n'accède pas au GPU. Les
   embeddings et le reranking y sont plus lents que sur l'hôte. Ollama reste sur
   l'hôte.
