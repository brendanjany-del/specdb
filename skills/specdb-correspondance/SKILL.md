---
name: specdb-correspondance
description: Proposer correspondance.json, le fichier qui relie les sources d'un projet specdb (base existante, Excel, CSV, tableaux Word) au format commun. À utiliser quand on demande de préparer ou corriger la correspondance d'un projet specdb.
---

# Correspondance des sources vers le format commun

Tu écris un seul fichier : `correspondance.json`, dans le dossier du projet. Tu ne modifies rien d'autre, et surtout aucune source.

## Ce que tu lis

1. `FORMAT.md` à la racine du dépôt specdb, sections 1 et 2 : le format commun et la forme exacte de `correspondance.json`.
2. `inspection.md` dans le projet : toutes les tables des sources, leurs colonnes, des exemples et, pour les colonnes qui ont peu de valeurs distinctes, la liste de ces valeurs.
3. `projet.json` : la description que l'utilisateur a donnée de chaque source. Elle prime sur tes suppositions.

Si le projet a une base existante, tu peux l'interroger **en lecture seule** pour lever un doute (Python `sqlite3`, ou `outils/sqlite3.exe` du dépôt).

## Méthode

1. **Classe chaque table** : liste d'objets (quel type ?), composition (quel objet dans quel conteneur), valeurs de domaines, liens, évolutions, ou hors sujet. Les tables dont le nom commence par `_` sont internes à specdb : ignore-les.
2. **Repère l'historique.** Une colonne de version et une colonne d'action, avec une ligne par objet et par version, c'est le mode `photos`. Une ligne par objet, c'est le mode `etat`.
3. **Relève les codes d'action** dans la liste des valeurs distinctes de `inspection.md`, et range-les dans les cinq classes de `actions`. Ne devine pas le sens d'un code : s'il n'est pas évident, demande.
4. **Écris un SELECT par section**, en renommant chaque colonne avec `AS` vers le nom attendu.
5. **Vérifie** : chaque colonne obligatoire est présente, chaque table citée existe dans `inspection.md`, le JSON est valide.

## Règles

- N'invente rien. Une information absente des sources reste absente : pas de colonne fabriquée, pas de valeur par défaut déguisée.
- Garde les codes en texte. N'utilise jamais `CAST(... AS INTEGER)` sur un code ou une valeur de domaine.
- `commentaire_evolution` est le motif d'un changement à une version. `commentaire` est une note permanente. Ne les confonds pas.
- Une colonne utile qui n'a pas de nom attendu se garde quand même dans `objets` : elle ira dans `extra`.
- Les requêtes peuvent joindre plusieurs tables et filtrer des lignes parasites (lignes de titre, totaux), mais restent de simples `SELECT`.
- Les noms de colonnes avec espace ou mot réservé se mettent entre guillemets doubles : `"table" AS conteneur`.
- Si la source distingue plusieurs vues du même dictionnaire (par exemple tables et blocs), déclare chaque vue comme un type de conteneur et écris une section `presences` par vue.
- Les règles de gestion sont des objets de type `regle`, avec leur texte dans `description`. Leur lien vers les données est une section `relations` de nature `concerne`. Si ce lien n'est pas écrit dans la source et que tu le déduis du texte de la règle, mets `"certitude": "deduit"`.

## Plusieurs sources, tables de correspondance

- Si deux sources décrivent les mêmes objets, écris une section par source. Donne à chacune un `source` (son nom) et un `niveau` (`reference`, `complement`, `contexte`), d'après ce que l'utilisateur a indiqué dans `projet.json`. Ne choisis pas toi-même laquelle fait foi : en cas de doute, demande. specdb fusionne et signale les désaccords, tu n'as pas à les arbitrer dans le SQL.
- Une table qui fait passer d'un code à un autre (transcodification, reprise d'un ancien système, équivalence) va dans `correspondances`, avec `de`, `vers` et, s'il y en a, `condition`. Si les valeurs d'arrivée appartiennent à un domaine connu, indique-le dans `domaine` : specdb contrôlera qu'elles y existent.

## Pièges connus

- Les versions se trient comme des nombres (V10 après V2) : c'est le réglage par défaut, ne le change que si les codes de version ne contiennent pas de nombre.
- Une ligne « déjà supprimé » répétée à chaque version n'est pas une nouvelle évolution : elle se range dans `deja_supprime`, pas dans `suppression`.
- Les tableurs ont parfois deux lignes d'en-tête ou un titre au-dessus : si les colonnes de `inspection.md` s'appellent `col_1`, `col_2`, signale-le, l'utilisateur doit indiquer la ligne d'en-tête dans la page Sources.
- La colonne `_ligne` est ajoutée par specdb (numéro de ligne d'origine) : ne la reprends pas.

## Fin de tâche

Arrête-toi après avoir écrit `correspondance.json`. Résume en quelques lignes : ce que chaque table alimente, les tables ignorées et pourquoi, et **tes doutes**, pour que l'utilisateur les tranche avant de construire la base.
