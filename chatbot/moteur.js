/* specdb - moteur de chatbot documentaire, sans IA et sans appel exterieur.
 * Fonctionne dans le navigateur (window.SpecdbMoteur) et dans Node (module.exports).
 * Il lit une base au format commun specdb via sql.js et repond par des requetes.
 */
(function (racine, fabrique) {
  if (typeof module === 'object' && module.exports) module.exports = fabrique();
  else racine.SpecdbMoteur = fabrique();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var MOTS_VIDES = ('le la les l un une des du de d a au aux et ou en dans sur pour par avec sans que qu qui quoi ' +
    'quel quelle quels quelles est sont ete etre ont avoir ce cet cette ces ca c se sa son ses leur leurs mon ma mes ' +
    'je j tu il elle on nous vous ils elles moi me m te t y ne n pas tout tous toute toutes donne donner dire ' +
    'savoir voudrais voudrai veux veut peux peut pouvez stp svp merci bonjour salut hello est-ce si alors donc ' +
    'liste lister affiche afficher montre montrer indique indiquer trouve trouver cherche chercher ' +
    'faut fait faire as ai avez besoin lie liee lies liees concernant concerne possible possibles ' +
    'actuel actuelle actuellement exactement svp info infos information informations existe existent existant disponible disponibles total').split(' ');

  // Intentions integrees. "mots" : expressions declencheuses (sans accents). Le poids favorise les expressions longues.
  var INTENTIONS = [
    { id: 'format', mots: ['longueur', 'taille', 'combien de caractere', 'cb de car', 'nb de car', 'nombre de caractere', 'type', 'format', 'nb car', 'cb car'] },
    { id: 'creation', mots: ['depuis quand', 'quelle version', 'version de creation', 'date de creation', 'cree', 'creation', 'apparu', 'apparition', 'ajoute en', 'a partir de quelle version', 'depuis quelle version', 'quand a ete ajoute', 'existe depuis'] },
    { id: 'presence', mots: ['dans quelle table', 'dans quel', 'ou trouve', 'ou est', 'ou se trouve', 'present dans', 'presente dans', 'presence', 'utilise dans', 'figure dans', 'quelle table contient', 'ou trouve t on'] },
    { id: 'contenu', mots: ['contenu', 'contient', 'composition', 'compose', 'combien de', 'liste des champ', 'quelles donnee dans', 'quels champ dans', 'champ de la table', 'donnee de la table', 'colonne de', 'structure'] },
    { id: 'chemin', mots: ['chemin', 'aller de', 'relier', 'jointure entre', 'comment joindre', 'lien entre', 'passer de'] },
    { id: 'liens', mots: ['lien', 'relation', 'jointure', 'liee a quelle', 'rattache', 'cle etrangere', 'dependance'] },
    { id: 'valeurs', mots: ['valeur', 'domaine de valeur', 'veut dire', 'signifie', 'signification', 'sens de', 'code possible', 'liste de valeur', 'correspond a quoi', 'nomenclature'] },
    { id: 'evolutions', mots: ['evolution', 'historique', 'change', 'changement', 'modifie', 'modification', 'modif', 'nouveaute', 'quoi de neuf', 'a bouge', 'histoire'] },
    { id: 'supprimes', mots: ['supprime', 'suppression', 'hs', 'hors service', 'existe encore', 'existe toujours', 'toujours actif', 'encore actif', 'obsolete', 'retire'] },
    { id: 'description', mots: ['description', 'decrit', 'definition', 'commentaire', 'a quoi sert', 'sert a quoi', 'explique', 'explication', 'c est quoi', 'qu est ce que'] },
    { id: 'regles', mots: ['regle', 'rg', 'regle de gestion', 'controle', 'contrainte'] },
    { id: 'utilisateurs', mots: ['qui utilise', 'utilise par', 'quels champ utilise', 'quelles donnee utilise', 'ou est utilise', 'utilisateur de'] }
  ];
  var PRIORITE_FAIBLE = { description: 1, regles: 1, contenu: 1 };

  function sansAccents(s) { return s.normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
  function normaliser(s) { return sansAccents(String(s == null ? '' : s)).toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim(); }
  function compacter(s) { return normaliser(s).replace(/ /g, ''); }
  function racine(m) {
    if (m.length > 3 && /[sx]$/.test(m) && !/ss$/.test(m)) m = m.slice(0, -1);
    if (m.length > 4 && /ee$/.test(m)) m = m.slice(0, -1);
    if (m.length > 4 && /er$/.test(m)) m = m.slice(0, -1);
    return m;
  }
  function distance(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return max + 1;
    var prec = [], i, j;
    for (j = 0; j <= b.length; j++) prec[j] = j;
    for (i = 1; i <= a.length; i++) {
      var cour = [i], mini = i;
      for (j = 1; j <= b.length; j++) {
        cour[j] = Math.min(prec[j] + 1, cour[j - 1] + 1, prec[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (cour[j] < mini) mini = cour[j];
      }
      if (mini > max) return max + 1;
      prec = cour;
    }
    return prec[b.length];
  }
  function proche(a, b) {
    if (a === b) return true;
    if (/^\d+$/.test(a) || /^\d+$/.test(b)) return false;
    var court = a.length < b.length ? a : b, long_ = a.length < b.length ? b : a;
    if (court.length >= 4 && long_.indexOf(court) === 0 && long_.length - court.length <= 3) return true;
    if (court.length >= 5 && distance(a, b, 1) <= 1) return true;
    if (court.length >= 9 && distance(a, b, 2) <= 2) return true;
    return false;
  }

  function creer(options) {
    var SQL = options.SQL, MiniSearch = options.MiniSearch, config = options.config || {};
    var db = new SQL.Database(options.base);
    var types = config.types || {};
    var synonymes = {};
    Object.keys(config.synonymes || {}).forEach(function (k) { synonymes[normaliser(k)] = normaliser(config.synonymes[k]); });

    function q(sql, params) {
      var st = db.prepare(sql), res = [];
      try {
        st.bind(params || {});
        while (st.step()) res.push(st.getAsObject());
      } finally { st.free(); }
      return res;
    }
    function existe(table) { try { return q('SELECT COUNT(*) n FROM ' + table)[0].n > 0; } catch (e) { return false; } }

    q('SELECT terme, equivalent FROM vocabulaire').forEach(function (v) {
      if (v.terme && v.equivalent) synonymes[normaliser(v.terme)] = normaliser(v.equivalent);
    });
    var meta = {};
    q('SELECT cle, valeur FROM meta').forEach(function (m) { meta[m.cle] = m.valeur; });
    var versions = q('SELECT code, ordre FROM versions ORDER BY ordre');
    var ordreVersion = {};
    versions.forEach(function (v) { ordreVersion[v.code] = v.ordre; });
    var typesConteneurs = q('SELECT DISTINCT conteneur_type t FROM presences').map(function (r) { return r.t; });
    Object.keys(types).forEach(function (t) { if (types[t].conteneur && typesConteneurs.indexOf(t) < 0) typesConteneurs.push(t); });

    function nomType(t, pluriel) {
      var d = types[t];
      if (!d) return t + (pluriel ? 's' : '');
      return pluriel ? (d.pluriel || d.nom + 's') : (d.nom || t);
    }
    function decouper(texte) { return normaliser(texte).split(' ').filter(Boolean); }
    // racines avec synonymes : sert a indexer et a comparer les libelles, jamais a reconnaitre un code
    function racines(texte) {
      return decouper(texte).map(function (m) { return synonymes[m] || synonymes[racine(m)] || m; })
        .join(' ').split(' ').filter(Boolean).map(racine);
    }

    // ------------------------------------------------------------------ index des objets
    var objets = q('SELECT type, code, libelle, statut, domaine FROM objets');
    var parCompact = {};
    objets.forEach(function (o, i) {
      o.id = i;
      o.compact = compacter(o.code);
      o.motsCode = racines(o.code);
      o.motsLibelle = racines(o.libelle || '').filter(function (m) { return MOTS_VIDES.indexOf(m) < 0; });
      (parCompact[o.compact] = parCompact[o.compact] || []).push(o);
    });
    var motsTypes = {};
    Object.keys(types).forEach(function (t) {
      (types[t].mots || []).concat([types[t].nom || t]).forEach(function (m) {
        racines(m).forEach(function (r) { if (r.length > 1) motsTypes[r] = t; });
      });
    });
    var indexObjets = new MiniSearch({
      fields: ['c', 'l'], storeFields: ['i'], idField: 'i',
      tokenize: function (s) { return s.split(' ').filter(Boolean); },
      searchOptions: { fuzzy: 0.2, prefix: true, combineWith: 'OR', boost: { c: 2 } }
    });
    indexObjets.addAll(objets.map(function (o) {
      return { i: o.id, c: o.motsCode.join(' ') + ' ' + o.compact, l: o.motsLibelle.join(' ') };
    }));

    // ------------------------------------------------------------------ index des textes
    var textes = [], indexTextes = null;
    if (existe('questions') || existe('passages')) {
      q('SELECT q.id, q.question, q.reponse, f.citation, f.statut, p.section, d.chemin FROM questions q ' +
        'JOIN faits f ON f.id = q.fait JOIN passages p ON p.id = f.passage LEFT JOIN documents d ON d.id = p.document')
        .forEach(function (r) { textes.push({ genre: 'question', t: r.question, r: r }); });
      q('SELECT f.id, f.texte, f.citation, f.statut, p.section, d.chemin FROM faits f JOIN passages p ON p.id = f.passage ' +
        'LEFT JOIN documents d ON d.id = p.document')
        .forEach(function (r) { textes.push({ genre: 'fait', t: r.texte, r: r }); });
      q('SELECT p.id, p.texte, p.section, p.type, d.chemin FROM passages p LEFT JOIN documents d ON d.id = p.document')
        .forEach(function (r) { textes.push({ genre: 'passage', t: (r.section || '') + ' ' + r.texte, r: r }); });
      textes.forEach(function (t, i) { t.i = i; t.mots = racines(t.t).filter(function (m) { return MOTS_VIDES.indexOf(m) < 0; }); });
      indexTextes = new MiniSearch({
        fields: ['m'], storeFields: ['i'], idField: 'i',
        tokenize: function (s) { return s.split(' ').filter(Boolean); },
        searchOptions: { fuzzy: 0.2, prefix: true, combineWith: 'OR' }
      });
      indexTextes.addAll(textes.map(function (t) { return { i: t.i, m: t.mots.join(' ') }; }));
    }

    // ------------------------------------------------------------------ analyse
    var intentions = INTENTIONS.concat((config.intentions || []).map(function (i) {
      return { id: i.id, mots: i.mots || [], sql: i.sql, reponse: i.reponse, colonnes: i.colonnes, cible: i.cible };
    })).map(function (i) {
      return Object.assign({}, i, { expr: i.mots.map(function (m) { return racines(m); }) });
    });

    function trouverSequence(mots, expr, pris) {
      for (var i = 0; i + expr.length <= mots.length; i++) {
        var ok = true;
        for (var j = 0; j < expr.length; j++) {
          var m = mots[i + j], e = expr[j];
          if (!(m === e || (e.length >= 6 && m.length >= 5 && distance(m, e, 1) <= 1) ||
                (e.length >= 5 && m.indexOf(e) === 0 && m.length - e.length <= 4))) { ok = false; break; }
        }
        if (ok) return i;
      }
      return -1;
    }

    function trouverVersion(brut, mots) {
      // "depuis la V12", "a partir de V3", "en V4", "version 12", "en 2024.1"
      var res = { depuis: null, exacte: null, positions: [] };
      if (!versions.length) return res;
      var connues = versions.map(function (v) { var c = compacter(v.code); return { code: v.code, c: c, num: c.replace(/^[a-z]+/, '') }; });
      for (var i = 0; i < mots.length; i++) {
        var prefixe = (mots[i] === 'version' || mots[i] === 'v') ? 1 : 0, trouve = null, taille = 0;
        for (var n = 3; n >= 1 && !trouve; n--) {
          var x = mots.slice(i + prefixe, i + prefixe + n).join('');
          if (!x) continue;
          for (var k = 0; k < connues.length && !trouve; k++) {
            var v = connues[k], numerique = /^\d+$/.test(v.c);
            // une version qui n'est qu'un nombre ne compte que si un mot l'annonce ("en 12", "version 12")
            if (x === v.c && (!numerique || prefixe || /^(en|depuis|version|v)$/.test(mots[i - 1] || ''))) trouve = v.code;
            else if (prefixe && v.num && x === v.num) trouve = v.code;
          }
          if (trouve) taille = prefixe + n;
        }
        if (!trouve) continue;
        var avant = mots.slice(Math.max(0, i - 4), i).join(' ');
        for (var j = i; j < i + taille; j++) res.positions.push(j);
        if (/(depuis|partir|apres|a compter)/.test(avant)) res.depuis = trouve; else res.exacte = trouve;
        i += taille - 1;
      }
      return res;
    }

    function chercherCodes(brut, mots) {
      // Codes exacts : fenetres de 1 a 5 mots, comparees sans espace ni ponctuation.
      var trouves = [], pris = {};
      for (var taille = Math.min(5, mots.length); taille >= 1; taille--) {
        for (var i = 0; i + taille <= mots.length; i++) {
          var libre = true, k;
          for (k = i; k < i + taille; k++) if (pris[k]) libre = false;
          if (!libre) continue;
          var c = mots.slice(i, i + taille).join('');
          var cands = parCompact[c];
          if (!cands) continue;
          // un seul mot : s'il est tres court, courant, ou sans chiffre ni "_" (un mot ordinaire),
          // il ne compte comme code que s'il est ecrit exactement comme dans la base
          if (taille === 1 && (c.length <= 2 || MOTS_VIDES.indexOf(c) >= 0 || motsTypes[racine(c)] ||
              cands.every(function (o) { return /^[A-Za-z\u00C0-\u017F]+$/.test(o.code); }))) {
            // code tres court ou mot courant : exige l'ecriture exacte dans la question
            var exact = cands.filter(function (o) {
              return new RegExp('(^|[^A-Za-z0-9_])' + o.code.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '($|[^A-Za-z0-9_])').test(brut);
            });
            if (!exact.length) continue;
            cands = exact;
          }
          for (k = i; k < i + taille; k++) pris[k] = true;
          trouves.push({ position: i, taille: taille, objets: cands });
        }
      }
      trouves.sort(function (a, b) { return a.position - b.position; });
      return { trouves: trouves, pris: pris };
    }

    function codeApprochant(mots, pris) {
      // faute de frappe dans un code long : distance 1, resultat unique
      var meilleur = null, nb = 0;
      for (var taille = Math.min(5, mots.length); taille >= 1; taille--) {
        for (var i = 0; i + taille <= mots.length; i++) {
          var libre = true, k;
          for (k = i; k < i + taille; k++) if (pris[k]) libre = false;
          if (!libre) continue;
          var c = mots.slice(i, i + taille).join('');
          if (c.length < 7) continue;
          objets.forEach(function (o) {
            if (o.compact.length >= 7 && distance(c, o.compact, 1) <= 1) {
              if (!meilleur || meilleur.objet !== o) nb++;
              meilleur = { objet: o, position: i, taille: taille };
            }
          });
          if (meilleur) return nb === 1 ? meilleur : null;
        }
      }
      return null;
    }

    function chercherLibelle(motsQ, typeSouhaite, typesAcceptes) {
      if (!motsQ.length) return [];
      var ids = {};
      indexObjets.search(motsQ.join(' ')).slice(0, 60).forEach(function (r) { ids[r.i] = true; });
      var res = [];
      Object.keys(ids).forEach(function (i) {
        var o = objets[i];
        if (typesAcceptes && typesAcceptes.indexOf(o.type) < 0) return;
        var cible = o.motsLibelle.concat(o.motsCode), n = 0, vusL = {};
        motsQ.forEach(function (m) {
          for (var k = 0; k < cible.length; k++) if (proche(m, cible[k])) { n++; vusL[cible[k]] = true; return; }
        });
        if (!n) return;
        var nl = o.motsLibelle.filter(function (m) { return vusL[m]; }).length;
        var cq = n / motsQ.length, cl = o.motsLibelle.length ? nl / o.motsLibelle.length : 0;
        res.push({ objet: o, cq: cq, cl: cl, score: cq * 2 + cl + (typeSouhaite && o.type === typeSouhaite ? 0.3 : 0) + (o.statut === 'HS' ? -0.05 : 0) });
      });
      res.sort(function (a, b) { return b.score - a.score; });
      return res;
    }

    function chercherTextes(motsQ) {
      if (!indexTextes || !motsQ.length) return [];
      var res = [];
      indexTextes.search(motsQ.join(' ')).slice(0, 40).forEach(function (r) {
        var t = textes[r.i], n = 0;
        motsQ.forEach(function (m) { for (var k = 0; k < t.mots.length; k++) if (proche(m, t.mots[k])) { n++; return; } });
        if (!n) return;
        var cq = n / motsQ.length, ct = n / Math.max(1, t.genre === 'passage' ? motsQ.length : t.mots.length);
        res.push({ t: t, cq: cq, score: cq * 2 + ct + (t.genre === 'question' ? 0.5 : t.genre === 'fait' ? 0.25 : 0) });
      });
      res.sort(function (a, b) { return b.score - a.score; });
      return res;
    }

    // ------------------------------------------------------------------ mise en forme
    function ficheObjet(type, code) {
      return q('SELECT * FROM objets WHERE type = :t AND code = :c', { ':t': type, ':c': code })[0];
    }
    function depuisTexte(r) {
      if (!r.depuis) return 'version de création non renseignée';
      return (r.depuis_certain === 0 ? 'depuis au moins ' : 'depuis ') + r.depuis;
    }
    function creeTexte(r) {
      if (!r.depuis) return 'version de création non renseignée';
      return r.depuis_certain === 0 ? 'présent depuis au moins ' + r.depuis + ' (première version connue)' : 'créé en ' + r.depuis;
    }
    function hsTexte(r) {
      if (r.statut !== 'HS') return '';
      if (!r.supprime_en) return 'HS (supprimé)';
      return r.supprime_certain === 0 ? 'HS, supprimé en ' + r.supprime_en + ' ou avant' : 'HS, supprimé en ' + r.supprime_en;
    }
    function titre(o) { return o.code + (o.libelle ? ' (' + o.libelle + ')' : ''); }
    function nomConteneur(p) { return p.conteneur + (typesConteneurs.length > 1 && p.conteneur_type ? ' (' + nomType(p.conteneur_type) + ')' : ''); }
    function etatEn(o, version) {
      // Reconstitue l'objet tel qu'il etait a une version, en annulant les evolutions posterieures.
      var cible = ordreVersion[version], e = Object.assign({}, o);
      if (cible == null) return o;
      q('SELECT e.*, v.ordre FROM evolutions e JOIN versions v ON v.code = e.version WHERE e.objet_type = :t AND e.objet = :c ' +
        'AND e.conteneur IS NULL ORDER BY v.ordre DESC', { ':t': o.type, ':c': o.code }).forEach(function (ev) {
        if (ev.ordre <= cible) return;
        if (ev.attribut && ev.attribut in e) e[ev.attribut] = ev.avant;
        if (ev.action === 'S') { e.statut = 'ACTIF'; e.supprime_en = null; }
      });
      e.enVersion = version;
      if (o.depuis && ordreVersion[o.depuis] > cible && o.depuis_certain !== 0) e.pasEncore = true;
      if (o.statut === 'HS' && o.supprime_en && ordreVersion[o.supprime_en] <= cible) { e.statut = 'HS'; e.supprime_en = o.supprime_en; }
      return e;
    }
    function alerteHS(o) { var h = hsTexte(o); return h ? [{ type: 'alerte', texte: 'Attention : ' + titre(o) + ' est ' + h + '.' }] : []; }
    function estConteneur(o) { return typesConteneurs.indexOf(o.type) >= 0; }
    function action(a) { return { A: 'ajout', M: 'modification', S: 'suppression', '?': 'changement non tracé' }[a] || a; }

    // ------------------------------------------------------------------ intentions
    var executer = {
      fiche: function (a) {
        var o = a.objet, l = [];
        if (o.type === 'domaine') return executer.valeurs(a);
        var lignes = [['Type', nomType(o.type)]];
        if (o.libelle) lignes.push(['Libellé', o.libelle]);
        if (o.format || o.longueur) lignes.push(['Format', [o.format, o.longueur].filter(Boolean).join(' ')]);
        if (o.obligatoire) lignes.push(['Obligatoire', o.obligatoire]);
        if (o.domaine) lignes.push(['Domaine', o.domaine]);
        lignes.push(['Création', creeTexte(o)]);
        lignes.push(['Statut', hsTexte(o) || 'actif']);
        if (o.description) lignes.push(['Description', o.description]);
        if (o.commentaire) lignes.push(['Commentaire', o.commentaire]);
        var pres = q('SELECT conteneur FROM presences WHERE objet_type = :t AND objet = :c ORDER BY conteneur', { ':t': o.type, ':c': o.code });
        if (pres.length) lignes.push(['Présent dans', pres.map(function (p) { return p.conteneur; }).join(', ')]);
        if (estConteneur(o)) {
          var n = q('SELECT COUNT(*) n, SUM(statut = \'HS\') hs FROM presences WHERE conteneur_type = :t AND conteneur = :c', { ':t': o.type, ':c': o.code })[0];
          if (n.n) lignes.push(['Contenu', n.n + ' éléments' + (n.hs ? ', dont ' + n.hs + ' HS' : '')]);
        }
        l.push({ type: 'texte', texte: titre(o) });
        l.push({ type: 'tableau', colonnes: ['', ''], lignes: lignes });
        if (o.url) l.push({ type: 'lien', url: o.url, texte: 'Voir la fiche' });
        return l;
      },
      format: function (a) {
        var o = a.objet;
        if (!o.format && !o.longueur) return [{ type: 'texte', texte: titre(o) + ' : format et longueur non renseignés.' }].concat(alerteHS(o));
        return [{ type: 'texte', texte: titre(o) + ' : ' + (o.format ? 'type ' + o.format : 'type non renseigné') +
          (o.longueur ? ', longueur ' + o.longueur : ', longueur non renseignée') + '.' }].concat(alerteHS(o));
      },
      creation: function (a) {
        var o = a.objet, l = [{ type: 'texte', texte: titre(o) + ' : ' + creeTexte(o) + '.' }];
        var pres = q('SELECT conteneur, conteneur_type, depuis, depuis_certain, statut, supprime_en, supprime_certain FROM presences ' +
          'WHERE objet_type = :t AND objet = :c ORDER BY conteneur', { ':t': o.type, ':c': o.code });
        if (pres.length > 1 || (pres.length === 1 && pres[0].depuis !== o.depuis)) {
          l.push({ type: 'tableau', colonnes: ['Dans', 'Présence', 'Statut'], lignes: pres.map(function (p) {
            return [nomConteneur(p), depuisTexte(p), hsTexte(p) || 'actif'];
          }) });
        }
        return l.concat(alerteHS(o));
      },
      presence: function (a) {
        var o = a.objet;
        if (estConteneur(o)) return executer.contenu(a);
        var pres = q('SELECT conteneur, conteneur_type, depuis, depuis_certain, statut, supprime_en, supprime_certain FROM presences ' +
          'WHERE objet_type = :t AND objet = :c', { ':t': o.type, ':c': o.code });
        if (!pres.length) return [{ type: 'texte', texte: titre(o) + " n'est présent dans aucun conteneur connu." }].concat(alerteHS(o));
        pres.sort(function (x, y) { return (ordreVersion[x.depuis] || 0) - (ordreVersion[y.depuis] || 0) || (x.conteneur < y.conteneur ? -1 : 1); });
        return [{ type: 'texte', texte: titre(o) + ' est présent dans ' + pres.length + ' ' + (pres.length > 1 ? 'endroits' : 'endroit') + ' :' },
          { type: 'tableau', colonnes: ['Dans', 'Présence', 'Statut'], lignes: pres.map(function (p) {
            return [nomConteneur(p), depuisTexte(p), hsTexte(p) || 'actif'];
          }) }].concat(alerteHS(o));
      },
      contenu: function (a) {
        var o = a.objet;
        if (!estConteneur(o)) return executer.presence(a);
        var ls = q('SELECT p.objet, o.libelle, o.format, o.longueur, p.obligatoire, p.depuis, p.depuis_certain, p.statut, p.supprime_en, p.supprime_certain ' +
          'FROM presences p LEFT JOIN objets o ON o.type = p.objet_type AND o.code = p.objet ' +
          'WHERE p.conteneur_type = :t AND p.conteneur = :c ORDER BY CAST(p.ordre AS INTEGER), p.objet', { ':t': o.type, ':c': o.code });
        var hs = ls.filter(function (x) { return x.statut === 'HS'; }).length;
        return [{ type: 'texte', texte: titre(o) + ' : ' + ls.length + ' éléments' + (hs ? ', dont ' + hs + ' HS' : '') + '.' },
          { type: 'tableau', colonnes: ['Code', 'Libellé', 'Format', 'Oblig.', 'Présence', 'Statut'], lignes: ls.map(function (x) {
            return [x.objet, x.libelle || '', [x.format, x.longueur].filter(Boolean).join(' '), x.obligatoire || '', depuisTexte(x), hsTexte(x) || 'actif'];
          }) }].concat(alerteHS(o));
      },
      liens: function (a) {
        var o = a.objet;
        var ls = q("SELECT nature, de, vers, champs, cardinalite, certitude FROM relations WHERE (de = :c OR vers = :c) AND nature <> 'concerne'", { ':c': o.code });
        if (!ls.length) return [{ type: 'texte', texte: titre(o) + " n'a aucun lien connu." }];
        return [{ type: 'texte', texte: titre(o) + ' : ' + ls.length + ' lien' + (ls.length > 1 ? 's' : '') + '.' },
          { type: 'tableau', colonnes: ['De', 'Vers', 'Par', 'Cardinalité'], lignes: ls.map(function (r) {
            return [r.de, r.vers, r.champs || '', (r.cardinalite || '') + (r.certitude && r.certitude !== 'sur' ? ' (lien déduit)' : '')];
          }) }];
      },
      chemin: function (a) {
        var dep = a.objets[0], arr = a.objets[1];
        var aretes = q("SELECT de, vers, champs FROM relations WHERE nature <> 'concerne'");
        var voisins = {};
        aretes.forEach(function (r) {
          (voisins[r.de] = voisins[r.de] || []).push({ n: r.vers, r: r });
          (voisins[r.vers] = voisins[r.vers] || []).push({ n: r.de, r: r });
        });
        var file = [dep.code], prec = {}; prec[dep.code] = null;
        while (file.length) {
          var n = file.shift();
          if (n === arr.code) break;
          (voisins[n] || []).forEach(function (v) { if (!(v.n in prec)) { prec[v.n] = { de: n, r: v.r }; file.push(v.n); } });
        }
        if (!(arr.code in prec)) return [{ type: 'texte', texte: 'Aucun chemin connu entre ' + dep.code + ' et ' + arr.code + '.' }];
        var etapes = [], c = arr.code;
        while (prec[c]) { etapes.unshift([prec[c].de, c, prec[c].r.champs || '']); c = prec[c].de; }
        return [{ type: 'texte', texte: 'Chemin le plus court de ' + dep.code + ' à ' + arr.code + ' : ' + [dep.code].concat(etapes.map(function (e) { return e[1]; })).join(' → ') + '.' },
          { type: 'tableau', colonnes: ['De', 'Vers', 'Jointure sur'], lignes: etapes }];
      },
      valeurs: function (a) {
        var o = a.objet, dom = o.type === 'domaine' ? o.code : o.domaine;
        if (!dom) return [{ type: 'texte', texte: titre(o) + " n'a pas de domaine de valeurs." }];
        var vs = q('SELECT code, libelle, statut FROM valeurs WHERE domaine = :d ORDER BY CAST(ordre AS INTEGER), code', { ':d': dom });
        if (!vs.length) return [{ type: 'texte', texte: 'Aucune valeur connue pour le domaine ' + dom + '.' }];
        var prefixe = o.type === 'domaine' ? 'Domaine ' + titre(o) : titre(o) + ', domaine ' + dom;
        if (a.valeur) {
          var v = vs.filter(function (x) { return x.code.toUpperCase() === a.valeur.toUpperCase(); })[0];
          if (v) return [{ type: 'texte', texte: prefixe + ' : ' + v.code + ' = ' + (v.libelle || 'libellé non renseigné') + (v.statut === 'HS' ? ' (HS)' : '') + '.' }].concat(alerteHS(o));
        }
        return [{ type: 'texte', texte: prefixe + ' : ' + vs.length + ' valeurs.' },
          { type: 'tableau', colonnes: ['Code', 'Libellé'], lignes: vs.map(function (x) { return [x.code, (x.libelle || '') + (x.statut === 'HS' ? ' (HS)' : '')]; }) }].concat(alerteHS(o));
      },
      evolutions: function (a) {
        var cond = ['1 = 1'], p = {}, quoi = '';
        if (a.objet) {
          cond.push('(e.objet = :c OR e.conteneur = :c)'); p[':c'] = a.objet.code; quoi = ' pour ' + titre(a.objet);
        }
        if (!a.objet && a.typeSouhaite) { cond.push('e.objet_type = :ty'); p[':ty'] = a.typeSouhaite; quoi = ' sur les ' + nomType(a.typeSouhaite, true); }
        if (a.version && a.version.exacte) { cond.push('e.version = :v'); p[':v'] = a.version.exacte; quoi += ' en ' + a.version.exacte; }
        var ls = q('SELECT e.*, v.ordre FROM evolutions e LEFT JOIN versions v ON v.code = e.version WHERE ' + cond.join(' AND ') +
          ' ORDER BY v.ordre, e.objet_type, e.objet, e.conteneur', p);
        if (a.version && a.version.depuis) {
          var mini = ordreVersion[a.version.depuis];
          ls = ls.filter(function (e) { return e.ordre >= mini; });
          quoi += ' depuis ' + a.version.depuis;
        }
        if (a.theme) {
          var th = racines(a.theme);
          ls = ls.filter(function (e) {
            var mots = racines(e.commentaire || '');
            return th.every(function (t) { return mots.indexOf(t) >= 0; });
          });
          quoi += ' liées à « ' + a.theme + ' »';
        }
        if (!ls.length) return [{ type: 'texte', texte: 'Aucune évolution trouvée' + quoi + '.' }];
        return [{ type: 'texte', texte: ls.length + ' évolution' + (ls.length > 1 ? 's' : '') + quoi + '.' },
          { type: 'tableau', colonnes: ['Version', 'Objet', 'Dans', 'Action', 'Détail', 'Commentaire'], lignes: ls.map(function (e) {
            var det = e.attribut ? e.attribut + ' : ' + (e.avant == null ? 'vide' : e.avant) + ' → ' + (e.apres == null ? 'vide' : e.apres) : '';
            return [e.version, e.objet, e.conteneur || '', action(e.action), det, e.commentaire || ''];
          }) }].concat(a.objet ? alerteHS(a.objet) : []);
      },
      supprimes: function (a) {
        if (a.objet && !estConteneur(a.objet)) {
          var o = a.objet, h = hsTexte(o);
          var com = h ? q("SELECT commentaire FROM evolutions WHERE objet_type = :t AND objet = :c AND action = 'S' AND conteneur IS NULL", { ':t': o.type, ':c': o.code })[0] : null;
          return [{ type: 'texte', texte: titre(o) + ' : ' + (h ? h + (com && com.commentaire ? ' (' + com.commentaire + ')' : '') : 'toujours actif') + '.' }];
        }
        var ls;
        if (a.objet) {
          ls = q("SELECT p.objet code, o.libelle, p.supprime_en, p.supprime_certain, p.statut FROM presences p LEFT JOIN objets o ON o.type = p.objet_type AND o.code = p.objet " +
            "WHERE p.conteneur = :c AND p.statut = 'HS' ORDER BY p.objet", { ':c': a.objet.code });
        } else {
          ls = q("SELECT code, libelle, type, supprime_en, supprime_certain, statut FROM objets WHERE statut = 'HS'" + (a.typeSouhaite ? ' AND type = :t' : '') + ' ORDER BY type, code',
            a.typeSouhaite ? { ':t': a.typeSouhaite } : {});
        }
        var ou = a.objet ? ' dans ' + a.objet.code : '';
        if (!ls.length) return [{ type: 'texte', texte: 'Aucun élément supprimé' + ou + '.' }];
        return [{ type: 'texte', texte: ls.length + ' élément' + (ls.length > 1 ? 's' : '') + ' HS' + ou + '.' },
          { type: 'tableau', colonnes: ['Code', 'Libellé', 'Statut'], lignes: ls.map(function (x) { return [x.code, x.libelle || '', hsTexte(x)]; }) }];
      },
      description: function (a) {
        var o = a.objet, l = [];
        if (!o.description && !o.commentaire) return executer.fiche(a);
        l.push({ type: 'texte', texte: titre(o) + (o.description ? ' : ' + o.description : '') });
        if (o.commentaire) l.push({ type: 'citation', texte: o.commentaire, source: 'Commentaire des spécifications' });
        return l.concat(alerteHS(o));
      },
      regles: function (a) {
        var o = a.objet;
        if (o.type === 'regle') return executer.fiche(a);
        var ls = q("SELECT g.code, g.libelle, g.description, g.statut, g.supprime_en, g.supprime_certain, r.certitude FROM relations r " +
          "JOIN objets g ON g.code = r.de AND (r.de_type IS NULL OR g.type = r.de_type) WHERE r.nature = 'concerne' AND r.vers = :c ORDER BY g.code", { ':c': o.code });
        if (!ls.length) return [{ type: 'texte', texte: 'Aucune règle rattachée à ' + titre(o) + '.' }].concat(alerteHS(o));
        return [{ type: 'texte', texte: ls.length + ' règle' + (ls.length > 1 ? 's' : '') + ' pour ' + titre(o) + ' :' },
          { type: 'tableau', colonnes: ['Règle', 'Libellé', 'Texte', 'Statut'], lignes: ls.map(function (g) {
            return [g.code, g.libelle || '', g.description || '', (hsTexte(g) || 'active') + (g.certitude && g.certitude !== 'sur' ? ' (lien déduit)' : '')];
          }) }].concat(alerteHS(o));
      },
      inventaire: function (a) {
        var ls = q('SELECT code, libelle, statut, supprime_en, supprime_certain FROM objets WHERE type = :t ORDER BY code', { ':t': a.typeSouhaite });
        if (!ls.length) return [{ type: 'texte', texte: 'Aucun objet de type ' + nomType(a.typeSouhaite) + '.' }];
        var hs = ls.filter(function (x) { return x.statut === 'HS'; }).length;
        return [{ type: 'texte', texte: ls.length + ' ' + nomType(a.typeSouhaite, ls.length > 1) + (hs ? ', dont ' + hs + ' HS' : '') + '.' },
          { type: 'tableau', colonnes: ['Code', 'Libellé', 'Statut'], lignes: ls.map(function (x) { return [x.code, x.libelle || '', hsTexte(x) || 'actif']; }) }];
      },
      utilisateurs: function (a) {
        var o = a.objet, dom = o.type === 'domaine' ? o.code : o.domaine;
        if (!dom) return executer.presence(a);
        var ls = q('SELECT code, libelle, type, statut, supprime_en, supprime_certain FROM objets WHERE domaine = :d ORDER BY code', { ':d': dom });
        if (!ls.length) return [{ type: 'texte', texte: 'Le domaine ' + dom + " n'est utilisé par aucun objet." }];
        return [{ type: 'texte', texte: 'Le domaine ' + dom + ' est utilisé par ' + ls.length + ' objet' + (ls.length > 1 ? 's' : '') + ' :' },
          { type: 'tableau', colonnes: ['Code', 'Libellé', 'Statut'], lignes: ls.map(function (x) { return [x.code, x.libelle || '', hsTexte(x) || 'actif']; }) }];
      }
    };

    function executerSql(intention, a) {
      // intention declaree dans la configuration : une requete a parametres nommes
      var p = {};
      if (/:code\b/.test(intention.sql)) p[':code'] = a.objet ? a.objet.code : null;
      if (/:type\b/.test(intention.sql)) p[':type'] = a.objet ? a.objet.type : null;
      if (/:version\b/.test(intention.sql)) p[':version'] = a.version && (a.version.exacte || a.version.depuis) || meta.version_reference || null;
      var ls = q(intention.sql, p);
      if (!ls.length) return [{ type: 'texte', texte: 'Aucun résultat.' }];
      if (intention.reponse && ls.length === 1) {
        return [{ type: 'texte', texte: intention.reponse.replace(/\{(\w+)\}/g, function (_, k) { return ls[0][k] == null ? 'non renseigné' : ls[0][k]; }) }];
      }
      var cols = Object.keys(ls[0]);
      return [{ type: 'texte', texte: ls.length + ' résultat' + (ls.length > 1 ? 's' : '') + '.' },
        { type: 'tableau', colonnes: cols.map(function (c) { return (intention.colonnes || {})[c] || c; }),
          lignes: ls.map(function (r) { return cols.map(function (c) { return r[c] == null ? '' : String(r[c]); }); }) }];
    }

    // ------------------------------------------------------------------ reponse
    function aplatir(blocs) {
      return blocs.map(function (b) {
        if (b.type === 'tableau') return b.lignes.map(function (l) { return l.join(' | '); }).join('\n');
        if (b.type === 'choix') return b.options.map(function (o) { return o.label; }).join('\n');
        return (b.texte || '') + (b.source ? ' [' + b.source + ']' : '');
      }).join('\n');
    }
    function finir(res, ctx) {
      res.texte = aplatir(res.blocs);
      res.contexte = res.contexte || ctx || {};
      return res;
    }
    function optionObjet(o, question) {
      return { label: o.code + (o.libelle ? ' - ' + o.libelle : '') + ' (' + nomType(o.type) + ')' + (o.statut === 'HS' ? ' [HS]' : ''), objet: { type: o.type, code: o.code } };
    }

    function repondre(question, contexte, force) {
      contexte = contexte || {};
      var brut = String(question || '').trim();
      var mots = decouper(brut), rac = mots.map(racine);
      if (!mots.length) return finir({ etat: 'NON_COMPRIS', blocs: [{ type: 'texte', texte: 'Pose ta question, par exemple : ' + (config.exemples || ['longueur de CODE'])[0] }] }, contexte);

      // 1. version, codes exacts
      var version = trouverVersion(brut, mots);
      var codes = force && force.objet ? { trouves: [], pris: {} } : chercherCodes(brut, mots);
      var pris = codes.pris;
      version.positions.forEach(function (i) { pris[i] = pris[i] || 'v'; });

      // 2. intention
      var meilleure = null, positionsIntention = [];
      intentions.forEach(function (it) {
        var score = 0, pos = [];
        it.expr.forEach(function (e) {
          if (!e.length) return;
          var i = trouverSequence(rac, e, pris);
          if (i < 0) return;
          var libre = true;
          for (var k = i; k < i + e.length; k++) if (pris[k] === true) libre = false;
          if (!libre) return;
          score = Math.max(score, e.length * e.length + e.join('').length / 100);
          for (k = i; k < i + e.length; k++) pos.push(k);
        });
        if (!score) return;
        if (PRIORITE_FAIBLE[it.id]) score -= 0.5;
        if (it.id === 'description') score = 0.1;   // ne gagne que si rien d'autre n'est reconnu
        if (!meilleure || score > meilleure.score) { meilleure = { it: it, score: score }; positionsIntention = pos; }
      });
      var toutesPositions = {};
      intentions.forEach(function (it) {
        it.expr.forEach(function (e) {
          var i = trouverSequence(rac, e, pris);
          if (i >= 0) for (var k = i; k < i + e.length; k++) toutesPositions[k] = true;
        });
      });
      var intention = meilleure ? meilleure.it : null;
      if (force && force.intention) intention = intentions.filter(function (i) { return i.id === force.intention; })[0] || intention;

      // 3. type souhaite et mots restants
      var typeSouhaite = null, restants = [], indicesRestants = [];
      rac.forEach(function (m, i) {
        if (pris[i]) return;
        // "données" et "donne" ont la meme racine : le mot tel qu'il est ecrit departage
        if (motsTypes[m] && !typeSouhaite && MOTS_VIDES.indexOf(mots[i]) < 0) typeSouhaite = motsTypes[m];
        if (toutesPositions[i] || MOTS_VIDES.indexOf(m) >= 0 || MOTS_VIDES.indexOf(mots[i]) >= 0 || motsTypes[m]) return;
        if (/^(version|v)$/.test(m)) return;
        var syn = synonymes[mots[i]] || synonymes[m];
        (syn ? syn.split(' ').map(racine) : [m]).forEach(function (x) {
          if (MOTS_VIDES.indexOf(x) < 0) { restants.push(x); indicesRestants.push(i); }
        });
      });

      // 4. objets
      var trouves = codes.trouves.slice(), objetsTrouves = [], note = null;
      if (force && force.objet) {
        var fo = ficheObjet(force.objet.type, force.objet.code);
        if (fo) objetsTrouves.push(fo);
      }
      var ambigu = null;
      trouves.forEach(function (t) {
        var c = t.objets;
        if (c.length > 1 && typeSouhaite) { var f = c.filter(function (o) { return o.type === typeSouhaite; }); if (f.length) c = f; }
        if (c.length > 1) ambigu = c; else objetsTrouves.push(ficheObjet(c[0].type, c[0].code));
      });
      if (ambigu && !objetsTrouves.length) {
        return finir({ etat: 'AMBIGU', intention: intention && intention.id, blocs: [{ type: 'texte', texte: 'Plusieurs objets portent ce code. Lequel ?' },
          { type: 'choix', options: ambigu.map(function (o) { return Object.assign(optionObjet(o), { intention: intention && intention.id }); }) }] }, contexte);
      }

      // valeur d'un domaine citee dans la question ("ca veut dire quoi 02 dans X")
      var valeur = null;
      if (objetsTrouves.length) {
        var dom0 = objetsTrouves[0].type === 'domaine' ? objetsTrouves[0].code : objetsTrouves[0].domaine;
        if (dom0) {
          var exacts = q('SELECT code FROM valeurs WHERE domaine = :d', { ':d': dom0 }).map(function (v) { return v.code; });
          var vals = exacts.map(function (c) { return c.toUpperCase(); });
          brut.split(/[^A-Za-z0-9_]+/).forEach(function (m) {
            var bas = m.toLowerCase();
            if ((MOTS_VIDES.indexOf(bas) >= 0 || motsTypes[racine(bas)]) && (m === bas || exacts.indexOf(m) < 0)) return;
            if (vals.indexOf(m.toUpperCase()) >= 0 && compacter(m) !== compacter(objetsTrouves[0].code) && (m.length > 1 || /\d/.test(m))) {
              valeur = m;
              restants = restants.filter(function (r) { return r !== racine(normaliser(m)); });
            }
          });
        }
      }

      // theme d'evolution : mots restants presents tels quels dans les commentaires
      var theme = null;
      if (intention && intention.id === 'evolutions' && restants.length && !objetsTrouves.length) {
        var motsCom = {};
        q('SELECT DISTINCT commentaire FROM evolutions WHERE commentaire IS NOT NULL').forEach(function (r) {
          racines(r.commentaire).forEach(function (m) { motsCom[m] = true; });
        });
        if (restants.every(function (m) { return motsCom[m]; })) {
          theme = indicesRestants.filter(function (i, n, t) { return t.indexOf(i) === n; }).map(function (i) { return mots[i]; }).join(' ');
          restants = [];
        }
      }

      // code mal orthographie
      var codeExplicite = /[A-Za-z]+_[A-Za-z0-9_]+|\b[A-Z]{2,}\d+\b/.exec(brut);
      if (!objetsTrouves.length && restants.length && !theme && codeExplicite) {
        var app = codeApprochant(mots, pris);
        if (app) {
          objetsTrouves.push(ficheObjet(app.objet.type, app.objet.code));
          note = "J'ai compris « " + app.objet.code + ' ».';
          var retire = {};
          for (var kk = app.position; kk < app.position + app.taille; kk++) retire[kk] = true;
          var r2 = [], i2 = [];
          indicesRestants.forEach(function (i, n) { if (!retire[i]) { r2.push(restants[n]); i2.push(i); } });
          restants = r2; indicesRestants = i2;
        }
      }

      // recherche par libelle
      var candidats = [], faq = [];
      if (!objetsTrouves.length && restants.length && !theme) {
        candidats = chercherLibelle(restants, typeSouhaite, null);
        faq = chercherTextes(restants);
        var cl0 = candidats.length ? candidats[0] : null, tx0 = faq.length ? faq[0] : null;
        var preferTexte = tx0 && tx0.cq >= 0.6 && (!cl0 || tx0.cq > cl0.cq + 0.01 || (!intention && tx0.t.genre === 'question' && tx0.cq >= cl0.cq && cl0.cq < 1));
        if (codeExplicite && (!cl0 || cl0.cq < 1)) {
          var proches = candidats.slice(0, 5).map(function (c) { return optionObjet(c.objet); });
          var bl = [{ type: 'texte', texte: 'Je ne trouve pas « ' + codeExplicite[0] + ' » dans les spécifications.' }];
          if (proches.length) { bl.push({ type: 'texte', texte: 'Les plus proches :' }); bl.push({ type: 'choix', options: proches.map(function (o) { return Object.assign(o, { intention: intention && intention.id }); }) }); }
          return finir({ etat: 'INTROUVABLE', intention: intention && intention.id, blocs: bl }, contexte);
        }
        if (preferTexte) return finir(repondreTexte(faq, restants), contexte);
        if (cl0 && cl0.cq >= 0.5) {
          var maxi = cl0.cq, tete = candidats.filter(function (c) { return c.cq === maxi && c.score >= cl0.score - 0.35; });
          var net = tete.length === 1 || (cl0.cl === 1 && (tete.length < 2 || tete[1].cl < 1));
          if (maxi === 1 && net) {
            objetsTrouves.push(ficheObjet(cl0.objet.type, cl0.objet.code));
          } else if (maxi === 1) {
            return finir({ etat: 'AMBIGU', intention: intention && intention.id, blocs: [{ type: 'texte', texte: 'Plusieurs objets correspondent. Lequel ?' },
              { type: 'choix', options: tete.slice(0, 8).map(function (c) { return Object.assign(optionObjet(c.objet), { intention: intention && intention.id }); }) }] }, contexte);
          } else {
            return finir({ etat: 'CONFIRMER', intention: intention && intention.id, blocs: [{ type: 'texte', texte: 'Je ne suis pas sûr. Tu parles de :' },
              { type: 'choix', options: candidats.slice(0, 4).map(function (c) { return Object.assign(optionObjet(c.objet), { intention: intention && intention.id }); }) }] }, contexte);
          }
        } else if (tx0 && tx0.cq >= 0.5) {
          return finir(repondreTexte(faq, restants), contexte);
        }
      }

      // filtre sur la longueur : "champs de plus de 30 caracteres"
      var fl = /(plus|moins|superieur|inferieur|exactement|egal)?\s*(?:de|a|ou egal a)?\s*(\d+)\s*(?:caractere|car)s?\b/.exec(normaliser(brut));
      if (fl && !objetsTrouves.length && (fl[1] || /longueur|taille|caractere/.test(normaliser(brut)))) {
        var op = /plus|superieur/.test(fl[1] || '') ? '>' : /moins|inferieur/.test(fl[1] || '') ? '<' : '=';
        var lsF = q("SELECT code, libelle, format, longueur, statut, supprime_en, supprime_certain FROM objets WHERE longueur GLOB '[0-9]*' AND CAST(longueur AS INTEGER) " + op + ' :n' +
          (typeSouhaite ? ' AND type = :t' : '') + ' ORDER BY CAST(longueur AS INTEGER) DESC, code', typeSouhaite ? { ':n': +fl[2], ':t': typeSouhaite } : { ':n': +fl[2] });
        var txtF = { '>': 'plus de ', '<': 'moins de ', '=': 'exactement ' }[op] + fl[2] + ' caractères';
        return finir({ etat: 'OK', intention: 'filtre_longueur', blocs: lsF.length ? [{ type: 'texte', texte: lsF.length + ' objet' + (lsF.length > 1 ? 's' : '') + ' de ' + txtF + '.' },
          { type: 'tableau', colonnes: ['Code', 'Libellé', 'Format', 'Statut'], lignes: lsF.map(function (x) { return [x.code, x.libelle || '', [x.format, x.longueur].filter(Boolean).join(' '), hsTexte(x) || 'actif']; }) }]
          : [{ type: 'texte', texte: 'Aucun objet de ' + txtF + '.' }] }, contexte);
      }

      // 5. contexte de conversation
      var suite = /^(et|puis|pareil|idem|aussi)\b/.test(normaliser(brut));
      // inventaire d'un type d'objet : "liste des tables", "combien de donnees", "quels domaines existent"
      var inventaire = !objetsTrouves.length && typeSouhaite && !restants.length && !theme && !suite &&
        !version.exacte && !version.depuis && (!intention || intention.id === 'contenu' ||
          // "liste des regles", "combien de domaines" : le mot du type est aussi un mot d'intention
          (/\b(liste|lister|tous|toutes|combien|existe|existent|quels sont|quelles sont)\b/.test(normaliser(brut)) &&
           ((intention.id === 'regles' && typeSouhaite === 'regle') || (intention.id === 'valeurs' && typeSouhaite === 'domaine'))));
      if (inventaire) {
        intention = null;
      } else if (!objetsTrouves.length && intention && contexte.objet && !restants.length && !theme &&
          ['evolutions', 'supprimes'].indexOf(intention.id) < 0) {
        var co = ficheObjet(contexte.objet.type, contexte.objet.code);
        if (co) objetsTrouves.push(co);
      } else if (!objetsTrouves.length && contexte.objet && suite && !restants.length && !theme) {
        var co2 = ficheObjet(contexte.objet.type, contexte.objet.code);
        if (co2) objetsTrouves.push(co2);
      }
      if (objetsTrouves.length && !intention && suite && contexte.intention && contexte.intention !== 'chemin') {
        intention = intentions.filter(function (i) { return i.id === contexte.intention; })[0] || null;
      }
      if (!objetsTrouves.length && !intention && (version.exacte || version.depuis) && contexte.intention === 'evolutions') {
        intention = intentions.filter(function (i) { return i.id === 'evolutions'; })[0];
        if (contexte.objet) { var co3 = ficheObjet(contexte.objet.type, contexte.objet.code); if (co3) objetsTrouves.push(co3); }
      }

      // 6. execution
      var a = { objet: objetsTrouves[0] || null, objets: objetsTrouves, version: version, theme: theme, valeur: valeur, typeSouhaite: typeSouhaite };
      var id = intention ? intention.id : null;
      if (objetsTrouves.length >= 2 && (!id || id === 'liens' || id === 'chemin') &&
          estConteneur(objetsTrouves[0]) && estConteneur(objetsTrouves[1])) id = 'chemin';
      if (id === 'chemin' && objetsTrouves.length < 2) id = objetsTrouves.length ? 'liens' : null;
      if (valeur && (!id || id === 'description')) id = 'valeurs';
      if (inventaire) id = 'inventaire';
      if (!id && a.objet) id = 'fiche';
      if (!id && !a.objet && (version.exacte || version.depuis)) id = 'evolutions';
      var sansObjet = { evolutions: 1, supprimes: 1, inventaire: 1 };
      if (!id || (!a.objet && !sansObjet[id] && !(intention && intention.sql && !/:code\b/.test(intention.sql)))) {
        var blocs = [{ type: 'texte', texte: id ? "Je n'ai pas trouvé de quel objet tu parles." : "Je n'ai pas compris la question." }];
        var pr = candidats.slice(0, 5).map(function (c) { return optionObjet(c.objet); });
        if (pr.length) { blocs.push({ type: 'texte', texte: 'Résultats les plus proches :' }); blocs.push({ type: 'choix', options: pr }); }
        else if (faq.length) return finir(repondreTexte(faq, restants), contexte);
        else if (config.exemples && config.exemples.length) { blocs.push({ type: 'texte', texte: 'Exemples de questions :' }); blocs.push({ type: 'choix', options: config.exemples.map(function (e) { return { label: e, question: e }; }) }); }
        return finir({ etat: 'NON_COMPRIS', intention: id, blocs: blocs }, contexte);
      }
      var it = intentions.filter(function (i) { return i.id === id; })[0];
      var blocsRes;
      if (a.objet && version.exacte && ['format', 'fiche', 'description'].indexOf(id) >= 0 && version.exacte !== meta.version_reference) {
        a.objet = etatEn(a.objet, version.exacte);
        if (a.objet.pasEncore) {
          return finir({ etat: 'OK', intention: id, objet: a.objet.code, blocs: [{ type: 'texte', texte: titre(a.objet) + " n'existait pas encore en " + version.exacte + ' : ' + creeTexte(a.objet) + '.' }],
            contexte: { intention: id, objet: { type: a.objet.type, code: a.objet.code, libelle: a.objet.libelle } } }, contexte);
        }
        note = 'État en ' + version.exacte + ' (version courante : ' + (meta.version_reference || '?') + ').';
      }
      try {
        blocsRes = it && it.sql ? executerSql(it, a) : executer[id](a);
      } catch (e) {
        return finir({ etat: 'ERREUR', intention: id, blocs: [{ type: 'texte', texte: 'Erreur pendant la recherche : ' + e.message }] }, contexte);
      }
      if (note) blocsRes.unshift({ type: 'note', texte: note });
      var nouveau = { intention: id, objet: a.objet ? { type: a.objet.type, code: a.objet.code, libelle: a.objet.libelle } : (contexte.objet || null) };
      return finir({ etat: 'OK', intention: id, objet: a.objet ? a.objet.code : null, theme: theme, blocs: blocsRes, contexte: nouveau }, contexte);
    }

    function repondreTexte(liste, motsQ) {
      var t0 = liste[0], blocs = [];
      function source(r) { return [r.chemin, r.section].filter(Boolean).join(', '); }
      if (t0.t.genre === 'question' && t0.cq >= 0.6) {
        blocs.push({ type: 'texte', texte: t0.t.r.reponse });
        blocs.push({ type: 'citation', texte: t0.t.r.citation, source: source(t0.t.r) + (t0.t.r.statut === 'valide' ? '' : ' - non relu') });
        return { etat: 'OK', intention: 'faq', blocs: blocs };
      }
      if (t0.t.genre === 'fait' && t0.cq >= 0.6) {
        blocs.push({ type: 'texte', texte: t0.t.r.texte });
        blocs.push({ type: 'citation', texte: t0.t.r.citation, source: source(t0.t.r) + (t0.t.r.statut === 'valide' ? '' : ' - non relu') });
        return { etat: 'OK', intention: 'faq', blocs: blocs };
      }
      var vus = {}, extraits = [];
      liste.forEach(function (x) {
        var r = x.t.r, cle = x.t.genre === 'passage' ? 'p' + r.id : x.t.genre + r.id;
        if (vus[cle] || extraits.length >= 3) return;
        vus[cle] = true;
        var txt = x.t.genre === 'passage' ? r.texte : (x.t.genre === 'fait' ? r.texte : r.reponse);
        extraits.push({ type: 'citation', texte: txt.length > 420 ? txt.slice(0, 420) + '...' : txt, source: source(r) });
      });
      return { etat: 'EXTRAITS', intention: 'passages', blocs: [{ type: 'texte', texte: 'Je n\'ai pas de réponse directe. Voici les extraits les plus proches :' }].concat(extraits) };
    }

    function suggestions(saisie, maxi) {
      var m = racines(saisie);
      if (!m.length) return [];
      var dernier = m[m.length - 1], res = [], vus = {};
      if (dernier.length < 2) return [];
      var c = compacter(saisie.split(/\s+/).pop());
      objets.forEach(function (o) {
        if (res.length >= (maxi || 8) || vus[o.id]) return;
        if (o.compact.indexOf(c) === 0 || o.motsLibelle.some(function (x) { return x.indexOf(dernier) === 0; })) {
          vus[o.id] = true;
          res.push({ code: o.code, libelle: o.libelle || '', type: nomType(o.type) });
        }
      });
      return res;
    }

    function evaluer(cas) {
      // Rejoue un cas de test et dit s'il passe.
      var r = repondre(cas.question, {}), pb = [];
      var etat = cas.etat || 'OK';
      if (etat === 'OK' && r.etat === 'CONFIRMER' && cas.tolere_confirmation) etat = 'CONFIRMER';
      if (r.etat !== etat) pb.push('état ' + r.etat + ' au lieu de ' + etat);
      if (cas.intention && r.intention !== cas.intention) pb.push('intention ' + r.intention + ' au lieu de ' + cas.intention);
      if (cas.objet && r.objet !== cas.objet) pb.push('objet ' + r.objet + ' au lieu de ' + cas.objet);
      if (cas.theme && normaliser(r.theme || '') !== normaliser(cas.theme)) pb.push('thème ' + r.theme + ' au lieu de ' + cas.theme);
      (cas.contient || []).forEach(function (c) { if (r.texte.indexOf(c) < 0) pb.push('absent : ' + c); });
      (cas.absent || []).forEach(function (c) { if (r.texte.indexOf(c) >= 0) pb.push('présent à tort : ' + c); });
      return { cas: cas, ok: !pb.length, problemes: pb, reponse: r };
    }

    return {
      repondre: repondre, suggestions: suggestions, evaluer: evaluer, requete: q,
      infos: { projet: meta.projet, version: meta.version_reference, objets: objets.length, textes: textes.length,
               versions: versions.map(function (v) { return v.code; }) }
    };
  }

  return { creer: creer, normaliser: normaliser, racine: racine };
});
