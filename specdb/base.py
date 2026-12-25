"""Format commun specdb : schema SQLite et petits utilitaires partages.

Aucune dependance hors bibliotheque standard.
"""
import json
import os
import re
import sqlite3
import unicodedata

VERSION_FORMAT = "2"

SCHEMA = """
CREATE TABLE meta(cle TEXT PRIMARY KEY, valeur TEXT);
CREATE TABLE versions(code TEXT PRIMARY KEY, ordre INTEGER);
CREATE TABLE objets(
  type TEXT NOT NULL, code TEXT NOT NULL,
  libelle TEXT, description TEXT, commentaire TEXT,
  format TEXT, longueur TEXT, obligatoire TEXT, domaine TEXT,
  statut TEXT DEFAULT 'ACTIF',
  depuis TEXT, depuis_certain INTEGER DEFAULT 1,
  supprime_en TEXT, supprime_certain INTEGER DEFAULT 1,
  url TEXT, source TEXT, extra TEXT,
  PRIMARY KEY(type, code));
CREATE TABLE presences(
  conteneur_type TEXT, conteneur TEXT, objet_type TEXT, objet TEXT,
  ordre TEXT, obligatoire TEXT, commentaire TEXT,
  statut TEXT DEFAULT 'ACTIF',
  depuis TEXT, depuis_certain INTEGER DEFAULT 1,
  supprime_en TEXT, supprime_certain INTEGER DEFAULT 1,
  PRIMARY KEY(conteneur_type, conteneur, objet_type, objet));
CREATE TABLE valeurs(
  domaine TEXT, code TEXT, libelle TEXT, ordre TEXT,
  statut TEXT DEFAULT 'ACTIF', depuis TEXT, supprime_en TEXT,
  PRIMARY KEY(domaine, code));
CREATE TABLE relations(
  nature TEXT, de_type TEXT, de TEXT, vers_type TEXT, vers TEXT,
  champs TEXT, cardinalite TEXT, certitude TEXT DEFAULT 'sur', commentaire TEXT);
CREATE TABLE evolutions(
  version TEXT, objet_type TEXT, objet TEXT, conteneur TEXT,
  action TEXT, attribut TEXT, avant TEXT, apres TEXT, commentaire TEXT);
CREATE TABLE documents(
  id INTEGER PRIMARY KEY, chemin TEXT, type TEXT, niveau TEXT, description TEXT);
CREATE TABLE passages(
  id INTEGER PRIMARY KEY, document INTEGER, section TEXT, ordre INTEGER,
  type TEXT, texte TEXT, tableau TEXT);
CREATE TABLE faits(
  id INTEGER PRIMARY KEY, passage INTEGER, type TEXT, texte TEXT,
  citation TEXT, concerne TEXT, statut TEXT DEFAULT 'a_valider');
CREATE TABLE questions(
  id INTEGER PRIMARY KEY, fait INTEGER, question TEXT, reponse TEXT);
CREATE TABLE vocabulaire(terme TEXT, equivalent TEXT, type TEXT);
CREATE TABLE correspondances(
  nom TEXT, de TEXT, vers TEXT, condition TEXT, commentaire TEXT, domaine TEXT, source TEXT);
CREATE TABLE divergences(
  objet_type TEXT, objet TEXT, attribut TEXT,
  valeur TEXT, source TEXT, niveau TEXT,
  autre_valeur TEXT, autre_source TEXT, autre_niveau TEXT);
CREATE TABLE anomalies(
  niveau TEXT, categorie TEXT, objet_type TEXT, objet TEXT, message TEXT);
CREATE INDEX i_pres_objet ON presences(objet_type, objet);
CREATE INDEX i_evo_objet ON evolutions(objet_type, objet);
CREATE INDEX i_obj_domaine ON objets(domaine);
"""

# Colonnes reconnues par l'adaptateur (le reste part dans objets.extra)
COLS_OBJET = ["libelle", "description", "commentaire", "format", "longueur",
              "obligatoire", "domaine", "url", "source"]
COLS_PRESENCE = ["ordre", "obligatoire", "commentaire"]
COLS_VALEUR = ["libelle", "ordre"]


def creer_base(chemin):
    """Cree une base vide au format commun (ecrase l'existante)."""
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    if os.path.exists(chemin):
        os.remove(chemin)
    con = sqlite3.connect(chemin)
    con.executescript(SCHEMA)
    con.execute("INSERT INTO meta VALUES('format', ?)", (VERSION_FORMAT,))
    con.commit()
    return con


def ouvrir_lecture(chemin):
    """Ouvre une base SQLite en lecture seule (y compris sur un lecteur reseau)."""
    from urllib.parse import quote
    p = os.path.abspath(chemin).replace("\\", "/")
    con = None
    if not p.startswith("//"):
        try:
            con = sqlite3.connect("file://" + quote(p if p.startswith("/") else "/" + p, safe="/:") + "?mode=ro", uri=True)
            con.execute("SELECT 1 FROM sqlite_master LIMIT 1")
        except sqlite3.Error:
            con = None
    if con is None:
        # chemin que SQLite n'accepte pas en adresse (partage reseau...) : ouverture simple, ecriture interdite
        con = sqlite3.connect(chemin)
        con.execute("PRAGMA query_only = ON")
    con.row_factory = sqlite3.Row
    return con


def sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn")


def normaliser(texte):
    """minuscules, sans accents, ponctuation et _ - remplaces par des espaces."""
    if texte is None:
        return ""
    t = sans_accents(str(texte)).lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return t.strip()


def slug(texte, defaut="x"):
    s = normaliser(texte).replace(" ", "_")
    s = re.sub(r"_+", "_", s).strip("_")
    if not s:
        s = defaut
    if s[0].isdigit():
        s = "_" + s
    return s[:60]


def cle_version(code):
    """Cle de tri naturel : V2 < V10, 1.9 < 1.10."""
    morceaux = re.split(r"(\d+)", str(code))
    return [int(m) if m.isdigit() else m.lower() for m in morceaux]


def texte_ou_none(v):
    if v is None:
        return None
    if isinstance(v, float) and v == int(v):
        v = int(v)
    s = str(v).strip()
    return s if s != "" else None


def lire_json(chemin, defaut=None):
    if not os.path.exists(chemin):
        return defaut
    with open(chemin, "r", encoding="utf-8") as f:
        return json.load(f)


def ecrire_json(chemin, objet):
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(objet, f, ensure_ascii=False, indent=2)


def ecrire_texte(chemin, texte):
    os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
    with open(chemin, "w", encoding="utf-8", newline="\n") as f:
        f.write(texte)


def lire_texte(chemin, defaut=""):
    if not os.path.exists(chemin):
        return defaut
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(chemin, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    return defaut
