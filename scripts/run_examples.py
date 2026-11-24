"""Exécute un jeu de questions de démonstration avec l'agent et écrit
`docs/EXEMPLES_QR.md` (réponses, outils appelés, sources, durée).

Usage : python -m scripts.run_examples
"""
from __future__ import annotations

import time
import uuid
import warnings
from datetime import date

warnings.filterwarnings("ignore")

from config import settings  # noqa: E402

QUESTIONS = [
    ("Texte", "Pourquoi les auteurs remplacent-ils les réseaux récurrents par l'attention ?"),
    ("Tableau", "Quel score BLEU obtient le Transformer (big) en anglais-français, et quel est son coût d'entraînement ?"),
    ("Figure", "Que montre la figure 1 ? Décris l'architecture représentée."),
    ("Multi-outils", "Explique le multi-head attention et indique combien de têtes utilise le modèle de base."),
    ("Hors corpus", "Comment remplacer le roulement d'un moteur asynchrone triphasé ?"),
]


def main() -> None:
    from agent.agent import ask

    lines = [
        "# Exemples de questions / réponses (agent LangChain)",
        "",
        f"Généré le {date.today():%d/%m/%Y} avec `python -m scripts.run_examples`.  ",
        f"LLM : `{settings.llm_model}` · embeddings texte : `{settings.text_embed_model}` · "
        f"CLIP : `{settings.clip_model}/{settings.clip_pretrained}`.  ",
        "Document indexé : *Attention Is All You Need* (11 pages).",
        "",
        "> Réponses brutes du système, non retouchées. Les références sont à vérifier "
        "dans le PDF (colonne « Sources »).",
        "",
    ]
    for cat, q in QUESTIONS:
        t0 = time.time()
        res = ask(q, thread_id=str(uuid.uuid4()))
        dt = time.time() - t0
        tools = ", ".join(f"`{s.tool}({s.args.get('query', '')!s})`" for s in res.steps) or "aucun"
        srcs = sorted({(a['metadata'].get('page'), a['metadata'].get('type')) for a in res.sources})
        src_txt = ", ".join(f"p.{p} ({t})" for p, t in srcs) or "—"
        lines += [
            f"## {cat} — {q}",
            "",
            f"**Outils appelés :** {tools}  ",
            f"**Passages récupérés :** {src_txt}  ",
            f"**Durée :** {dt:.0f} s",
            "",
            "**Réponse :**",
            "",
            *[f"> {ln}" if ln.strip() else ">" for ln in res.answer.splitlines()],
            "",
        ]
        print(f"[{cat}] {dt:.0f}s — {len(res.steps)} outil(s)")

    out = settings.root_dir / "docs" / "EXEMPLES_QR.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Écrit : {out}")


if __name__ == "__main__":
    main()
