# MaintiDoc — Note technique, étape 3 : orchestration agentique et MCP

## 1. Objectif

Intégrer la consultation de l'historique et la préparation de tickets dans un workflow
**contrôlé**. L'assistant consulte l'historique, propose un ticket et ne le crée
qu'**après approbation humaine explicite**.

| Livrable | Réalisation | Fichiers |
|---|---|---|
| L3.1 Workflow LangGraph documenté | Graphe d'états explicite, 7 nœuds, routage conditionnel, checkpointer SQLite | [workflow/graph.py](../workflow/graph.py) |
| L3.2 Serveur MCP de démonstration | Serveur FastMCP « maintidoc-gmao », 3 outils, base SQLite simulée | [mcp_server/server.py](../mcp_server/server.py), [gmao/](../gmao/) |
| L3.3 Client MCP intégré | Client stdio (initialize → tools/list → tools/call) appelé par le workflow | [mcp_server/client.py](../mcp_server/client.py) |
| L3.4 Génération de brouillons de tickets | Le LLM produit un `TicketDecision` (Pydantic) fondé sur la documentation et l'historique | `decider` dans [workflow/graph.py](../workflow/graph.py) |
| L3.5 Validation humaine et contrôles d'accès | `interrupt()` + jeton d'approbation lié au contenu et à l'utilisateur, vérifié par le serveur | [gmao/security.py](../gmao/security.py), [gmao/service.py](../gmao/service.py) |
| L3.6 Démonstration de bout en bout | Interface Streamlit (mode « Assistant complet (V3) », étapes en direct, panneau de validation au nom de l'utilisateur connecté) et script terminal | [ui/app.py](../ui/app.py), [scripts/demo_v3.py](../scripts/demo_v3.py) |

## 2. Graphe d'états (LangGraph)

```mermaid
flowchart LR
    S([début]) --> A[analyser]
    A --> D[documentation<br/>pipeline V2]
    D -->|équipement identifié| H[historique<br/>MCP]
    D -->|sinon| R[répondre]
    H -->|succès| C[décider<br/>LLM → TicketDecision]
    H -->|erreur MCP| R
    C -->|ticket utile et pas de doublon| P{{approbation<br/>interrupt}}
    C -->|pas de ticket / doublon| R
    P -->|approuvé ou modifié| T[créer_ticket<br/>MCP]
    P -->|refusé / non habilité| R
    T --> R
    R --> E([fin])
```

| Nœud | Rôle | LLM ? |
|---|---|---|
| `analyser` | Extrait l'identifiant d'équipement (`CMP-101`, `PMP-201`…) et détecte une demande de ticket | non (regex) |
| `documentation` | Pipeline RAG multimodal de l'étape 2 : photo, recherche filtrée par rôle, reranking, réponse citée | oui |
| `historique` | `get_equipment_history` et `get_open_tickets` via MCP | non |
| `decider` | Décide si un ticket est utile, détecte un doublon, rédige le brouillon (sortie Pydantic) | oui |
| `approbation` | `interrupt()` : suspend le graphe et attend la décision humaine | non |
| `creer_ticket` | `create_ticket` via MCP avec le jeton d'approbation | non |
| `repondre` | Assemble la réponse finale de façon déterministe | non |

**Choix de conception.** Seuls deux nœuds utilisent le LLM. Les actions qui ont un
effet (lecture GMAO, création de ticket) sont déclenchées **par le graphe, jamais par
le LLM**. Le modèle ne peut donc ni appeler `create_ticket` de lui-même, ni voir ou
fabriquer un jeton. C'est la différence principale avec l'agent ReAct de la Partie I,
où le LLM choisit librement ses outils.

**Garde-fous sur la sortie du LLM** :
- un `duplicate_of` qui ne correspond à aucun ticket réellement ouvert est ignoré ;
- un brouillon sans titre ni description n'est pas proposé.

**Persistance.** Le checkpointer `SqliteSaver` (`data/workflow.db`) sauvegarde l'état
après chaque nœud. Le workflow suspendu peut donc être repris plus tard, depuis un
autre processus ou une autre interface (le bot Telegram à l'étape 4), grâce à son
`thread_id`. Ce comportement a été vérifié : interruption dans un processus, reprise
dans un autre.

## 3. Serveur MCP « maintidoc-gmao »

Le service de maintenance (GMAO) est simulé par une base SQLite (`data/gmao.db`). Elle
contient les 5 équipements du parc fictif, un historique d'interventions cohérent avec
le corpus et un ticket ouvert pour le test des doublons.

| Outil MCP | Paramètres | Autorisation côté serveur |
|---|---|---|
| `get_equipment_history` | `equipment_id`, `user_token`, `limit` | jeton utilisateur valide |
| `get_open_tickets` | `equipment_id`, `user_token` | jeton utilisateur valide |
| `create_ticket` | `equipment_id`, `title`, `description`, `approval_token`, `user_token`, `priority` | jeton utilisateur + jeton d'approbation valides, liés entre eux et au contenu |

`user_token` a été ajouté aux signatures de la feuille de route : il porte l'identité
de l'utilisateur final, pour que le **serveur** puisse contrôler l'accès à chaque appel.

**Transports** :
- `stdio` : utilisé par le client MaintiDoc, qui lance le serveur en sous-processus ;
- HTTP « streamable » : `python -m mcp_server.server --http 8765`, pour tester avec MCP Inspector.

**Journal d'audit** : chaque appel enregistre l'horodatage, l'utilisateur, l'outil,
l'équipement et le résultat, refus compris. Il ne stocke pas le contenu complet des
requêtes (journalisation minimale).

## 4. Modèle de sécurité de l'approbation

```
 technicien (rôle technicien)            backend MaintiDoc                 serveur MCP
          │  approuve le brouillon  ───►  issue_approval_token(              │
          │  (contenu éventuellement       approbateur, équipement,          │
          │   modifié)                     SHA-256(titre, description,       │
          │                                priorité), nonce, expiration 15 min)
          │                                       │ create_ticket(…, approval_token, user_token)
          │                                       └──────────────────────────► vérifie :
          │                                                                     · signatures HMAC
          │                                                                     · expiration
          │                                                                     · approbateur = appelant
          │                                                                     · même équipement
          │                                                                     · empreinte du contenu reçu
          │                                                                     · nonce jamais utilisé
          │                                                                     · idempotence (doublon)
```

| Menace | Parade | Test |
|---|---|---|
| Le LLM crée un ticket sans validation | `create_ticket` n'est appelé que par le nœud qui suit l'approbation ; le LLM ne voit pas les jetons | `test_workflow_stops_for_approval_then_creates_ticket` |
| Contenu modifié après approbation | Empreinte SHA-256 du contenu exact dans le jeton, recalculée par le serveur | `test_create_requires_matching_approval` |
| Approbation réutilisée par un autre utilisateur ou pour un autre équipement | Identité et équipement inclus dans le jeton signé | idem |
| Approbation par un rôle non habilité (opérateur) | Refus à l'émission du jeton (le serveur exige aussi un jeton valide) | `test_operator_cannot_approve`, `test_workflow_rejection_and_unauthorised_approver` |
| Rejeu, double clic, réessai réseau | Identifiant de ticket dérivé du contenu (idempotence) + nonce à usage unique | `test_idempotence_and_single_use_token` |
| Jeton falsifié ou expiré | HMAC-SHA256 avec comparaison à temps constant, champ `exp` | `test_tampered_or_expired_tokens_are_rejected` |
| Fuite des jetons via l'état sauvegardé | Jetons retirés de l'état dès que le ticket est créé | `test_workflow_stops_for_approval_then_creates_ticket` |

Le secret HMAC (`MAINTIDOC_SECRET`) est lu dans `.env`, qui n'est jamais versionné.

## 5. Démonstration (scénario de l'énoncé)

> « Voici une photo du panneau de commande du compresseur CMP-101. Que signifie ce
> voyant ? Consulte les dernières interventions et prépare un ticket si nécessaire. »
> (photo `cmp_fault_E02.jpg`, utilisateur `tech.amine`)

Trace observée :
```
analyser : équipement=CMP-101, ticket demandé=True
documentation : 5 sources, confiance moyenne
historique (MCP) : 4 interventions, 0 ticket(s) ouvert(s)
décider : ticket=True, doublon=None, priorité=urgente
⏸ interrupt — brouillon : « CMP-101 — AERIS CV-37 : Récidive E02 (Température d'huile excessive) »
   (cite les arrêts E02 du 2025-11-18 et du 2025-12-02, la procédure PR-CMP-06,
    le contrôle de la vanne thermostatique à 71 °C)
--- reprise dans un autre processus : priorité modifiée en « haute », puis approuvée ---
approbation : modifiée et approuvée par tech.amine
créer_ticket (MCP) : TCK-A5ACA7665F (créé)
```

Journal d'audit du serveur après le scénario : `get_equipment_history`,
`get_open_tickets`, `create_ticket → créé : TCK-A5ACA7665F`.

Durée observée : environ 4 minutes jusqu'à l'interruption, dont la quasi-totalité pour
l'analyse de la photo et les deux appels au LLM (`qwen3-vl:8b-instruct`, Ollama local,
machine partagée). La création après approbation prend quelques secondes.

## 6. Tests

`tests/test_step3.py` contient 11 tests, sans LLM : les nœuds `documentation` et
`decider` sont remplacés par des stubs. Ils couvrent :
- les jetons ;
- le service GMAO : autorisations, idempotence, audit ;
- toutes les branches du graphe : approbation, refus, approbateur non habilité, pas
  d'équipement, doublon ;
- un test d'intégration sur le **vrai serveur MCP** lancé en sous-processus (stdio).

## 7. Limites

1. **Authentification simulée** : le backend émet les jetons utilisateur sans mot de
   passe. La liaison avec de vrais comptes (Telegram ou Discord) est prévue à
   l'étape 4.
2. **Approbateur = créateur** : le ticket est créé sous l'identité de l'approbateur.
   Une validation à deux niveaux (technicien qui demande, responsable qui approuve)
   reste à faire.
3. **Détection de doublon** : l'identité exacte du contenu est garantie par le
   serveur. La similarité de sens (« même problème, autre formulation ») dépend du
   LLM, à partir des tickets ouverts.
4. **Identifiant d'équipement obligatoire** pour l'historique et le ticket : sans lui,
   le workflow répond et demande de le préciser.
5. **Secret partagé** : HMAC symétrique entre backend et serveur MCP. En production,
   il faudrait des signatures asymétriques ou OAuth, et un stockage des secrets hors
   du dépôt (coffre-fort).
