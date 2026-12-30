"""Interface Streamlit de MaintiDoc.

Lancer depuis la racine du projet :
    streamlit run ui/app.py
"""
from __future__ import annotations

import json
import sys
import time
import uuid
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from config import settings  # noqa: E402
from gmao.users import USERS  # noqa: E402
from retrieval.access import ROLE_LEVELS  # noqa: E402

st.set_page_config(page_title="MaintiDoc", page_icon="🛠️", layout="wide")

PHOTOS_DIR = settings.root_dir / "data" / "photos"
UPLOADS_DIR = settings.root_dir / "data" / "uploads"

# ----------------------------------------------------------------- modes et exemples
MODES = OrderedDict({
    "v3": {"label": "🎫 Assistant complet (V3)",
           "desc": "Documentation, historique de l'équipement via le serveur MCP et brouillon de ticket. "
                   "Le ticket n'est créé qu'après votre validation.",
           "photo": True,
           "examples": [
               ("Exemple de l'énoncé : E02 sur CMP-101",
                "Voici une photo du panneau de commande du compresseur CMP-101. Que signifie ce voyant ? "
                "Consulte les dernières interventions et prépare un ticket si nécessaire.", "cmp_fault_E02.jpg"),
               ("Palier chaud sur PMP-201",
                "Le palier côté accouplement de la pompe PMP-201 chauffe à 85 °C (alarme W03). Consulte "
                "l'historique et prépare un ticket si nécessaire.", None),
               ("A03 sur CMP-102 (ticket déjà ouvert)",
                "Alarme A03 sur le compresseur CMP-102 : faut-il ouvrir un ticket ?", None),
           ]},
    "v2": {"label": "📷 Questions et photos (V2)",
           "desc": "Réponse sourcée à partir de la documentation, avec photo facultative du panneau. "
                   "Recherche hybride, reranker adapté, citations et niveau de confiance.",
           "photo": True,
           "examples": [
               ("Que signifie le code E02 ?", "Que signifie le code E02 sur le compresseur et que dois-je faire ?", None),
               ("Photo : défaut P01 sur la pompe",
                "Voici une photo du panneau. Que signifie ce que l'on voit et que dois-je faire ?", "pmp_trip_P01.jpg"),
               ("Photo ambiguë", "Que signifie ce voyant orange ?", "ambigu_voyant_orange.jpg"),
               ("Couple de serrage", "Quel couple de serrage pour le couvercle du réservoir séparateur ?", None),
               ("Schéma électrique (selon le rôle)", "Que montre le schéma électrique du compresseur ?", None),
           ]},
    "agent": {"label": "🧠 Agent LangChain (Partie I)",
              "desc": "Agent à outils : il choisit lui-même la recherche dans les textes, les tableaux ou les figures.",
              "photo": False,
              "examples": [
                  ("Multi-head attention",
                   "Explique le multi-head attention et indique combien de têtes utilise le modèle de base.", None),
                  ("Que montre la figure 1 ?", "Que montre la figure 1 de l'article Attention is all you need ?", None),
                  ("Vidange du compresseur", "Quelles sont les étapes de la vidange d'huile du compresseur ?", None),
              ]},
    "rag": {"label": "📚 RAG simple (Partie I)",
            "desc": "Une recherche puis une génération : le pipeline de référence de la Partie I.",
            "photo": False,
            "examples": [
                ("Score BLEU EN-FR", "Quel score BLEU obtient le Transformer (big) en anglais-français ?", None),
                ("Consignation de la pompe", "Quelles sont les étapes de consignation de la pompe ?", None),
            ]},
})

V3_STEPS = {"analyser": "Analyse de la demande", "documentation": "Recherche documentaire (pipeline V2)",
            "historique": "Historique et tickets ouverts (serveur MCP)", "decider": "Décision : ticket nécessaire ?",
            "approbation": "En attente de votre validation", "creer_ticket": "Création du ticket (serveur MCP)",
            "repondre": "Réponse finale", "__interrupt__": "Workflow suspendu"}
