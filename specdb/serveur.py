"""Serveur local de specdb : uniquement sur 127.0.0.1, pour l'utilisateur du poste.

Lancement : python -m specdb   (ou lancer.bat)
"""
import base64
import json
import mimetypes
import os
import secrets
import shutil
import socket
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote

from . import __version__, projet, chatbot_gen, outils, ia
from .base import lire_json, ecrire_json, lire_texte, ecrire_texte, slug, ouvrir_lecture
from .lire_db_existante import ErreurCorrespondance

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(RACINE, "web")
JETON = secrets.token_urlsafe(24)
FICHIERS_EDITABLES = {"correspondance.json", "config.json", "faits.json", "tests/cas.json", "vocabulaire.json"}
FICHIERS_LISIBLES = FICHIERS_EDITABLES | {"inspection.md", "passages.md", "projet.json"}
REGLAGES_DEFAUT = {"moteur_ia": "prompt", "kilo_auto": False, "kilo_modele": "", "chemins_skills": [], "dossier_projets": "projets"}


class Erreur(Exception):
    pass


def reglages():
    r = dict(REGLAGES_DEFAUT)
    r.update(lire_json(os.path.join(RACINE, "reglages.json"), {}) or {})
    return r


def racine_projets():
    d = reglages().get("dossier_projets") or "projets"
    return d if os.path.isabs(d) else os.path.join(RACINE, d)


def dossier(ident):
    if not ident or slug(ident) != ident:
        raise Erreur("Identifiant de projet invalide.")
    d = os.path.join(racine_projets(), ident)
    if not os.path.isfile(os.path.join(d, "projet.json")):
        raise Erreur("Projet introuvable : %s" % ident)
    return d


def _resume(d):
    chemin = os.path.join(d, "base", "spec.sqlite")
    if not os.path.exists(chemin):
        return None
    con = ouvrir_lecture(chemin)
    try:
        return projet.resume(con)
    except Exception:
        return None
    finally:
        con.close()


def detail(ident):
    d = dossier(ident)
    p = projet.charger(d)
    insp = lire_json(os.path.join(d, "inspection.json"))
    tables = []
    if insp:
        tables = [{"nom": t["nom"], "nb_lignes": t["nb_lignes"], "colonnes": [c["nom"] for c in t["colonnes"]],
                   "exemples": t["exemples"][:3]} for t in insp["tables"] if not t["nom"].startswith("_")]
    cas = lire_json(os.path.join(d, "tests", "cas.json"), []) or []
    return {
        "projet": p, "chemin": d, "tables": tables,
        "inspection": os.path.exists(os.path.join(d, "inspection.md")),
        "correspondance": lire_texte(os.path.join(d, "correspondance.json"), ""),
        "config": lire_texte(os.path.join(d, "config.json"), ""),
        "faits": os.path.exists(os.path.join(d, "faits.json")),
        "passages": os.path.exists(os.path.join(d, "passages.md")),
        "nb_cas": len(cas),
        "resume": _resume(d),
        "chatbot": os.path.exists(os.path.join(d, "chatbot", "index.html")),
        "outils": outils.lister_outils(d, RACINE),
    }


# --------------------------------------------------------------------- actions
def a_etat(q):
    exemples = []
    d_ex = os.path.join(RACINE, "exemples")
    for n in sorted(os.listdir(d_ex)) if os.path.isdir(d_ex) else []:
        p = lire_json(os.path.join(d_ex, n, "projet.json"))
        if p:
            exemples.append({"id": n, "nom": p.get("nom"), "description": p.get("description")})
    return {"version": __version__, "depot": RACINE, "projets": projet.lister(racine_projets()), "reglages": reglages(),
            "exemples": exemples, "kilo": bool(ia.kilo_disponible()), "dossier_projets": racine_projets()}


def a_projet_creer(q):
    if not (q.get("nom") or "").strip():
        raise Erreur("Donne un nom au projet.")
    p = projet.creer(racine_projets(), q["nom"].strip(), q.get("description") or "")
    return detail(p["id"])


def a_projet(q):
    return detail(q["id"])


def a_exemple_charger(q):
    nom = slug(q.get("nom") or "")
    src = os.path.join(RACINE, "exemples", nom)
    if not os.path.isfile(os.path.join(src, "projet.json")):
        raise Erreur("Exemple introuvable. Lance d'abord : python exemples/creer_exemples.py")
    cible = os.path.join(racine_projets(), nom)
    if os.path.exists(cible):
        raise Erreur("Le projet '%s' existe déjà." % nom)
    shutil.copytree(src, cible, ignore=shutil.ignore_patterns("base", "chatbot", "sorties"))
    os.makedirs(os.path.join(cible, "base"), exist_ok=True)
    return detail(nom)


def a_source_ajouter(q):
    d = dossier(q["id"])
    contenu = base64.b64decode(q["base64"])
    ext = os.path.splitext(q["fichier"])[1].lower()
    if ext not in projet.EXT_TABLEUR + projet.EXT_TEXTE:
        raise Erreur("Type de fichier non pris en charge : %s. Acceptés : csv, xlsx, docx, md, txt." % (ext or "sans extension"))
    projet.ajouter_source(d, q["fichier"], contenu, q.get("description") or "", q.get("niveau") or "reference",
                          q.get("ligne_entete") or None)
    return detail(q["id"])


