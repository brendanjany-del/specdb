---
name: specdb-jeu-de-test
description: Créer tests/cas.json, le jeu de questions de test d'un chatbot specdb, avec des réponses attendues calculées sur la base du projet. À utiliser quand on demande un jeu de test ou des cas de test pour un projet specdb.
---

# Jeu de test du chatbot

Tu écris un seul fichier : `tests/cas.json` dans le dossier du projet. La base `base/spec.sqlite` est en lecture seule.

## Ce que tu lis

- `FORMAT.md` du dépôt specdb, sections 1 (la base) et 4 (le format des cas).
- `base/spec.sqlite` du projet, par requêtes (Python `sqlite3`, ou `outils/sqlite3.exe`).
- `config.json` du projet : les types d'objets et le vocabulaire.

## Ce que tu produis

Entre 40 et 60 cas, avec de vrais codes tirés de la base, répartis ainsi :

| Sujet | Part |
|---|---|
| format et longueur | 6 |
| version de création | 5 |
| présence dans les conteneurs, et depuis quand | 6 |
| valeurs d'un domaine, sens d'un code | 6 |
| évolutions : d'un objet, d'une version, d'un thème des commentaires | 7 |
| liens et chemin entre conteneurs (si la base a des relations) | 6 |
| contenu d'un conteneur, description, règles | 6 |
| listes à critères combinés (« données obligatoires de X modifiées depuis V3 ») | 6 |
| pourquoi un changement, impact d'un changement, comparaison de deux versions | 5 |
| tables de correspondance, si la base en a | 3 |
| objets HS | 4 |
| objets inexistants | 3 |
| hors sujet ou trop vague | 3 |

Si un sujet n'existe pas dans la base (pas de relations, pas de règles), ne l'invente pas : reporte ses cas sur les autres.

## Style des questions

Écris comme des collègues pressés dans un chat. Un tiers des questions avec fautes de frappe, abréviations ou sans phrase complète. Certaines désignent l'objet par son libellé au lieu de son code. Varie les tournures : ne répète pas le même gabarit.

## Règles

- **Chaque réponse attendue vient d'une requête exécutée**, jamais de mémoire. Garde la requête dans un champ `sql` du cas : il n'est pas utilisé par les tests, mais il permet de relire.
- `contient` liste des fragments courts et sûrs que la réponse doit comporter : un code, une longueur, une version, un libellé de valeur. Pas de phrase entière.
- Un objet HS : mets `"HS"` et sa version de suppression dans `contient`.
- Un objet dont `depuis_certain` vaut 0 : mets `"au moins"` et la version dans `contient`.
- Un objet inexistant : `"etat": "INTROUVABLE"`, écris un code plausible mais absent de la base (vérifie-le).
- Une question hors sujet : `"etat": "NON_COMPRIS"`.
- Un libellé porté par plusieurs objets : vérifie par requête, puis `"etat": "AMBIGU"` avec les codes concernés dans `contient`.
- Pour un thème d'évolution, choisis un mot qui figure en entier dans des commentaires, et si possible un piège : un autre commentaire qui contient ce mot à l'intérieur d'un mot plus long, à mettre dans `absent`.
- Les codes restent du texte (`"01"`).

## Fin de tâche

Affiche un tableau question / état / intention / objet / contient pour relecture, et signale les cas dont tu n'es pas sûr. Ne modifie ni la base, ni le moteur, ni `config.json`.