LEVEL_LABEL = {"operateur": "opérateur", "technicien": "technicien", "electricien": "électricien",
               "responsable": "responsable"}
FAMILY_LABEL = {"compresseur": "🌀 Compresseur AERIS CV-37", "pompe": "💧 Pompe HYDRA PC-80",
                "general": "📋 Documents généraux", "demo": "📄 Article de démonstration (Partie I)", None: "📄 Autres"}
CONF_BADGE = {"élevée": "🟢 Confiance élevée", "moyenne": "🟠 Confiance moyenne", "faible": "🔴 Confiance faible"}

# ----------------------------------------------------------------- état
for key, default in {"history": [], "pending": None, "queued": None, "thread_id": str(uuid.uuid4()),
                     "photo_round": 0}.items():
    if key not in st.session_state:
        st.session_state[key] = default


@st.cache_resource(show_spinner="Chargement des modèles d'embeddings…")
def _warmup() -> bool:
    from ingestion.embeddings import get_text_embed_model
    get_text_embed_model()
    return True


@st.cache_data(ttl=30, show_spinner=False)
def services_status() -> dict:
    """État des services nécessaires (vérifié toutes les 30 s au plus)."""
    import httpx

    from ingestion.vector_stores import list_documents
    from retrieval.reranker import latest_adapted

    status = {}
    docs = list_documents()
    status["pgvector"] = (bool(docs), f"{len(docs)} documents indexés" if docs
                          else "base vide ou arrêtée : `docker compose up -d pgvector`")
    try:
        tags = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=3).json()
        names = {m["name"] for m in tags.get("models", [])}
        ok = settings.llm_model in names
        status["ollama"] = (ok, settings.llm_model if ok else f"modèle absent : `ollama pull {settings.llm_model}`")
    except Exception:
        status["ollama"] = (False, "injoignable : lancer l'application Ollama")
    adapted = latest_adapted()
    status["reranker"] = (adapted is not None, adapted.name if adapted else "non entraîné (reranker initial utilisé)")
    return status


def _documents() -> list[dict]:
    from ingestion.vector_stores import list_documents
    return list_documents()


def _test_photos() -> list[dict]:
    try:
        return json.loads((PHOTOS_DIR / "labels.json").read_text(encoding="utf-8"))
    except Exception:
        return []


def friendly_error(exc: Exception) -> str:
    msg = str(exc)
    low = msg.lower()
    if "11434" in msg or "ollama" in low or ("connection refused" in low and "5433" not in msg):
        return "Le modèle de langage (Ollama) ne répond pas. Vérifiez que l'application Ollama est lancée."
    if "5433" in msg or "psycopg" in low or "postgres" in low:
        return "La base documentaire (PGVector) est inaccessible. Lancez `docker compose up -d pgvector`."
    if "MAINTIDOC_SECRET" in msg:
        return "Configuration incomplète : définissez MAINTIDOC_SECRET dans le fichier .env."
    if "structurée" in low:
        return "Le modèle n'a pas produit de réponse exploitable. Reformulez la question ou réessayez."
    return f"Une erreur est survenue : {msg[:300]}"


