"""Ligne de commande de specdb.

  python -m specdb                         lance l'appli locale (page web)
  python -m specdb analyser  <projet>      lit les sources et ecrit inspection.md
  python -m specdb construire <projet>     construit la base commune et le chatbot
  python -m specdb outil <projet> <nom> [cle=valeur ...]
  python -m specdb prompt <projet> <etape> [outil]

<projet> est un dossier de projet (celui qui contient projet.json).
"""
import json
import os
import sys

from . import projet, chatbot_gen, outils, ia, serveur


def principal(args):
    for flux in (sys.stdout, sys.stderr):
        try:   # une console en vieil encodage ne doit pas faire planter l'affichage d'un caractere rare
            flux.reconfigure(errors="replace")
        except Exception:
            pass
    if not args or args[0] in ("serveur", "--sans-navigateur"):
        return serveur.lancer(ouvrir="--sans-navigateur" not in args)
    if args[0] in ("-h", "--help", "aide"):
        print(__doc__)
        return 0
    cmd, d = args[0], os.path.abspath(args[1]) if len(args) > 1 else None
    if not d or not os.path.isfile(os.path.join(d, "projet.json")):
        print("Dossier de projet introuvable (projet.json absent).")
        return 2
    if cmd == "analyser":
        r = projet.analyser(d)
        for e in r["erreurs"]:
            print("ATTENTION :", e)
        print("%d tables decrites dans %s" % (len(r["tables"]), os.path.join(d, "inspection.md")))
    elif cmd == "construire":
        r = projet.construire(d)
        c = chatbot_gen.generer(d)
        print(json.dumps(r["compte"], ensure_ascii=False, indent=1))
        for a in r["anomalies"]:
            print("[%s] %s %s : %s" % (a["niveau"], a["categorie"], a["objet"] or "", a["message"]))
        print("Chatbot :", os.path.join(c["dossier"], "index.html"))
    elif cmd == "outil":
        params = dict(a.split("=", 1) for a in args[3:] if "=" in a)
        r = outils.INTEGRES[args[2]](d, **params)
        print(r["resume"])
        for f in r["fichiers"]:
            print(" ", os.path.join(d, f))
    elif cmd == "prompt":
        print(ia.prompt(d, args[2], args[3] if len(args) > 3 else None))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]) or 0)
