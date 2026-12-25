# Formats de specdb

Tout ce que specdb lit ou écrit pour un projet. Un projet est un dossier :

```
projets/<projet>/
├── projet.json            nom, description, sources déclarées
├── sources/               fichiers déposés (Excel, CSV, Word, texte)
├── inspection.md          description des tables trouvées (généré)
├── passages.md            passages de texte numérotés (généré, si textes)
├── correspondance.json    sources -> format commun            (à écrire)
├── config.json            réglages du chatbot                 (à compléter)
├── faits.json             faits extraits des textes           (facultatif)
├── vocabulaire.json       synonymes supplémentaires           (facultatif)
├── tests/cas.json         questions de test                   (facultatif)
├── base/sources.sqlite    base intermédiaire des documents (générée)
├── base/spec.sqlite       LA base au format commun (générée)
├── chatbot/               chatbot prêt à copier (généré)
├── tools/                 outils sur mesure du projet
└── sorties/               résultats des outils
```

## 1. La base commune (`base/spec.sqlite`)

| Table | Contenu | Colonnes |
|---|---|---|
| `meta` | informations générales | `cle`, `valeur` (dont `version_reference`, `projet`) |
| `versions` | versions connues, dans l'ordre | `code`, `ordre` |
| `objets` | tout ce qui a un code : donnée, table, bloc, domaine, règle... | `type`, `code`, `libelle`, `description`, `commentaire`, `format`, `longueur`, `obligatoire`, `domaine`, `statut`, `depuis`, `depuis_certain`, `supprime_en`, `supprime_certain`, `url`, `source`, `extra` |
| `presences` | quel objet est dans quel conteneur | `conteneur_type`, `conteneur`, `objet_type`, `objet`, `ordre`, `obligatoire`, `commentaire`, `statut`, `depuis`, `depuis_certain`, `supprime_en`, `supprime_certain` |
| `valeurs` | valeurs des domaines | `domaine`, `code`, `libelle`, `ordre`, `statut`, `depuis`, `supprime_en` |
| `relations` | liens entre objets | `nature`, `de_type`, `de`, `vers_type`, `vers`, `champs`, `cardinalite`, `certitude`, `commentaire` |
| `evolutions` | un événement par ligne | `version`, `objet_type`, `objet`, `conteneur`, `action`, `attribut`, `avant`, `apres`, `commentaire` |
| `documents`, `passages` | textes découpés par section | `passages` : `id`, `document`, `section`, `ordre`, `type`, `texte`, `tableau` |
| `faits`, `questions` | faits tirés des textes, avec citation | `faits` : `passage`, `type`, `texte`, `citation`, `concerne`, `statut` |
| `vocabulaire` | synonymes | `terme`, `equivalent`, `type` |
| `correspondances` | tables de correspondance (transcodifications, reprises) | `nom`, `de`, `vers`, `condition`, `commentaire`, `domaine`, `source` |
| `divergences` | désaccords entre sources sur un même objet | `objet_type`, `objet`, `attribut`, `valeur`, `source`, `niveau`, `autre_valeur`, `autre_source`, `autre_niveau` |
| `anomalies` | résultat des contrôles | `niveau`, `categorie`, `objet_type`, `objet`, `message` |

Conventions :

- `statut` vaut `ACTIF` ou `HS`. Une suppression est logique : l'objet reste dans la base.
- `depuis_certain = 0` signifie « présent depuis au moins cette version » : l'historique connu commence là, la vraie création peut être antérieure.
- `supprime_certain = 0` signifie « supprimé à cette version ou avant ».
- `evolutions.action` vaut `A` (ajout), `M` (modification), `S` (suppression) ou `?` (changement constaté sans action déclarée).
- `evolutions.conteneur` est vide pour une évolution de l'objet lui-même, renseigné pour une évolution de sa présence dans un conteneur.
- `relations.nature` : `jointure` entre conteneurs, `concerne` d'une règle vers un objet, ou toute autre nature utile. `certitude` vaut `sur` ou `deduit`.
- Tous les codes sont du texte (`"01"` reste `"01"`).
- Ce qui ne rentre dans aucune colonne d'un objet va dans `extra` (JSON).

## 2. `correspondance.json`

Il décrit comment remplir la base commune à partir des sources. Chaque section contient une requête `SELECT` exécutée en lecture seule sur la base source (la base existante du projet, ou `base/sources.sqlite` pour des documents). **Les colonnes du SELECT doivent porter les noms attendus**, grâce à `AS`.

