"""Outils preenregistres, tous rejouables sans IA, a partir de la base commune d'un projet.

Chaque fonction ecrit dans <projet>/sorties/<outil>/ et renvoie
{"resume": "...", "fichiers": [chemins relatifs au projet]}.
"""
import csv
import html
import os
import re
import sqlite3

from .base import normaliser, lire_json, ecrire_json, ecrire_texte, slug
from .ecrire import ecrire_xlsx
from .lecteurs import tableur

STYLE = """<style>
body{font-family:"Segoe UI",system-ui,Arial,sans-serif;margin:28px;color:#1c2733;line-height:1.45}
h1{font-size:22px}h2{font-size:17px;margin-top:26px;border-bottom:2px solid #dde4ec;padding-bottom:4px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:10px 0}
th,td{border:1px solid #d5dde6;padding:5px 8px;text-align:left;vertical-align:top}th{background:#e8eef5}
.erreur{color:#b3261e;font-weight:600}.avertissement{color:#a15c00;font-weight:600}.info{color:#4a5b6d}
.chiffres{display:flex;flex-wrap:wrap;gap:10px}.chiffres div{background:#f1f5f9;border-radius:8px;padding:8px 14px}
.chiffres b{display:block;font-size:20px}small{color:#5a6b7d}
</style>"""


def _base(dossier):
    chemin = os.path.join(dossier, "base", "spec.sqlite")
    if not os.path.exists(chemin):
        raise ValueError("La base du projet n'existe pas encore : construis-la d'abord.")
    con = sqlite3.connect(chemin)
    con.row_factory = sqlite3.Row
    return con


def _sortie(dossier, outil):
    d = os.path.join(dossier, "sorties", outil)
    os.makedirs(d, exist_ok=True)
    return d


def _rel(dossier, chemin):
    return os.path.relpath(chemin, dossier).replace("\\", "/")


def _e(v):
    return html.escape("" if v is None else str(v))


def _table(colonnes, lignes, classes=None):
    h = "<table><thead><tr>%s</tr></thead><tbody>" % "".join("<th>%s</th>" % _e(c) for c in colonnes)
    for i, l in enumerate(lignes):
        h += "<tr>%s</tr>" % "".join(
            "<td%s>%s</td>" % (' class="%s"' % _e(classes[i]) if classes and j == 0 else "", _e(c))
            for j, c in enumerate(l))
    return h + "</tbody></table>"


def _page(titre, corps):
    return ('<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>%s</title>%s</head>'
            "<body><h1>%s</h1>%s</body></html>" % (_e(titre), STYLE, _e(titre), corps))


def _projet(con):
    r = con.execute("SELECT valeur FROM meta WHERE cle='projet'").fetchone()
    return r[0] if r else "Projet"