# ----------------------------------------------------------------- barre latérale
with st.sidebar:
    st.title("🛠️ MaintiDoc")
    st.caption("Assistant documentaire pour techniciens de maintenance")

    user_id = st.selectbox("👤 Utilisateur connecté", list(USERS), index=1,
                           format_func=lambda u: USERS[u]["name"])
    role = USERS[user_id]["role"]
    can_approve = role in ("technicien", "electricien", "responsable")
    st.caption(f"Accès aux documents : {', '.join(LEVEL_LABEL[x] for x in ROLE_LEVELS[role])}  \n"
               f"Approbation de tickets : {'✅ autorisée' if can_approve else '⛔ non autorisée'}")

    mode = st.radio("Mode", list(MODES), format_func=lambda m: MODES[m]["label"])

    rerank_choice = "adapted"
    if mode == "v2":
        rerank_choice = st.selectbox("Reranker", ["adapted", "base", "none"],
                                     format_func={"adapted": "Adapté (fine-tuné MaintiDoc)",
                                                  "base": "Initial (mMiniLM mMARCO)", "none": "Aucun"}.get,
                                     help="Pour comparer en direct l'effet du reranking (étape 2).")
    show_details = st.toggle("Afficher le détail technique", value=False,
                             help="Étapes de l'agent, requêtes, trace du workflow, durées.")

    if st.button("🗑️ Nouvelle conversation", use_container_width=True):
        st.session_state.update(history=[], pending=None, queued=None, thread_id=str(uuid.uuid4()))
        st.rerun()

    status = services_status()
    all_ok = all(ok for ok, _ in status.values())
    with st.expander(("🟢" if all_ok else "🔴") + " État des services", expanded=not all_ok):
        for name, label in [("pgvector", "Base PGVector"), ("ollama", "LLM (Ollama)"), ("reranker", "Reranker adapté")]:
            ok, detail = status[name]
            st.markdown(f"{'✅' if ok else '⚠️'} **{label}** : {detail}")
        if st.button("Revérifier", key="recheck"):
            services_status.clear()
            st.rerun()

    with st.expander("📁 Administration documentaire"):
        uploaded = st.file_uploader("Ajouter des PDF", type=["pdf"], accept_multiple_files=True)
        use_vlm = st.checkbox("Décrire les figures avec le VLM", value=True,
                              help="Plus lent, mais rend les figures interrogeables par leur contenu.")
        if uploaded and st.button("Indexer", type="primary", use_container_width=True):
            from ingestion.indexer import ingest_pdf
            settings.ensure_dirs()
            for f in uploaded:
                dest = settings.pdf_dir / Path(f.name).name
                dest.write_bytes(f.getbuffer())
                bar = st.progress(0.0, text=f.name)
                try:
                    rep = ingest_pdf(dest, describe_images=use_vlm,
                                     progress=lambda msg, frac: bar.progress(min(frac, 1.0), text=msg))
                    st.success(f"{rep.source} : {rep.pages} pages, {rep.text_chunks} passages, "
                               f"{rep.tables} tableaux, {rep.images} figures")
                except Exception as exc:
                    st.error(friendly_error(exc))
            services_status.clear()
        docs = _documents()
        groups: dict = OrderedDict()
        for d in docs:
            groups.setdefault(d.get("family"), []).append(d)
        for fam, items in groups.items():
            st.markdown(f"**{FAMILY_LABEL.get(fam, fam)}** ({len(items)})")
            st.caption("  \n".join(f"{d['source']} · {d['n_text']} passages · {d['n_table']} tab. · "
                                   f"{d['n_image']} fig."
                                   + (" · 🔒 électricien" if d.get("access_level") == "electricien" else "")
                                   for d in items))

    st.caption(f"LLM : `{settings.llm_model}` · Embeddings : `{Path(settings.text_embed_model).name}` · "
               f"CLIP : `{settings.clip_model}`")


# ----------------------------------------------------------------- rendu des messages
def _render_sources(sources: list[dict]) -> None:
    if not sources:
        return
    by_doc: dict = OrderedDict()
    for i, s in enumerate(sources, 1):
        by_doc.setdefault(s["metadata"].get("source", "?"), []).append((i, s))
    with st.expander(f"📚 Sources : {len(sources)} passage(s), {len(by_doc)} document(s)"):
        for doc, items in by_doc.items():
            st.markdown(f"**📄 {doc}**")
            for i, s in items:
                m = s["metadata"]
                kind = {"table": "tableau", "image": "figure"}.get(m.get("type"), "texte")
                score = m.get("rerank_score", s.get("score") or 0)
                extra = " · correspondance exacte du code" if m.get("exact_match") else (
                    f" · pertinence {score:.2f}" if score else "")
                st.caption(f"[S{i}] page {m.get('page', '?')} · {kind}{extra}")
                img = m.get("image_path")
                if img and Path(img).exists():
                    st.image(img, caption=m.get("caption") or None, width=360)
                if m.get("type") == "table":
                    st.markdown(s["text"][:1500])
                else:
                    text = " ".join(s["text"].split())
                    st.markdown("> " + text[:600] + ("…" if len(text) > 600 else ""))


