"""Fine-tuning du reranker multilingue sur le jeu MaintiDoc (L2.4).

Modèle de départ : models/reranker-mminilm (cross-encoder/mmarco-mMiniLMv2-L12-H384-v1).
Données : split « train » de data/dataset/maintidoc_rerank_v{N}.jsonl
  - paires positives (question, passage pertinent)      -> 1
  - paires négatives (question, négatif difficile bge-m3) -> 0
Perte : entropie croisée binaire. Sélection sur le split « val ».

Sortie versionnée : models/reranker-maintidoc-v{K}/ + maintidoc_card.json
(modèle de base, empreinte du jeu de données, hyperparamètres, date).

Usage : python -m scripts.train_reranker [--dataset-version 1] [--epochs 2]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from datetime import datetime

from config import settings
from retrieval.reranker import BASE_RERANKER, MODELS_DIR, latest_adapted

DATA = settings.root_dir / "data" / "dataset"


def load(version: int):
    path = DATA / f"maintidoc_rerank_v{version}.jsonl"
    examples = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]
    nodes = {n["node_id"]: n["text"] for n in map(json.loads, (DATA / f"nodes_v{version}.jsonl").read_text(encoding="utf-8").splitlines())}
    sha = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    return examples, nodes, sha


def pairs(examples, nodes, split: str, rnd: random.Random, max_pos: int = 2):
    q, p, y = [], [], []
    for ex in examples:
        if ex["split"] != split:
            continue
        pos = sorted(ex["positives"], key=lambda x: -x["grade"])[:max_pos]
        for x in pos:
            q.append(ex["query"]); p.append(nodes[x["node_id"]]); y.append(1.0)
        for nid in ex["hard_negatives"]:
            q.append(ex["query"]); p.append(nodes[nid]); y.append(0.0)
    idx = list(range(len(q)))
    rnd.shuffle(idx)
    return [q[i] for i in idx], [p[i] for i in idx], [y[i] for i in idx]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-version", type=int, default=1)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--lr", type=float, default=2e-5)
    args = ap.parse_args()

    from datasets import Dataset
    from sentence_transformers.cross_encoder import (CrossEncoder, CrossEncoderTrainer,
                                                     CrossEncoderTrainingArguments)
    from sentence_transformers.cross_encoder.losses import BinaryCrossEntropyLoss

    from ingestion.embeddings import _device

    rnd = random.Random(42)
    examples, nodes, sha = load(args.dataset_version)
    tq, tp, ty = pairs(examples, nodes, "train", rnd)
    vq, vp, vy = pairs(examples, nodes, "val", rnd)
    print(f"Paires : train {len(tq)} ({int(sum(ty))} positives), val {len(vq)}")

    prev = latest_adapted()
    k = int(prev.name.rsplit("v", 1)[-1]) + 1 if prev else 1
    out = MODELS_DIR / f"reranker-maintidoc-v{k}"

    model = CrossEncoder(str(BASE_RERANKER), num_labels=1, max_length=384, device=_device())
    train_ds = Dataset.from_dict({"query": tq, "passage": tp, "label": ty})
    val_ds = Dataset.from_dict({"query": vq, "passage": vp, "label": vy})
    targs = CrossEncoderTrainingArguments(
        output_dir=str(settings.root_dir / "logs" / f"train_reranker_v{k}"),
        num_train_epochs=args.epochs, per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=32, learning_rate=args.lr, warmup_ratio=0.1,
        eval_strategy="epoch", save_strategy="epoch", save_total_limit=1,
        load_best_model_at_end=True, metric_for_best_model="eval_loss",
        logging_steps=20, report_to="none", seed=42, dataloader_pin_memory=False,
    )
    trainer = CrossEncoderTrainer(model=model, args=targs, train_dataset=train_ds, eval_dataset=val_ds,
                                  loss=BinaryCrossEntropyLoss(model))
    result = trainer.train()
    model.save_pretrained(str(out))

    card = {
        "name": out.name, "version": k, "created": datetime.now().isoformat(timespec="seconds"),
        "base_model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
        "dataset": f"data/dataset/maintidoc_rerank_v{args.dataset_version}.jsonl", "dataset_sha256_16": sha,
        "train_pairs": len(tq), "val_pairs": len(vq),
        "hyperparameters": {"epochs": args.epochs, "batch_size": args.batch_size, "lr": args.lr,
                            "loss": "BinaryCrossEntropyLoss", "max_length": 384, "hard_negatives_per_query": 5},
        "train_loss": round(result.training_loss, 4),
        "eval": trainer.evaluate(),
    }
    (out / "maintidoc_card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(card, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