# ------------------------------------------------------------- rapport de coherence
def rapport_coherence(dossier, **_):
    con = _base(dossier)
    anomalies = con.execute(
        "SELECT niveau, categorie, objet_type, objet, message FROM anomalies ORDER BY "
        "CASE niveau WHEN 'erreur' THEN 0 WHEN 'avertissement' THEN 1 ELSE 2 END, categorie, objet").fetchall()
    compte = con.execute("SELECT type, COUNT(*), SUM(statut='HS') FROM objets GROUP BY type ORDER BY 2 DESC").fetchall()
    par_niveau = {}
    for a in anomalies:
        par_niveau[a[0]] = par_niveau.get(a[0], 0) + 1
    corps = '<div class="chiffres">'
    for t, n, hs in compte:
        corps += "<div><b>%d</b>%s%s</div>" % (n, _e(t), " <small>dont %d HS</small>" % hs if hs else "")
    for t in ("presences", "valeurs", "relations", "evolutions", "passages", "faits"):
        n = con.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
        if n:
            corps += "<div><b>%d</b>%s</div>" % (n, t)
    corps += "</div><h2>Anomalies : %d erreur(s), %d avertissement(s), %d information(s)</h2>" % (
        par_niveau.get("erreur", 0), par_niveau.get("avertissement", 0), par_niveau.get("info", 0))
    div = con.execute("SELECT objet_type, objet, attribut, valeur, source, niveau, autre_valeur, autre_source, autre_niveau "
                      "FROM divergences ORDER BY objet_type, objet, attribut").fetchall()
    if div:
        corps += "<h2>Sources en désaccord : %d</h2>" % len(div) + _table(
            ["Type", "Objet", "Attribut", "Valeur retenue", "Source retenue", "Autre valeur", "Autre source"],
            [[d[0], d[1], d[2], d[3], "%s (%s)" % (d[4] or "non nommée", d[5]), d[6], "%s (%s)" % (d[7] or "non nommée", d[8])] for d in div])
        corps += "<h2>Autres constats</h2>"
    if anomalies:
        corps += _table(["Niveau", "Catégorie", "Type", "Objet", "Constat"],
                        [[a[0], a[1], a[2] or "", a[3] or "", a[4]] for a in anomalies], [a[0] for a in anomalies])
    else:
        corps += "<p>Aucune anomalie détectée.</p>"
    d = _sortie(dossier, "rapport-coherence")
    f1 = os.path.join(d, "rapport.html")
    ecrire_texte(f1, _page("Rapport de cohérence - " + _projet(con), corps))
    f2 = os.path.join(d, "anomalies.csv")
    with open(f2, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["niveau", "categorie", "type", "objet", "constat"])
        w.writerows([list(a) for a in anomalies])
    con.close()
    return {"resume": "%d anomalie(s) : %d erreur(s), %d avertissement(s)." % (
        len(anomalies), par_niveau.get("erreur", 0), par_niveau.get("avertissement", 0)),
        "fichiers": [_rel(dossier, f1), _rel(dossier, f2)]}


# ------------------------------------------------------------- export du dictionnaire
def export_dictionnaire(dossier, **_):
    con = _base(dossier)
    feuilles, md = [], ["# Dictionnaire - %s" % _projet(con), ""]
    for (typ,) in con.execute("SELECT DISTINCT type FROM objets ORDER BY type").fetchall():
        lignes = [["Code", "Libellé", "Format", "Longueur", "Obligatoire", "Domaine", "Statut", "Depuis", "Supprimé en",
                   "Présent dans", "Description", "Commentaire"]]
        for o in con.execute("SELECT * FROM objets WHERE type=? ORDER BY code", (typ,)):
            pres = ", ".join(r[0] for r in con.execute(
                "SELECT conteneur FROM presences WHERE objet_type=? AND objet=? ORDER BY 1", (typ, o["code"])))
            depuis = (("au moins " if o["depuis_certain"] == 0 else "") + o["depuis"]) if o["depuis"] else ""
            lignes.append([o["code"], o["libelle"], o["format"], o["longueur"], o["obligatoire"], o["domaine"],
                           o["statut"], depuis, o["supprime_en"], pres, o["description"], o["commentaire"]])
        feuilles.append({"nom": typ[:28], "lignes": lignes})
        md += ["## %s (%d)" % (typ, len(lignes) - 1), "", "| " + " | ".join(lignes[0][:9]) + " |", "|" + "---|" * 9]
        md += ["| " + " | ".join("" if c is None else str(c).replace("|", "/") for c in l[:9]) + " |" for l in lignes[1:]]
        md.append("")
    feuilles.append({"nom": "Présences", "lignes": [["Conteneur", "Objet", "Ordre", "Obligatoire", "Statut", "Depuis", "Supprimé en"]] + [
        list(r) for r in con.execute("SELECT conteneur, objet, ordre, obligatoire, statut, depuis, supprime_en FROM presences "
                                     "ORDER BY conteneur, CAST(ordre AS INTEGER)")]})
    feuilles.append({"nom": "Valeurs", "lignes": [["Domaine", "Code", "Libellé", "Statut"]] + [
        list(r) for r in con.execute("SELECT domaine, code, libelle, statut FROM valeurs ORDER BY domaine, CAST(ordre AS INTEGER)")]})
    feuilles.append({"nom": "Relations", "lignes": [["Nature", "De", "Vers", "Champs", "Cardinalité"]] + [
        list(r) for r in con.execute("SELECT nature, de, vers, champs, cardinalite FROM relations ORDER BY nature, de")]})
    feuilles.append({"nom": "Correspondances", "lignes": [["Table", "De", "Vers", "Condition", "Commentaire", "Domaine", "Source"]] + [
        list(r) for r in con.execute("SELECT nom, de, vers, condition, commentaire, domaine, source FROM correspondances ORDER BY nom, de")]})
    feuilles.append({"nom": "Évolutions", "lignes": [["Version", "Type", "Objet", "Dans", "Action", "Attribut", "Avant", "Après", "Commentaire"]] + [
        list(r) for r in con.execute("SELECT e.version, e.objet_type, e.objet, e.conteneur, e.action, e.attribut, e.avant, e.apres, e.commentaire "
                                     "FROM evolutions e LEFT JOIN versions v ON v.code=e.version ORDER BY v.ordre, e.objet")]})
    d = _sortie(dossier, "export-dictionnaire")
    f1 = os.path.join(d, "dictionnaire.xlsx")
    ecrire_xlsx(f1, feuilles)
    f2 = os.path.join(d, "dictionnaire.md")
    ecrire_texte(f2, "\n".join(md))
    con.close()
    return {"resume": "%d onglets exportés." % len(feuilles), "fichiers": [_rel(dossier, f1), _rel(dossier, f2)]}


