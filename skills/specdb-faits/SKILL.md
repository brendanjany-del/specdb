---
name: specdb-faits
description: Extraire des passages de texte d'un projet specdb (Word, Confluence, Markdown) les faits vérifiables, avec citation exacte, et les questions auxquelles ils répondent, dans faits.json. À utiliser quand on demande de structurer les textes d'un projet specdb.
---

# Des textes aux faits

Tu écris un seul fichier : `faits.json` dans le dossier du projet. Format : `FORMAT.md` du dépôt specdb, section 5.

## Ce que tu lis

`passages.md` dans le projet : chaque passage a un numéro, une source et son texte. Les tableaux y figurent aussi, mais ils sont déjà structurés par ailleurs : ne les transforme pas en faits ligne par ligne.

## Ce qu'est un fait

Une information précise qu'on peut vérifier dans le texte : une règle, un délai, un montant, une obligation, une exception, une définition, une décision. Un fait = une idée. Types possibles : `regle`, `delai`, `definition`, `exception`, `decision`, `obligation`, `fait`.

Tout ne devient pas un fait. Une introduction, un paragraphe de contexte ou une phrase vague restent de simples passages : le chatbot sait déjà les retrouver par recherche. Si tu forces l'extraction, tu fabriques des faits creux qui noient les bons.

## Pour chaque fait

- `passage` : le numéro du passage d'où il vient.
- `texte` : le fait, reformulé en une phrase complète et autonome (on doit le comprendre sans lire le passage).
- `citation` : **un extrait copié mot pour mot du passage**, de préférence court. specdb vérifie que la citation existe dans le passage et rejette le fait sinon.
- `concerne` : les codes ou notions du projet que le fait touche, si le texte les nomme.
- `questions` : une à trois questions auxquelles ce fait répond, formulées comme les poserait un collègue, avec des mots différents de ceux du texte quand c'est naturel. Chaque question a une `reponse` courte.

## Règles

- N'ajoute rien qui ne soit pas dans le passage : pas de déduction, pas de connaissance générale.
- Ne fusionne pas deux passages dans un fait. Si une exception dans un passage modifie une règle d'un autre, écris deux faits.
- Garde les chiffres, unités et conditions exactement comme dans le texte.
- Si deux passages se contredisent, écris les deux faits et signale la contradiction dans ton résumé. Ne tranche pas.
- Laisse `statut` vide : les faits sont « à valider » tant qu'un humain ne les a pas relus.

## Fin de tâche

Donne le nombre de faits par type, les passages dont tu n'as rien tiré (c'est normal qu'il y en ait), les contradictions repérées, et les faits chiffrés à faire relire en priorité.
