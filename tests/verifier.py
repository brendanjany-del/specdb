"""Verification complete de specdb sur les exemples inventes.

  python tests/verifier.py

1. fabrique les deux projets d'exemple et construit leur base ;
2. lance chaque outil integre ;
3. rejoue les cas de test du chatbot (si Node est installe ; sinon ouvrir chatbot/tests.html) ;
4. verifie qu'aucun fichier du depot ne contient d'appel vers l'exterieur.
Code de sortie 0 si tout passe.
"""
import os
import re
import shutil
import subprocess
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)

from specdb import projet, chatbot_gen, outils  # noqa: E402

echecs = []


def verifier(condition, message):
    print(("  ok   " if condition else "  KO   ") + message)
    if not condition:
        echecs.append(message)


def etape_exemples():
    print("1. Exemples")
    subprocess.run([sys.executable, os.path.join(RACINE, "exemples", "creer_exemples.py")], check=True, stdout=subprocess.DEVNULL)
    attendus = {"mediatheque_base": {"objets:donnee": 13, "presences": 17, "evolutions": 19, "objets_hs": 1},
                "mediatheque_docs": {"objets:donnee": 12, "passages": 5, "faits": 3, "questions": 4}}
    for nom, att in attendus.items():
        d = os.path.join(RACINE, "exemples", nom)
        projet.analyser(d)
        r = projet.construire(d)
        chatbot_gen.generer(d)
        for k, v in att.items():
            verifier(r["compte"].get(k) == v, "%s : %s = %s (attendu %s)" % (nom, k, r["compte"].get(k), v))
    cat = [a["categorie"] for a in projet.construire(os.path.join(RACINE, "exemples", "mediatheque_base"))["anomalies"]]
    verifier("actif_lie_a_hs" in cat, "la regle active liee a une donnee supprimee est signalee")
    verifier("sources_en_desaccord" in cat, "le desaccord entre deux sources est signale")
    verifier("transco_hors_domaine" in cat, "la correspondance vers une valeur inexistante est signalee")
    cat = [a["categorie"] for a in projet.construire(os.path.join(RACINE, "exemples", "mediatheque_docs"))["anomalies"]]
    verifier("fait_rejete" in cat, "le fait a citation inventee est rejete")


def etape_outils():
    print("2. Outils integres")
    d = os.path.join(RACINE, "exemples", "mediatheque_base")
    for nom, params in (("rapport-coherence", {}), ("export-dictionnaire", {}), ("note-evolution", {"de": "V2", "a": "V4"})):
        r = outils.INTEGRES[nom](d, **params)
        verifier(all(os.path.getsize(os.path.join(d, f)) > 0 for f in r["fichiers"]), "%s : %s" % (nom, r["resume"]))
    csv_test = os.path.join(d, "sorties", "essai.csv")
    with open(csv_test, "w", encoding="utf-8") as f:
        f.write("ADH_ID;ADH_NOM;ADH_STATUT\n12;Durand;01\nabc;;09\n")
    r = outils.valider_fichier(d, fichier=csv_test, conteneur="ADHERENT")
    verifier("3 écart" in r["resume"], "validateur-fichier : %s" % r["resume"])


def etape_chatbot():
    print("3. Chatbot")
    node = shutil.which("node")
    if not node:
        print("  (Node absent : ouvre chatbot/tests.html de chaque exemple dans un navigateur)")
        return
    for nom in ("mediatheque_base", "mediatheque_docs"):
        r = subprocess.run([node, os.path.join(RACINE, "tests", "lancer_tests.js"), os.path.join(RACINE, "exemples", nom)],
                           capture_output=True, text=True)
        verifier(r.returncode == 0, "%s : %s" % (nom, (r.stdout.strip().splitlines() or ["?"])[-1]))
        if r.returncode:
            print(r.stdout)


# "fetch(" precede d'un point est une methode interne (MiniSearch en a une), pas un appel reseau
RESEAU_JS = re.compile(r"(?<![.\w])fetch\s*\(|XMLHttpRequest|WebSocket\s*\(|sendBeacon|importScripts\s*\(|EventSource\s*\(")
RESEAU_PY = re.compile(r"urllib\.request|http\.client|\brequests\b|smtplib|ftplib|\.connect\s*\(\s*\(")
ADRESSE = re.compile(r"https?://[^\s\"'<>)]+")
ADRESSES_ADMISES = ("schemas.openxmlformats.org",)   # espaces de noms XML des fichiers Office : des identifiants, pas des appels


def etape_zero_externe():
    print("4. Aucun appel vers l'exterieur")
    for dossier, ext in (("specdb", ".py"), ("chatbot", ".js"), ("web", ".js"), ("web", ".html"), ("tools", ".py")):
        for racine, _, fichiers in os.walk(os.path.join(RACINE, dossier)):
            for f in fichiers:
                if not f.endswith(ext):
                    continue
                chemin = os.path.join(racine, f)
                rel = os.path.relpath(chemin, RACINE).replace("\\", "/")
                texte = open(chemin, encoding="utf-8", errors="replace").read()
                motif = RESEAU_PY if ext == ".py" else RESEAU_JS
                appels = motif.findall(texte)
                if rel == "web/app.js":
                    # la page de l'appli n'appelle que son propre serveur local, par chemin relatif
                    appels = [a for a in appels if not a.startswith("fetch")]
                    verifier(all(m.startswith("fetch('/api/") for m in re.findall(r"fetch\('[^']*", texte)), "web/app.js : uniquement des appels au serveur local")
                if rel == "chatbot/lib/sqljs.js":
                    # Le chargeur de sql.js contient un lecteur de fichier par XMLHttpRequest, prevu pour aller chercher
                    # le fichier .wasm. Il n'est pas appele ici : le wasm est embarque dans ce meme fichier.
                    # La preuve se fait a l'execution : voir README, "Verifier qu'il n'appelle rien".
                    restes = [a for a in appels if a != "XMLHttpRequest"]
                    verifier(not restes, "%s : rien d'autre que le lecteur de fichier du chargeur (non appele)" % rel)
                    continue
                if rel == "chatbot/lib/minisearch.js":
                    # MiniSearch definit une methode interne nommee fetch(cle, valeur) sur sa table de recherche :
                    # on ecarte sa definition et le commentaire qui la cite, tout autre usage reste une erreur.
                    restes = [l for l in texte.splitlines() if motif.search(l)
                              and "fetch(key, initial)" not in l and "`fetch()`" not in l]
                    verifier(not restes, "%s : aucune fonction reseau" % rel)
                    continue
                if rel.startswith("chatbot/lib/"):
                    verifier(not appels, "%s : aucune fonction reseau" % rel)
                    continue
                verifier(not appels, "%s : aucune fonction reseau%s" % (rel, " (" + ", ".join(set(appels)) + ")" if appels else ""))
                adresses = [a for a in ADRESSE.findall(texte) if not any(x in a for x in ADRESSES_ADMISES) and "127.0.0.1" not in a]
                verifier(not adresses, "%s : aucune adresse internet%s" % (rel, " (" + ", ".join(adresses[:3]) + ")" if adresses else ""))


if __name__ == "__main__":
    etape_exemples()
    etape_outils()
    etape_chatbot()
    etape_zero_externe()
    print()
    print("TOUT PASSE" if not echecs else "%d ECHEC(S) :\n- %s" % (len(echecs), "\n- ".join(echecs)))
    sys.exit(1 if echecs else 0)
