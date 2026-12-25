"""Gestion d'un projet : sources, base intermediaire, construction de la base commune."""
import json
import os
import re
import shutil
import sqlite3

from . import lire_db_existante, controles
from .base import (lire_json, ecrire_json, slug, normaliser, ouvrir_lecture)
from .inspecter_db import ecrire_inspection
from .lecteurs import tableur, texte

EXT_TABLEUR = (".csv", ".xlsx", ".xlsm", ".tsv")
EXT_TEXTE = (".docx", ".md", ".txt")
TAILLE_PASSAGE = 1200


def chemin_projet(racine, nom):
    return os.path.join(racine, slug(nom))


def lister(racine):
    res = []
    if not os.path.isdir(racine):
        return res
    for d in sorted(os.listdir(racine)):
        p = lire_json(os.path.join(racine, d, "projet.json"))
        if p:
            res.append(p)
    return res


def creer(racine, nom, description=""):
    dossier = chemin_projet(racine, nom)
    if os.path.exists(os.path.join(dossier, "projet.json")):
        raise ValueError("Le projet '%s' existe deja." % slug(nom))
    for d in ("sources", "base", "tests", "tools"):
        os.makedirs(os.path.join(dossier, d), exist_ok=True)
    p = {"id": slug(nom), "nom": nom, "description": description, "base_source": None, "sources": []}
    ecrire_json(os.path.join(dossier, "projet.json"), p)
    return p


def charger(dossier):
    p = lire_json(os.path.join(dossier, "projet.json"))
    if p is None:
        raise ValueError("Projet introuvable : %s" % dossier)
    return p


def enregistrer(dossier, p):
    ecrire_json(os.path.join(dossier, "projet.json"), p)


def ajouter_source(dossier, nom_fichier, contenu, description="", niveau="reference", ligne_entete=None):
    p = charger(dossier)
    nom_fichier = os.path.basename(nom_fichier.replace("\\", "/"))
    with open(os.path.join(dossier, "sources", nom_fichier), "wb") as f:
        f.write(contenu)
    p["sources"] = [s for s in p["sources"] if s["fichier"] != nom_fichier]
    p["sources"].append({"fichier": nom_fichier, "description": description, "niveau": niveau,
                         "ligne_entete": ligne_entete})
    enregistrer(dossier, p)
    return p


def retirer_source(dossier, nom_fichier):
    p = charger(dossier)
    p["sources"] = [s for s in p["sources"] if s["fichier"] != nom_fichier]
    enregistrer(dossier, p)
    f = os.path.join(dossier, "sources", os.path.basename(nom_fichier))
    if os.path.exists(f):
        os.remove(f)
    return p


def definir_base_source(dossier, chemin):
    p = charger(dossier)
    if chemin and not os.path.exists(chemin):
        raise ValueError("Fichier introuvable : %s" % chemin)
    p["base_source"] = chemin or None
    enregistrer(dossier, p)
    return p


# --------------------------------------------------------------- base intermediaire
def _ligne_entete(lignes):
    debut = lignes[:15]
    if not debut:
        return 0
    # on compte les valeurs distinctes : un titre fusionne sur toute la largeur n'en a qu'une
    maxi = max(len(set(c for c in l if c)) for l in debut)
    for i, l in enumerate(debut):
        n = len(set(c for c in l if c))
        if n >= 2 and n >= 0.6 * maxi:
            return i
    return 0


def _colonnes(entete):
    noms, vus = [], {}
    for i, c in enumerate(entete):
        n = slug(c, "col_%d" % (i + 1)) if c else "col_%d" % (i + 1)
        if n in vus or n in ("_ligne",):
            vus[n] = vus.get(n, 1) + 1
            n = "%s_%d" % (n, vus[n])
        vus.setdefault(n, 1)
        noms.append(n)
    return noms


def _creer_table(con, nom, lignes, i_entete, fichier, feuille, section):
    if len(lignes) <= i_entete:
        return None
    entete = lignes[i_entete]
    largeur = max(len(l) for l in lignes[i_entete:])
    entete = list(entete) + [""] * (largeur - len(entete))
    cols = _colonnes(entete)
    base, n = nom, 1
    while con.execute("SELECT 1 FROM sqlite_master WHERE name=?", (nom,)).fetchone():
        n += 1
        nom = "%s_%d" % (base, n)
    con.execute('CREATE TABLE "%s" (%s, "_ligne" INTEGER)' % (nom, ", ".join('"%s" TEXT' % c for c in cols)))
    marques = ",".join("?" * (len(cols) + 1))
    for j, l in enumerate(lignes[i_entete + 1:]):
        l = list(l) + [""] * (largeur - len(l))
        con.execute('INSERT INTO "%s" VALUES(%s)' % (nom, marques),
                    [(c if c != "" else None) for c in l[:largeur]] + [i_entete + 2 + j])
    con.execute("INSERT INTO _tables VALUES(?,?,?,?,?,?)",
                (nom, fichier, feuille, section, json.dumps(dict(zip(cols, entete)), ensure_ascii=False),
                 len(lignes) - i_entete - 1))
    return nom