```json
{
  "versions": {"tri": "numerique"},
  "actions": {"ajout": ["A"], "modification": ["M"], "inchange": ["_", ""], "suppression": ["S"], "deja_supprime": ["HS"]},
  "objets": [
    {"type": "donnee", "mode": "photos",
     "sql": "SELECT VERS AS version, ACT AS action, COMM AS commentaire_evolution, COD AS code, LIB AS libelle, TYP AS format, LNG AS longueur, DDV AS domaine FROM T_DICO"},
    {"type": "table", "mode": "etat", "sql": "SELECT COD AS code, LIB AS libelle FROM T_TABLES"}
  ],
  "presences": [
    {"conteneur_type": "table", "objet_type": "donnee", "mode": "photos",
     "sql": "SELECT VERS AS version, ACT AS action, TAB AS conteneur, DON AS objet, RANG AS ordre FROM T_COMPO"}
  ],
  "valeurs": [{"mode": "etat", "sql": "SELECT DDV AS domaine, VAL AS code, LIB AS libelle FROM T_DDV"}],
  "relations": [
    {"nature": "jointure", "de_type": "table", "vers_type": "table",
     "sql": "SELECT SRC AS de, CIBLE AS vers, CLE AS champs, CARD AS cardinalite FROM T_LIENS"}
  ]
}
```

### Les deux modes

- `"mode": "etat"` : une ligne par objet, l'état courant. Colonnes facultatives `statut`, `depuis`, `supprime_en`.
- `"mode": "photos"` : une ligne par objet **et par version**, avec une colonne `version` et une colonne `action`. specdb en déduit tout seul : depuis quand l'objet existe, s'il est supprimé et quand, la liste des évolutions, et l'avant/après de chaque attribut modifié (par comparaison avec la version précédente).

### Colonnes attendues par section

| Section | Obligatoires | Facultatives |
|---|---|---|
| `objets` | `code` | `libelle`, `description`, `commentaire`, `format`, `longueur`, `obligatoire`, `domaine`, `url`, `source` ; toute autre colonne va dans `extra` |
| `presences` | `conteneur`, `objet` | `ordre`, `obligatoire`, `commentaire` |
| `valeurs` | `domaine`, `code` | `libelle`, `ordre` |
| `relations` | `de`, `vers` | `champs`, `cardinalite`, `commentaire` |
| `evolutions` (directes) | `version`, `objet`, `action` | `objet_type`, `conteneur`, `attribut`, `avant`, `apres`, `commentaire` |
| en mode `photos` | `version`, `action` en plus | `commentaire_evolution` (le motif du changement) |

Attention à ne pas confondre `commentaire` (une note permanente sur l'objet) et `commentaire_evolution` (le motif d'un changement à une version).

### Plusieurs sources pour un même objet

Deux sections peuvent alimenter le même type d'objet à partir de sources différentes. Chaque section peut porter :

- `"source"` : le nom de la source, affiché dans les réponses (« fiche métier », « dictionnaire.xlsx ») ;
- `"niveau"` : `reference` (fait foi, défaut), `complement` ou `contexte`.

Pour des documents déposés dans l'appli, ces deux informations sont reprises automatiquement du fichier d'origine et du niveau de confiance choisi dans la page Sources.

Quand deux sources donnent le même objet : une information absente d'un côté est complétée par l'autre ; si elles se contredisent, **la source de meilleur niveau l'emporte**, et le désaccord est enregistré dans `divergences`. À niveau égal, la première section garde la main et le désaccord est signalé comme à trancher. Le chatbot mentionne ces désaccords dans ses réponses.

### Tables de correspondance

```json
"correspondances": [
  {"nom": "Reprise des statuts", "domaine": "ddv_statut",
   "sql": "SELECT ANCIEN AS de, NOUVEAU AS vers, COND AS condition FROM T_REPRISE"}
]
```

Colonnes : `de` (obligatoire), `vers` (vide = valeur non reprise), `condition`, `commentaire`. Si `domaine` est donné, specdb contrôle que chaque valeur d'arrivée existe dans ce domaine et n'y est pas supprimée.

### Autres clés

