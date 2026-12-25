"""Fabrique le chatbot d'un projet : copie du moteur + base embarquee + configuration."""
import base64
import datetime
import json
import os
import shutil
import sqlite3

from .base import lire_json, ecrire_texte, ecrire_json

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOTEUR = os.path.join(RACINE, "chatbot")
FICHIERS = ["chatbot.js", "chatbot.css", "moteur.js", "lib/sqljs.js", "lib/minisearch.js",
            "lib/LICENCE-sqljs.txt", "lib/LICENCE-minisearch.txt"]

TYPES_DEFAUT = {
    "donnee": {"nom": "donnée", "pluriel": "données", "mots": ["donnee", "champ", "zone", "rubrique", "attribut", "colonne"]},
    "table": {"nom": "table", "pluriel": "tables", "mots": ["table", "entite"]},
    "bloc": {"nom": "bloc", "pluriel": "blocs", "mots": ["bloc", "segment"]},
    "domaine": {"nom": "domaine de valeurs", "pluriel": "domaines", "mots": ["domaine", "ddv", "liste de valeurs", "nomenclature"]},
    "regle": {"nom": "règle de gestion", "pluriel": "règles de gestion", "mots": ["regle", "rg", "regle de gestion"]},
}

CSP = ("default-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval' data: blob:; "
       "connect-src 'self' data: blob:; img-src 'self' data:")

