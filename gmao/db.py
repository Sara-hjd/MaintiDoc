"""Base SQLite de la GMAO simulée : équipements, historique d'interventions, tickets.

Initialisée à partir de data/corpus/equipment.json et d'un historique fictif cohérent
avec le corpus (codes d'alarme, procédures PR-xxx).
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from config import settings

DB_PATH = Path(settings.root_dir / "data" / "gmao.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS equipment (
    equipment_id TEXT PRIMARY KEY, family TEXT, model TEXT, site TEXT, serial TEXT, firmware TEXT,
    hours INTEGER);
CREATE TABLE IF NOT EXISTS interventions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, equipment_id TEXT, date TEXT, type TEXT, code TEXT,
    summary TEXT, technician TEXT, procedure TEXT);
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY, equipment_id TEXT, title TEXT, description TEXT, priority TEXT,
    status TEXT, created_by TEXT, approved_by TEXT, content_sha256 TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS used_approvals (nonce TEXT PRIMARY KEY, ticket_id TEXT, used_at TEXT);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, user_id TEXT, tool TEXT, equipment_id TEXT,
    outcome TEXT);
"""

HOURS = {"CMP-101": 7980, "CMP-102": 3420, "PMP-201": 15870, "PMP-202": 9120, "PMP-203": 2950}

HISTORY = [
    ("CMP-101", "2025-06-12", "préventive", None, "Visite 4 000 h : vidange 18 L AERILUB S-46, remplacement séparateur et filtre à huile", "tech.amine", "PR-CMP-03"),
    ("CMP-101", "2025-10-03", "corrective", "A01", "Alarme A01 (huile 101 °C) : refroidisseur encrassé, nettoyage effectué", "tech.amine", "PR-CMP-06"),
    ("CMP-101", "2025-11-18", "corrective", "E02", "Arrêt E02 (huile 111 °C) : refroidisseur de nouveau encrassé, nettoyage et réarmement", "tech.amine", "PR-CMP-05"),
    ("CMP-101", "2025-12-02", "corrective", "E02", "Arrêt E02 récidivant : ventilateur contrôlé OK, vanne thermostatique suspectée, réarmement", "elec.sara", "PR-CMP-05"),
    ("CMP-102", "2025-08-21", "préventive", None, "Visite 2 000 h : filtre à air et filtre à huile remplacés", "tech.amine", "PR-CMP-02"),
    ("CMP-102", "2025-11-30", "corrective", "A03", "Avertissement A03 : perte de charge séparateur 1,1 bar", "tech.amine", None),
    ("PMP-201", "2025-05-14", "préventive", None, "Regraissage roulements (15 g par roulement)", "tech.amine", "PR-PMP-03"),
    ("PMP-201", "2025-09-09", "corrective", "W02", "Vibrations 4,8 mm/s : désalignement corrigé (0,04 mm)", "tech.amine", "PR-PMP-05"),
    ("PMP-201", "2025-12-05", "corrective", "W03", "Palier côté accouplement à 84 °C : excès de graisse retiré", "tech.amine", None),
    ("PMP-202", "2025-10-22", "corrective", "P01", "Marche à sec : niveau bâche bas, réamorçage effectué", "op.yassine", "PR-PMP-02"),
    ("PMP-203", "2025-11-15", "préventive", None, "Mise en service, contrôle d'alignement initial", "tech.amine", "PR-PMP-05"),
]

OPEN_TICKETS = [
    ("TCK-SEED-0001", "CMP-102", "Remplacer l'élément séparateur (A03)",
     "Avertissement A03 persistant, perte de charge 1,1 bar. Planifier PR-CMP-04.", "normale", "ouvert",
     "tech.amine", "resp.nadia"),
]


@contextmanager
def connect(path: Path | None = None):
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(path: Path | None = None, reset: bool = False) -> None:
    path = Path(path or DB_PATH)
    if reset and path.exists():
        path.unlink()
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM equipment").fetchone()[0]:
            return
        eqs = json.loads((settings.root_dir / "data" / "corpus" / "equipment.json").read_text(encoding="utf-8"))
        for e in eqs:
            conn.execute("INSERT INTO equipment VALUES (?,?,?,?,?,?,?)",
                         (e["equipment_id"], e["family"], e["model"], e["site"], e["serial"], e["firmware"],
                          HOURS.get(e["equipment_id"], 0)))
        conn.executemany("INSERT INTO interventions (equipment_id, date, type, code, summary, technician, procedure) "
                         "VALUES (?,?,?,?,?,?,?)", HISTORY)
        now = datetime.now().isoformat(timespec="seconds")
        conn.executemany("INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?,?,?)",
                         [(*t, "seed", now) for t in OPEN_TICKETS])


def audit(conn, user_id: str, tool: str, equipment_id: str, outcome: str) -> None:
    conn.execute("INSERT INTO audit (at, user_id, tool, equipment_id, outcome) VALUES (?,?,?,?,?)",
                 (datetime.now().isoformat(timespec="seconds"), user_id, tool, equipment_id, outcome))
