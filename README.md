# specdb

Des spécifications à une base structurée, puis de cette base à des outils : chatbot documentaire, contrôles, exports, notes d'évolution.

- **Spec to DB** : lit une base existante, des Excel, des CSV, des Word, du Markdown, et range le tout dans une base SQLite au format commun.
- **DB to Tools** : tire des outils de cette base. Quatre sont fournis, les autres se construisent sur mesure et se rangent dans le projet comme des skills.
- **Chatbot** : un outil particulier, sans IA, qui répond aux questions sur la spécification depuis une simple page web.

Tout tourne sur le poste. Aucune dépendance à installer, aucun appel vers internet, aucune IA appelée par specdb lui-même.

## Démarrer

```
git clone <adresse du dépôt>
cd specdb
lancer.bat            (Windows)
./lancer.sh           (macOS, Linux)
```

`lancer.bat` utilise le Python du poste (3.8 ou plus). S'il n'y en a pas, il prépare celui fourni dans `outils/`. Une page s'ouvre dans le navigateur, servie par un petit serveur local accessible uniquement depuis ce poste.

Pour voir tout de suite ce que ça donne : page **Projets**, bloc **Exemples à charger**. Deux projets inventés (une médiathèque) sont fournis, l'un à partir d'une base existante, l'autre à partir d'un Excel, d'un CSV et d'un Word.

## Parcours 1 : j'ai déjà une base

1. **Projets** : créer le projet.
2. **Sources** : donner le chemin de la base SQLite. Elle est seulement lue. Cliquer sur **Analyser les sources**.
3. **Correspondance** : dire quelle colonne alimente quoi. Soit avec l'assistant de la page, soit avec une IA : **Copier le prompt**, le coller dans l'assistant, puis **Relire le résultat**. Vérifier surtout les versions, les codes d'action et la composition, puis **Enregistrer et construire la base**.
4. **Base et contrôles** : les volumes, et la liste des anomalies trouvées.
5. **Chatbot** : il est déjà généré. L'essayer, lancer les tests, puis copier le dossier `chatbot/` du projet sur un serveur web.

## Parcours 2 : je pars de documents

1. **Projets** : créer le projet.
2. **Sources** : déposer les fichiers. Décrire chacun : ce qu'il contient, où est l'en-tête, comment lire les colonnes. **Analyser les sources**.
3. **Correspondance** : chaque onglet, chaque fichier CSV et chaque tableau Word est devenu une table. Même principe que le parcours 1.
4. Les textes des Word sont découpés en passages et déjà cherchables par le chatbot. Pour qu'il réponde directement, page **Chatbot**, bloc **Textes** : une IA extrait les faits, chacun avec sa citation exacte. Les citations introuvables sont rejetées à la construction.

## Parcours 3 : les outils

Page **Outils**, une fois la base construite.

| Outil | Ce qu'il fait |
|---|---|
| Chatbot documentaire | Répond aux questions sur un objet, son histoire, sa place, des listes à critères combinés, des comparaisons, l'impact d'un changement, les correspondances, les textes |
| Rapport de cohérence | Sources en désaccord, objets supprimés encore utilisés, domaines sans valeurs, liens dans le vide, correspondances vers une valeur inexistante, modifications non tracées |
| Export du dictionnaire | Toute la base en Excel et en Markdown |
| Note d'évolution | Ce qui a changé entre deux versions, filtrable par thème, en HTML (à coller dans Confluence) et en Markdown |
| Validateur de fichier | Contrôle un fichier de données contre la spécification : longueurs, formats, obligatoires, valeurs de domaine |

**Nouvel outil sur mesure** : décrire le besoin, le format attendu, les données et les skills complémentaires (Confluence, Jira...). specdb prépare le dossier `tools/<outil>/` du projet et le prompt. L'IA y construit un skill local, avec le plus possible en script pour qu'il se relance sans elle.

## L'IA : où, et comment

specdb n'appelle jamais une IA de lui-même. Quand une étape en a besoin, il passe par le mode choisi dans **Réglages** :

- **Copier le prompt** : un texte court à coller dans n'importe quel assistant (Kilo dans VS Code, par exemple). Il lui dit quel skill lire, quels fichiers du projet lire, et où écrire.
- **Kilo CLI** : la page lance `kilo run` dans le dossier du projet.
- **Aucune IA** : tout se fait à la main.

Dans tous les cas, l'IA écrit un fichier convenu (`correspondance.json`, `config.json`, `tests/cas.json`, `faits.json`, ou un dossier d'outil), que tu relis avant de construire. Les consignes sont dans `skills/`.

| Étape | Sans IA | Avec IA |
|---|---|---|
| Lire les fichiers, les tableaux, découper les textes | toujours | jamais |
| Correspondance colonnes -> format commun | assistant de la page | propose, tu valides |
| Construire la base, calculer l'historique, contrôler | toujours | jamais |
| Répondre dans le chatbot | toujours | jamais |
| Vocabulaire, jeu de test | à la main | propose, tu valides |
| Faits tirés des textes | - | extrait, specdb vérifie les citations |
| Outils sur mesure | - | construit une fois, puis script |

## Ligne de commande

