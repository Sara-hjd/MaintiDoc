"""Construit le jeu de données d'adaptation du reranker (L2.3).

Source de vérité : data/corpus/facts.json (faits connus par construction du corpus).

Pour chaque fait :
1. questions générées par gabarits variés + reformulations par le LLM (style oral,
   vocabulaire différent du document) ;
2. passages positifs = passages indexés qui CONTIENNENT le fait
   (grade 2 : document source du fait ; grade 1 : autre document le mentionnant) ;
3. vérification : un exemple sans passage positif de grade 2 est rejeté ;
4. découpage train/val/test PAR FAIT (aucun fait commun entre train et test) ;
5. négatifs difficiles : passages bien classés par bge-m3 mais non positifs.

Usage : python -m scripts.build_dataset [--no-llm] [--version 1]
Sorties : data/dataset/maintidoc_rerank_v{N}.jsonl, nodes_v{N}.jsonl, DATASET_CARD_v{N}.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import text as sa_text

from config import settings
from ingestion.vector_stores import get_engine

OUT = settings.root_dir / "data" / "dataset"
FACTS = settings.root_dir / "data" / "corpus" / "facts.json"
SEED = 42
EQUIP = {"compresseur": ("le compresseur", "AERIS CV-37", ["CMP-101", "CMP-102"]),
         "pompe": ("la pompe", "HYDRA PC-80", ["PMP-201", "PMP-202", "PMP-203"])}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).replace("’", "'").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def low1(s: str) -> str:
    return s[:1].lower() + s[1:] if s else s


# ---------------------------------------------------------------- gabarits
def template_queries(f: dict, rnd: random.Random) -> list[str]:
    generic, model, ids = EQUIP[f["family"]]
    eq = lambda: rnd.choice([generic, f"le {model}", model, f"l'équipement {rnd.choice(ids)}"])  # noqa: E731
    k = f["kind"]
    if k == "code":
        c, lib = f["code"], f["label"]
        return [f"Que signifie le code {c} sur {eq()} ?",
                f"{c} affiché sur {eq()}, que faire ?",
                f"Quelles sont les causes possibles de l'alarme « {low1(lib)} » ?",
                f"{generic.capitalize()} s'est arrêté{'e' if f['family'] == 'pompe' else ''} avec le code {c}, quelles vérifications faire ?",
                f"Quelle est la condition de déclenchement du code {c} ?",
                f"Qui est habilité à intervenir sur le défaut {c} ?",
                f"{low1(lib).capitalize()} sur {eq()} : quelles actions ?",
                f"code {c.lower()} {model.split()[-1].lower()}"]
    if k == "led":
        col, lab, st = f["color"], f["label"], f["state"]
        return [f"Que signifie le voyant {col} {lab} {st} sur {eq()} ?",
                f"voyant {col} {st} {generic.split()[-1]}",
                f"Le témoin {lab} est {st}, est-ce grave ?",
                f"Sur le panneau de {generic.split()[-1]}, le voyant {col} est {st} : qu'est-ce que ça veut dire ?",
                f"signification led {lab} {col} {st} {model}"]
    if k == "spec":
        lab = low1(f["label"])
        return [f"Quelle est la valeur « {lab} » du {model} ?", f"{lab} {generic.split()[-1]} {model}",
                f"Donne-moi {lab} de {eq()}"]
    if k == "plan":
        op = low1(f["operation"])
        return [f"À quelle fréquence faut-il {op} sur {eq()} ?", f"Périodicité : {op}",
                f"Quand doit-on {op} ?"]
    if k == "part":
        return [f"Quelle est la référence de la pièce « {low1(f['designation'])} » ?",
                f"À quoi correspond la référence {f['reference']} ?",
                f"Tous les combien remplacer {low1(f['designation'])} ?"]
    if k == "procedure":
        t = low1(f["title"])
        return [f"Comment procéder pour {t} sur {eq()} ?", f"Procédure {f['procedure_id']}",
                f"Quel outillage pour {t} ?", f"Combien de temps dure {t} ?",
                f"Qui peut réaliser {t} ?"]
    if k == "step":
        s, t = f["step"], low1(f["title"])
        out = []
        if "N·m" in s:
            out.append(f"Quel couple de serrage lors de « {t} » ?")
        if re.search(r"\d+ ?°C", s):
            out.append(f"Quelle température faut-il respecter pendant « {t} » ?")
        if re.search(r"\d+ (minutes|secondes|heure)", s):
            out.append(f"Combien de temps attendre pendant « {t} » ?")
        if re.search(r"\d+ ?(L|g|litres)\b", s):
            out.append(f"Quelle quantité utiliser pour « {t} » ?")
        if re.search(r"\b(ne (jamais|pas)|interdit)", s, re.I):
            out.append(f"Quelle précaution prendre lors de « {t} » ?")
        return out[:1]
    if k == "bulletin":
        return [f"Quelles évolutions apporte le bulletin de service pour {eq()} ?"] if rnd.random() < 0.5 else []
    return []


# ---------------------------------------------------------------- reformulations LLM
LLM_PROMPT = """Tu prépares un jeu de données d'évaluation pour un assistant de maintenance.
Pour chaque fait technique ci-dessous, écris 2 questions EN FRANÇAIS qu'un technicien poserait
sur le terrain pour obtenir ce fait. Contraintes :
- style oral et naturel, parfois abrégé ; une question doit utiliser des synonymes
  (ne pas recopier les mots exacts du fait) ;
