# MaintiDoc — Guide d'installation

## 1. Prérequis

| Composant | Version testée | Rôle |
|---|---|---|
| macOS Apple Silicon ou Linux, 16 Go de RAM minimum (24 Go conseillés) | — | |
| Python | 3.11 | application |
| Docker + Docker Compose | 28+ | base PGVector (et déploiement complet) |
| [Ollama](https://ollama.com) | 0.40+ | LLM et VLM locaux |
| Espace disque | environ 15 Go | modèles Ollama (6 Go) + bge-m3 (2,2 Go) + reranker + image Docker |

## 2. Installation locale (développement)

```bash
git clone https://github.com/Sara-hjd/MaintiDoc.git && cd MaintiDoc

# Python
python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# Configuration : copier puis compléter (secrets !)
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"      # -> MAINTIDOC_SECRET
python -c "import secrets; print(secrets.token_urlsafe(32))"  # -> MAINTIDOC_API_KEY

# Modèles
ollama pull qwen3-vl:8b-instruct
bash scripts/download_models.sh          # bge-m3 + reranker initial -> ./models (curl, reprise auto)

# Base vectorielle
docker compose up -d pgvector

# Corpus de démonstration + indexation
python -m corpus.build
python -m scripts.ingest_corpus --reset --with-demo

# Reranker adapté (environ 30 min sur GPU Apple, beaucoup plus sur CPU)
bash scripts/run_step2_pipeline.sh       # jeu de données -> entraînement -> métriques -> photos

# Vérification
python -m pytest -q
```

## 3. Lancement des services

| Service | Commande | Adresse |
|---|---|---|
| Interface web | `streamlit run ui/app.py` | http://localhost:8501 |
| API | `uvicorn api.main:app --port 8010` | http://localhost:8010/docs |
| Bot Telegram | `python -m bot.telegram_bot` | dans Telegram |
| Serveur MCP seul (test) | `python -m mcp_server.server --http 8765` | MCP Inspector |

En temps normal, le serveur MCP n'a pas besoin d'être lancé à la main : le client
MaintiDoc le démarre en sous-processus (transport stdio).

## 4. Bot Telegram

1. Dans Telegram, ouvrir **@BotFather**, envoyer `/newbot`, puis copier le jeton dans
   `.env` (`TELEGRAM_BOT_TOKEN=`). Ne jamais le versionner.
2. Lancer l'API, puis le bot.
3. Chaque technicien envoie `/start` au bot. Le bot lui répond avec son identifiant Telegram.
4. L'administrateur lie cet identifiant à un compte applicatif :
   ```bash
   python -m api.store link telegram 123456789 tech.amine
   python -m api.store list
   ```
   Un compte non lié ne peut rien faire (réponse 403).

## 5. Déploiement Docker Compose

```bash
docker compose --profile app up -d --build   # pgvector + api + web + bot
docker compose ps
docker compose logs -f api
```

- Ollama tourne **sur l'hôte** : il utilise le GPU, auquel un conteneur n'a pas accès
  sous macOS. Les conteneurs le joignent via `host.docker.internal:11434`.
- `./models`, `./data` et `./logs` sont montés en volumes. Le cache HuggingFace de
  l'hôte (poids CLIP) est monté en lecture seule.
- Les ports sont liés à `127.0.0.1` : rien n'est exposé sur le réseau sans action
  volontaire.
- Dans le conteneur, PyTorch tourne sur CPU : les embeddings et le reranking y sont
  plus lents que sur l'hôte.

## 6. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| Téléchargement HuggingFace bloqué | client Python / CDN Xet | `bash scripts/download_models.sh` (curl), `HF_HUB_DISABLE_XET=1` |
| Réponses très lentes (> 2 min) | tag `qwen3-vl:8b` (raisonnement) ou Ollama partagé | `LLM_MODEL=qwen3-vl:8b-instruct`, fermer les autres clients Ollama |
| `MAINTIDOC_SECRET absent` | `.env` incomplet | générer le secret (section 2) |
| API sur le port 8000 inaccessible | port déjà pris | MaintiDoc utilise **8010** |
| `Aucun document indexé` | base vide ou arrêtée | `docker compose up -d pgvector`, puis indexation |
| Bot : « compte non lié » | identité Telegram non associée | `python -m api.store link telegram <id> <utilisateur>` |
