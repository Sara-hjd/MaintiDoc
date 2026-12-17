"""Évalue l'application V2 sur les photos de test (critère de validation de l'étape 2).

Critère : « une photographie d'équipement donne lieu à une réponse documentaire
sourcée ou à une clarification explicite en cas d'ambiguïté ».

Pour chaque photo de data/photos/labels.json :
- photo non ambiguë : succès si la famille est correcte, le code attendu est cité
  dans la réponse (si un code est affiché) et au moins une citation valide existe ;
- photo ambiguë : succès si needs_clarification est vrai avec une question.

Usage : python -m scripts.evaluate_photos [--reranker adapted]
Sortie : docs/EXEMPLES_V2.md
"""
from __future__ import annotations

import argparse
import json
import time
import warnings
from datetime import date

warnings.filterwarnings("ignore")

from config import settings  # noqa: E402

PHOTOS = settings.root_dir / "data" / "photos"
QUESTION = "Voici une photo du panneau de commande. Que signifie ce que l'on voit et que dois-je faire ?"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reranker", default="adapted")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    from llm.multimodal_rag import answer_v2
    from llm.photo_analyzer import summary

    labels = json.loads((PHOTOS / "labels.json").read_text(encoding="utf-8"))
    if args.limit:
        labels = labels[:args.limit]
    lines = ["# Application V2 — évaluation sur photos de panneaux (L2.6)", "",
             f"Généré le {date.today():%d/%m/%Y} avec `python -m scripts.evaluate_photos`. "
             f"Reranker : `{args.reranker}`. Question posée avec chaque photo : « {QUESTION} »", "",
             "| Photo | Attendu | Famille détectée | Code lu | Clarification | Citations | Résultat | Durée |",
             "|---|---|---|---|---|---|---|---|"]
    details, ok_count = [], 0
    for lab in labels:
        t0 = time.time()
        try:
            r = answer_v2(QUESTION, photo_path=str(PHOTOS / lab["file"]), rerank_model=args.reranker)
        except Exception as exc:  # une erreur (ex. Ollama indisponible) ne doit pas arrêter l'évaluation
            lines.append(f"| `{lab['file']}` | — | — | — | — | — | ⚠️ erreur : {str(exc)[:80]} | {time.time() - t0:.0f} s |")
            print(f"{lab['file']}: ERREUR {exc}", flush=True)
            continue
        dt = time.time() - t0
        a = r.answer
        if lab.get("ambiguous"):
            ok = a.needs_clarification and bool(a.clarification_question)
        else:
            code_ok = lab["code"] is None or lab["code"] in a.answer
            ok = (r.family == lab["family"]) and code_ok and bool(a.citations)
        ok_count += ok
        expected = "ambiguë → clarification" if lab.get("ambiguous") else f"{lab['family']} {lab['led']} {lab['code'] or ''}"
        lines.append(f"| `{lab['file']}` | {expected} | {r.family or '—'} | "
                     f"{(r.analysis.display_code if r.analysis else None) or '—'} | "
                     f"{'oui' if a.needs_clarification else 'non'} | {len(a.citations)} | "
                     f"{'✅' if ok else '❌'} | {dt:.0f} s |")
        srcs = ", ".join(f"S{i} {h.metadata.get('source')} p.{h.metadata.get('page')}" for i, h in enumerate(r.sources, 1))
        details += [f"## {lab['file']}", "", f"![{lab['file']}](../data/photos/{lab['file']})", "",
                    f"**Analyse VLM :** {summary(r.analysis) if r.analysis else '—'}  ",
                    f"**Famille :** {r.family or 'non déterminée'} {('(' + r.family_evidence + ')') if r.family_evidence else ''}  ",
                    f"**Requêtes :** {' · '.join(r.queries)}  ",
                    f"**Sources (après reranking) :** {srcs}  ",
                    f"**Confiance :** {a.confidence} · **clarification :** {a.clarification_question or 'non'}", "",
                    "**Réponse :**", "", *[f"> {ln}" if ln.strip() else ">" for ln in a.answer.splitlines()], ""]
        if a.uncertainties:
            details += ["**Incertitudes :** " + " ; ".join(a.uncertainties), ""]
        print(f"{lab['file']}: {'OK' if ok else 'ÉCHEC'} ({dt:.0f}s)", flush=True)

    lines.insert(4, f"**Taux de réussite : {ok_count}/{len(labels)}**\n")
    (settings.root_dir / "docs" / "EXEMPLES_V2.md").write_text("\n".join(lines + [""] + details), encoding="utf-8")
    print(f"Réussite : {ok_count}/{len(labels)}")


if __name__ == "__main__":
    main()