PAGE = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="%(csp)s">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(titre)s</title>
<style>body{margin:0;background:#e9eef3;font-family:"Segoe UI",system-ui,Arial,sans-serif}</style>
</head><body>
<script src="chatbot.js" data-plein defer></script>
</body></html>
"""

PAGE_TESTS = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="%(csp)s">
<title>Tests - %(titre)s</title>
<style>
body{font-family:"Segoe UI",system-ui,Arial,sans-serif;margin:24px;color:#1c2733}
table{border-collapse:collapse;width:100%%;font-size:13px}th,td{border:1px solid #d5dde6;padding:5px 8px;text-align:left;vertical-align:top}
th{background:#e8eef5}.ok{color:#17693b;font-weight:600}.ko{color:#b3261e;font-weight:600}tr.ko td{background:#fdf1f0}
</style></head><body>
<h1>Tests du chatbot</h1><p id="bilan">Chargement...</p>
<table><thead><tr><th>#</th><th>Question</th><th>Résultat</th><th>Écarts</th><th>Réponse obtenue</th></tr></thead><tbody id="corps"></tbody></table>
<script src="config.js"></script><script src="data.js"></script><script src="cas.js"></script>
<script src="lib/sqljs.js"></script><script src="lib/minisearch.js"></script><script src="moteur.js"></script>
<script>
initSqlJs().then(function (SQL) {
  var bin = atob(SPECDB_DATA.base64), o = new Uint8Array(bin.length);
  for (var i = 0; i < bin.length; i++) o[i] = bin.charCodeAt(i);
  var m = SpecdbMoteur.creer({ SQL: SQL, MiniSearch: MiniSearch, base: o, config: SPECDB_CONFIG });
  var ok = 0, corps = document.getElementById('corps');
  SPECDB_CAS.forEach(function (c) {
    var r = m.evaluer(c); if (r.ok) ok++;
    var tr = document.createElement('tr'); tr.className = r.ok ? '' : 'ko';
    [c.id, c.question, r.ok ? 'OK' : 'KO', r.problemes.join(' ; '), r.reponse.texte.slice(0, 300)].forEach(function (v, n) {
      var td = document.createElement('td'); td.textContent = v; if (n === 2) td.className = r.ok ? 'ok' : 'ko'; tr.appendChild(td);
    });
    corps.appendChild(tr);
  });
  document.getElementById('bilan').textContent = ok + ' / ' + SPECDB_CAS.length + ' cas réussis';
});
</script></body></html>
"""


def config_par_defaut(dossier):
    """Configuration de depart, deduite de la base : a completer dans config.json."""
    p = lire_json(os.path.join(dossier, "projet.json"), {}) or {}
    con = sqlite3.connect(os.path.join(dossier, "base", "spec.sqlite"))
    types = {}
    for (t,) in con.execute("SELECT DISTINCT type FROM objets"):
        types[t] = dict(TYPES_DEFAUT.get(t, {"nom": t, "pluriel": t + "s", "mots": [t]}))
    for (t,) in con.execute("SELECT DISTINCT conteneur_type FROM presences"):
        types.setdefault(t, {"nom": t, "pluriel": t + "s", "mots": [t]})["conteneur"] = True
    exemples = []
    r = con.execute("SELECT code FROM objets WHERE longueur IS NOT NULL LIMIT 1").fetchone()
    if r:
        exemples.append("Longueur de %s ?" % r[0])
    r = con.execute("SELECT objet FROM presences LIMIT 1").fetchone()
    if r:
        exemples.append("Dans quelles tables est %s ?" % r[0])
    r = con.execute("SELECT domaine FROM valeurs LIMIT 1").fetchone()
    if r:
        exemples.append("Valeurs de %s" % r[0])
    r = con.execute("SELECT code FROM versions ORDER BY ordre DESC LIMIT 1").fetchone()
    if r:
        exemples.append("Qu'est-ce qui a changé en %s ?" % r[0])
    con.close()
    return {"titre": p.get("nom") or "Spécifications",
            "accueil": "Pose une question sur les spécifications : format, version de création, présence, valeurs, évolutions.",
            "types": types, "synonymes": {}, "exemples": exemples, "intentions": []}


def generer(dossier):
    base = os.path.join(dossier, "base", "spec.sqlite")
    if not os.path.exists(base):
        raise ValueError("La base du projet n'existe pas encore : construis-la d'abord.")
    cible = os.path.join(dossier, "chatbot")
    os.makedirs(os.path.join(cible, "lib"), exist_ok=True)
    for f in FICHIERS:
        shutil.copyfile(os.path.join(MOTEUR, f), os.path.join(cible, f))
    chemin_cfg = os.path.join(dossier, "config.json")
    config = lire_json(chemin_cfg)
    if config is None:
        config = config_par_defaut(dossier)
        ecrire_json(chemin_cfg, config)
    with open(base, "rb") as f:
        octets = f.read()
    maintenant = datetime.datetime.now().strftime("%d/%m/%Y")
    ecrire_texte(os.path.join(cible, "data.js"),
                 "window.SPECDB_DATA = " + json.dumps({"genere": maintenant, "base64": base64.b64encode(octets).decode("ascii")}) + ";\n")
    ecrire_texte(os.path.join(cible, "config.js"),
                 "window.SPECDB_CONFIG = " + json.dumps(config, ensure_ascii=False, indent=1) + ";\n")
    cas = lire_json(os.path.join(dossier, "tests", "cas.json"), []) or []
    ecrire_texte(os.path.join(cible, "cas.js"), "window.SPECDB_CAS = " + json.dumps(cas, ensure_ascii=False) + ";\n")
    titre = config.get("titre") or "Spécifications"
    ecrire_texte(os.path.join(cible, "index.html"), PAGE % {"csp": CSP, "titre": titre})
    ecrire_texte(os.path.join(cible, "tests.html"), PAGE_TESTS % {"csp": CSP, "titre": titre})
    ecrire_texte(os.path.join(cible, "LISEZMOI.txt"),
                 "Chatbot documentaire genere par specdb le %s.\n\n"
                 "- Essai : ouvrir index.html (double-clic).\n"
                 "- Tests : ouvrir tests.html.\n"
                 "- Mise en ligne : copier ce dossier sur le serveur, puis ajouter dans une page :\n"
                 '    <script src="CHEMIN/chatbot/chatbot.js" defer></script>\n'
                 "- Tout est local : aucun appel vers internet, aucune IA.\n" % maintenant)
    return {"dossier": cible, "taille_base": len(octets), "nb_cas": len(cas)}
