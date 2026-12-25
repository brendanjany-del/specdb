/* Rejoue tests/cas.json d'un projet contre le moteur du chatbot.
 *   node tests/lancer_tests.js <dossier du projet> [-v]
 * Les memes cas se rejouent sans Node dans le navigateur : ouvrir chatbot/tests.html du projet.
 */
const fs = require('fs'), path = require('path');
const racine = path.join(__dirname, '..');
const projet = path.resolve(process.argv[2] || '.');
const bavard = process.argv.includes('-v');
const initSql = require(path.join(racine, 'chatbot/lib/sqljs.js'));
const MiniSearch = require(path.join(racine, 'chatbot/lib/minisearch.js'));
const Moteur = require(path.join(racine, 'chatbot/moteur.js'));
initSql().then(SQL => {
  const lire = f => JSON.parse(fs.readFileSync(path.join(projet, f), 'utf8'));
  const config = fs.existsSync(path.join(projet, 'config.json')) ? lire('config.json') : {};
  const moteur = Moteur.creer({ SQL, MiniSearch, config, base: fs.readFileSync(path.join(projet, 'base/spec.sqlite')) });
  const cas = lire('tests/cas.json');
  let ok = 0;
  cas.forEach(c => {
    const r = moteur.evaluer(c);
    if (r.ok) ok++;
    if (!r.ok || bavard) {
      console.log((r.ok ? 'OK  ' : 'KO  ') + '#' + c.id + ' ' + c.question);
      if (!r.ok) console.log('      ' + r.problemes.join(' ; ') + '\n      -> ' + r.reponse.texte.replace(/\n/g, ' / ').slice(0, 260));
    }
  });
  console.log(ok + ' / ' + cas.length + ' cas réussis');
  process.exit(ok === cas.length ? 0 : 1);
});