def a_source_decrire(q):
    d = dossier(q["id"])
    p = projet.charger(d)
    for s in p["sources"]:
        if s["fichier"] == q["fichier"]:
            s["description"] = q.get("description") or ""
            s["niveau"] = q.get("niveau") or "reference"
            s["ligne_entete"] = q.get("ligne_entete") or None
    projet.enregistrer(d, p)
    return detail(q["id"])


def a_source_retirer(q):
    projet.retirer_source(dossier(q["id"]), q["fichier"])
    return detail(q["id"])


def a_base_source(q):
    projet.definir_base_source(dossier(q["id"]), (q.get("chemin") or "").strip().strip('"'))
    return detail(q["id"])


def a_analyser(q):
    d = dossier(q["id"])
    r = projet.analyser(d)
    res = detail(q["id"])
    res["erreurs_lecture"] = r["erreurs"]
    return res


def a_fichier_lire(q):
    if q["nom"] not in FICHIERS_LISIBLES:
        raise Erreur("Fichier non autorisé.")
    return {"texte": lire_texte(os.path.join(dossier(q["id"]), q["nom"]), "")}


def a_fichier_ecrire(q):
    if q["nom"] not in FICHIERS_EDITABLES:
        raise Erreur("Fichier non autorisé.")
    if q["nom"].endswith(".json"):
        try:
            json.loads(q["texte"])
        except ValueError as e:
            raise Erreur("JSON invalide : %s" % e)
    ecrire_texte(os.path.join(dossier(q["id"]), q["nom"]), q["texte"])
    return {"ok": True}


def a_construire(q):
    d = dossier(q["id"])
    r = projet.construire(d)
    c = chatbot_gen.generer(d)
    res = detail(q["id"])
    res["construction"] = {"compte": r["compte"], "chatbot": c}
    return res


def a_prompt(q):
    d = dossier(q["id"])
    if q.get("etape") not in ia.ETAPES:
        raise Erreur("Étape inconnue.")
    ia.installer_skills(d)
    return {"texte": ia.prompt(d, q["etape"], q.get("outil"), q.get("complement") or "")}


def a_ia_lancer(q):
    d = dossier(q["id"])
    if q.get("etape") not in ia.ETAPES:
        raise Erreur("Étape inconnue.")
    ia.installer_skills(d)
    try:
        return {"tache": ia.lancer_kilo(d, ia.prompt(d, q["etape"], q.get("outil"), q.get("complement") or ""), reglages())}
    except ValueError as e:
        raise Erreur(str(e))


def a_tache(q):
    t = ia.etat_tache(q.get("tache"))
    if not t:
        raise Erreur("Tâche inconnue.")
    return t


def a_tache_arreter(q):
    return {"ok": ia.arreter_tache(q.get("tache"))}


