"""Decrit n'importe quelle base SQLite dans un fichier lisible (inspection.md).

Sert a preparer la correspondance vers le format commun, a la main ou par une IA.
Ne modifie jamais la base inspectee.
"""
from .base import ouvrir_lecture, ecrire_texte, ecrire_json

MAX_DISTINCT = 20
NB_EXEMPLES = 5


def _court(v, n=80):
    if v is None:
        return ""
    s = str(v).replace("\n", " ").replace("|", "/")
    return s if len(s) <= n else s[: n - 1] + "..."


def _q(nom):
    return '"' + nom.replace('"', '""') + '"'


def inspecter(chemin_db):
    con = ouvrir_lecture(chemin_db)
    tables = []
    noms = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','view') "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    for nom in noms:
        cols = [dict(nom=r[1], type=r[2] or "", cle=bool(r[5]))
                for r in con.execute("PRAGMA table_info(%s)" % _q(nom))]
        try:
            nb = con.execute("SELECT COUNT(*) FROM %s" % _q(nom)).fetchone()[0]
        except Exception:
            nb = None
        exemples = []
        try:
            for r in con.execute("SELECT * FROM %s LIMIT %d" % (_q(nom), NB_EXEMPLES)):
                exemples.append([_court(v, 40) for v in r])
        except Exception:
            pass
        for c in cols:
            c["valeurs"] = None
            try:
                rs = con.execute(
                    "SELECT %s, COUNT(*) FROM %s GROUP BY 1 ORDER BY 2 DESC LIMIT %d"
                    % (_q(c["nom"]), _q(nom), MAX_DISTINCT + 1)).fetchall()
                if len(rs) <= MAX_DISTINCT and nb and nb > len(rs):
                    c["valeurs"] = [[_court(v, 30) if v is not None else None, n] for v, n in rs]
            except Exception:
                pass
        cles = []
        try:
            for r in con.execute("PRAGMA foreign_key_list(%s)" % _q(nom)):
                cles.append(dict(colonne=r[3], table=r[2], vers=r[4]))
        except Exception:
            pass
        tables.append(dict(nom=nom, nb_lignes=nb, colonnes=cols, exemples=exemples, cles_etrangeres=cles))
    con.close()
    return dict(base=chemin_db, tables=tables)


def en_markdown(insp):
    l = ["# Inspection de la base", "",
         "Base : `%s`" % insp["base"], "",
         "%d tables ou vues." % len(insp["tables"]), ""]
    for t in insp["tables"]:
        l += ["## %s" % t["nom"], "", "%s lignes." % ("?" if t["nb_lignes"] is None else t["nb_lignes"]), "",
              "| Colonne | Type | Cle | Valeurs distinctes (si 20 au plus) |", "|---|---|---|---|"]
        for c in t["colonnes"]:
            vals = ""
            if c["valeurs"] is not None:
                vals = ", ".join("`%s` (%d)" % ("vide" if v in (None, "") else v, n) for v, n in c["valeurs"])
            l.append("| %s | %s | %s | %s |" % (c["nom"], c["type"], "oui" if c["cle"] else "", vals))
        if t["cles_etrangeres"]:
            l += ["", "Cles etrangeres : " + ", ".join(
                "%s -> %s.%s" % (k["colonne"], k["table"], k["vers"]) for k in t["cles_etrangeres"])]
        if t["exemples"]:
            noms = [c["nom"] for c in t["colonnes"]]
            l += ["", "Exemples :", "", "| " + " | ".join(noms) + " |", "|" + "---|" * len(noms)]
            for e in t["exemples"]:
                l.append("| " + " | ".join(e) + " |")
        l.append("")
    return "\n".join(l)


def ecrire_inspection(chemin_db, dossier):
    insp = inspecter(chemin_db)
    ecrire_json(dossier + "/inspection.json", insp)
    ecrire_texte(dossier + "/inspection.md", en_markdown(insp))
    return insp
