---
name: rapport-coherence
description: Liste les incohérences de la spécification : objets supprimés encore utilisés, domaines sans valeurs, liens dans le vide, modifications non tracées.
---

# Rapport de cohérence

Liste les incohérences de la spécification : objets supprimés encore utilisés, domaines sans valeurs, liens dans le vide, modifications non tracées.

Outil intégré à specdb, rejouable sans IA.

## Lancer

Depuis la page Outils de l'appli, ou en ligne de commande :

```
python -m specdb outil <dossier du projet> rapport-coherence
```

Les résultats sont écrits dans `<projet>/sorties/rapport-coherence/`.
