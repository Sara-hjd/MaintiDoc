"""Compare les configurations de recherche sur le split « test » (L2.5).

Configurations :
  A. dense seul (bge-m3, PGVector)            — sans reranker
  B. dense + reranker initial (mMiniLM mMARCO)
  C. dense + reranker adapté (fine-tuné MaintiDoc)

Protocole : pour chaque question de test, 20 candidats denses ; chaque configuration
réordonne ces MÊMES candidats. Métriques : nDCG@5 (pertinence graduée 2/1/0),
MRR@10, Recall@5, plus la latence moyenne de reranking.
Les métriques sont aussi ventilées par type de question et par origine (gabarit / LLM).

Usage : python -m scripts.evaluate_retrieval [--dataset-version 1]
Sorties : docs/RAPPORT_METRIQUES_ETAPE2.md, logs/eval_retrieval_v{N}.json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import time
from collections import defaultdict
from pathlib import Path

from sqlalchemy import text as sa_text

from config import settings
from ingestion.vector_stores import get_engine
from retrieval import reranker
from retrieval.retriever import Hit, search_text

DATA = settings.root_dir / "data" / "dataset"
K_CAND = 20


def ndcg_at(grades: list[int], ideal: list[int], k: int) -> float:
    dcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades[:k]))
    idcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(ideal, reverse=True)[:k]))
    return dcg / idcg if idcg else 0.0


def mrr_at(grades: list[int], k: int) -> float:
    return next((1.0 / (i + 1) for i, g in enumerate(grades[:k]) if g > 0), 0.0)


def recall_at(grades: list[int], n_rel: int, k: int) -> float:
    return sum(1 for g in grades[:k] if g > 0) / n_rel if n_rel else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-version", type=int, default=1)
    args = ap.parse_args()

    examples = [json.loads(l) for l in (DATA / f"maintidoc_rerank_v{args.dataset_version}.jsonl")
                .read_text(encoding="utf-8").splitlines()]
    test = [ex for ex in examples if ex["split"] == "test"]
    with get_engine().connect() as conn:
        text_to_id = {r[1]: r[0] for r in conn.execute(sa_text(f"SELECT node_id, text FROM data_{settings.text_table}"))}

    adapted = reranker.latest_adapted()
    configs = {"A. Dense seul (bge-m3)": None, "B. + reranker initial": "base"}
    if adapted:
        configs[f"C. + reranker adapté ({adapted.name})"] = str(adapted)

    rows = defaultdict(list)       # config -> [metrics]
    by_kind = defaultdict(lambda: defaultdict(list))
    by_origin = defaultdict(lambda: defaultdict(list))
    latency = defaultdict(list)
    recall_cand = []

    for i, ex in enumerate(test, 1):
        grade = {p["node_id"]: p["grade"] for p in ex["positives"]}
        cands = search_text(ex["query"], k=K_CAND)
        ids = [text_to_id.get(h.text) for h in cands]
        recall_cand.append(recall_at([grade.get(x, 0) for x in ids], len(grade), K_CAND))
        for name, model in configs.items():
            t0 = time.time()
            ranked: list[Hit] = reranker.rerank(ex["query"], cands, model=model or "none", top_n=K_CAND)
            latency[name].append(time.time() - t0)
            g = [grade.get(text_to_id.get(h.text), 0) for h in ranked]
            m = {"ndcg@5": ndcg_at(g, list(grade.values()), 5), "mrr@10": mrr_at(g, 10),
                 "recall@5": recall_at(g, len(grade), 5)}
            rows[name].append(m)
            by_kind[name][ex["kind"]].append(m["ndcg@5"])
            by_origin[name][ex["origin"]].append(m["ndcg@5"])
        if i % 25 == 0:
            print(f"  {i}/{len(test)}", flush=True)

    avg = lambda xs: statistics.mean(xs) if xs else 0.0  # noqa: E731
    summary = {name: {k: round(avg([m[k] for m in ms]), 4) for k in ("ndcg@5", "mrr@10", "recall@5")}
               | {"latence_rerank_ms": round(1000 * avg(latency[name]), 1)} for name, ms in rows.items()}
    result = {"dataset_version": args.dataset_version, "n_test_queries": len(test), "k_candidates": K_CAND,
              "embedding": settings.text_embed_model, "recall@20_candidats": round(avg(recall_cand), 4),
              "summary": summary,
              "ndcg@5_par_type": {n: {k: round(avg(v), 4) for k, v in d.items()} for n, d in by_kind.items()},
              "ndcg@5_par_origine": {n: {k: round(avg(v), 4) for k, v in d.items()} for n, d in by_origin.items()},
              "reranker_adapte": reranker.model_card(adapted) if adapted else None}
    (settings.root_dir / "logs" / f"eval_retrieval_v{args.dataset_version}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    # Rapport Markdown
    names = list(summary)
    kinds = sorted({k for d in by_kind.values() for k in d})
    lines = ["# Rapport comparatif des métriques — étape 2 (L2.5)", "",
             f"Jeu de test : **{len(test)} questions** (split par fait, aucun fait vu à l'entraînement), "
             f"jeu `maintidoc_rerank_v{args.dataset_version}`. Embeddings : `{Path(settings.text_embed_model).name}`. "
             f"Chaque configuration réordonne les mêmes {K_CAND} candidats denses "
             f"(rappel@{K_CAND} des candidats : {result['recall@20_candidats']:.3f}, plafond commun aux trois configurations).", "",
             "| Configuration | nDCG@5 | MRR@10 | Recall@5 | Latence reranking (ms/requête) |",
             "|---|---|---|---|---|"]
    for n in names:
        s = summary[n]
        lines.append(f"| {n} | {s['ndcg@5']:.3f} | {s['mrr@10']:.3f} | {s['recall@5']:.3f} | {s['latence_rerank_ms']:.0f} |")
    lines += ["", "## nDCG@5 par type de question", "", "| Type | " + " | ".join(names) + " |",
              "|---|" + "---|" * len(names)]
    for k in kinds:
        n_q = sum(1 for ex in test if ex["kind"] == k)
        lines.append(f"| {k} ({n_q}) | " + " | ".join(f"{result['ndcg@5_par_type'][n].get(k, 0):.3f}" for n in names) + " |")
    lines += ["", "## nDCG@5 par origine de la question", "", "| Origine | " + " | ".join(names) + " |",
              "|---|" + "---|" * len(names)]
    for o in sorted({ex["origin"] for ex in test}):
        n_q = sum(1 for ex in test if ex["origin"] == o)
        lines.append(f"| {o} ({n_q}) | " + " | ".join(f"{result['ndcg@5_par_origine'][n].get(o, 0):.3f}" for n in names) + " |")
    lines += ["", "Ces résultats sont des observations sur un corpus fictif et un jeu de test de taille modeste : "
              "ils ne constituent pas une garantie de performance sur des documents réels.", ""]
    (settings.root_dir / "docs" / "RAPPORT_METRIQUES_ETAPE2.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
