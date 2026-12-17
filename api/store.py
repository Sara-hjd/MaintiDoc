"""Stockage du backend (SQLite) : comptes de messagerie liés et workflows en attente.

- identities : compte externe (ex. « telegram:123456789 ») -> utilisateur applicatif autorisé.
  Un compte non lié est refusé : l'identité n'est jamais déduite du message lui-même.
- workflows  : propriétaire et statut de chaque workflow V3 (pour /approve et /cancel).

Administration :
    python -m api.store link telegram 123456789 tech.amine
    python -m api.store unlink telegram 123456789
    python -m api.store list
"""
from __future__ import annotations

import argparse
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from config import settings
from gmao.users import USERS

DB_PATH = Path(settings.root_dir / "data" / "api.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS identities (external_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, linked_at TEXT);
CREATE TABLE IF NOT EXISTS workflows (
    thread_id TEXT PRIMARY KEY, owner TEXT NOT NULL, status TEXT NOT NULL, equipment_id TEXT,
    title TEXT, created_at TEXT, updated_at TEXT);
"""


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------------ identités
def link(platform: str, external_id: str, user_id: str) -> None:
    if user_id not in USERS:
        raise KeyError(f"utilisateur inconnu : {user_id}")
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO identities VALUES (?,?,?)", (f"{platform}:{external_id}", user_id, _now()))


def unlink(platform: str, external_id: str) -> None:
    with connect() as c:
        c.execute("DELETE FROM identities WHERE external_id = ?", (f"{platform}:{external_id}",))


def resolve(external: str) -> str | None:
    with connect() as c:
        row = c.execute("SELECT user_id FROM identities WHERE external_id = ?", (external,)).fetchone()
    return row["user_id"] if row else None


# ------------------------------------------------------------------ workflows
def save_workflow(thread_id: str, owner: str, status: str, equipment_id: str | None = None,
                  title: str | None = None) -> None:
    with connect() as c:
        c.execute("INSERT INTO workflows VALUES (?,?,?,?,?,?,?) ON CONFLICT(thread_id) DO UPDATE SET "
                  "status=excluded.status, updated_at=excluded.updated_at",
                  (thread_id, owner, status, equipment_id, title, _now(), _now()))


def get_workflow(thread_id: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM workflows WHERE thread_id = ?", (thread_id,)).fetchone()
    return dict(row) if row else None


def latest_pending(owner: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT * FROM workflows WHERE owner = ? AND status = 'en_attente' "
                        "ORDER BY created_at DESC LIMIT 1", (owner,)).fetchone()
    return dict(row) if row else None


def main() -> None:
    ap = argparse.ArgumentParser(description="Administration des comptes de messagerie liés")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("link"); p.add_argument("platform"); p.add_argument("external_id"); p.add_argument("user_id")
    p = sub.add_parser("unlink"); p.add_argument("platform"); p.add_argument("external_id")
    sub.add_parser("list")
    a = ap.parse_args()
    if a.cmd == "link":
        link(a.platform, a.external_id, a.user_id)
        print(f"{a.platform}:{a.external_id} -> {a.user_id}")
    elif a.cmd == "unlink":
        unlink(a.platform, a.external_id)
        print("supprimé")
    else:
        with connect() as c:
            for r in c.execute("SELECT * FROM identities ORDER BY linked_at"):
                print(f"{r['external_id']:<28} -> {r['user_id']:<12} ({r['linked_at']})")


if __name__ == "__main__":
    main()
