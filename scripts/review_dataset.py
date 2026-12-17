"""Affiche un échantillon aléatoire du jeu de données pour contrôle manuel.

Pour chaque exemple : la question, puis le passage positif principal. Le relecteur
vérifie que le passage répond bien à la question (et que la question est réaliste).

Usage : python -m scripts.review_dataset [--version 1] [--n 30] [--origin llm]
"""
from __future__ import annotations

import argparse
import json
import random

from config import settings

DATA = settings.root_dir / "data" / "dataset"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", type=int, default=1)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--origin", choices=["gabarit", "llm"], default=None)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    exs = [json.loads(l) for l in (DATA / f"maintidoc_rerank_v{args.version}.jsonl").read_text(encoding="utf-8").splitlines()]
    nodes = {n["node_id"]: n for n in map(json.loads, (DATA / f"nodes_v{args.version}.jsonl").read_text(encoding="utf-8").splitlines())}
    if args.origin:
        exs = [e for e in exs if e["origin"] == args.origin]
    for e in random.Random(args.seed).sample(exs, min(args.n, len(exs))):
        best = max(e["positives"], key=lambda p: p["grade"])
        n = nodes[best["node_id"]]
        print(f"\n[{e['qid']}] ({e['split']}, {e['origin']}, {e['kind']}) {e['query']}")
        print(f"  -> {n['source']} p.{n['page']} : {n['text'][:300].replace(chr(10), ' ')}…")


if __name__ == "__main__":
    main()