- `versions` : `{"tri": "numerique"}` (défaut : V2 avant V10), `"alpha"`, ou `{"liste": ["V1", "V2"]}` pour imposer l'ordre, ou `{"sql": "SELECT ... AS code"}`.
- `actions` : les codes d'action utilisés par la source, rangés dans les cinq classes `ajout`, `modification`, `inchange`, `suppression`, `deja_supprime`. Un code inconnu est signalé comme anomalie.
- `source` : chemin de la base à lire, si ce n'est ni celle du projet ni la base intermédiaire.
- `vocabulaire` : `[{"terme": "tx", "equivalent": "taux"}]`.
- `meta` : paires clé/valeur libres.

## 3. `config.json` (chatbot)

```json
{
  "titre": "Nom affiché",
  "accueil": "Message d'accueil",
  "types": {
    "donnee": {"nom": "donnée", "pluriel": "données", "mots": ["donnee", "champ", "zone"]},
    "table": {"nom": "table", "pluriel": "tables", "mots": ["table"], "conteneur": true}
  },
  "synonymes": {"tx": "taux", "dt": "date"},
  "exemples": ["Longueur de CODE_X ?"],
  "intentions": [
    {"id": "obligatoires", "mots": ["obligatoire", "champs obligatoires"],
     "sql": "SELECT objet, conteneur FROM presences WHERE obligatoire = 'O' AND conteneur = :code",
     "colonnes": {"objet": "Donnée", "conteneur": "Table"}}
  ]
}
```

- `types.*.mots` : les mots (sans accents) par lesquels les gens désignent ce type d'objet.
- `synonymes` : abréviation ou jargon -> mot du libellé. Sert à rapprocher la question des libellés, jamais à reconnaître un code.
- `intentions` : questions supplémentaires. `sql` peut utiliser `:code`, `:type` (l'objet reconnu) et `:version`. `reponse` est une phrase à trous (`{colonne}`) utilisée quand la requête rend une seule ligne.

## 4. `tests/cas.json`

```json
[
  {"id": 1, "question": "cb de car pour CODE_X", "intention": "format", "objet": "CODE_X", "contient": ["3"]},
  {"id": 2, "question": "longueur de CODE_INCONNU", "etat": "INTROUVABLE"},
  {"id": 3, "question": "évolutions liées à RELANCE", "intention": "evolutions", "theme": "relance", "contient": ["CODE_X"], "absent": ["CODE_Y"]}
]
```

- `etat` attendu : `OK` (défaut), `AMBIGU`, `CONFIRMER`, `INTROUVABLE`, `NON_COMPRIS`, `EXTRAITS`.
- `intention` : `fiche`, `format`, `creation`, `presence`, `contenu`, `inventaire`, `ensemble` (liste d'objets selon un ou plusieurs critères), `pourquoi`, `impact`, `comparer`, `transco`, `aide`, `liens`, `chemin`, `valeurs`, `evolutions`, `supprimes`, `description`, `regles`, `utilisateurs`, `faq`, `passages`, ou l'identifiant d'une intention de `config.json`.
- `contient` / `absent` : textes qui doivent, ou ne doivent pas, figurer dans la réponse.

## 5. `faits.json` (textes)

```json
[
  {"passage": 12, "type": "regle", "texte": "Le délai de clôture est de 30 jours.",
   "citation": "le délai de clôture est de 30 jours", "concerne": ["clôture"],
   "questions": [{"question": "Quel est le délai de clôture ?", "reponse": "30 jours"}]}
]
```

`passage` est le numéro donné dans `passages.md`. **La citation doit exister mot pour mot dans ce passage**, sinon le fait est rejeté à la construction (et signalé dans les anomalies).

## 6. `tools/<outil>/outil.json`

```json
{"nom": "fiche-par-table", "titre": "Fiche par table", "besoin": "...", "format_attendu": "...",
 "donnees": "...", "skills_complementaires": ["confluence"], "mode": "script",
 "parametres": [{"nom": "table", "libelle": "Table", "aide": "code de la table"}],
 "commande": "scripts/run.py"}
```

`mode` : `script` (rejouable sans IA), `mixte` (scripts + rédaction par une IA) ou `agent`. Le script est lancé ainsi :

```
python tools/<outil>/scripts/run.py --projet <dossier du projet> --sortie <dossier de sortie> [--parametre valeur]
```

Il lit `base/spec.sqlite`, écrit ses fichiers dans le dossier de sortie, et affiche un résumé d'une ligne.
