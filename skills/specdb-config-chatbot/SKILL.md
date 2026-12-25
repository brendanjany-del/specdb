---
name: specdb-config-chatbot
description: Enrichir config.json d'un chatbot specdb avec le vocabulaire du projet (noms des types d'objets, synonymes, abréviations, exemples de questions, intentions supplémentaires). À utiliser quand on demande d'améliorer la compréhension d'un chatbot specdb.
---

# Vocabulaire et configuration du chatbot

Tu modifies un seul fichier : `config.json` dans le dossier du projet. Garde tout ce qu'il contient déjà et que tu n'as pas de raison de changer.

## Ce que tu lis

- `FORMAT.md` du dépôt specdb, section 3.
- `config.json` actuel.
- `base/spec.sqlite` en lecture seule : les libellés, les codes, les commentaires d'évolution.
- `tests/cas.json` s'il existe, et le fichier des questions exportées par les utilisateurs si on te le fournit : ce sont les meilleures sources de vocabulaire réel.

## Ce que tu enrichis

1. **`types`** : pour chaque type d'objet, les mots par lesquels on le désigne (`mots`, sans accents, au singulier). Marque `"conteneur": true` les types qui contiennent d'autres objets.
2. **`synonymes`** : abréviation ou jargon vers le mot utilisé dans les libellés. Cherche dans les codes les morceaux qui abrègent un mot des libellés (par exemple `DT` pour « date », `NB` pour « nombre », `TX` pour « taux »). Un synonyme sert à rapprocher une question d'un libellé : il doit donc pointer vers un mot qui existe vraiment dans les libellés.
3. **`exemples`** : cinq questions courtes, variées, avec de vrais codes, qui montrent ce que le chatbot sait faire.
4. **`intentions`** (facultatif) : seulement si un besoin récurrent n'est couvert par aucune intention intégrée. Une intention est une requête `SELECT` sur la base commune, avec `:code`, `:type`, `:version`. Teste chaque requête sur la base avant de l'écrire.

## Règles

- Ne mets en synonyme que ce que tu as constaté dans la base ou dans de vraies questions. Pas de liste générique de synonymes français.
- Un synonyme ne doit jamais être un mot courant qui changerait le sens des questions (« de », « en », « date »...).
- N'ajoute pas un synonyme identique à un code existant : les codes sont reconnus avant tout le reste.
- Écris les clés de `synonymes` et les `mots` en minuscules, sans accents.
- Ne touche pas au moteur du chatbot. Si un besoin ne peut pas s'exprimer dans `config.json`, signale-le au lieu de bricoler.

## Fin de tâche

Liste ce que tu as ajouté, avec pour chaque synonyme l'exemple de code ou de question qui le justifie. Rappelle à l'utilisateur de reconstruire puis de relancer les tests : aucun cas qui passait ne doit échouer.
