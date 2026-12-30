#!/usr/bin/env bash
# Reproduit la chaîne complète de l'étape 2 (à lancer après l'indexation du corpus) :
#   jeu de données -> entraînement du reranker -> métriques -> évaluation sur photos.
# Usage : nohup bash scripts/run_step2_pipeline.sh > logs/chain.log 2>&1 &
set -u
cd "$(dirname "$0")/.."
source venv/bin/activate
export HF_HUB_OFFLINE=1
V="${DATASET_VERSION:-1}"

echo "== jeu de données v$V   $(date +%T)"
python -W ignore -m scripts.build_dataset --version "$V" > "logs/build_dataset_v$V.log" 2>&1 || exit 1
echo "== entraînement         $(date +%T)"
python -W ignore -m scripts.train_reranker --dataset-version "$V" --epochs 2 > logs/train_reranker.log 2>&1 || exit 2
echo "== métriques            $(date +%T)"
python -W ignore -m scripts.evaluate_retrieval --dataset-version "$V" > "logs/eval_v$V.log" 2>&1 || exit 3
echo "== photos               $(date +%T)"
python -W ignore -m scripts.evaluate_photos > logs/evaluate_photos.log 2>&1 || exit 4
echo "== terminé              $(date +%T)"