def _render_v2(v2: dict) -> None:
    a = v2["answer"]
    if a["needs_clarification"]:
        st.warning(f"❓ **Clarification nécessaire** : {a['clarification_question']}")
    badges = [CONF_BADGE.get(a["confidence"], a["confidence"])]
    if v2.get("family"):
        badges.append(f"famille : {v2['family']}")
    if v2.get("analysis_summary"):
        badges.append("photo analysée")
    st.caption(" · ".join(badges))
    if a["safety_notes"]:
        st.info("🦺 **Sécurité** : " + " · ".join(a["safety_notes"]))
    if a["uncertainties"]:
        with st.expander(f"⚠️ Points incertains ({len(a['uncertainties'])})"):
            for u in a["uncertainties"]:
                st.markdown(f"- {u}")
    if a["citations"]:
        with st.expander(f"🔖 Citations ({len(a['citations'])})"):
            for c in a["citations"]:
                st.markdown(f"- **[{c['source_id']}]** « {c['quote']} »")
    if show_details:
        with st.expander("🔎 Détail technique (V2)"):
            if v2.get("analysis_summary"):
                st.markdown(f"**Analyse de la photo** : {v2['analysis_summary']}")
            if v2.get("family_evidence"):
                st.markdown(f"**Famille** : {v2['family']} ({v2['family_evidence']})")
            st.markdown("**Requêtes** : " + " · ".join(f"`{q}`" for q in v2["queries"]))
            st.markdown(f"**Reranker** : `{v2['reranker']}` · **rôle** : `{v2['role']}`")
            st.markdown("**Durées** : " + " · ".join(f"{k} {v} s" for k, v in v2["timings"].items()
                                                     if isinstance(v, (int, float))))


def _render_message(msg: dict) -> None:
    with st.chat_message(msg["role"], avatar="🧑‍🔧" if msg["role"] == "user" else "🛠️"):
        if msg.get("photo") and Path(msg["photo"]).exists():
            st.image(msg["photo"], width=300)
        if msg.get("error"):
            st.error(msg["content"])
            return
        st.markdown(msg["content"])
        if msg.get("duration"):
            st.caption(f"⏱️ {msg['duration']:.0f} s · {msg.get('mode_label', '')}")
        if msg.get("v2"):
            _render_v2(msg["v2"])
        if msg.get("v3") and show_details:
            with st.expander(f"🔀 Trace du workflow LangGraph ({len(msg['v3']['trace'])} étapes)"):
                for t in msg["v3"]["trace"]:
                    st.markdown(f"- {t}")
                st.caption(f"thread_id : `{msg['v3']['thread_id']}`")
        if msg["role"] == "assistant":
            imgs = [s["metadata"]["image_path"] for s in msg.get("sources", [])
                    if s["metadata"].get("type") == "image" and Path(s["metadata"].get("image_path", "")).exists()]
            if imgs:
                st.image(imgs[:3], width=240)
            if show_details and msg.get("steps"):
                with st.expander(f"🧠 Outils appelés par l'agent ({len(msg['steps'])})"):
                    for i, s in enumerate(msg["steps"], 1):
                        st.markdown(f"**{i}. `{s['tool']}`** — `{s['args']}`")
                        st.caption(s["output"][:500] + ("…" if len(s["output"]) > 500 else ""))
            _render_sources(msg.get("sources", []))


