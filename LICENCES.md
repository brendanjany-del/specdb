# Licences et composants fournis

specdb lui-même est sous licence MIT (voir `LICENSE`).

Le code Python de specdb n'utilise que la bibliothèque standard de Python : aucun paquet à installer. Les lecteurs Excel, CSV et Word sont écrits dans ce dépôt.

## Composants tiers embarqués

| Composant | Version | Licence | Fichier dans le dépôt | Source officielle |
|---|---|---|---|---|
| MiniSearch | 7.3.0 | MIT | `chatbot/lib/minisearch.js` | paquet npm `minisearch`, fichier `dist/umd/index.js` |
| sql.js | 1.17.0 | MIT | `chatbot/lib/sqljs.js` | paquet npm `sql.js`, fichier `dist/sql-wasm-inline.js` |
| SQLite (ligne de commande) | 3.55.0 | Domaine public | `outils/sqlite3.exe` | sqlite.org, archive `sqlite-tools-win-x64-3550000.zip` |
| Python embarquable Windows | 3.13.17 | PSF License | `outils/python-3.13.17-embed-amd64.zip` | python.org, `ftp/python/3.13.17/` |

Les textes de licence de MiniSearch et de sql.js sont dans `chatbot/lib/`. Celui de Python est dans l'archive (`LICENSE.txt`).

## Empreintes

Pour vérifier qu'un fichier est bien celui publié par son éditeur :

| Fichier | Empreinte |
|---|---|
| `sqlite-tools-win-x64-3550000.zip` (archive d'origine) | SHA3-256 `44f171f4e6a60b71f07863c30047862cf0a0d0dc980e9db2c11bb14ed447d890`, identique à celle affichée sur la page de téléchargement de sqlite.org |
| `outils/sqlite3.exe` (extrait de cette archive) | SHA-256 `12fcfacba589ec810d824688074c7b5065e0f117378fc5a50a3816a9dc158b18` |
| `outils/python-3.13.17-embed-amd64.zip` | SHA-256 `9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38` |

Les deux fichiers de `outils/` sont facultatifs :

- `sqlite3.exe` sert à interroger une base à la main ou depuis un assistant. specdb ne l'appelle pas : il lit SQLite avec Python.
- l'archive Python n'est utilisée par `lancer.bat` que si aucun Python n'est installé sur le poste. Elle est fournie telle que publiée, non modifiée.

Si la politique de ton organisation interdit les exécutables dans un dépôt, supprime ces deux fichiers : tout le reste fonctionne avec un Python déjà installé.
