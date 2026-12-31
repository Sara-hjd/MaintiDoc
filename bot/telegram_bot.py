"""Bot Telegram de MaintiDoc (L4.1), relié au backend FastAPI.

Le bot ne détient aucun droit : il relaie les demandes à l'API avec sa clé de service et
l'identifiant Telegram de l'expéditeur ; l'API résout le compte applicatif lié et vérifie
les permissions côté serveur.

Commandes :
  /start                   initialiser la session (affiche votre identifiant Telegram à faire lier)
  /ask <question>          question documentaire
  /analyze                 analyse d'une photo : envoyez une photo (légende = question)
  /history <équipement>    dernières interventions (ex. /history CMP-101)
  /tickets <équipement>    tickets ouverts
  /create_ticket <équipement> <problème>   préparer un ticket (soumis à validation)
  /approve                 approuver le brouillon en attente (contenu exact affiché)
  /cancel                  annuler l'action en attente

Lancement : python -m bot.telegram_bot   (TELEGRAM_BOT_TOKEN, MAINTIDOC_API_KEY, MAINTIDOC_API_URL dans .env)
"""
from __future__ import annotations

import logging
import os
import re

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler,
                          filters)

import config  # noqa: F401  (charge .env)

log = logging.getLogger("maintidoc.bot")
API_URL = os.getenv("MAINTIDOC_API_URL", "http://localhost:8010")
TIMEOUT = httpx.Timeout(900.0, connect=10.0)   # une réponse avec photo peut prendre plusieurs minutes
EQUIP_RE = re.compile(r"^(CMP|PMP)-\d{3}$", re.IGNORECASE)
MAX_MSG = 3900

HELP = ("🛠️ MaintiDoc — assistant documentaire de maintenance\n\n"
        "/ask <question> — question sur la documentation\n"
        "📷 envoyez une photo (légende = question) — analyse du panneau\n"
        "/history CMP-101 — dernières interventions\n"
        "/tickets CMP-101 — tickets ouverts\n"
        "/create_ticket CMP-101 <problème> — préparer un ticket (validation requise)\n"
        "/approve — approuver le brouillon en attente\n"
        "/cancel — annuler l'action en attente\n\n"
        "⚠️ MaintiDoc ne pilote aucun équipement et ne remplace pas un technicien habilité.")


# ------------------------------------------------------------------ appels API
def _headers(update: Update) -> dict:
    return {"X-API-Key": os.getenv("MAINTIDOC_API_KEY", ""),
            "X-External-User": f"telegram:{update.effective_user.id}"}


async def api(update: Update, method: str, path: str, **kw) -> dict:
    async with httpx.AsyncClient(base_url=API_URL, timeout=TIMEOUT) as client:
        r = await client.request(method, path, headers=_headers(update), **kw)
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
        except Exception:
            detail = r.text
        raise RuntimeError(f"{detail}")
    return r.json()


async def reply(update: Update, text: str, **kw) -> None:
    for i in range(0, len(text), MAX_MSG):          # limite Telegram : 4 096 caractères
        await update.effective_message.reply_text(text[i:i + MAX_MSG], **kw)


def fmt_answer(a: dict) -> str:
    out = [a["answer"]]
    if a.get("photo_summary"):
        out.insert(0, f"📷 {a['photo_summary']}")
    if a.get("needs_clarification") and a.get("clarification_question"):
        out.append(f"❓ {a['clarification_question']}")
    if a.get("safety_notes"):
        out.append("🦺 " + " · ".join(a["safety_notes"]))
    srcs = [f"S{i} {s['source']} p.{s['page']}" for i, s in enumerate(a.get("sources", []), 1)]
    if srcs:
        out.append("📚 Sources : " + " ; ".join(srcs))
    out.append(f"Confiance : {a.get('confidence', '?')}")
    return "\n\n".join(out)


def draft_keyboard(thread_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("✅ Approuver", callback_data=f"approve:{thread_id}"),
                                  InlineKeyboardButton("❌ Annuler", callback_data=f"cancel:{thread_id}")]])


async def send_workflow(update: Update, view: dict) -> None:
    await reply(update, view.get("answer") or "")
    d = view.get("draft")
    if d:
        await reply(update, f"🎫 BROUILLON DE TICKET — validation requise\n\nÉquipement : {d['equipment_id']}\n"
                            f"Titre : {d['title']}\nPriorité : {d['priority']}\n\n{d['description']}\n\n"
                            f"Motif : {d['reason']}\n\nCe contenu exact sera transmis si vous l'approuvez.",
                    reply_markup=draft_keyboard(view["thread_id"]))


async def guarded(update: Update, coro) -> None:
    try:
        await coro
    except RuntimeError as exc:
        await reply(update, f"⛔ {exc}")
    except httpx.HTTPError:
        await reply(update, "⚠️ Le service MaintiDoc est indisponible pour le moment.")


