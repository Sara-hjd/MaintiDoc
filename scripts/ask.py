"""Pose une question en ligne de commande (agent ou RAG simple).

Usage :
    python -m scripts.ask "Qu'est-ce que le multi-head attention ?"
    python -m scripts.ask --rag "Quel score BLEU pour le Transformer big ?"
"""
from __future__ import annotations

import argparse
import warnings

warnings.filterwarnings("ignore")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--rag", action="store_true", help="RAG simple au lieu de l'agent")
    args = ap.parse_args()

    if args.rag:
        from llm.rag import answer
        res = answer(args.question)
        print(res.answer, "\n\nSources :")
        for i, h in enumerate(res.sources, 1):
            print(f"  [S{i}] {h.reference}  score={h.score:.3f}")
    else:
        from agent.agent import ask
        res = ask(args.question)
        for s in res.steps:
            print(f"🔧 {s.tool}({s.args}) -> {len(s.artifact)} résultat(s)")
        print("\n" + res.answer)


if __name__ == "__main__":
    main()
