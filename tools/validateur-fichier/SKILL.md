---
name: validateur-fichier
description: Contrôle un fichier de données CSV ou Excel contre la spécification : longueurs, formats, obligatoires, valeurs de domaine.
---

# Validateur de fichier

Contrôle un fichier de données CSV ou Excel contre la spécification : longueurs, formats, obligatoires, valeurs de domaine.

Outil intégré à specdb, rejouable sans IA.

## Lancer

Depuis la page Outils de l'appli, ou en ligne de commande :

```
python -m specdb outil <dossier du projet> validateur-fichier fichier=... conteneur=...
```

Les résultats sont écrits dans `<projet>/sorties/validateur-fichier/`.
