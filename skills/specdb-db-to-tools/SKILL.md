---
name: specdb-db-to-tools
description: Construire un outil sur mesure à partir de la base d'un projet specdb (tableau de bord, export Excel ou CSV, documentation, page Confluence, tickets Jira...), rangé comme un skill local rejouable. À utiliser quand on demande de créer ou modifier un outil dans le dossier tools d'un projet specdb.
---

# De la base à l'outil

Tu construis un outil dans `tools/<outil>/` du projet, à partir de la fiche `tools/<outil>/outil.json` déjà préparée (besoin, format attendu, données, skills complémentaires).

## Ce que tu lis

- `tools/<outil>/outil.json` : la demande.
- `FORMAT.md` du dépôt specdb, sections 1 et 6 : la base commune et la forme d'un outil.
- `base/spec.sqlite` du projet, en lecture seule, pour vérifier que les données demandées existent.
- Un outil intégré comme modèle : `specdb/outils.py` dans le dépôt (rapport de cohérence, note d'évolution, export).
- Les skills complémentaires cités dans la fiche, s'ils sont installés.

## Ce que tu produis

```
tools/<outil>/
├── SKILL.md        quand et comment utiliser l'outil (name = nom du dossier)
├── outil.json      complété : mode, parametres, commande, etat = "pret"
├── scripts/run.py  tout ce qui peut se faire sans IA
├── modeles/        gabarits de sortie, si utile
└── exemples/       une sortie de référence, produite sur la base actuelle
```

## Le principe : le plus possible en script

Tout ce qui est requête, calcul, tri, mise en forme mécanique va dans `scripts/run.py`. L'outil doit redonner le même fond à chaque lancement.

- Si le script suffit : `"mode": "script"`. L'outil se relance d'un clic, sans IA.
- Si une rédaction ou une publication demande une IA (texte de synthèse, envoi vers Confluence ou Jira par un autre skill) : `"mode": "mixte"`. Le script prépare les données dans un fichier, et `SKILL.md` décrit précisément ce que l'IA fait ensuite avec ce fichier, et avec quel skill.
- `"mode": "agent"` seulement si rien n'est scriptable.

## Contrat du script

```
python tools/<outil>/scripts/run.py --projet <dossier du projet> --sortie <dossier de sortie> [--parametre valeur]
```

- Python standard uniquement. Le paquet `specdb` du dépôt est importable (`from specdb.base import ouvrir_lecture`, `from specdb.ecrire import ecrire_xlsx`).
- Ouvre `base/spec.sqlite` en lecture seule. N'écris que dans le dossier de sortie.
- Aucun appel réseau dans le script. Une publication vers un outil en ligne passe par un skill complémentaire, lancé par l'IA, jamais par le script.
- Affiche à la fin un résumé d'une ligne. En cas d'erreur, un message clair et un code de sortie non nul.
- Chaque paramètre du script est déclaré dans `outil.json` (`nom`, `libelle`, `aide`), pour que la page puisse le demander.
- Les objets HS apparaissent toujours, marqués comme tels. Une date « depuis au moins » (`depuis_certain = 0`) est écrite comme telle.

## Règles

- N'invente aucune donnée. Ce que la base n'a pas, l'outil l'affiche comme « non renseigné ».
- Les sorties HTML sont autonomes : styles dans la page, aucune ressource externe.
- Ne modifie ni la base, ni les sources, ni le dépôt specdb.
- Lance le script une fois sur la base actuelle, vérifie la sortie, et garde-la dans `exemples/`.

## Fin de tâche

Dis ce que fait l'outil, comment le relancer, ce qui est automatique et ce qui demande encore une IA, et ce que tu n'as pas pu faire.
