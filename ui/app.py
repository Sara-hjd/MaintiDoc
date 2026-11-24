"""Interface Streamlit de MaintiDoc.

Lancer depuis la racine du projet :
    streamlit run ui/app.py
"""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from config import settings  # noqa: E402

st.set_page_config(page_title="MaintiDoc", page_icon="🛠️", layout="wide")


# ----------------------------------------------------------------- état
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())
if "history" not in st.session_state:
    st.session_state.history = []  # [{role, content, sources, steps}]


@st.cache_resource(show_spinner="Chargement des modèles d'embeddings…")
def _warmup():
    from ingestion.embeddings import get_text_embed_model
    get_text_embed_model()
    return True


def _list_docs():
    from ingestion.vector_stores import list_documents
    return list_documents()


# ----------------------------------------------------------------- sidebar
with st.sidebar:
    st.title("🛠️ MaintiDoc")
    st.caption("Assistant documentaire multimodal pour techniciens de maintenance")

    st.subheader("1. Charger un PDF")
    uploaded = st.file_uploader("PDF technique (texte, images, tableaux)", type=["pdf"],
                                accept_multiple_files=True)
    use_vlm = st.checkbox("Décrire les images avec le VLM (Qwen-VL)", value=True,
                          help="Plus lent, mais rend les figures interrogeables par leur contenu.")
    if uploaded and st.button("Indexer", type="primary", use_container_width=True):
        from ingestion.indexer import ingest_pdf
        settings.ensure_dirs()
        for f in uploaded:
            dest = settings.pdf_dir / f.name
            dest.write_bytes(f.getbuffer())
            bar = st.progress(0.0, text=f"{f.name}")
            try:
                rep = ingest_pdf(dest, describe_images=use_vlm,
                                 progress=lambda msg, frac: bar.progress(min(frac, 1.0), text=msg))
                st.success(f"**{rep.source}** : {rep.pages} pages, {rep.text_chunks} passages, "
                           f"{rep.tables} tableaux, {rep.images} figures "
                           f"({rep.described_images} décrites)")
            except Exception as exc:
                st.error(f"Échec de l'indexation de {f.name} : {exc}")

    st.subheader("2. Documents indexés")
    docs = _list_docs()
    if docs:
        for d in docs:
            st.markdown(f"- **{d['source']}**  \n  {d['n_text']} passages · "
                        f"{d['n_table']} tableaux · {d['n_image']} figures")
    else:
        st.info("Aucun document indexé (PGVector démarré ? `docker compose up -d`).")

    st.subheader("3. Mode de réponse")
    mode = st.radio("Mode", ["Agent LangChain (outils)", "RAG simple"], label_visibility="collapsed")
    show_steps = st.checkbox("Afficher le raisonnement de l'agent (outils appelés)", value=True)

    if st.button("Nouvelle conversation", use_container_width=True):
        st.session_state.thread_id = str(uuid.uuid4())
        st.session_state.history = []
        st.rerun()

    st.caption(f"LLM : `{settings.llm_model}` · Embeddings : `{settings.text_embed_model}` · "
               f"CLIP : `{settings.clip_model} ({settings.clip_pretrained})`")


# ----------------------------------------------------------------- rendu
def _render_sources(sources: list[dict]) -> None:
    if not sources:
        return
    with st.expander(f"📚 Sources ({len(sources)})"):
        for i, s in enumerate(sources, 1):
            m = s["metadata"]
            kind = {"table": "Tableau", "image": "Figure"}.get(m.get("type"), "Texte")
            st.markdown(f"**[{i}] {kind} — {m.get('source')} · page {m.get('page')}** "
                        f"(score {s['score']:.3f})")
            img = m.get("image_path")
            if img and Path(img).exists():
                st.image(img, caption=m.get("caption") or None, width=380)
            if m.get("type") == "table":
                st.markdown(s["text"])
            else:
                st.text(s["text"][:900] + ("…" if len(s["text"]) > 900 else ""))
            st.divider()


def _render_steps(steps: list[dict]) -> None:
    if not steps:
        return
    with st.expander(f"🧠 Étapes de l'agent ({len(steps)} appel(s) d'outil)"):
        for i, s in enumerate(steps, 1):
            st.markdown(f"**{i}. `{s['tool']}`** — arguments : `{s['args']}`")
            st.caption(s["output"][:600] + ("…" if len(s["output"]) > 600 else ""))


def _render_message(msg: dict) -> None:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant":
            imgs = [s["metadata"]["image_path"] for s in msg.get("sources", [])
                    if s["metadata"].get("type") == "image"
                    and Path(s["metadata"].get("image_path", "")).exists()]
            if imgs:
                st.image(imgs[:3], width=260)
            if show_steps:
                _render_steps(msg.get("steps", []))
            _render_sources(msg.get("sources", []))


# ----------------------------------------------------------------- chat
st.header("Posez une question sur vos documents techniques")
st.caption("Exemples : *Qu'est-ce que le multi-head attention ?* · *Montre-moi le schéma de "
           "l'architecture du Transformer* · *Quel score BLEU obtient le Transformer big en EN-DE ?*")

for m in st.session_state.history:
    _render_message(m)

question = st.chat_input("Votre question…")
if question:
    st.session_state.history.append({"role": "user", "content": question})
    _render_message(st.session_state.history[-1])
    _warmup()
    with st.spinner("Recherche dans la documentation et génération…"):
        try:
            if mode.startswith("Agent"):
                from agent.agent import ask
                res = ask(question, thread_id=st.session_state.thread_id)
                msg = {"role": "assistant", "content": res.answer, "sources": res.sources,
                       "steps": [{"tool": s.tool, "args": s.args, "output": s.output} for s in res.steps]}
            else:
                from llm.rag import answer
                res = answer(question)
                msg = {"role": "assistant", "content": res.answer, "steps": [],
                       "sources": [{"text": h.text, "score": h.score, "metadata": h.metadata}
                                   for h in res.sources]}
        except Exception as exc:
            msg = {"role": "assistant", "content": f"⚠️ Erreur : {exc}", "sources": [], "steps": []}
    st.session_state.history.append(msg)
    _render_message(msg)
