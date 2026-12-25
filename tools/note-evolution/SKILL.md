---
name: note-evolution
description: Note des évolutions entre deux versions, en HTML (à coller dans Confluence) et en Markdown. Filtre possible par thème.
---

# Note d'évolution

Note des évolutions entre deux versions, en HTML (à coller dans Confluence) et en Markdown. Filtre possible par thème.

Outil intégré à specdb, rejouable sans IA.

## Lancer

Depuis la page Outils de l'appli, ou en ligne de commande :

```
python -m specdb outil <dossier du projet> note-evolution de=... a=... theme=...
```

Les résultats sont écrits dans `<projet>/sorties/note-evolution/`.