```
python -m specdb                                  lance l'appli
python -m specdb analyser   <dossier du projet>
python -m specdb construire <dossier du projet>
python -m specdb outil <dossier du projet> note-evolution de=V3 a=V4
python -m specdb prompt <dossier du projet> correspondance
python tests/verifier.py                          vérifie tout le dépôt sur les exemples
```

## Organisation du dépôt

```
specdb/        le code Python (bibliothèque standard uniquement)
chatbot/       le moteur du chatbot : moteur.js, chatbot.js, chatbot.css, lib/
web/           les pages de l'appli locale
skills/        les consignes pour les assistants, une par étape
tools/         les fiches des outils intégrés
exemples/      deux projets inventés, et le script qui les fabrique
tests/         vérification du dépôt, lanceur des cas de test du chatbot
outils/        sqlite3.exe et le Python embarquable Windows (facultatifs)
projets/       tes projets : jamais envoyés dans git
FORMAT.md      tous les formats : base commune, correspondance, config, cas, faits, outils
LICENCES.md    composants tiers, versions, licences, empreintes
```

Rien de propre à une spécification n'est dans le code. Ce qui change d'un projet à l'autre tient dans des fichiers du projet.

## Le chatbot

Il se compose de `moteur.js` (compréhension et réponses), `chatbot.js` (la bulle), de deux librairies locales (sql.js pour lire la base, MiniSearch pour la recherche floue) et de trois fichiers générés par projet : `data.js` (la base, embarquée), `config.js` et `cas.js`.

- Il marche en double-clic sur `index.html`, sans serveur.
- Pour l'ajouter à un site : copier le dossier, puis une ligne dans la page : `<script src="CHEMIN/chatbot/chatbot.js" defer></script>`.
- Il comprend les codes écrits de plusieurs façons, les libellés, les fautes de frappe sur les codes, et les enchaînements (« et sa longueur ? », « et en V3 ? »).
- Il combine les critères : « données obligatoires de la table X modifiées depuis V3 », puis « parmi celles-ci, lesquelles sont numériques ? ». Il rappelle les critères qu'il a compris, et quand il ne trouve rien, il dit lequel bloque.
- Il explique : pourquoi un objet a changé (le motif écrit dans les spécifications), ce qu'un changement toucherait (tables, règles, jointures), ce qui sépare deux versions, deux tables ou deux objets.
- Il connaît les tables de correspondance : « B devient quoi ? », « qu'est-ce qui donne 03 ? ».
- Il prévient de lui-même : objet supprimé, sources en désaccord, modification dans la dernière version, anomalie connue. Et il propose la suite logique sous chaque réponse.
- Il signale toujours un objet supprimé, distingue « créé en V3 » de « présent depuis au moins V1 », et sait redonner l'état d'un objet à une version passée.
- Quand il hésite, il propose des choix. Quand il ne trouve pas, il le dit.
- Les questions posées restent dans le navigateur de la personne. Le bouton « Exporter mes questions » lui permet de les transmettre si elle le veut.

Ajouter un type de question : une entrée dans `intentions` de `config.json`, avec ses mots déclencheurs et sa requête SQL (voir `FORMAT.md`).

### Vérifier qu'il n'appelle rien

- `python tests/verifier.py` contrôle qu'aucun fichier du dépôt ne contient d'appel réseau ni d'adresse internet. Seule exception connue et documentée : le chargeur de sql.js contient un lecteur de fichier qui n'est pas utilisé ici, car son module est embarqué dans le même fichier.
- Les pages générées portent une règle de sécurité (`Content-Security-Policy`) qui fait refuser par le navigateur toute connexion vers un autre site.
- À l'usage : onglet Réseau des outils du navigateur, on ne doit y voir que les fichiers du dossier.

## Sécurité de l'appli locale

- Le serveur n'écoute que sur `127.0.0.1` et refuse les requêtes venant d'une autre adresse.
- Chaque action exige un jeton tiré au hasard à chaque lancement.
- Les bases sources sont ouvertes en lecture seule.
- Les seuls fichiers modifiables depuis la page sont ceux du projet prévus pour ça.
- Les pages générées (chatbot, sorties d'outils) sont servies dans une origine isolée : elles ne peuvent pas piloter l'appli.
- L'option `--auto` de Kilo CLI est désactivée par défaut.
- En mode Kilo CLI, la consigne complète est écrite dans `consigne_ia.md` du projet, et Kilo reçoit une phrase qui y renvoie.

## Limites connues

- Le chatbot répond à ce qui est dans la base. Sur du texte libre, il répond directement seulement si des faits ont été extraits, sinon il montre les extraits les plus proches. Il ne résume pas et ne compare pas.
- Les fichiers Excel sont lus en texte. Les dates sont rendues au format `AAAA-MM-JJ`. Un code saisi comme un nombre a déjà perdu ses zéros dans le fichier : specdb ne peut pas les retrouver.
- Dans un Word sans styles de titre, les lignes courtes numérotées (« 1.2 Contexte ») sont prises pour des titres. Le sommaire est ignoré.
- Les anciens formats `.xls` et `.doc`, les PDF, Confluence et Jira en direct ne sont pas lus. Passer par un export `.xlsx`, `.docx`, CSV ou Markdown.
- Les bases Access et Oracle ne sont pas lues en direct : les exporter vers SQLite ou CSV.
- Un seul utilisateur à la fois par projet.

## Licence

MIT. Voir `LICENSE` et `LICENCES.md` pour les composants tiers.