def _v3_message(r: dict) -> dict:
    s = r["state"]
    doc = s.get("doc", {})
    sources = [{"text": x["text"], "score": 0.0, "metadata": {"source": x["source"], "page": x["page"]}}
               for x in doc.get("sources", [])]
    msg = {"role": "assistant", "sources": sources, "steps": [],
           "v3": {"trace": s.get("trace", []), "thread_id": r["thread_id"]}}
    if r["pending_approval"]:
        msg["content"] = (doc.get("answer", "") +
                          "\n\n⏸️ **Un brouillon de ticket attend votre validation** (ci-dessous).")
        st.session_state.pending = {"thread_id": r["thread_id"], "draft": r["pending_approval"]["draft"],
                                    "msg_index": len(st.session_state.history)}
    else:
        msg["content"] = s.get("final_answer", doc.get("answer", ""))
    return msg


def _render_approval_panel() -> None:
    """Validation humaine : l'approbateur est l'utilisateur connecté, jamais une identité choisie librement."""
    p = st.session_state.pending
    if not p:
        return
    d = p["draft"]
    with st.container(border=True):
        st.subheader(f"🎫 Brouillon de ticket — {d['equipment_id']}")
        st.caption(f"Pourquoi ce ticket : {d['reason']}")
        title = st.text_input("Titre", d["title"])
        desc = st.text_area("Description", d["description"], height=160)
        prios = ["basse", "normale", "haute", "urgente"]
        prio = st.select_slider("Priorité", prios, value=d["priority"])
        if can_approve:
            st.caption(f"Vous approuvez en tant que **{USERS[user_id]['name']}**. Le contenu exact affiché sera "
                       "signé : toute modification ultérieure invaliderait l'approbation.")
        else:
            st.warning(f"Votre rôle ({role}) ne permet pas d'approuver un ticket : le serveur refusera la "
                       "création. Connectez-vous avec un technicien, un électricien ou un responsable.")
        c1, c2 = st.columns(2)
        action = None
        if c1.button("✅ Approuver et créer le ticket", type="primary", use_container_width=True):
            edited = (title, desc, prio) != (d["title"], d["description"], d["priority"])
            action = ("edit", {"title": title, "description": desc, "priority": prio}) if edited else ("approve", {})
        if c2.button("❌ Refuser", use_container_width=True):
            action = ("reject", {})
        if action:
            from workflow.graph import resume
            with st.status("Traitement de votre décision…", expanded=True) as box:
                try:
                    r = resume(p["thread_id"], user_id=user_id, action=action[0],
                               on_step=lambda n: box.write(f"✓ {V3_STEPS.get(n, n)}"), **action[1])
                    box.update(label="Décision enregistrée", state="complete")
                except Exception as exc:
                    box.update(label="Échec", state="error")
                    st.error(friendly_error(exc))
                    return
            m = st.session_state.history[p["msg_index"]]
            m["content"] = r["state"].get("final_answer", m["content"])
            m["v3"]["trace"] = r["state"].get("trace", [])
            st.session_state.pending = None
            st.rerun()


# ----------------------------------------------------------------- traitement d'une question
def process(question: str, photo_path: str | None) -> dict:
    t0 = time.time()
    with st.status("Préparation…", expanded=True) as box:
        def say(text: str) -> None:
            box.update(label=text + "…")
            box.write(f"✓ {text}")
        try:
            _warmup()
            if mode == "v3":
                from workflow.graph import start
                r = start(question, user_id=user_id, photo_path=photo_path,
                          on_step=lambda n: say(V3_STEPS.get(n, n)))
                msg = _v3_message(r)
            elif mode == "v2":
                from llm.multimodal_rag import answer_v2
                from llm.photo_analyzer import summary
                r = answer_v2(question, photo_path=photo_path, role=role, rerank_model=rerank_choice, progress=say)
                msg = {"role": "assistant", "content": r.answer.answer, "steps": [],
                       "sources": [{"text": h.text, "score": h.score, "metadata": h.metadata} for h in r.sources],
                       "v2": {"answer": r.answer.model_dump(), "family": r.family,
                              "family_evidence": r.family_evidence, "queries": r.queries, "timings": r.timings,
                              "reranker": rerank_choice, "role": role,
                              "analysis_summary": summary(r.analysis) if r.analysis else ""}}
            elif mode == "agent":
                from agent.agent import ask
                say("L'agent choisit ses outils de recherche")
                res = ask(question, thread_id=st.session_state.thread_id, role=role)
                msg = {"role": "assistant", "content": res.answer, "sources": res.sources,
                       "steps": [{"tool": s.tool, "args": s.args, "output": s.output} for s in res.steps]}
            else:
                from llm.rag import answer
                say("Recherche puis génération")
                res = answer(question, role=role)
                msg = {"role": "assistant", "content": res.answer, "steps": [],
                       "sources": [{"text": h.text, "score": h.score, "metadata": h.metadata} for h in res.sources]}
            box.update(label=f"Réponse prête en {time.time() - t0:.0f} s", state="complete", expanded=False)
        except Exception as exc:
            box.update(label="Échec", state="error", expanded=False)
            return {"role": "assistant", "content": friendly_error(exc), "error": True}
    msg.update(duration=time.time() - t0, mode_label=MODES[mode]["label"])
    return msg