def a_outil_lancer(q):
    d = dossier(q["id"])
    nom = q.get("nom")
    params = {k: v for k, v in (q.get("params") or {}).items() if v not in (None, "")}
    if nom == "chatbot":
        c = chatbot_gen.generer(d)
        return {"resume": "Chatbot régénéré (%d Ko de base, %d cas de test)." % (c["taille_base"] // 1024, c["nb_cas"]),
                "fichiers": ["chatbot/index.html", "chatbot/tests.html"]}
    if nom in outils.INTEGRES:
        try:
            return outils.INTEGRES[nom](d, **params)
        except ValueError as e:
            raise Erreur(str(e))
    # outil sur mesure : un script du projet, lance avec le Python courant
    import subprocess
    fiche = lire_json(os.path.join(d, "tools", slug(nom).replace("_", "-"), "outil.json"))
    if not fiche:
        raise Erreur("Outil inconnu : %s" % nom)
    script = os.path.join(d, "tools", fiche["nom"], fiche.get("commande") or "scripts/run.py")
    if not os.path.isfile(script):
        raise Erreur("Cet outil n'est pas encore construit (script absent).")
    sortie = os.path.join(d, "sorties", fiche["nom"])
    os.makedirs(sortie, exist_ok=True)
    cmd = [sys.executable, script, "--projet", d, "--sortie", sortie]
    for k, v in params.items():
        cmd += ["--" + k, str(v)]
    env = dict(os.environ, PYTHONPATH=RACINE + os.pathsep + os.environ.get("PYTHONPATH", ""), PYTHONIOENCODING="utf-8")
    r = subprocess.run(cmd, cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600, env=env)
    if r.returncode != 0:
        raise Erreur("L'outil a échoué :\n" + (r.stderr or r.stdout)[-1500:])
    fichiers = sorted(os.path.relpath(os.path.join(sortie, f), d).replace("\\", "/") for f in os.listdir(sortie))
    return {"resume": (r.stdout or "").strip()[-400:] or "Terminé.", "fichiers": fichiers}


def a_outil_creer(q):
    d = dossier(q["id"])
    if not (q.get("nom") or "").strip() or not (q.get("besoin") or "").strip():
        raise Erreur("Donne au moins un nom et un besoin.")
    f = outils.creer_outil(d, q["nom"].strip(), q["besoin"].strip(), q.get("format_attendu") or "",
                           q.get("donnees") or "", q.get("skills") or [], q.get("mode") or "agent")
    ia.installer_skills(d)
    return {"outil": f, "prompt": ia.prompt(d, "outil", f["nom"]), "projet": detail(q["id"])}


def a_skills(q):
    d = dossier(q["id"]) if q.get("id") else None
    return {"chemins": ia.lister_skills(d, reglages())}


def a_skills_installer(q):
    return {"installes": ia.installer_skills(dossier(q["id"]))}


def a_reglages_ecrire(q):
    r = reglages()
    for k in REGLAGES_DEFAUT:
        if k in q:
            r[k] = q[k]
    ecrire_json(os.path.join(RACINE, "reglages.json"), r)
    return {"reglages": r}


ACTIONS = {n[2:]: f for n, f in list(globals().items()) if n.startswith("a_") and callable(f)}


# --------------------------------------------------------------------- serveur
class Gestionnaire(BaseHTTPRequestHandler):
    server_version = "specdb"

    def log_message(self, *a):
        pass

    def _hote_ok(self):
        hote = (self.headers.get("Host") or "").split(":")[0]
        return hote in ("127.0.0.1", "localhost")

    def _envoyer(self, code, corps, type_mime="application/json; charset=utf-8", isole=False):
        if isinstance(corps, (dict, list)):
            corps = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        elif isinstance(corps, str):
            corps = corps.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", type_mime)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if isole:
            # Les pages generees (chatbot, sorties d'outils) tournent dans une origine a part :
            # meme si l'une contenait un script inattendu, il ne pourrait pas piloter l'appli.
            self.send_header("Content-Security-Policy", "sandbox allow-scripts allow-popups allow-downloads allow-forms allow-modals")
        self.end_headers()
        self.wfile.write(corps)

    def _fichier(self, racine, relatif, isole=False):
        chemin = os.path.realpath(os.path.join(racine, relatif))
        if not chemin.startswith(os.path.realpath(racine) + os.sep) or not os.path.isfile(chemin):
            return self._envoyer(404, "Introuvable", "text/plain; charset=utf-8")
        mime = mimetypes.guess_type(chemin)[0] or "application/octet-stream"
        if chemin.endswith(".js"):
            mime = "text/javascript"
        if mime.startswith("text/") or mime in ("application/json",):
            mime += "; charset=utf-8"
        with open(chemin, "rb") as f:
            self._envoyer(200, f.read(), mime, isole)

    def do_GET(self):
        if not self._hote_ok():
            return self._envoyer(403, "Refusé", "text/plain; charset=utf-8")
        chemin = unquote(urlparse(self.path).path)
        if chemin in ("/", "/index.html"):
            page = lire_texte(os.path.join(WEB, "index.html")).replace("__JETON__", JETON)
            return self._envoyer(200, page, "text/html; charset=utf-8")
        if chemin == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if chemin.startswith("/web/"):
            return self._fichier(WEB, chemin[5:])
        if chemin.startswith("/p/"):
            morceaux = chemin[3:].split("/", 2)
            if len(morceaux) == 3 and morceaux[1] in ("chatbot", "sorties") and slug(morceaux[0]) == morceaux[0]:
                return self._fichier(os.path.join(racine_projets(), morceaux[0], morceaux[1]), morceaux[2], isole=True)
        self._envoyer(404, "Introuvable", "text/plain; charset=utf-8")

    def do_POST(self):
        if not self._hote_ok() or self.headers.get("X-Specdb-Jeton") != JETON:
            return self._envoyer(403, {"erreur": "Accès refusé."})
        action = urlparse(self.path).path.replace("/api/", "", 1)
        try:
            taille = int(self.headers.get("Content-Length") or 0)
            q = json.loads(self.rfile.read(taille).decode("utf-8") or "{}")
            if action not in ACTIONS:
                raise Erreur("Action inconnue : %s" % action)
            self._envoyer(200, ACTIONS[action](q))
        except (Erreur, ErreurCorrespondance, ValueError) as e:
            self._envoyer(400, {"erreur": str(e)})
        except Exception as e:
            traceback.print_exc()
            self._envoyer(500, {"erreur": "Erreur interne : %s" % e})


def port_libre(prefere=8765):
    for port in [prefere] + list(range(8766, 8790)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("Aucun port libre entre 8765 et 8789.")


def lancer(ouvrir=True, port=None):
    os.makedirs(racine_projets(), exist_ok=True)
    port = port or port_libre()
    serveur = ThreadingHTTPServer(("127.0.0.1", port), Gestionnaire)
    url = "http://127.0.0.1:%d/" % port
    print("specdb %s - %s" % (__version__, url))
    print("Accessible uniquement depuis ce poste. Ctrl+C pour arrêter.")
    if ouvrir:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt.")
    finally:
        serveur.server_close()
