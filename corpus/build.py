"""Construit le corpus fictif : PDF, catalogue, faits de référence et photos de test.

Usage : python -m corpus.build

Sorties :
- data/corpus/pdf/*.pdf          documents (texte, tableaux, figures)
- data/corpus/figures/*.png      figures intégrées aux PDF
- data/corpus/catalog.json       métadonnées par document (famille, version, niveau d'accès)
- data/corpus/equipment.json     parc d'équipements (identifiants utilisés à l'étape 3)
- data/corpus/facts.json         faits de référence -> jeu de données et évaluation
- data/photos/*.jpg + labels.json  « photos » de panneaux pour tester l'analyse d'images
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import fitz

from config import settings
from corpus import data_compresseur, data_pompe
from corpus.images import draw_panel, draw_schematic, draw_section, photo_effect

OUT = settings.root_dir / "data" / "corpus"
PDF_DIR, FIG_DIR = OUT / "pdf", OUT / "figures"
PHOTO_DIR = settings.root_dir / "data" / "photos"
DISCLAIMER = ("DOCUMENT FICTIF — usage pédagogique uniquement (projet MaintiDoc). "
              "Marque, modèle et valeurs inventés : ne pas utiliser sur un équipement réel.")

CSS = """
body { font-family: sans-serif; font-size: 10.5pt; line-height: 1.35; }
h1 { font-size: 17pt; color: #1b3a5c; margin-bottom: 2pt; }
h2 { font-size: 13pt; color: #1b3a5c; margin-top: 12pt; }
h3 { font-size: 11pt; margin-top: 8pt; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0; }
th, td { border: 1px solid #444; padding: 3pt 4pt; font-size: 9.5pt; vertical-align: top; }
th { background-color: #dde6f0; }
.meta { font-size: 9pt; color: #555; }
.warn { font-size: 8.5pt; color: #a00; border: 1px solid #a00; padding: 4pt; }
.caption { font-size: 9pt; font-style: italic; text-align: center; }
img { width: 100%; }
"""

LEVELS = {"opérateur formé": "operateur", "technicien de maintenance": "technicien",
          "électricien habilité": "electricien"}


def e(s: str) -> str:
    return html.escape(s)


def table(headers: list[str], rows: list[list[str]]) -> str:
    th = "".join(f"<th>{e(h)}</th>" for h in headers)
    trs = "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{trs}</table>"


def figure(name: str, caption: str, width: int = 100) -> str:
    return f'<p><img src="{name}" style="width:{width}%"/></p><p class="caption">{e(caption)}</p>'


def header(doc_id: str, title: str, fam: dict, version: str, date: str, access: str) -> str:
    who = f"{fam['brand']} {fam['model']}" if fam else "Tous équipements"
    return (f"<h1>{e(title)}</h1><p class='meta'>Référence : {doc_id} — Équipement : {e(who)} — "
            f"Version {version} du {date} — Accès : {access}</p><p class='warn'>{DISCLAIMER}</p>")


def render_pdf(path: Path, body_html: str, title: str) -> None:
    story = fitz.Story(html=f"<html><body>{body_html}</body></html>", user_css=CSS,
                       archive=fitz.Archive(str(FIG_DIR)))
    writer = fitz.DocumentWriter(str(path))
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (50, 50, -50, -50)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    with fitz.open(path) as doc:  # métadonnées + pied de page
        doc.set_metadata({"title": title, "author": "MaintiDoc (corpus fictif)"})
        for i, page in enumerate(doc, 1):
            page.insert_text((50, 822), f"{title} — page {i}/{doc.page_count} — document fictif",
                             fontsize=7, color=(0.4, 0.4, 0.4))
        doc.saveIncr()


# ---------------------------------------------------------------------- familles
def build_family(mod, catalog: list, facts: list) -> None:
    fam, P = mod.FAMILY, mod.FAMILY["prefix"]
    model = f"{fam['brand']} {fam['model']}"
    led_labels = list(dict.fromkeys((led["label"], led["color"]) for led in mod.LEDS))
    is_cmp = fam["family"] == "compresseur"

    # Figures
    panel = f"{P.lower()}_panneau.png"
    draw_panel(fam["brand"], fam["model"], led_labels,
               buttons=["START", "STOP", "RESET"] if is_cmp else ["START", "STOP", "ACK"]).save(FIG_DIR / panel)
    schema = f"{P.lower()}_schema.png"
    if is_cmp:
        draw_schematic(f"Schéma de principe du circuit d'air — {model}",
                       ["Filtre à air", "Vanne d'admission", "Bloc vis compresseur", "Réservoir séparateur",
                        "Élément séparateur d'huile", "Vanne de pression minimale", "Refroidisseur d'air",
                        "Sortie air comprimé"],
                       loop=["Réservoir séparateur", "Vanne thermostatique", "Refroidisseur d'huile", "Filtre à huile",
                             "Injection bloc vis"],
                       loop_title="Circuit d'huile").save(FIG_DIR / schema)
    else:
        draw_schematic(f"Schéma hydraulique de l'installation — {model}",
                       ["Bâche d'aspiration", "Crépine d'aspiration", "Vanne d'aspiration", "Pompe HYDRA PC-80",
                        "Clapet anti-retour", "Capteur de pression", "Vanne de refoulement", "Réseau"],
                       ).save(FIG_DIR / schema)
    section = f"{P.lower()}_coupe.png"
    if is_cmp:
        draw_section(f"Vue simplifiée du groupe compresseur — {model}",
                     ["Accouplement moteur", "Roulement moteur", "Roulement bloc vis", "Joint d'arbre",
                      "Rotors à vis", "Réservoir séparateur", "Arbre"]).save(FIG_DIR / section)
    else:
        draw_section(f"Coupe de la pompe — {model}",
                     ["Accouplement", "Roulement 6308-2Z", "Roulement 6307-2Z", "Garniture mécanique",
                      "Roue Ø 200 mm", "Volute (corps)", "Arbre"]).save(FIG_DIR / section)
    elec = f"{P.lower()}_elec.png"
    draw_schematic(f"Schéma électrique simplifié — {model}",
                   ["Sectionneur Q0", "Fusibles F1-F3", "Contacteurs étoile-triangle" if is_cmp else "Variateur HYDRA Control",
                    "Moteur principal", "Disjoncteur ventilateur Q2" if is_cmp else "Sonde PTC moteur",
                    "Contrôleur" if is_cmp else "Coffret HYDRA Control"]).save(FIG_DIR / elec)

    def add(doc_id, title, body, version, date, access, doc_type):
        fname = f"{doc_id}.pdf"
        render_pdf(PDF_DIR / fname, header(doc_id, title, fam, version, date, access) + body, title)
        catalog.append({"file": fname, "doc_id": doc_id, "title": title, "family": fam["family"],
                        "model": model, "doc_type": doc_type, "version": version, "date": date,
                        "access_level": access})
        return fname

    def fact(kind, doc, key, **kw):
        facts.append({"fact_id": f"{doc}:{kind}:{len(facts)}", "family": fam["family"], "model": model,
                      "doc_file": f"{doc}.pdf", "kind": kind, "key": key, **kw})

    led_rows = [[l["color"], l["label"], l["state"], l["meaning"]] for l in mod.LEDS]

    # 1. Manuel
    doc = f"MAN-{P}"
    body = (f"<h2>1. Présentation</h2><p>Le {e(fam['label'])} est destiné à un usage industriel. "
            f"Ce manuel décrit le fonctionnement, le panneau de commande et l'entretien courant. Les opérations "
            f"de maintenance détaillées sont décrites dans les fiches procédures PR-{P}-xx.</p>"
            f"<h2>2. Caractéristiques techniques</h2>{table(['Caractéristique', 'Valeur'], [list(s) for s in mod.SPECS])}"
            f"<p class='caption'>Tableau 1 : caractéristiques techniques du {e(model)}</p>"
            f"<h2>3. Schéma de principe</h2>{figure(schema, f'Figure 1 : schéma de principe du {model}')}"
            f"<h2>4. Panneau de commande</h2>{figure(panel, f'Figure 2 : panneau de commande du {model} (voyants et afficheur)', 80)}"
            f"<p>Le panneau comporte des voyants d'état, un afficheur de codes, les touches de commande et un "
            f"bouton d'arrêt d'urgence. Signification des voyants :</p>"
            f"{table(['Couleur', 'Voyant', 'État', 'Signification'], led_rows)}"
            f"<p class='caption'>Tableau 2 : signification des voyants du panneau {e(model)}</p>"
            f"<h2>5. Entretien courant</h2><p>Les échéances d'entretien sont définies dans le plan de maintenance "
            f"PM-{P}. En cas de code d'alarme ou de défaut, se reporter au guide de dépannage DEP-{P}.</p>")
    add(doc, f"Manuel d'utilisation et d'entretien — {model}", body, "3.2", "2025-02-10", "technicien", "manuel")
    for s, v in mod.SPECS:
        fact("spec", doc, v, label=s, value=v)
    for led in mod.LEDS:
        fact("led", doc, led["meaning"], color=led["color"], label=led["label"], state=led["state"])

    # 2. Guide de dépannage
    doc = f"DEP-{P}"
    rows = [[c, lib, cond, niv] for c, lib, cond, _, _, niv in mod.CODES]
    body = (f"<h2>1. Lecture des voyants</h2>{table(['Couleur', 'Voyant', 'État', 'Signification'], led_rows)}"
            f"<h2>2. Liste des codes</h2><p>Les codes commençant par une lettre d'avertissement signalent une "
            f"dérive sans arrêt ; les autres codes signalent un arrêt sur défaut.</p>"
            f"{table(['Code', 'Libellé', 'Condition de déclenchement', 'Niveau requis'], rows)}"
            f"<p class='caption'>Tableau 1 : codes d'alarme et de défaut du {e(model)}</p>"
            f"<h2>3. Détail des codes</h2>")
    for c, lib, cond, causes, actions, niv in mod.CODES:
        body += (f"<h3>Code {c} — {e(lib)}</h3><p><b>Déclenchement :</b> {e(cond)}.</p>"
                 f"<p><b>Causes probables :</b> {e('; '.join(causes))}.</p><p><b>Actions :</b></p><ol>"
                 + "".join(f"<li>{e(a)}</li>" for a in actions)
                 + f"</ol><p><b>Niveau d'intervention :</b> {e(niv)}.</p>")
        fact("code", doc, f"Code {c} — {lib}", code=c, label=lib, condition=cond, causes=causes,
             actions=actions, level=niv)
    add(doc, f"Guide de dépannage — codes d'alarme et de défaut — {model}", body, "2.4", "2025-03-01", "technicien",
        "depannage")

    # 3. Plan de maintenance
    doc = f"PM-{P}"
    rows = [[ech, op] for ech, ops in mod.MAINTENANCE_PLAN for op in ops]
    body = (f"<h2>Plan de maintenance préventive</h2><p>Les échéances en heures sont comptées par le compteur "
            f"de fonctionnement du contrôleur. Réaliser l'échéance atteinte la première (heures ou calendrier).</p>"
            f"{table(['Échéance', 'Opération'], rows)}"
            f"<p class='caption'>Tableau 1 : plan de maintenance préventive du {e(model)}</p>")
    add(doc, f"Plan de maintenance préventive — {model}", body, "1.3", "2024-11-15", "technicien", "plan")
    for ech, ops in mod.MAINTENANCE_PLAN:
        for op in ops:
            fact("plan", doc, op, interval=ech, operation=op)

    # 4. Nomenclature
    doc = f"NOM-{P}"
    body = (f"<h2>Pièces de rechange</h2>{table(['Référence', 'Désignation', 'Périodicité de remplacement'], [list(p) for p in mod.PARTS])}"
            f"<p class='caption'>Tableau 1 : pièces de rechange du {e(model)}</p>"
            f"<h2>Vue en coupe</h2>{figure(section, f'Figure 1 : vue en coupe simplifiée du {model} avec repères')}")
    add(doc, f"Nomenclature des pièces de rechange — {model}", body, "2.0", "2025-01-20", "technicien", "nomenclature")
    for ref, des, per in mod.PARTS:
        fact("part", doc, ref, reference=ref, designation=des, period=per)

    # 5. Schéma électrique (accès restreint)
    doc = f"ELEC-{P}"
    body = (f"<h2>Schéma électrique simplifié</h2><p>Document réservé au personnel titulaire d'une habilitation "
            f"électrique (BR, B2V). Toute intervention dans l'armoire nécessite une consignation électrique.</p>"
            f"{figure(elec, f'Figure 1 : schéma électrique simplifié du {model}')}"
            f"<p>Le sectionneur général Q0 isole l'ensemble de l'équipement. "
            + ("Le démarrage étoile-triangle limite l'appel de courant ; le basculement étoile vers triangle "
               "intervient après 6 secondes. Le disjoncteur Q2 protège le moteur du ventilateur (réglage 1,8 A).</p>"
               if is_cmp else
               "Le variateur HYDRA Control alimente le moteur ; ses condensateurs restent chargés 5 minutes après "
               "coupure. La sonde PTC du moteur est raccordée aux bornes T1-T2 du variateur.</p>"))
    add(doc, f"Schéma électrique simplifié — {model}", body, "1.1", "2024-06-03", "electricien", "schema_electrique")
    fact("elec", doc, "Q0", detail="sectionneur général")

    # 6. Procédures
    for pid, title, objet, niv, duree, outils, pieces, steps in mod.PROCEDURES:
        body = (f"<h2>Objet</h2><p>{e(objet)}.</p>"
                f"{table(['Niveau requis', 'Durée estimée', 'Outillage', 'Pièces'], [[niv, duree, ', '.join(outils) or '—', ', '.join(pieces) or '—']])}"
                f"<h2>Mode opératoire</h2><ol>" + "".join(f"<li>{e(s)}</li>" for s in steps) + "</ol>"
                f"<h2>Sécurité</h2><p>Porter les EPI adaptés (gants, lunettes, chaussures de sécurité). "
                f"Respecter la consignation avant toute intervention sur l'équipement.</p>")
        add(pid, f"{pid} — {title} — {model}", body, "1.0", "2025-01-05",
            "electricien" if niv == "électricien habilité" else "technicien", "procedure")
        fact("procedure", pid, title, procedure_id=pid, title=title, objet=objet, level=niv, duration=duree,
             tools=outils, parts=pieces, steps=steps)
        for s in steps:
            fact("step", pid, s, procedure_id=pid, title=title, step=s)

    # 7. Bulletin de service
    b = mod.BULLETIN
    body = "<h2>Contenu</h2>" + "".join(f"<p>{e(x)}</p>" for x in b["body"])
    add(b["id"], b["title"], body, "1.0", "2025-04-02", "technicien", "bulletin")
    for x in b["body"]:
        fact("bulletin", b["id"], x, text=x)

    # Photos de test (le technicien photographie le panneau)
    return panel, led_labels


def build_general(catalog: list) -> None:
    body = ("<h2>Règles générales</h2>"
            "<p>Toute intervention de maintenance est précédée d'une analyse des risques et d'une consignation "
            "(électrique, hydraulique, pneumatique) réalisée par une personne habilitée.</p>"
            "<p>Les interventions sur les armoires électriques sont réservées au personnel titulaire d'une "
            "habilitation électrique adaptée (B1V, B2V, BR, BC).</p>"
            "<p>Un défaut qui réapparaît après deux réarmements ne doit plus être réarmé : un ticket de maintenance "
            "est ouvert et validé par le responsable maintenance.</p>"
            "<p>L'assistant MaintiDoc fournit une aide documentaire. Il ne pilote aucun équipement et ne remplace "
            "pas le jugement d'un technicien habilité.</p>"
            + table(["EPI", "Usage"], [["Gants anti-coupure", "Manipulation de filtres et de pièces"],
                                       ["Lunettes de protection", "Soufflage, vidange, purge"],
                                       ["Protections auditives", "Travail à proximité d'un compresseur en marche"],
                                       ["Gants isolants", "Travaux électriques (habilitation requise)"]]))
    render_pdf(PDF_DIR / "SEC-GEN.pdf", header("SEC-GEN", "Règles générales de sécurité en maintenance", None,
                                               "4.0", "2025-01-02", "operateur") + body,
               "Règles générales de sécurité en maintenance")
    catalog.append({"file": "SEC-GEN.pdf", "doc_id": "SEC-GEN", "title": "Règles générales de sécurité en maintenance",
                    "family": "general", "model": "", "doc_type": "securite", "version": "4.0",
                    "date": "2025-01-02", "access_level": "operateur"})

    gloss = [("Consignation", "Ensemble des opérations qui mettent un équipement en sécurité et empêchent sa remise en marche intempestive."),
             ("Garniture mécanique", "Dispositif d'étanchéité tournant entre l'arbre et le corps de pompe."),
             ("NPSH", "Net Positive Suction Head : marge de pression à l'aspiration évitant la cavitation."),
             ("Cavitation", "Formation puis implosion de bulles de vapeur dans la pompe, source de bruit et d'érosion."),
             ("Séparateur d'huile", "Élément filtrant qui sépare l'huile de l'air comprimé dans un compresseur à vis lubrifié."),
             ("Marche à vide", "Fonctionnement du compresseur moteur tournant sans production d'air."),
             ("Réarmement / acquittement", "Action qui efface un défaut mémorisé après élimination de sa cause.")]
    render_pdf(PDF_DIR / "GLO-GEN.pdf", header("GLO-GEN", "Glossaire de la maintenance", None, "1.2", "2024-09-01",
                                               "operateur") + table(["Terme", "Définition"], [list(g) for g in gloss]),
               "Glossaire de la maintenance")
    catalog.append({"file": "GLO-GEN.pdf", "doc_id": "GLO-GEN", "title": "Glossaire de la maintenance",
                    "family": "general", "model": "", "doc_type": "glossaire", "version": "1.2",
                    "date": "2024-09-01", "access_level": "operateur"})


def build_photos(spec: list[tuple]) -> None:
    """spec : (fichier, module, états, afficheur, attendu, force_effet, recadrage)."""
    labels = []
    for i, (fname, mod, states, display, expected, strength, crop) in enumerate(spec):
        fam = mod.FAMILY
        leds = list(dict.fromkeys((l["label"], l["color"]) for l in mod.LEDS))
        img = draw_panel(fam["brand"] if not crop else "", fam["model"] if not crop else "", leds, display=display,
                         states=states, lit_all=False,
                         buttons=["START", "STOP", "RESET"] if fam["family"] == "compresseur" else ["START", "STOP", "ACK"])
        if crop:
            img = img.crop((40, 160, 640, 400))  # ni marque ni afficheur : photo ambiguë
        photo_effect(img, seed=i, strength=strength).save(PHOTO_DIR / fname, quality=85)
        labels.append({"file": fname, "family": fam["family"] if not crop else None, **expected})
    (PHOTO_DIR / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    for d in (PDF_DIR, FIG_DIR, PHOTO_DIR):
        d.mkdir(parents=True, exist_ok=True)
    catalog, facts = [], []
    for mod in (data_compresseur, data_pompe):
        build_family(mod, catalog, facts)
    build_general(catalog)

    equipment = [dict(eq, family=m.FAMILY["family"], model=f"{m.FAMILY['brand']} {m.FAMILY['model']}")
                 for m in (data_compresseur, data_pompe) for eq in m.FAMILY["equipments"]]
    (OUT / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "equipment.json").write_text(json.dumps(equipment, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")

    C, Pm = data_compresseur, data_pompe
    build_photos([
        ("cmp_warn_fixe_A05.jpg", C, {"POWER": "on", "RUN": "on", "WARN": "on"}, "A05",
         {"led": "orange fixe", "code": "A05"}, 1.0, False),
        ("cmp_warn_clignotant_A01.jpg", C, {"POWER": "on", "RUN": "on", "WARN": "blink"}, "A01",
         {"led": "orange clignotant", "code": "A01"}, 1.0, False),
        ("cmp_fault_E02.jpg", C, {"POWER": "on", "FAULT": "on"}, "E02",
         {"led": "rouge fixe", "code": "E02"}, 1.2, False),
        ("cmp_fault_clignotant_E09.jpg", C, {"POWER": "on", "FAULT": "blink"}, "E09",
         {"led": "rouge clignotant", "code": "E09"}, 1.0, False),
        ("cmp_marche_normale.jpg", C, {"POWER": "on", "RUN": "on"}, "7.9",
         {"led": "vert fixe", "code": None}, 0.8, False),
        ("pmp_alarm_W03.jpg", Pm, {"POWER": "on", "RUN": "on", "ALARM": "on"}, "W03",
         {"led": "orange fixe", "code": "W03"}, 1.0, False),
        ("pmp_trip_P01.jpg", Pm, {"POWER": "on", "TRIP": "on"}, "P01",
         {"led": "rouge fixe", "code": "P01"}, 1.1, False),
        ("pmp_trip_clignotant_P07.jpg", Pm, {"POWER": "on", "TRIP": "blink"}, "P07",
         {"led": "rouge clignotant", "code": "P07"}, 1.0, False),
        ("ambigu_voyant_orange.jpg", C, {"POWER": "on", "WARN": "on"}, "",
         {"led": "orange", "code": None, "ambiguous": True}, 1.6, True),
    ])
    print(f"{len(catalog)} documents, {len(facts)} faits, photos dans {PHOTO_DIR}")


if __name__ == "__main__":
    main()