# ----------------------------------------------------------------- page principale
st.header(MODES[mode]["label"])
st.caption(MODES[mode]["desc"])

if not st.session_state.history:
    st.markdown("**Essayez un exemple :**")
    examples = MODES[mode]["examples"]
    cols = st.columns(min(3, len(examples)))
    for i, (label, q, photo) in enumerate(examples):
        if cols[i % len(cols)].button(("📷 " if photo else "💬 ") + label, key=f"ex_{mode}_{i}",
                                      use_container_width=True, help=q):
            st.session_state.queued = (q, str(PHOTOS_DIR / photo) if photo else None)
            st.rerun()

photo_path_choice = None
if MODES[mode]["photo"]:
    rnd = st.session_state.photo_round  # change après chaque envoi : la photo n'est jointe qu'une fois
    with st.expander("📷 Joindre une photo du panneau (facultatif)",
                     expanded=bool(st.session_state.get(f"photo_upload_{rnd}") or st.session_state.get(f"photo_test_{rnd}"))):
        c1, c2 = st.columns([3, 2])
        upload = c1.file_uploader("Photo prise sur le terrain", type=["jpg", "jpeg", "png"], key=f"photo_upload_{rnd}")
        tests = {p["file"]: p for p in _test_photos()}
        test_choice = c2.selectbox("…ou une photo de test", [""] + list(tests), key=f"photo_test_{rnd}",
                                   format_func=lambda f: "—" if not f else f)
        if upload is not None:
            import hashlib
            data = upload.getvalue()
            UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
            target = UPLOADS_DIR / f"{hashlib.sha1(data).hexdigest()[:16]}{Path(upload.name).suffix.lower()}"
            if not target.exists():  # un seul fichier par photo, même si la page se rafraîchit
                target.write_bytes(data)
            photo_path_choice = str(target)
        elif test_choice:
            photo_path_choice = str(PHOTOS_DIR / test_choice)
        if photo_path_choice:
            c2.image(photo_path_choice, width=220, caption="Sera jointe à la prochaine question")

for m in st.session_state.history:
    _render_message(m)
_render_approval_panel()

typed = st.chat_input("Votre question… (ex. Que signifie le code E02 sur CMP-101 ?)",
                      disabled=bool(st.session_state.pending))
if st.session_state.pending:
    st.caption("Validez ou refusez le brouillon de ticket avant de poser une nouvelle question.")

job = None
if st.session_state.queued:
    job, st.session_state.queued = st.session_state.queued, None
elif typed:
    job = (typed, photo_path_choice)
    if photo_path_choice:
        st.session_state.photo_round += 1

if job:
    question, photo_path = job
    st.session_state.history.append({"role": "user", "content": question, "photo": photo_path})
    _render_message(st.session_state.history[-1])
    with st.chat_message("assistant", avatar="🛠️"):
        reply = process(question, photo_path)
    st.session_state.history.append(reply)
    st.rerun()
