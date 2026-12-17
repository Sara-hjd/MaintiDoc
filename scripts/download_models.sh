#!/usr/bin/env bash
# Télécharge les modèles HuggingFace dans ./models avec curl (reprise automatique).
# Alternative robuste au client Python huggingface_hub, qui peut bloquer sur
# certains réseaux (CDN Xet / timeouts).
#
# Usage : bash scripts/download_models.sh [bge-m3] [reranker]   (défaut : les deux)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/models"
HF="https://huggingface.co"

fetch() {  # fetch <repo> <dossier_local> <fichier>...
  local repo="$1" dir="$2"; shift 2
  for f in "$@"; do
    local out="$DEST/$dir/$f"
    mkdir -p "$(dirname "$out")"
    for attempt in 1 2 3 4 5 6 7 8 9 10; do
      if curl -fL --retry 5 --retry-delay 3 -C - --connect-timeout 20 \
           -o "$out" "$HF/$repo/resolve/main/$f"; then
        break
      fi
      echo "  nouvelle tentative ($attempt) pour $f" >&2
      sleep 3
    done
  done
  echo "OK $repo -> models/$dir"
}

want="${*:-bge-m3 reranker}"

if [[ " $want " == *" bge-m3 "* ]]; then
  fetch BAAI/bge-m3 bge-m3 \
    config.json tokenizer.json tokenizer_config.json special_tokens_map.json \
    sentencepiece.bpe.model modules.json sentence_bert_config.json \
    config_sentence_transformers.json 1_Pooling/config.json pytorch_model.bin
fi

if [[ " $want " == *" reranker "* ]]; then
  # Petit cross-encoder multilingue (MiniLM, 118 M paramètres, entraîné sur mMARCO)
  fetch cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 reranker-mminilm \
    config.json tokenizer.json tokenizer_config.json special_tokens_map.json \
    sentencepiece.bpe.model pytorch_model.bin
fi