# ------------------------------------------------------------------ commandes
async def start_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    try:
        me = await api(update, "GET", "/v1/me")
        status = f"✅ Compte lié : {me['name']} (rôle {me['role']})."
    except RuntimeError:
        # trace pour l'administrateur (identifiant numérique uniquement, aucun contenu de message)
        log.info("Compte non lié : telegram:%s — à lier avec : python -m api.store link telegram %s <utilisateur>",
                 uid, uid)
        status = (f"🔒 Compte non lié. Communiquez cet identifiant à l'administrateur : {uid}\n"
                  f"(commande admin : python -m api.store link telegram {uid} <utilisateur>)")
    except httpx.HTTPError:
        status = "⚠️ Service indisponible."
    await reply(update, f"{HELP}\n\n{status}")


async def ask_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = " ".join(ctx.args)
    if not q:
        return await reply(update, "Usage : /ask <question>")

    async def run():
        await update.effective_chat.send_action(ChatAction.TYPING)
        await reply(update, "⏳ Recherche dans la documentation…")
        await reply(update, fmt_answer(await api(update, "POST", "/v1/ask", data={"question": q})))
    await guarded(update, run())


async def analyze_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await reply(update, "📷 Envoyez une photo du panneau. La légende sert de question ; ajoutez l'identifiant "
                        "de l'équipement (ex. CMP-101) et « ticket » pour consulter l'historique et préparer un ticket.")


async def photo_msg(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    caption = (update.effective_message.caption or "").strip()
    question = caption or "Que signifie ce que montre la photo et que dois-je faire ?"

    async def run():
        await update.effective_chat.send_action(ChatAction.TYPING)
        f = await update.effective_message.photo[-1].get_file()
        data = bytes(await f.download_as_bytearray())
        files = {"photo": ("photo.jpg", data, "image/jpeg")}
        await reply(update, "⏳ Analyse de la photo et recherche documentaire…")
        if re.search(r"\b(CMP|PMP)-\d{3}\b", caption, re.I) and re.search(r"ticket|intervention", caption, re.I):
            await send_workflow(update, await api(update, "POST", "/v1/workflows", data={"question": question},
                                                  files=files))
        else:
            await reply(update, fmt_answer(await api(update, "POST", "/v1/ask", data={"question": question},
                                                     files=files)))
    await guarded(update, run())


async def history_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if len(ctx.args) != 1 or not EQUIP_RE.match(ctx.args[0]):
        return await reply(update, "Usage : /history CMP-101")

    async def run():
        h = await api(update, "GET", f"/v1/equipment/{ctx.args[0].upper()}/history")
        e = h["equipment"]
        lines = [f"- {i['date']} [{i['type']}] {i['summary']}" for i in h["interventions"]] or ["aucune intervention"]
        await reply(update, f"📋 {e['equipment_id']} — {e['model']} ({e['site']}, {e['hours']} h)\n" + "\n".join(lines))
    await guarded(update, run())


async def tickets_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if len(ctx.args) != 1 or not EQUIP_RE.match(ctx.args[0]):
        return await reply(update, "Usage : /tickets CMP-101")

    async def run():
        t = await api(update, "GET", f"/v1/equipment/{ctx.args[0].upper()}/tickets")
        lines = [f"- {x['ticket_id']} [{x['priority']}, {x['status']}] {x['title']}" for x in t["open_tickets"]]
        await reply(update, f"🎫 Tickets ouverts {t['equipment_id']} :\n" + ("\n".join(lines) or "aucun"))
    await guarded(update, run())


async def create_ticket_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if len(ctx.args) < 2 or not EQUIP_RE.match(ctx.args[0]):
        return await reply(update, "Usage : /create_ticket CMP-101 <description du problème>")
    question = f"{' '.join(ctx.args[1:])} sur {ctx.args[0].upper()} : consulte l'historique et prépare un ticket."

    async def run():
        await update.effective_chat.send_action(ChatAction.TYPING)
        await reply(update, "⏳ Documentation, historique (MCP) et préparation du brouillon…")
        await send_workflow(update, await api(update, "POST", "/v1/workflows", data={"question": question}))
    await guarded(update, run())


async def _decide(update: Update, thread_id: str, action: str) -> None:
    view = await api(update, "POST", f"/v1/workflows/{thread_id}/{action}")
    await reply(update, view.get("answer") or "Action enregistrée.")


async def approve_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await guarded(update, _decide(update, ctx.args[0] if ctx.args else "latest", "approve"))


async def cancel_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    await guarded(update, _decide(update, ctx.args[0] if ctx.args else "latest", "cancel"))


async def button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer()
    action, thread_id = q.data.split(":", 1)
    await q.edit_message_reply_markup(None)   # empêche un double clic
    await guarded(update, _decide(update, thread_id, action))


def build_app(token: str) -> Application:
    app = Application.builder().token(token).concurrent_updates(True).build()
    for name, fn in [("start", start_cmd), ("help", start_cmd), ("ask", ask_cmd), ("analyze", analyze_cmd),
                     ("history", history_cmd), ("tickets", tickets_cmd), ("create_ticket", create_ticket_cmd),
                     ("approve", approve_cmd), ("cancel", cancel_cmd)]:
        app.add_handler(CommandHandler(name, fn))
    app.add_handler(MessageHandler(filters.PHOTO, photo_msg))
    app.add_handler(CallbackQueryHandler(button, pattern=r"^(approve|cancel):"))
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)   # n'écrit pas l'URL contenant le jeton du bot
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN absent : créez un bot avec @BotFather et ajoutez le jeton dans .env")
    build_app(token).run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
