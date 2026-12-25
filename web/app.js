/* specdb - page de l'appli locale. Aucune dependance, aucun appel hors de ce poste. */
(function () {
  'use strict';
  var etat = null, P = null, vue = 'projets', taches = {};
  var menu = document.getElementById('menu'), page = document.getElementById('page'), toast = document.getElementById('toast');

  // ------------------------------------------------------------------ utilitaires
  function h(nom, attrs) {
    var e = document.createElement(nom), i;
    attrs = attrs || {};
    Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v == null || v === false) return;
      if (k === 'class') e.className = v;
      else if (k === 'text') e.textContent = v;
      else if (k.indexOf('on') === 0) e[k] = v;
      else if (k === 'value') e.value = v;
      else if (v === true) e.setAttribute(k, '');
      else e.setAttribute(k, v);
    });
    for (i = 2; i < arguments.length; i++) {
      var c = arguments[i];
      if (c == null || c === false) continue;
      (Array.isArray(c) ? c : [c]).forEach(function (x) {
        if (x == null || x === false) return;
        e.appendChild(typeof x === 'string' ? document.createTextNode(x) : x);
      });
    }
    return e;
  }
  function api(action, corps) {
    return fetch('/api/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Specdb-Jeton': window.SPECDB_JETON },
      body: JSON.stringify(corps || {}) }).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.erreur || 'Erreur'); return j; });
    });
  }
  var minuterie = null;
  function dire(texte, ko) {
    toast.textContent = texte; toast.className = ko ? 'ko' : ''; toast.hidden = false;
    clearTimeout(minuterie); minuterie = setTimeout(function () { toast.hidden = true; }, ko ? 9000 : 3500);
  }
  function oups(e) { dire(e.message || String(e), true); }
  function occupe(bouton, promesse) {
    var t = bouton.textContent; bouton.disabled = true; bouton.textContent = 'En cours...';
    return promesse.then(function (r) { bouton.disabled = false; bouton.textContent = t; return r; },
      function (e) { bouton.disabled = false; bouton.textContent = t; oups(e); return new Promise(function () {}); });
  }
  function champ(libelle, element, aide) {
    return h('div', { class: 'large' }, h('label', { text: libelle }), element, aide ? h('p', { class: 'aide', text: aide }) : null);
  }
  function tableau(colonnes, lignes, classes) {
    return h('div', { class: 'defile' }, h('table', { class: 't' },
      h('thead', {}, h('tr', {}, colonnes.map(function (c) { return h('th', { text: c }); }))),
      h('tbody', {}, lignes.map(function (l, i) {
        return h('tr', {}, l.map(function (c, j) { return h('td', { text: c == null ? '' : String(c), class: classes && j === 0 ? classes[i] : null }); }));
      }))));
  }
  function copier(texte) {
    function secours() {
      var t = h('textarea', { value: texte }); document.body.appendChild(t); t.select();
      try { document.execCommand('copy'); dire('Copié.'); } catch (e) { dire('Copie impossible : sélectionne le texte à la main.', true); }
      t.remove();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(texte).then(function () { dire('Copié dans le presse-papiers.'); }, secours);
    else secours();
  }
  function recharger() { return api('projet', { id: P.projet.id }).then(function (d) { P = d; }); }
  function aller(v) { vue = v; dessiner(); window.scrollTo(0, 0); }

  // ------------------------------------------------------------------ bloc IA
  function blocIA(etape, titre, fichier, outil, apres) {
    var mode = etat.reglages.moteur_ia;
    var boite = h('div', { class: 'etapes-ia pile' }, h('div', { class: 'ligne' }, h('strong', { text: titre }),
      h('span', { class: 'badge', text: mode === 'kilo' ? 'Kilo CLI' : mode === 'prompt' ? 'Copier le prompt' : 'Sans IA' })));
    if (mode === 'aucun') {
      boite.appendChild(h('p', { class: 'aide', text: "Le moteur IA est désactivé (Réglages). Cette étape se fait à la main, dans le fichier " + fichier + '.' }));
      return boite;
    }
    var precision = h('input', { type: 'text', placeholder: 'Précisions pour l\'IA (facultatif)' });
    var zone = h('div', { class: 'pile' });
    var bRelire = h('button', { class: 'btn second', text: 'Relire le résultat', onclick: function () {
      recharger().then(function () { dire('Projet rechargé.'); if (apres) apres(); else dessiner(); }).catch(oups);
    } });
    if (mode === 'prompt') {
      boite.appendChild(h('p', { class: 'aide', text: "Copie le texte, colle-le dans ton assistant (Kilo dans VS Code ou autre). Il écrira " + fichier + ', puis clique sur « Relire le résultat ».' }));
      var bCopier = h('button', { class: 'btn', text: 'Copier le prompt', onclick: function () {
        occupe(bCopier, api('prompt', { id: P.projet.id, etape: etape, outil: outil, complement: precision.value })).then(function (r) {
          zone.textContent = ''; zone.appendChild(h('pre', { text: r.texte })); copier(r.texte);
        });
      } });
      boite.appendChild(h('div', { class: 'ligne' }, h('div', { class: 'large' }, precision), bCopier, bRelire));
    } else {
      boite.appendChild(h('p', { class: 'aide', text: 'Kilo est lancé dans le dossier du projet et écrit ' + fichier + '.' + (etat.kilo ? '' : " Attention : la commande kilo n'a pas été trouvée sur ce poste.") }));
      var journal = h('pre', { text: '' }), cle = etape + (outil || '');
      var bLancer = h('button', { class: 'btn', text: 'Lancer Kilo' });
      var bStop = h('button', { class: 'btn danger', text: 'Arrêter', hidden: true });
      function suivre(id) {
        zone.textContent = ''; zone.appendChild(journal); bStop.hidden = false; bLancer.disabled = true;
        (function tour() {
          api('tache', { tache: id }).then(function (t) {
            journal.textContent = t.journal || '(en attente de la première sortie, ' + t.duree + ' s)';
            journal.scrollTop = journal.scrollHeight;
            if (!t.fini) { taches[cle] = setTimeout(tour, 2000); return; }
            bStop.hidden = true; bLancer.disabled = false;
            dire(t.code === 0 ? 'Kilo a terminé.' : 'Kilo s\'est arrêté avec le code ' + t.code + '.', t.code !== 0);
            recharger().then(function () { if (apres) apres(); });
          }).catch(oups);
        })();
        bStop.onclick = function () { api('tache_arreter', { tache: id }); };
      }
      bLancer.onclick = function () {
        occupe(bLancer, api('ia_lancer', { id: P.projet.id, etape: etape, outil: outil, complement: precision.value })).then(function (r) { suivre(r.tache); });
      };
      boite.appendChild(h('div', { class: 'ligne' }, h('div', { class: 'large' }, precision), bLancer, bStop, bRelire));
    }
    boite.appendChild(zone);
    return boite;
  }

  // ------------------------------------------------------------------ menu
  function dessinerMenu() {
    menu.textContent = '';
    menu.appendChild(h('div', { class: 'logo', text: 'specdb' }));
    menu.appendChild(h('div', { class: 'slogan', text: 'Des spécifications à la base, de la base aux outils' }));
    function entree(id, texte, num, fait) {
      return h('button', { class: (vue === id ? 'actif ' : '') + (fait ? 'fait' : ''), onclick: function () { aller(id); } },
        num ? h('span', { class: 'num', text: fait ? '✓' : String(num) }) : null, texte);
    }
    menu.appendChild(entree('projets', 'Projets'));
    if (P) {
      var r = P.resume;
      menu.appendChild(h('div', { class: 'groupe', text: 'Projet ouvert' }));
      menu.appendChild(h('div', { class: 'projet-nom', text: P.projet.nom }));
      menu.appendChild(entree('sources', 'Sources', 1, P.projet.sources.length > 0 || !!P.projet.base_source));
      menu.appendChild(entree('correspondance', 'Correspondance', 2, !!P.correspondance));
      menu.appendChild(entree('base', 'Base et contrôles', 3, !!r));
      menu.appendChild(entree('chatbot', 'Chatbot', 4, P.chatbot));
      menu.appendChild(entree('outils', 'Outils', 5, false));
    }
    menu.appendChild(h('div', { class: 'groupe', text: 'Général' }));
    menu.appendChild(entree('skills', 'Skills'));
    menu.appendChild(entree('reglages', 'Réglages'));
    menu.appendChild(h('div', { class: 'slogan', text: 'Version ' + etat.version + ' · tout reste sur ce poste', style: 'margin-top:26px' }));
  }

  // ------------------------------------------------------------------ vues
  var vues = {};

  vues.projets = function () {
    var nom = h('input', { type: 'text', placeholder: 'Nom du projet' });
    var desc = h('input', { type: 'text', placeholder: 'En une phrase : quelles spécifications, pour qui' });
    var bCreer = h('button', { class: 'btn', text: 'Créer le projet', onclick: function () {
      occupe(bCreer, api('projet_creer', { nom: nom.value, description: desc.value })).then(function (d) { P = d; return api('etat'); })
        .then(function (e) { etat = e; aller('sources'); });
    } });
    page.appendChild(h('h1', { text: 'Projets' }));
    page.appendChild(h('p', { class: 'chapeau', text: "Un projet, c'est un jeu de spécifications : ses documents ou sa base existante, la base structurée qu'on en tire, puis le chatbot et les outils." }));
    page.appendChild(h('div', { class: 'carte' }, h('h2', { text: 'Nouveau projet' }),
      h('div', { class: 'ligne' }, champ('Nom', nom), champ('Description', desc), h('div', { style: 'align-self:flex-end' }, bCreer))));
    var cartes = etat.projets.map(function (p) {
      return h('div', { class: 'carte' }, h('h2', { text: p.nom }), h('p', { class: 'aide', text: p.description || 'Sans description' }),
        h('p', { class: 'aide', text: (p.base_source ? 'Base existante' : p.sources.length + ' fichier(s) source') }),
        h('div', {}, h('button', { class: 'btn second', text: 'Ouvrir', onclick: function () {
          api('projet', { id: p.id }).then(function (d) { P = d; aller(d.resume ? 'base' : 'sources'); }).catch(oups);
        } })));
    });
    if (cartes.length) page.appendChild(h('div', { class: 'grille' }, cartes));
    else page.appendChild(h('p', { class: 'aide', text: 'Aucun projet pour le moment.' }));
    if (etat.exemples.length) {
      page.appendChild(h('h2', { text: 'Exemples à charger', style: 'margin-top:28px' }));
      page.appendChild(h('div', { class: 'grille' }, etat.exemples.map(function (x) {
        var b = h('button', { class: 'btn second', text: "Charger l'exemple", onclick: function () {
          occupe(b, api('exemple_charger', { nom: x.id })).then(function (d) { P = d; return api('etat'); }).then(function (e) { etat = e; aller('sources'); });
        } });
        return h('div', { class: 'carte' }, h('h2', { text: x.nom }), h('p', { class: 'aide', text: x.description }), h('div', {}, b));
      })));
    }
  };

  vues.sources = function () {
    page.appendChild(h('h1', { text: 'Sources' }));
    page.appendChild(h('p', { class: 'chapeau', text: "Indique d'où viennent les spécifications. Décris chaque fichier : ce qu'il contient, où est la ligne d'en-tête, comment lire les colonnes. Ces descriptions guident la suite." }));
    var chemin = h('input', { type: 'text', placeholder: 'C:\\chemin\\vers\\la_base.sqlite', value: P.projet.base_source || '' });
    var bBase = h('button', { class: 'btn second', text: 'Enregistrer', onclick: function () {
      occupe(bBase, api('base_source', { id: P.projet.id, chemin: chemin.value })).then(function (d) { P = d; dire('Base source enregistrée.'); dessiner(); });
    } });
    page.appendChild(h('div', { class: 'carte' }, h('h2', { text: 'Base existante (SQLite)' }),
      h('p', { class: 'aide', text: "Si les spécifications sont déjà dans une base, donne son chemin. Elle est seulement lue, jamais modifiée." }),
      h('div', { class: 'ligne' }, h('div', { class: 'large' }, chemin), bBase)));

    var entree = h('input', { type: 'file', multiple: true, accept: '.csv,.tsv,.xlsx,.xlsm,.docx,.md,.txt', hidden: true });
    function envoyer(fichiers) {
      var liste = Array.prototype.slice.call(fichiers), suite = Promise.resolve();
      liste.forEach(function (f) {
        suite = suite.then(function () {
          return new Promise(function (ok, ko) {
            var lecteur = new FileReader();
            lecteur.onload = function () { ok(String(lecteur.result).split(',')[1]); };
            lecteur.onerror = ko; lecteur.readAsDataURL(f);
          }).then(function (b64) { return api('source_ajouter', { id: P.projet.id, fichier: f.name, base64: b64 }); }).then(function (d) { P = d; });
        });
      });
      suite.then(function () { dire(liste.length + ' fichier(s) ajouté(s).'); dessiner(); }, oups);
    }
    entree.onchange = function () { envoyer(entree.files); };
    var depot = h('div', { class: 'depot', onclick: function () { entree.click(); } },
      'Dépose ici tes fichiers, ou clique pour les choisir.', h('br'), 'Excel (.xlsx), CSV, Word (.docx), Markdown et texte.');
    depot.ondragover = function (e) { e.preventDefault(); depot.classList.add('survol'); };
    depot.ondragleave = function () { depot.classList.remove('survol'); };
    depot.ondrop = function (e) { e.preventDefault(); depot.classList.remove('survol'); envoyer(e.dataTransfer.files); };
    var bloc = h('div', { class: 'carte pile' }, h('h2', { text: 'Fichiers' }), depot, entree);
    P.projet.sources.forEach(function (s) {
      var d = h('textarea', { placeholder: "Ce que décrit ce fichier, fonctionnement des en-têtes, onglets utiles, pièges..." }); d.value = s.description || '';
      var n = h('select', {}, [['reference', 'Référence (fait foi)'], ['complement', 'Complément'], ['contexte', 'Contexte (ne remplace jamais rien)']].map(function (o) {
        return h('option', { value: o[0], text: o[1], selected: s.niveau === o[0] });
      }));
      var le = h('input', { type: 'number', min: '1', placeholder: 'auto', value: s.ligne_entete || '' });
      bloc.appendChild(h('div', { class: 'source pile' }, h('div', { class: 'ligne' }, h('span', { class: 'nom large', text: s.fichier }),
        h('button', { class: 'btn petit second', text: 'Enregistrer', onclick: function () {
          api('source_decrire', { id: P.projet.id, fichier: s.fichier, description: d.value, niveau: n.value, ligne_entete: le.value ? +le.value : null })
            .then(function (x) { P = x; dire('Description enregistrée.'); }).catch(oups);
        } }),
        h('button', { class: 'btn petit danger', text: 'Retirer', onclick: function () {
          api('source_retirer', { id: P.projet.id, fichier: s.fichier }).then(function (x) { P = x; dessiner(); }).catch(oups);
        } })),
        champ('Description', d),
        h('div', { class: 'ligne' }, champ('Niveau de confiance', n), champ("Ligne d'en-tête (tableurs)", le, "Vide = détection automatique."))));
    });
    page.appendChild(bloc);
    var bAnalyser = h('button', { class: 'btn', text: 'Analyser les sources', onclick: function () {
      occupe(bAnalyser, api('analyser', { id: P.projet.id })).then(function (d) {
        P = d;
        if (d.erreurs_lecture && d.erreurs_lecture.length) dire(d.erreurs_lecture.join('\n'), true);
        aller('correspondance');
      });
    } });
    page.appendChild(h('div', { class: 'ligne' }, bAnalyser, h('span', { class: 'aide', text: "Lit tout, sans IA, et prépare la description des tables trouvées." })));
  };

  var ROLES = {
    objets: { titre: 'Une liste d\'objets (données, tables, règles...)', champs: ['code*', 'libelle', 'description', 'commentaire', 'format', 'longueur', 'obligatoire', 'domaine', 'depuis'], params: ['type'] },
    presences: { titre: 'La composition : quel objet est dans quel conteneur', champs: ['conteneur*', 'objet*', 'ordre', 'obligatoire', 'commentaire'], params: ['conteneur_type', 'objet_type'] },
    valeurs: { titre: 'Des valeurs de domaines', champs: ['domaine*', 'code*', 'libelle'], params: [] },
    relations: { titre: 'Des liens entre objets', champs: ['de*', 'vers*', 'champs', 'cardinalite'], params: ['nature', 'de_type', 'vers_type'] }
  };
  var DEFAUTS = { type: 'donnee', conteneur_type: 'table', objet_type: 'donnee', nature: 'jointure', de_type: 'table', vers_type: 'table' };

  vues.correspondance = function () {
    page.appendChild(h('h1', { text: 'Correspondance' }));
    page.appendChild(h('p', { class: 'chapeau', text: "C'est l'étape qui compte : dire quelle colonne de tes sources alimente quelle information du format commun. Elle se fait à la main avec l'assistant, ou avec une IA qui propose et que tu valides." }));
    if (!P.inspection) {
      page.appendChild(h('div', { class: 'carte' }, h('p', { text: "Les sources n'ont pas encore été analysées." }),
        h('button', { class: 'btn', text: 'Aller aux sources', onclick: function () { aller('sources'); } })));
      return;
    }
    var zone = h('textarea', { class: 'code', spellcheck: 'false' });
    zone.value = P.correspondance || '{\n  "objets": [],\n  "presences": [],\n  "valeurs": [],\n  "relations": []\n}';
    function lireJson() { try { return JSON.parse(zone.value); } catch (e) { dire('La correspondance n\'est pas un JSON valide : ' + e.message, true); return null; } }
    function enregistrer() { return api('fichier_ecrire', { id: P.projet.id, nom: 'correspondance.json', texte: zone.value }); }

    page.appendChild(h('div', { class: 'carte' }, blocIA('correspondance', 'Faire proposer la correspondance par une IA', 'correspondance.json', null, function () {
      zone.value = P.correspondance || zone.value; dire('Correspondance relue : vérifie-la avant de construire.');
    })));

    // tables trouvees
    var liste = h('div', { class: 'pile' });
    P.tables.forEach(function (t) {
      liste.appendChild(h('details', {}, h('summary', { text: t.nom + '  (' + (t.nb_lignes == null ? '?' : t.nb_lignes) + ' lignes, ' + t.colonnes.length + ' colonnes)' }),
        tableau(t.colonnes, t.exemples)));
    });
    // assistant manuel
    var selTable = h('select', {}, P.tables.map(function (t) { return h('option', { value: t.nom, text: t.nom }); }));
    var selRole = h('select', {}, Object.keys(ROLES).map(function (r) { return h('option', { value: r, text: ROLES[r].titre }); }));
    var selMode = h('select', {}, h('option', { value: 'etat', text: 'État courant : une ligne par objet' }),
      h('option', { value: 'photos', text: 'Historique : une ligne par objet et par version, avec une action' }));
    var formulaire = h('div', { class: 'pile' });
    function majFormulaire() {
      formulaire.textContent = '';
      var t = P.tables.filter(function (x) { return x.nom === selTable.value; })[0], role = ROLES[selRole.value];
      if (!t) return;
      var sels = {}, pars = {};
      var champs = role.champs.slice();
      if (selMode.value === 'photos' && selRole.value !== 'relations') champs = ['version*', 'action*', 'commentaire_evolution'].concat(champs);
      selMode.parentNode.hidden = selRole.value === 'relations';
      var grille = h('div', { class: 'ligne' });
      role.params.forEach(function (p) { pars[p] = h('input', { type: 'text', value: DEFAUTS[p] || '' }); grille.appendChild(champ(p, pars[p])); });
      champs.forEach(function (c) {
        var nomc = c.replace('*', '');
        var s = h('select', {}, [h('option', { value: '', text: c.indexOf('*') > 0 ? '(à choisir)' : '(aucune)' })].concat(t.colonnes.map(function (col) {
          var devine = col.toLowerCase() === nomc || col.toLowerCase().indexOf(nomc.slice(0, 4)) === 0;
          return h('option', { value: col, text: col, selected: devine });
        })));
        sels[nomc] = s; grille.appendChild(champ(c, s));
      });
      formulaire.appendChild(grille);
      formulaire.appendChild(h('div', {}, h('button', { class: 'btn second', text: 'Ajouter à la correspondance', onclick: function () {
        var manque = champs.filter(function (c) { return c.indexOf('*') > 0 && !sels[c.replace('*', '')].value; });
        if (manque.length) return dire('Colonnes obligatoires à choisir : ' + manque.join(', ').replace(/\*/g, ''), true);
        var j = lireJson(); if (!j) return;
        var cols = Object.keys(sels).filter(function (k) { return sels[k].value; }).map(function (k) { return '"' + sels[k].value.replace(/"/g, '""') + '" AS ' + k; });
        var sec = { sql: 'SELECT ' + cols.join(', ') + ' FROM "' + t.nom.replace(/"/g, '""') + '"' };
        if (selRole.value !== 'relations') sec.mode = selMode.value;
        Object.keys(pars).forEach(function (p) { sec[p] = pars[p].value; });
        (j[selRole.value] = j[selRole.value] || []).push(sec);
        zone.value = JSON.stringify(j, null, 2); dire('Ajouté. Pense à enregistrer.');
      } })));
    }
    selTable.onchange = selRole.onchange = selMode.onchange = majFormulaire;
    var assistant = h('div', { class: 'pile' }, h('div', { class: 'ligne' }, champ('Table source', selTable), champ('Elle décrit', selRole), champ('Forme', selMode)), formulaire);
    page.appendChild(h('div', { class: 'deux' },
      h('div', { class: 'carte' }, h('h2', { text: 'Tables trouvées dans les sources' }), liste),
      h('div', { class: 'carte' }, h('h2', { text: 'Assistant sans IA' }), assistant)));
    if (P.tables.length) majFormulaire();

    var bEnr = h('button', { class: 'btn second', text: 'Enregistrer', onclick: function () {
      if (!lireJson()) return;
      occupe(bEnr, enregistrer()).then(function () { return recharger(); }).then(function () { dire('Correspondance enregistrée.'); dessinerMenu(); });
    } });
    var bCons = h('button', { class: 'btn', text: 'Enregistrer et construire la base', onclick: function () {
      if (!lireJson()) return;
      occupe(bCons, enregistrer().then(function () { return api('construire', { id: P.projet.id }); })).then(function (d) { P = d; aller('base'); });
    } });
    page.appendChild(h('div', { class: 'carte pile' }, h('h2', { text: 'correspondance.json' }),
      h('p', { class: 'aide', text: 'Chaque section contient une requête SELECT sur les sources. Les colonnes doivent porter les noms attendus (voir FORMAT.md). Les codes d\'action de tes sources se déclarent dans "actions".' }),
      zone, h('div', { class: 'ligne' }, bEnr, bCons)));
  };

  vues.base = function () {
    page.appendChild(h('h1', { text: 'Base et contrôles' }));
    page.appendChild(h('p', { class: 'chapeau', text: 'La base structurée du projet, au format commun, et tout ce que les contrôles automatiques y ont trouvé de suspect.' }));
    var bCons = h('button', { class: 'btn', text: P.resume ? 'Reconstruire' : 'Construire la base', onclick: function () {
      occupe(bCons, api('construire', { id: P.projet.id })).then(function (d) { P = d; dire('Base et chatbot reconstruits.'); dessiner(); });
    } });
    if (!P.resume) {
      page.appendChild(h('div', { class: 'carte pile' }, h('p', { text: "La base n'a pas encore été construite." }), h('div', {}, bCons)));
      return;
    }
    var c = P.resume.compte, puces = h('div', { class: 'chiffres' });
    Object.keys(c).forEach(function (k) { if (c[k]) puces.appendChild(h('div', {}, h('b', { text: String(c[k]) }), k.replace('objets:', '').replace('_', ' '))); });
    page.appendChild(h('div', { class: 'carte pile' }, h('h2', { text: 'Contenu' }), puces,
      h('p', { class: 'aide', text: 'Fichier : ' + P.chemin + (P.chemin.indexOf('\\') >= 0 ? '\\base\\spec.sqlite' : '/base/spec.sqlite') }), h('div', {}, bCons)));
    var a = P.resume.anomalies, nb = { erreur: 0, avertissement: 0, info: 0 };
    a.forEach(function (x) { nb[x.niveau] = (nb[x.niveau] || 0) + 1; });
    page.appendChild(h('div', { class: 'carte pile' }, h('h2', { text: 'Anomalies' }),
      h('div', { class: 'ligne' }, h('span', { class: 'badge rouge', text: nb.erreur + ' erreur(s)' }), h('span', { class: 'badge orange', text: nb.avertissement + ' avertissement(s)' }),
        h('span', { class: 'badge', text: nb.info + ' information(s)' })),
      a.length ? tableau(['Niveau', 'Catégorie', 'Objet', 'Constat'], a.map(function (x) { return [x.niveau, x.categorie, x.objet || '', x.message]; }), a.map(function (x) { return x.niveau; }))
        : h('p', { text: 'Aucune anomalie.' })));
    page.appendChild(h('div', { class: 'ligne' }, h('button', { class: 'btn', text: 'Voir le chatbot', onclick: function () { aller('chatbot'); } }),
      h('button', { class: 'btn second', text: 'Voir les outils', onclick: function () { aller('outils'); } })));
  };

  function editeur(nom, titre, aide) {
    var zone = h('textarea', { class: 'code', spellcheck: 'false' }), boite = h('details', {}, h('summary', { text: titre }));
    var charge = false;
    boite.ontoggle = function () {
      if (!boite.open || charge) return;
      api('fichier_lire', { id: P.projet.id, nom: nom }).then(function (r) { zone.value = r.texte; charge = true; }).catch(oups);
    };
    var b = h('button', { class: 'btn second', text: 'Enregistrer et régénérer', onclick: function () {
      occupe(b, api('fichier_ecrire', { id: P.projet.id, nom: nom, texte: zone.value }).then(function () { return api('construire', { id: P.projet.id }); }))
        .then(function (d) { P = d; dire('Enregistré, base et chatbot régénérés.'); dessiner(); });
    } });
    boite.appendChild(h('p', { class: 'aide', text: aide })); boite.appendChild(zone); boite.appendChild(h('div', { style: 'margin-top:8px' }, b));
    return boite;
  }

  vues.chatbot = function () {
    page.appendChild(h('h1', { text: 'Chatbot' }));
    page.appendChild(h('p', { class: 'chapeau', text: "Un chatbot sans IA : il comprend la question, interroge la base du projet et répond avec ce qui y est écrit. Tout tient dans un dossier à copier sur un serveur web." }));
    if (!P.chatbot) {
      page.appendChild(h('div', { class: 'carte' }, h('p', { text: "Construis d'abord la base : le chatbot est généré en même temps." }),
        h('button', { class: 'btn', text: 'Aller à la base', onclick: function () { aller('base'); } })));
      return;
    }
    var url = '/p/' + P.projet.id + '/chatbot/';
    var sep = P.chemin.indexOf('\\') >= 0 ? '\\' : '/';
    page.appendChild(h('div', { class: 'carte pile' },
      h('div', { class: 'ligne' }, h('a', { class: 'btn', href: url + 'index.html', target: '_blank', text: 'Ouvrir dans un onglet' }),
        h('a', { class: 'btn second', href: url + 'tests.html', target: '_blank', text: 'Lancer les tests (' + P.nb_cas + ' cas)' })),
      h('iframe', { class: 'apercu', src: url + 'index.html?' + Date.now(), title: 'Aperçu du chatbot' })));
    page.appendChild(h('div', { class: 'carte pile' }, h('h2', { text: 'Mise en ligne' }),
      h('p', { text: 'Copie le dossier ci-dessous sur le serveur web, puis ajoute une ligne dans la page où la bulle doit apparaître.' }),
      h('pre', { text: P.chemin + sep + 'chatbot\n\n<script src="CHEMIN/chatbot/chatbot.js" defer></script>' }),
      h('p', { class: 'aide', text: "Le dossier marche aussi en double-clic sur index.html, sans serveur. Il ne fait aucun appel vers l'extérieur." })));
    var reglage = h('div', { class: 'carte pile' }, h('h2', { text: 'Améliorer la compréhension' }),
      blocIA('config', 'Vocabulaire, synonymes et exemples de questions', 'config.json'),
      blocIA('cas', 'Jeu de test : questions et réponses attendues', 'tests/cas.json'));
    if (P.passages) reglage.appendChild(blocIA('faits', 'Textes : extraire les faits et les questions auxquelles ils répondent', 'faits.json'));
    reglage.appendChild(h('p', { class: 'aide', text: 'Après chaque passage par l\'IA : « Relire le résultat », puis reconstruire depuis la page Base.' }));
    reglage.appendChild(editeur('config.json', 'Modifier config.json à la main', 'Titre, message d\'accueil, noms des types d\'objets, synonymes, exemples, intentions SQL supplémentaires.'));
    reglage.appendChild(editeur('tests/cas.json', 'Modifier tests/cas.json à la main', 'Une liste de cas : question, intention, objet, contient (textes attendus dans la réponse), etat.'));
    page.appendChild(reglage);
  };

  vues.outils = function () {
    page.appendChild(h('h1', { text: 'Outils' }));
    page.appendChild(h('p', { class: 'chapeau', text: "Ce qu'on tire de la base. Les outils intégrés tournent sans IA. Les outils sur mesure sont construits une fois par une IA, puis rangés dans le projet comme des skills, pour être relancés à chaque nouvelle version." }));
    if (!P.resume) {
      page.appendChild(h('div', { class: 'carte' }, h('p', { text: "Construis d'abord la base." }), h('button', { class: 'btn', text: 'Aller à la base', onclick: function () { aller('base'); } })));
      return;
    }
    var grille = h('div', { class: 'grille' });
    P.outils.forEach(function (o) {
      var entrees = {}, resultat = h('div', { class: 'pile' });
      function liens(fichiers) {
        resultat.textContent = '';
        (fichiers || []).forEach(function (f) {
          var visible = /^(sorties|chatbot)\//.test(f);
          resultat.appendChild(visible ? h('a', { href: '/p/' + P.projet.id + '/' + f, target: '_blank', text: f.split('/').pop() }) : h('span', { class: 'aide', text: f }));
        });
      }
      var carte = h('div', { class: 'carte' }, h('div', { class: 'ligne' }, h('h2', { class: 'large', text: o.titre || o.nom, style: 'margin:0' }),
        h('span', { class: 'badge ' + (o.mode === 'script' ? 'vert' : 'orange'), text: o.mode === 'script' ? 'sans IA' : o.mode === 'mixte' ? 'scripts + IA' : 'avec IA' }),
        o.origine === 'projet' ? h('span', { class: 'badge', text: 'sur mesure' }) : null),
        h('p', { class: 'aide', text: o.description || o.besoin || '' }));
      (o.parametres || []).forEach(function (p) {
        entrees[p.nom] = h('input', { type: 'text', placeholder: p.aide || '', value: p.defaut || '' });
        carte.appendChild(champ(p.libelle || p.nom, entrees[p.nom]));
      });
      if (o.origine === 'projet' && !o.pret) {
        carte.appendChild(h('p', { class: 'aide', text: "Pas encore construit : fais-le construire par l'IA." }));
        carte.appendChild(blocIA('outil', 'Construire cet outil', 'tools/' + o.nom + '/', o.nom));
      } else {
        var b = h('button', { class: 'btn', text: 'Lancer', onclick: function () {
          var params = {}; Object.keys(entrees).forEach(function (k) { params[k] = entrees[k].value; });
          occupe(b, api('outil_lancer', { id: P.projet.id, nom: o.nom, params: params })).then(function (r) { dire(r.resume); liens(r.fichiers); });
        } });
        carte.appendChild(h('div', {}, b));
      }
      liens(o.sorties); carte.appendChild(resultat);
      grille.appendChild(carte);
    });
    page.appendChild(grille);

    var nom = h('input', { type: 'text', placeholder: 'Ex. : fiche de synthèse par table' });
    var besoin = h('textarea', { placeholder: "À quoi sert l'outil, pour qui, dans quelle situation." });
    var format = h('input', { type: 'text', placeholder: 'Ex. : page Confluence, Excel, tableau de bord HTML, CSV, ticket Jira...' });
    var donnees = h('textarea', { placeholder: 'Quelles informations de la base : quels objets, quelles versions, quels filtres.' });
    var skills = h('input', { type: 'text', placeholder: 'Noms des skills complémentaires à utiliser, séparés par des virgules (ex. : confluence)' });
    var sortie = h('div', { class: 'pile' });
    var bNouveau = h('button', { class: 'btn', text: "Préparer l'outil", onclick: function () {
      occupe(bNouveau, api('outil_creer', { id: P.projet.id, nom: nom.value, besoin: besoin.value, format_attendu: format.value, donnees: donnees.value,
        skills: skills.value.split(',').map(function (s) { return s.trim(); }).filter(Boolean) })).then(function (r) {
        P = r.projet; dire("Outil préparé : il reste à le faire construire par l'IA."); dessiner();
      });
    } });
    page.appendChild(h('div', { class: 'carte pile', style: 'margin-top:20px' }, h('h2', { text: 'Nouvel outil sur mesure' }),
      h('div', { class: 'deux' }, h('div', { class: 'pile' }, champ('Nom', nom), champ('Besoin', besoin)),
        h('div', { class: 'pile' }, champ('Format attendu', format), champ('Données attendues', donnees))),
      champ('Skills complémentaires', skills, 'Ils doivent être visibles dans la page Skills.'), h('div', {}, bNouveau), sortie));
  };

  vues.skills = function () {
    page.appendChild(h('h1', { text: 'Skills' }));
    page.appendChild(h('p', { class: 'chapeau', text: "Les skills que les assistants peuvent utiliser : ceux de specdb, ceux du projet ouvert, ceux de ton poste, et les dossiers que tu ajoutes (Confluence, Jira, charte graphique...)." }));
    var boite = h('div', { class: 'pile' });
    page.appendChild(boite);
    api('skills', { id: P ? P.projet.id : null }).then(function (r) {
      r.chemins.forEach(function (c) {
        boite.appendChild(h('div', { class: 'carte pile' }, h('div', { class: 'ligne' }, h('span', { class: 'badge', text: c.origine }),
          h('code', { class: 'large', text: c.chemin }), h('span', { class: 'badge ' + (c.existe ? 'vert' : ''), text: c.existe ? c.skills.length + ' skill(s)' : 'dossier absent' })),
          c.skills.length ? tableau(['Nom', 'Description'], c.skills.map(function (s) { return [s.nom + (s.alerte ? '  (' + s.alerte + ')' : ''), s.description]; })) : null));
      });
    }).catch(oups);
    var chemin = h('input', { type: 'text', placeholder: 'C:\\chemin\\vers\\un\\dossier\\de\\skills' });
    var bAjout = h('button', { class: 'btn second', text: 'Ajouter ce dossier', onclick: function () {
      if (!chemin.value.trim()) return;
      var liste = (etat.reglages.chemins_skills || []).concat([chemin.value.trim()]);
      occupe(bAjout, api('reglages_ecrire', { chemins_skills: liste })).then(function (r) { etat.reglages = r.reglages; dessiner(); });
    } });
    var actions = h('div', { class: 'carte pile' }, h('h2', { text: 'Ajouter un dossier de skills' }), h('div', { class: 'ligne' }, h('div', { class: 'large' }, chemin), bAjout));
    (etat.reglages.chemins_skills || []).forEach(function (c) {
      actions.appendChild(h('div', { class: 'ligne' }, h('code', { class: 'large', text: c }), h('button', { class: 'btn petit danger', text: 'Retirer', onclick: function () {
        api('reglages_ecrire', { chemins_skills: etat.reglages.chemins_skills.filter(function (x) { return x !== c; }) }).then(function (r) { etat.reglages = r.reglages; dessiner(); }).catch(oups);
      } })));
    });
    if (P) {
      var bInst = h('button', { class: 'btn', text: 'Installer les skills specdb dans le projet', onclick: function () {
        occupe(bInst, api('skills_installer', { id: P.projet.id })).then(function (r) { dire(r.installes.length + ' skill(s) copié(s) dans .kilo/skills du projet.'); dessiner(); });
      } });
      actions.appendChild(h('div', {}, bInst));
      actions.appendChild(h('p', { class: 'aide', text: 'Kilo lit les skills du dossier .kilo/skills du projet. Cette copie est refaite automatiquement avant chaque appel à une IA.' }));
    }
    page.appendChild(actions);
  };

  vues.reglages = function () {
    var r = etat.reglages;
    page.appendChild(h('h1', { text: 'Réglages' }));
    page.appendChild(h('p', { class: 'chapeau', text: "specdb n'appelle jamais une IA de lui-même. Tu choisis ici par où passer quand une étape en a besoin." }));
    var modes = [['prompt', 'Copier le prompt', "La page prépare un texte à coller dans n'importe quel assistant (Kilo dans VS Code, par exemple)."],
      ['kilo', 'Kilo CLI', 'La page lance « kilo run » dans le dossier du projet.' + (etat.kilo ? '' : ' Commande kilo introuvable sur ce poste pour le moment.')],
      ['aucun', 'Aucune IA', 'Tout se fait à la main : assistant de correspondance et fichiers à modifier.']];
    var radios = modes.map(function (m) {
      return h('label', { style: 'font-weight:400;font-size:14.5px;display:flex;gap:10px;align-items:flex-start;margin-bottom:10px' },
        h('input', { type: 'radio', name: 'ia', value: m[0], checked: r.moteur_ia === m[0], style: 'margin-top:4px' }), h('span', {}, h('strong', { text: m[1] }), h('br'), h('span', { class: 'aide', text: m[2] })));
    });
    var auto = h('input', { type: 'checkbox', checked: !!r.kilo_auto });
    var modele = h('input', { type: 'text', value: r.kilo_modele || '', placeholder: 'fournisseur/modèle (vide = réglage par défaut de Kilo)' });
    var dossier = h('input', { type: 'text', value: r.dossier_projets || 'projets' });
    var b = h('button', { class: 'btn', text: 'Enregistrer', onclick: function () {
      var choisi = document.querySelector('input[name=ia]:checked');
      occupe(b, api('reglages_ecrire', { moteur_ia: choisi ? choisi.value : 'prompt', kilo_auto: auto.checked, kilo_modele: modele.value.trim(), dossier_projets: dossier.value.trim() || 'projets' }))
        .then(function () { return api('etat'); }).then(function (e) { etat = e; dire('Réglages enregistrés.'); dessiner(); });
    } });
    page.appendChild(h('div', { class: 'carte' }, h('h2', { text: 'Moteur IA' }), radios));
    page.appendChild(h('div', { class: 'carte pile' }, h('h2', { text: 'Kilo CLI' }),
      h('label', { style: 'font-weight:400;font-size:14.5px;display:flex;gap:10px' }, auto, h('span', {}, 'Approuver automatiquement les actions de Kilo (option --auto)', h('br'),
        h('span', { class: 'aide', text: "À n'activer que si tu acceptes que Kilo écrive et lance des commandes sans te demander. Sans cette option, une demande d'autorisation peut bloquer le lancement depuis la page : passe alors par « Copier le prompt »." }))),
      champ('Modèle', modele)));
    page.appendChild(h('div', { class: 'carte pile' }, h('h2', { text: 'Dossier des projets' }), champ('Chemin', dossier, 'Relatif au dépôt specdb, ou chemin complet. Actuellement : ' + etat.dossier_projets)));
    page.appendChild(b);
  };

  function dessiner() {
    Object.keys(taches).forEach(function (k) { clearTimeout(taches[k]); });
    dessinerMenu();
    page.textContent = '';
    if (!P && ['projets', 'skills', 'reglages'].indexOf(vue) < 0) vue = 'projets';
    vues[vue]();
  }

  api('etat').then(function (e) { etat = e; dessiner(); }).catch(function (e) {
    page.appendChild(h('p', { class: 'erreur', text: 'Impossible de joindre specdb : ' + e.message }));
  });
})();