def _rendu_tableau(lignes, maxi=30):
    return "\n".join(" | ".join(c.replace("\n", " ") for c in l) for l in lignes[:maxi])


def construire_intermediaire(dossier):
    """Lit tous les fichiers sources et les range dans base/sources.sqlite."""
    p = charger(dossier)
    cible = os.path.join(dossier, "base", "sources.sqlite")
    os.makedirs(os.path.dirname(cible), exist_ok=True)
    if os.path.exists(cible):
        os.remove(cible)
    con = sqlite3.connect(cible)
    con.executescript("""
      CREATE TABLE _tables(nom TEXT, fichier TEXT, feuille TEXT, section TEXT, colonnes TEXT, nb_lignes INTEGER);
      CREATE TABLE _documents(id INTEGER PRIMARY KEY, chemin TEXT, type TEXT, niveau TEXT, description TEXT);
      CREATE TABLE _passages(id INTEGER PRIMARY KEY, document INTEGER, section TEXT, ordre INTEGER,
                             type TEXT, texte TEXT, tableau TEXT);""")
    erreurs = []
    for s in p["sources"]:
        chemin = os.path.join(dossier, "sources", s["fichier"])
        racine_nom = slug(os.path.splitext(s["fichier"])[0])
        ext = os.path.splitext(s["fichier"])[1].lower()
        try:
            if ext in EXT_TABLEUR:
                for f in tableur.lire(chemin):
                    if not f["lignes"]:
                        continue
                    ie = (int(s["ligne_entete"]) - 1) if s.get("ligne_entete") else _ligne_entete(f["lignes"])
                    nom = racine_nom + ("__" + slug(f["nom"]) if f["nom"] else "")
                    _creer_table(con, nom, f["lignes"], ie, s["fichier"], f["nom"], None)
            elif ext in EXT_TEXTE:
                _charger_document(con, s, chemin, racine_nom)
            else:
                erreurs.append("%s : type de fichier non pris en charge." % s["fichier"])
        except Exception as e:  # un fichier illisible ne doit pas bloquer les autres
            erreurs.append("%s : lecture impossible (%s)." % (s["fichier"], e))
    con.commit()
    con.close()
    return erreurs


def _charger_document(con, s, chemin, racine_nom):
    blocs = texte.lire(chemin)
    cur = con.execute("INSERT INTO _documents(chemin, type, niveau, description) VALUES(?,?,?,?)",
                      (s["fichier"], os.path.splitext(s["fichier"])[1].lstrip(".").lower(),
                       s.get("niveau"), s.get("description")))
    doc = cur.lastrowid
    titres = []
    tampon = []
    ordre = [0]
    nb_tab = [0]

    def section():
        return " > ".join(t for t in titres if t)

    def vider():
        if tampon:
            ordre[0] += 1
            con.execute("INSERT INTO _passages(document, section, ordre, type, texte) VALUES(?,?,?,?,?)",
                        (doc, section(), ordre[0], "texte", "\n".join(tampon)))
            tampon[:] = []

    for b in blocs:
        if b["type"] == "titre":
            vider()
            n = b["niveau"]
            titres[:] = (titres + [""] * n)[: n - 1] + [b["texte"]]
        elif b["type"] == "texte":
            if sum(len(t) for t in tampon) + len(b["texte"]) > TAILLE_PASSAGE:
                vider()
            tampon.append(b["texte"])
        else:
            vider()
            lignes = b["lignes"]
            largeur = max(len(l) for l in lignes)
            ordre[0] += 1
            if largeur < 2 or len(lignes) < 2:
                # tableau de mise en page : traite comme du texte
                con.execute("INSERT INTO _passages(document, section, ordre, type, texte) VALUES(?,?,?,?,?)",
                            (doc, section(), ordre[0], "texte", "\n".join(" ".join(l) for l in lignes)))
                continue
            nb_tab[0] += 1
            nom = _creer_table(con, "%s__tableau_%d" % (racine_nom, nb_tab[0]), lignes, 0,
                               s["fichier"], None, section())
            con.execute("INSERT INTO _passages(document, section, ordre, type, texte, tableau) VALUES(?,?,?,?,?,?)",
                        (doc, section(), ordre[0], "tableau", _rendu_tableau(lignes), nom))
    vider()


def analyser(dossier):
    """Reconstruit la base intermediaire si besoin, puis ecrit inspection.md."""
    p = charger(dossier)
    erreurs = []
    if p["sources"]:
        erreurs = construire_intermediaire(dossier)
    src = lire_db_existante.chemin_source(dossier)
    if not os.path.exists(src):
        raise ValueError("Aucune source a analyser : ajoute des fichiers ou indique une base existante.")
    insp = ecrire_inspection(src, dossier)
    _ecrire_passages(dossier)
    return {"erreurs": erreurs, "tables": [{"nom": t["nom"], "nb_lignes": t["nb_lignes"],
                                            "colonnes": [c["nom"] for c in t["colonnes"]],
                                            "exemples": t["exemples"][:3]}
                                           for t in insp["tables"]]}