# ------------------------------------------------------------------ note d'evolution
def note_evolution(dossier, de=None, a=None, theme=None, **_):
    """Note des evolutions entre deux versions (bornes incluses), eventuellement filtree par theme."""
    con = _base(dossier)
    versions = [r[0] for r in con.execute("SELECT code FROM versions ORDER BY ordre")]
    if not versions:
        raise ValueError("Ce projet n'a pas d'historique de versions.")
    a = a or versions[-1]
    de = de or a
    for v in (de, a):
        if v not in versions:
            raise ValueError("Version inconnue : %s (versions : %s)" % (v, ", ".join(versions)))
    i1, i2 = sorted((versions.index(de), versions.index(a)))
    retenues = versions[i1:i2 + 1]
    mots_theme = normaliser(theme).split() if theme else []
    noms_action = {"A": "Ajout", "M": "Modification", "S": "Suppression", "?": "Changement non tracé"}
    md = ["# Note d'évolution - %s" % _projet(con), "",
          "Versions : %s%s" % (retenues[0] if len(retenues) == 1 else "%s à %s" % (retenues[0], retenues[-1]),
                               " - thème : %s" % theme if theme else ""), ""]
    corps = "<p>%s</p>" % _e(md[2])
    total = 0
    for v in retenues:
        evos = con.execute("SELECT e.*, o.libelle FROM evolutions e LEFT JOIN objets o ON o.type=e.objet_type AND o.code=e.objet "
                           "WHERE e.version=? ORDER BY e.objet_type, e.action, e.objet, e.conteneur", (v,)).fetchall()
        if mots_theme:
            evos = [e for e in evos if all(m in normaliser(e["commentaire"] or "").split() for m in mots_theme)]
        if not evos:
            continue
        md += ["## %s" % v, ""]
        corps += "<h2>%s</h2>" % _e(v)
        par_type = {}
        for e in evos:
            par_type.setdefault(e["objet_type"] or "autre", []).append(e)
        for typ, liste in par_type.items():
            lignes = []
            for e in liste:
                detail = ""
                if e["attribut"]:
                    detail = "%s : %s -> %s" % (e["attribut"], e["avant"] if e["avant"] is not None else "vide",
                                                e["apres"] if e["apres"] is not None else "vide")
                lignes.append([e["objet"], e["libelle"] or "", e["conteneur"] or "", noms_action.get(e["action"], e["action"]),
                               detail, e["commentaire"] or ""])
            total += len(lignes)
            cols = ["Objet", "Libellé", "Dans", "Action", "Détail", "Commentaire"]
            md += ["### %s (%d)" % (typ, len(lignes)), "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
            md += ["| " + " | ".join(str(c).replace("|", "/") for c in l) + " |" for l in lignes] + [""]
            corps += "<h3>%s (%d)</h3>" % (_e(typ), len(lignes)) + _table(cols, lignes)
    if not total:
        md.append("Aucune évolution sur cette période.")
        corps += "<p>Aucune évolution sur cette période.</p>"
    d = _sortie(dossier, "note-evolution")
    nom = "note_%s_%s%s" % (slug(retenues[0]), slug(retenues[-1]), "_" + slug(theme) if theme else "")
    f1 = os.path.join(d, nom + ".md")
    ecrire_texte(f1, "\n".join(md))
    f2 = os.path.join(d, nom + ".html")
    ecrire_texte(f2, _page(md[0][2:], corps))
    con.close()
    return {"resume": "%d évolution(s) sur %s." % (total, ", ".join(retenues)), "fichiers": [_rel(dossier, f2), _rel(dossier, f1)]}


# -------------------------------------------------------------- validateur de fichier
OUI = {"o", "oui", "1", "x", "y", "yes", "true", "vrai", "obligatoire"}


def _controle_format(fmt, valeur):
    f = normaliser(fmt)
    if not f or valeur == "":
        return None
    if re.match(r"^(n|num|numerique|number|int|integer|entier|decimal|dec)\b", f):
        if not re.fullmatch(r"[+-]?\d+([.,]\d+)?", valeur):
            return "valeur non numérique"
    elif re.match(r"^(d|date|dt)\b", f):
        if not re.fullmatch(r"\d{8}|\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}", valeur):
            return "date non reconnue"
    return None


def valider_fichier(dossier, fichier=None, conteneur=None, **_):
    """Controle un fichier de donnees (CSV ou Excel) contre la specification."""
    if not fichier:
        raise ValueError("Indique le fichier à contrôler.")
    chemin = fichier if os.path.isabs(fichier) else os.path.join(dossier, fichier)
    if not os.path.exists(chemin):
        raise ValueError("Fichier introuvable : %s" % chemin)
    con = _base(dossier)
    feuille = tableur.lire(chemin)[0]["lignes"]
    if not feuille:
        raise ValueError("Fichier vide.")
    entete, lignes = feuille[0], feuille[1:]
    types_conteneurs = [r[0] for r in con.execute("SELECT DISTINCT conteneur_type FROM presences")]
    specs, inconnues = {}, []
    for i, col in enumerate(entete):
        c = normaliser(col).replace(" ", "")
        cand = [o for o in con.execute("SELECT * FROM objets WHERE domaine IS NOT NULL OR longueur IS NOT NULL OR format IS NOT NULL "
                                       "OR type NOT IN (%s)" % ",".join("?" * len(types_conteneurs) or "''"), types_conteneurs)
                if normaliser(o["code"]).replace(" ", "") == c]
        if not cand:
            inconnues.append(col)
            continue
        o = cand[0]
        oblig = None
        if conteneur:
            r = con.execute("SELECT obligatoire, statut FROM presences WHERE conteneur=? AND objet=?", (conteneur, o["code"])).fetchone()
            if r is None:
                inconnues.append("%s (absente de %s)" % (col, conteneur))
            else:
                oblig = r["obligatoire"]
        valeurs = set(r[0] for r in con.execute("SELECT code FROM valeurs WHERE domaine=? AND statut<>'HS'", (o["domaine"],))) if o["domaine"] else None
        specs[i] = dict(objet=o, obligatoire=normaliser(oblig if oblig is not None else o["obligatoire"]) in OUI, valeurs=valeurs)
    manquantes = []
    if conteneur:
        presentes = set(s["objet"]["code"] for s in specs.values())
        manquantes = [r[0] for r in con.execute("SELECT objet FROM presences WHERE conteneur=? AND statut<>'HS' ORDER BY CAST(ordre AS INTEGER)", (conteneur,))
                      if r[0] not in presentes]
    erreurs = []
    for n, l in enumerate(lignes, 2):
        for i, s in specs.items():
            v = (l[i] if i < len(l) else "").strip()
            o = s["objet"]
            if v == "":
                if s["obligatoire"]:
                    erreurs.append([n, o["code"], "", "obligatoire mais vide"])
                continue
            if o["longueur"] and str(o["longueur"]).isdigit() and len(v) > int(o["longueur"]):
                erreurs.append([n, o["code"], v, "trop long : %d caractères pour %s autorisés" % (len(v), o["longueur"])])
            pb = _controle_format(o["format"], v)
            if pb:
                erreurs.append([n, o["code"], v, pb + " (format %s)" % o["format"]])
            if s["valeurs"] is not None and s["valeurs"] and v not in s["valeurs"]:
                erreurs.append([n, o["code"], v, "valeur hors du domaine %s" % o["domaine"]])
            if o["statut"] == "HS" and v:
                erreurs.append([n, o["code"], v, "donnée supprimée (HS) mais renseignée"])
    corps = '<div class="chiffres"><div><b>%d</b>lignes contrôlées</div><div><b>%d</b>colonnes reconnues</div><div><b>%d</b>écarts</div></div>' % (
        len(lignes), len(specs), len(erreurs))
    if inconnues:
        corps += "<h2>Colonnes non reconnues</h2><p>%s</p>" % _e(", ".join(inconnues))
    if manquantes:
        corps += "<h2>Données attendues dans %s mais absentes du fichier</h2><p>%s</p>" % (_e(conteneur), _e(", ".join(manquantes)))
    corps += "<h2>Écarts</h2>" + (_table(["Ligne", "Donnée", "Valeur", "Problème"], erreurs[:2000]) if erreurs else "<p>Aucun écart.</p>")
    if len(erreurs) > 2000:
        corps += "<p>Seuls les 2000 premiers écarts sont affichés. La liste complète est dans le CSV.</p>"
    d = _sortie(dossier, "validateur-fichier")
    nom = slug(os.path.splitext(os.path.basename(chemin))[0])
    f1 = os.path.join(d, "controle_%s.html" % nom)
    ecrire_texte(f1, _page("Contrôle de %s" % os.path.basename(chemin), corps))
    f2 = os.path.join(d, "controle_%s.csv" % nom)
    with open(f2, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["ligne", "donnee", "valeur", "probleme"])
        w.writerows(erreurs)
    con.close()
    return {"resume": "%d ligne(s), %d colonne(s) reconnue(s) sur %d, %d écart(s)." % (len(lignes), len(specs), len(entete), len(erreurs)),
            "fichiers": [_rel(dossier, f1), _rel(dossier, f2)]}


INTEGRES = {
    "rapport-coherence": rapport_coherence,
    "export-dictionnaire": export_dictionnaire,
    "note-evolution": note_evolution,
    "validateur-fichier": valider_fichier,
}


# ------------------------------------------------------------- outils sur mesure
def creer_outil(dossier, nom, besoin, format_attendu="", donnees="", skills=None, mode="agent"):
    """Prepare le dossier d'un outil sur mesure (skill local) a faire remplir par une IA."""
    ident = slug(nom).replace("_", "-")
    d = os.path.join(dossier, "tools", ident)
    os.makedirs(os.path.join(d, "scripts"), exist_ok=True)
    os.makedirs(os.path.join(d, "exemples"), exist_ok=True)
    fiche = {"nom": ident, "titre": nom, "besoin": besoin, "format_attendu": format_attendu,
             "donnees": donnees, "skills_complementaires": skills or [], "mode": mode, "etat": "a_construire",
             "parametres": [], "commande": "scripts/run.py"}
    ecrire_json(os.path.join(d, "outil.json"), fiche)
    return fiche


def lister_outils(dossier, racine_depot):
    """Outils integres du depot + outils sur mesure du projet."""
    res = []
    d_integres = os.path.join(racine_depot, "tools")
    for nom in sorted(os.listdir(d_integres)) if os.path.isdir(d_integres) else []:
        f = lire_json(os.path.join(d_integres, nom, "outil.json"))
        if f:
            f["origine"] = "integre"
            res.append(f)
    d_projet = os.path.join(dossier, "tools")
    for nom in sorted(os.listdir(d_projet)) if os.path.isdir(d_projet) else []:
        f = lire_json(os.path.join(d_projet, nom, "outil.json"))
        if f:
            f["origine"] = "projet"
            f["pret"] = os.path.exists(os.path.join(d_projet, nom, f.get("commande") or "scripts/run.py"))
            res.append(f)
    for f in res:
        ds = os.path.join(dossier, "sorties", f["nom"])
        f["sorties"] = sorted(_rel(dossier, os.path.join(ds, x)) for x in os.listdir(ds)) if os.path.isdir(ds) else []
    return res
