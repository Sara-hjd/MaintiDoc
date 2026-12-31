"""Enregistre le jeton du bot Telegram dans .env, après vérification auprès de Telegram.

Le jeton est saisi sans être affiché et n'est écrit que dans .env (jamais versionné).

Usage : python -m scripts.configure_bot
"""
from __future__ import annotations

import getpass
import re
import sys

import httpx

from config import ROOT_DIR

ENV = ROOT_DIR / ".env"
TOKEN_RE = re.compile(r"^\d+:[A-Za-z0-9_-]{30,}$")


def main() -> None:
    token = getpass.getpass("Collez le jeton fourni par @BotFather (la saisie reste invisible) : ").strip()
    if not TOKEN_RE.match(token):
        sys.exit("Format inattendu : un jeton ressemble à 123456789:AAH... (chiffres, deux-points, ~35 caractères).")
    try:
        r = httpx.get(f"https://api.telegram.org/bot{token}/getMe", timeout=15)
        data = r.json()
    except httpx.HTTPError:
        sys.exit("Telegram injoignable : vérifiez la connexion Internet.")
    if not data.get("ok"):
        sys.exit("Jeton refusé par Telegram : recopiez-le depuis le message de @BotFather.")

    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    lines = [l for l in lines if not l.startswith("TELEGRAM_BOT_TOKEN=")]
    lines.append(f"TELEGRAM_BOT_TOKEN={token}")
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ENV.chmod(0o600)  # lisible uniquement par vous
    bot = data["result"]
    print(f"✅ Jeton valide et enregistré dans .env pour le bot @{bot['username']} ({bot['first_name']}).")
    print(f"   Ouvrez https://t.me/{bot['username']} puis envoyez /start.")


if __name__ == "__main__":
    main()
