"""Démonstration de bout en bout du workflow V3 en ligne de commande (L3.6).

Scénario de l'énoncé : photo du panneau + « consulte les dernières interventions et prépare
un ticket si nécessaire ». Le workflow s'arrête sur l'approbation humaine, demandée ici au clavier.

Usage :
    python -m scripts.demo_v3
    python -m scripts.demo_v3 --user op.yassine          # un opérateur ne peut pas approuver
    python -m scripts.demo_v3 --question "..." --photo data/photos/pmp_alarm_W03.jpg
"""
from __future__ import annotations

import argparse
import time
import warnings

warnings.filterwarnings("ignore")

DEFAULT_Q = ("Voici une photo du panneau de commande du compresseur CMP-101. Que signifie ce voyant ? "
             "Consulte les dernières interventions et prépare un ticket si nécessaire.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", default=DEFAULT_Q)
    ap.add_argument("--photo", default="data/photos/cmp_fault_E02.jpg")
    ap.add_argument("--user", default="tech.amine")
    args = ap.parse_args()

    from workflow.graph import resume, start

    print(f"👤 {args.user} — ❓ {args.question}\n📷 {args.photo or '—'}\n")
    t0 = time.time()
    r = start(args.question, user_id=args.user, photo_path=args.photo or None)
    for line in r["state"]["trace"]:
        print(f"  · {line}")
    print(f"  ({time.time() - t0:.0f} s)\n")

    if r["pending_approval"]:
        d = r["pending_approval"]["draft"]
        print("⏸️  BROUILLON DE TICKET — validation humaine requise")
        print(f"   Équipement : {d['equipment_id']}\n   Titre      : {d['title']}\n   Priorité   : {d['priority']}")
        print(f"   Description: {d['description']}\n   Motif      : {d['reason']}\n")
        choice = input("Approuver (a), modifier la priorité (m), refuser (r) ? ").strip().lower()
        if choice == "m":
            prio = input("Nouvelle priorité (basse/normale/haute/urgente) : ").strip()
            r = resume(r["thread_id"], args.user, "edit", priority=prio)
        else:
            r = resume(r["thread_id"], args.user, "approve" if choice == "a" else "reject")
        for line in r["state"]["trace"][-3:]:
            print(f"  · {line}")
    print("\n" + "=" * 70 + "\n" + r["state"]["final_answer"])


if __name__ == "__main__":
    main()
