"""Passage par une IA quand une etape en a besoin : prompt a copier, ou lancement de Kilo CLI.

specdb n'appelle jamais une IA de lui-meme sur internet. Deux modes :
- "prompt" : la page affiche un texte a coller dans n'importe quel assistant (Kilo dans VS Code, etc.) ;
- "kilo"   : la page lance `kilo run` dans le dossier du projet.
Dans les deux cas l'IA ecrit un fichier convenu, que la page relit ensuite.
"""
import os
import shutil
import subprocess
import threading
import time

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ETAPES = {
    "correspondance": {
        "skill": "specdb-correspondance",
        "lire": ["inspection.md", "projet.json"],
        "ecrire": "correspondance.json",
        "but": "Proposer la correspondance entre les sources du projet et le format commun specdb.",
    },
    "config": {
        "skill": "specdb-config-chatbot",
        "lire": ["config.json", "base/spec.sqlite"],
        "ecrire": "config.json",
        "but": "Enrichir la configuration du chatbot : vocabulaire, synonymes, abréviations, exemples de questions.",
    },
    "cas": {
        "skill": "specdb-jeu-de-test",
        "lire": ["base/spec.sqlite", "config.json"],
        "ecrire": "tests/cas.json",
        "but": "Créer le jeu de questions de test avec les réponses attendues, calculées par requêtes sur la base.",
    },
    "faits": {
        "skill": "specdb-faits",
        "lire": ["passages.md"],
        "ecrire": "faits.json",
        "but": "Extraire des passages de texte les faits, avec citation exacte, et les questions auxquelles ils répondent.",
    },
    "outil": {
        "skill": "specdb-db-to-tools",
        "lire": ["base/spec.sqlite"],
        "ecrire": "tools/{outil}/",
        "but": "Construire l'outil décrit dans tools/{outil}/outil.json, sous forme de skill local rejouable.",
    },
}


def prompt(dossier, etape, outil=None, complement=""):
    e = ETAPES[etape]
    dossier = os.path.abspath(dossier)
    sep = os.sep
    lignes = [
        "Tâche specdb : %s" % e["but"].replace("{outil}", outil or ""),
        "",
        "Dossier du projet : %s" % dossier,
        "Dépôt specdb : %s" % RACINE,
        "",
        "1. Lis d'abord les consignes : %s" % os.path.join(RACINE, "skills", e["skill"], "SKILL.md"),
        "   et le format commun : %s" % os.path.join(RACINE, "FORMAT.md"),
        "2. Lis dans le projet : %s" % ", ".join(os.path.join(dossier, f.replace("/", sep)) for f in e["lire"]),
        "3. Écris le résultat dans : %s" % os.path.join(dossier, e["ecrire"].replace("{outil}", outil or "").replace("/", sep)),
        "",
        "Règles : ne modifie aucune source ni aucun autre fichier. N'invente rien : une information absente reste absente.",
        "Aucun appel vers internet. À la fin, résume en quelques lignes ce que tu as fait et tes doutes.",
    ]
    if etape == "outil" and outil:
        lignes.insert(6, "   et la fiche de l'outil : %s" % os.path.join(dossier, "tools", outil, "outil.json"))
    if complement:
        lignes += ["", "Précisions de l'utilisateur : " + complement]
    return "\n".join(lignes)


# ------------------------------------------------------------------- Kilo CLI
_taches = {}
_verrou = threading.Lock()


def kilo_disponible():
    return shutil.which("kilo")