- la question doit rester sans ambiguïté sur l'équipement concerné ({hint}) ;
- ne pas inclure la réponse dans la question.
Faits :
{facts}"""


def fact_text(f: dict) -> str:
    k = f["kind"]
    if k == "code":
        return f"Code {f['code']} ({f['label']}) : déclenché si {f['condition']}. Actions : {'; '.join(f['actions'][:2])}"
    if k == "led":
        return f"Voyant {f['color']} {f['label']} {f['state']} : {f['key']}"
    if k == "spec":
        return f"{f['label']} : {f['value']}"
    if k == "plan":
        return f"{f['operation']} ({f['interval']})"
    if k == "part":
        return f"Pièce {f['reference']} : {f['designation']}, remplacement {f['period']}"
    if k == "procedure":
        return f"Procédure {f['procedure_id']} : {f['title']} ({f['objet']})"
    if k in ("step", "bulletin"):
        return f["key"]
    return f["key"]


def llm_paraphrases(facts: list[dict], cache_path: Path, batch: int = 16) -> dict[str, list[str]]:
    """Reformulations par lots (le modèle « réfléchit » ~2 700 tokens par appel : on amortit ce coût).
    Un lot qui échoue (JSON tronqué) est redécoupé en deux. Résultats mis en cache (reprise possible)."""
    import ollama

    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    schema = {"type": "object", "properties": {"items": {"type": "array", "items": {
        "type": "object", "properties": {"i": {"type": "integer"},
                                         "questions": {"type": "array", "items": {"type": "string"}}},
        "required": ["i", "questions"]}}}, "required": ["items"]}
    client = ollama.Client(host=settings.ollama_base_url, timeout=1200)

    def run(chunk: list[dict]) -> None:
        fam = chunk[0]["family"]
        listing = "\n".join(f"{i}. [{f['model']}] {fact_text(f)}" for i, f in enumerate(chunk))
        try:
            r = client.chat(model=settings.llm_model, think=False, format=schema,
                            options={"temperature": 0.7, "num_predict": 9000, "num_ctx": 16384},
                            messages=[{"role": "user", "content": LLM_PROMPT.format(
                                facts=listing, hint=f"{EQUIP[fam][1]}, {EQUIP[fam][0]}")}])
            items = json.loads(r["message"]["content"])["items"]
        except Exception as exc:
            if len(chunk) > 2:
                half = len(chunk) // 2
                run(chunk[:half]); run(chunk[half:])
            else:
                print(f"  lot ignoré ({len(chunk)} faits) : {exc}")
            return
        for it in items:
            if 0 <= it["i"] < len(chunk):
                cache[chunk[it["i"]]["fact_id"]] = [q.strip() for q in it["questions"] if 8 < len(q.strip()) < 220][:2]
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1))

    # lots homogènes par famille (l'indice d'équipement du prompt vaut pour tout le lot)
    for fam in ("compresseur", "pompe"):
        todo = [f for f in facts if f["fact_id"] not in cache and f["family"] == fam]
        for b in range(0, len(todo), batch):
            run(todo[b:b + batch])
            print(f"  reformulations {fam} : {min(b + batch, len(todo))}/{len(todo)}", flush=True)
    return cache


# ---------------------------------------------------------------- positifs / négatifs
def load_nodes() -> list[dict]:
    sql = sa_text(f"SELECT node_id, text, metadata_ FROM data_{settings.text_table} "
                  "WHERE metadata_->>'family' IN ('compresseur', 'pompe', 'general')")
    with get_engine().connect() as conn:
        return [{"node_id": r[0], "text": r[1], "meta": r[2], "norm": norm(r[1])} for r in conn.execute(sql)]


def positives(f: dict, nodes: list[dict]) -> list[dict]:
    key = norm(f["key"])[:70]
    out = []
    for n in nodes:
        if key and key in n["norm"]:
            out.append({"node_id": n["node_id"], "grade": 2 if n["meta"].get("source") == f["doc_file"] else 1})
    return out


def split_of(fact_id: str) -> str:
    h = int(hashlib.md5(fact_id.encode()).hexdigest(), 16) % 100
    return "test" if h < 20 else "val" if h < 30 else "train"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--version", type=int, default=1)
    ap.add_argument("--negatives", type=int, default=5)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(SEED)

    facts = [f for f in json.loads(FACTS.read_text(encoding="utf-8")) if f["kind"] != "elec"]
    nodes = load_nodes()
    if not nodes:
        raise SystemExit("Base vide : lancer d'abord python -m scripts.ingest_corpus --reset")
    by_id = {n["node_id"]: n for n in nodes}

    para = {} if args.no_llm else llm_paraphrases(facts, OUT / "llm_paraphrases_cache.json")

    examples, rejected = [], Counter()
    for f in facts:
        pos = positives(f, nodes)
        if not any(p["grade"] == 2 for p in pos):
            rejected[f["kind"]] += 1
            continue
        qs = [(q, "gabarit") for q in template_queries(f, rnd)] + [(q, "llm") for q in para.get(f["fact_id"], [])]
        seen = set()
        for q, origin in qs:
            if norm(q) in seen:
                continue
            seen.add(norm(q))
            examples.append({"qid": f"q{len(examples):05d}", "query": q, "origin": origin, "fact_id": f["fact_id"],
                             "kind": f["kind"], "family": f["family"], "source_doc": f["doc_file"],
                             "split": split_of(f["fact_id"]), "positives": pos})

    # Négatifs difficiles (bge-m3), pour train/val uniquement
    from retrieval.retriever import search_text
    for ex in examples:
        if ex["split"] == "test":
            ex["hard_negatives"] = []
            continue
        pos_ids = {p["node_id"] for p in ex["positives"]}
        hits = search_text(ex["query"], k=20)
        negs = []
        for h in hits:
            nid = next((n["node_id"] for n in nodes if n["text"] == h.text), None)
            if nid and nid not in pos_ids and nid not in negs:
                negs.append(nid)
        ex["hard_negatives"] = negs[:args.negatives]

    v = args.version
    with open(OUT / f"maintidoc_rerank_v{v}.jsonl", "w", encoding="utf-8") as fh:
        for ex in examples:
            fh.write(json.dumps(ex, ensure_ascii=False) + "\n")
    used = {p["node_id"] for ex in examples for p in ex["positives"]} | {n for ex in examples for n in ex["hard_negatives"]}
    with open(OUT / f"nodes_v{v}.jsonl", "w", encoding="utf-8") as fh:
        for nid in used:
            n = by_id[nid]
            fh.write(json.dumps({"node_id": nid, "text": n["text"], "source": n["meta"].get("source"),
                                 "page": n["meta"].get("page"), "type": n["meta"].get("type")}, ensure_ascii=False) + "\n")

    st = Counter(ex["split"] for ex in examples)
    kinds = Counter(ex["kind"] for ex in examples)
    origins = Counter(ex["origin"] for ex in examples)
    facts_split = defaultdict(set)
    for ex in examples:
        facts_split[ex["split"]].add(ex["fact_id"])
    card = [f"# Jeu de données MaintiDoc — reranker v{v}", "",
            f"- Exemples (question, passages pertinents) : **{len(examples)}**",
            f"- Faits couverts : {len({ex['fact_id'] for ex in examples})} ; faits rejetés (aucun passage source trouvé) : {sum(rejected.values())} {dict(rejected)}",
            f"- Découpage par fait : train {st['train']} ({len(facts_split['train'])} faits), "
            f"val {st['val']} ({len(facts_split['val'])}), test {st['test']} ({len(facts_split['test'])}) — aucun fait partagé",
            f"- Origine des questions : {dict(origins)}",
            f"- Types : {dict(kinds)}",
            f"- Passages distincts référencés : {len(used)}", "",
            "## Vérification", "",
            "Chaque exemple est vérifié automatiquement : au moins un passage indexé du document source "
            "contient le fait (grade 2). Les passages d'autres documents qui contiennent le fait sont "
            "pertinents de grade 1. Les reformulations LLM ne sont pas relues une à une : un échantillon "
            "doit être contrôlé manuellement (voir `scripts/review_dataset.py`).", "",
            "## Exemples", ""]
    for ex in rnd.sample(examples, 8):
        card.append(f"- ({ex['split']}, {ex['origin']}, {ex['kind']}) {ex['query']}")
    (OUT / f"DATASET_CARD_v{v}.md").write_text("\n".join(card) + "\n", encoding="utf-8")
    print("\n".join(card[:8]))


if __name__ == "__main__":
    main()