def _ecrire_passages(dossier):
    """Ecrit passages.md : les passages de texte numerotes, pour l'extraction des faits."""
    inter = os.path.join(dossier, "base", "sources.sqlite")
    cible = os.path.join(dossier, "passages.md")
    if not os.path.exists(inter):
        return
    con = ouvrir_lecture(inter)
    lignes = ["# Passages de texte du projet", "",
              "Chaque passage porte un numero : c'est lui qu'il faut citer dans faits.json.", ""]
    n = 0
    for r in con.execute("SELECT p.id, d.chemin, p.section, p.type, p.texte FROM _passages p "
                         "JOIN _documents d ON d.id = p.document ORDER BY p.id"):
        n += 1
        lignes += ["## Passage %d (%s)" % (r[0], r[3]), "", "Source : %s - %s" % (r[1], r[2] or "sans titre"), "", r[4], ""]
    con.close()
    if n:
        with open(cible, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lignes))
    elif os.path.exists(cible):
        os.remove(cible)


# ------------------------------------------------------------------- construction
def _copier_textes(dossier, dst):
    inter = os.path.join(dossier, "base", "sources.sqlite")
    if not os.path.exists(inter):
        return
    src = ouvrir_lecture(inter)
    try:
        for r in src.execute("SELECT id, chemin, type, niveau, description FROM _documents"):
            dst.execute("INSERT INTO documents VALUES(?,?,?,?,?)", tuple(r))
        for r in src.execute("SELECT id, document, section, ordre, type, texte, tableau FROM _passages"):
            dst.execute("INSERT INTO passages VALUES(?,?,?,?,?,?,?)", tuple(r))
    except sqlite3.OperationalError:
        pass
    finally:
        src.close()


def _compact(t):
    return re.sub(r"\s+", " ", normaliser(t))


def importer_faits(dossier, dst):
    """Charge faits.json en verifiant que chaque citation existe mot pour mot dans son passage."""
    faits = lire_json(os.path.join(dossier, "faits.json"))
    rejets = []
    if not faits:
        return rejets
    for i, f in enumerate(faits):
        r = dst.execute("SELECT texte FROM passages WHERE id=?", (f.get("passage"),)).fetchone()
        citation = f.get("citation") or ""
        if r is None:
            rejets.append("Fait %d : passage %s inconnu." % (i + 1, f.get("passage")))
            continue
        if not citation or _compact(citation) not in _compact(r[0]):
            rejets.append("Fait %d : citation introuvable dans le passage %s." % (i + 1, f.get("passage")))
            continue
        cur = dst.execute("INSERT INTO faits(passage, type, texte, citation, concerne, statut) VALUES(?,?,?,?,?,?)",
                          (f["passage"], f.get("type") or "fait", f.get("texte"), citation,
                           json.dumps(f.get("concerne") or [], ensure_ascii=False), f.get("statut") or "a_valider"))
        for q in f.get("questions") or []:
            if isinstance(q, str):
                q = {"question": q, "reponse": f.get("texte")}
            dst.execute("INSERT INTO questions(fait, question, reponse) VALUES(?,?,?)",
                        (cur.lastrowid, q.get("question"), q.get("reponse") or f.get("texte")))
    for r in rejets:
        dst.execute("INSERT INTO anomalies VALUES('erreur','fait_rejete',NULL,NULL,?)", (r,))
    return rejets


def resume(dst):
    c = {}
    for typ, n in dst.execute("SELECT type, COUNT(*) FROM objets GROUP BY type ORDER BY 2 DESC"):
        c["objets:" + typ] = n
    for t in ("presences", "valeurs", "relations", "evolutions", "versions", "documents", "passages",
              "faits", "questions", "vocabulaire", "correspondances", "divergences"):
        c[t] = dst.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
    c["objets_hs"] = dst.execute("SELECT COUNT(*) FROM objets WHERE statut='HS'").fetchone()[0]
    anomalies = [dict(niveau=r[0], categorie=r[1], objet_type=r[2], objet=r[3], message=r[4])
                 for r in dst.execute("SELECT * FROM anomalies ORDER BY CASE niveau WHEN 'erreur' THEN 0 "
                                      "WHEN 'avertissement' THEN 1 ELSE 2 END, categorie")]
    return {"compte": c, "anomalies": anomalies}


def construire(dossier):
    """Chaine complete : sources -> base commune -> controles. Renvoie un resume."""
    p = charger(dossier)
    if p["sources"]:
        construire_intermediaire(dossier)
    dst = lire_db_existante.construire(dossier)
    try:
        _copier_textes(dossier, dst)
        importer_faits(dossier, dst)
        for v in (lire_json(os.path.join(dossier, "vocabulaire.json")) or []):
            dst.execute("INSERT INTO vocabulaire VALUES(?,?,?)", (v.get("terme"), v.get("equivalent"), v.get("type")))
        dst.execute("INSERT OR REPLACE INTO meta VALUES('projet', ?)", (p.get("nom") or p["id"],))
        controles.controler(dst)
        dst.commit()
        res = resume(dst)
    finally:
        dst.close()
    return res


def supprimer_sorties(dossier):
    for d in ("chatbot",):
        shutil.rmtree(os.path.join(dossier, d), ignore_errors=True)