def lancer_kilo(dossier, texte, reglages):
    exe = kilo_disponible()
    if not exe:
        raise ValueError("La commande 'kilo' est introuvable sur ce poste. Utilise le mode « Copier le prompt ».")
    cmd = [exe, "run", "--dir", os.path.abspath(dossier)]
    if reglages.get("kilo_auto"):
        cmd.append("--auto")
    if reglages.get("kilo_modele"):
        cmd += ["--model", reglages["kilo_modele"]]
    # La consigne complete va dans un fichier : un message sur plusieurs lignes passe mal
    # par les lanceurs .cmd de Windows. Kilo ne recoit qu'une phrase qui y renvoie.
    with open(os.path.join(dossier, "consigne_ia.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(texte + "\n")
    cmd.append("Lis le fichier consigne_ia.md a la racine de ce dossier et execute exactement ses consignes.")
    ident = "t%d" % int(time.time() * 1000)
    tache = {"id": ident, "fini": False, "code": None, "journal": "", "debut": time.time()}
    with _verrou:
        _taches[ident] = tache

    def executer():
        try:
            p = subprocess.Popen(cmd, cwd=os.path.abspath(dossier), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
            tache["processus"] = p
            for ligne in p.stdout:
                tache["journal"] = (tache["journal"] + ligne)[-20000:]
            tache["code"] = p.wait()
        except Exception as ex:
            tache["journal"] += "\nErreur de lancement : %s" % ex
            tache["code"] = -1
        tache["fini"] = True

    threading.Thread(target=executer, daemon=True).start()
    return ident


def etat_tache(ident):
    t = _taches.get(ident)
    if not t:
        return None
    return {"id": t["id"], "fini": t["fini"], "code": t["code"], "journal": t["journal"],
            "duree": int(time.time() - t["debut"])}


def arreter_tache(ident):
    t = _taches.get(ident)
    if t and t.get("processus") and not t["fini"]:
        t["processus"].terminate()
        return True
    return False


# --------------------------------------------------------------------- skills
def _entete(chemin):
    nom, description = None, ""
    try:
        with open(chemin, "r", encoding="utf-8") as f:
            lignes = f.read(4000).splitlines()
    except Exception:
        return None, ""
    if lignes and lignes[0].strip() == "---":
        for l in lignes[1:]:
            if l.strip() == "---":
                break
            if l.startswith("name:"):
                nom = l.split(":", 1)[1].strip().strip("\"'")
            elif l.startswith("description:"):
                description = l.split(":", 1)[1].strip().strip("\"'")
    return nom, description


def chemins_skills(dossier_projet, reglages):
    maison = os.path.expanduser("~")
    chemins = [("specdb", os.path.join(RACINE, "skills"))]
    if dossier_projet:
        chemins.append(("projet", os.path.join(dossier_projet, ".kilo", "skills")))
    chemins += [("utilisateur", os.path.join(maison, ".kilo", "skills")),
                ("utilisateur", os.path.join(maison, ".kilocode", "skills")),
                ("utilisateur", os.path.join(maison, ".agents", "skills"))]
    chemins += [("ajouté", c) for c in reglages.get("chemins_skills") or []]
    return chemins


def lister_skills(dossier_projet, reglages):
    res = []
    for origine, chemin in chemins_skills(dossier_projet, reglages):
        entree = {"origine": origine, "chemin": chemin, "existe": os.path.isdir(chemin), "skills": []}
        if entree["existe"]:
            for d in sorted(os.listdir(chemin)):
                f = os.path.join(chemin, d, "SKILL.md")
                if os.path.isfile(f):
                    nom, description = _entete(f)
                    entree["skills"].append({"dossier": d, "nom": nom or d, "description": description,
                                             "alerte": "" if (nom or d) == d else "le champ name diffère du nom du dossier"})
        res.append(entree)
    return res


def installer_skills(dossier_projet):
    """Copie les skills du depot dans <projet>/.kilo/skills pour que Kilo les voie."""
    cible = os.path.join(dossier_projet, ".kilo", "skills")
    os.makedirs(cible, exist_ok=True)
    source = os.path.join(RACINE, "skills")
    faits = []
    for d in sorted(os.listdir(source)):
        if os.path.isfile(os.path.join(source, d, "SKILL.md")):
            shutil.rmtree(os.path.join(cible, d), ignore_errors=True)
            shutil.copytree(os.path.join(source, d), os.path.join(cible, d))
            faits.append(d)
    # les outils sur mesure du projet sont aussi des skills
    d_outils = os.path.join(dossier_projet, "tools")
    for d in sorted(os.listdir(d_outils)) if os.path.isdir(d_outils) else []:
        if os.path.isfile(os.path.join(d_outils, d, "SKILL.md")):
            shutil.rmtree(os.path.join(cible, d), ignore_errors=True)
            shutil.copytree(os.path.join(d_outils, d), os.path.join(cible, d))
            faits.append(d)
    return faits
