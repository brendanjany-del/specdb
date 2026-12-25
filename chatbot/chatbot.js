/* specdb - interface du chatbot. Une seule balise suffit :
 *   <script src="chemin/vers/chatbot/chatbot.js" defer></script>
 * Attributs optionnels : data-ouvert (ouvre au chargement), data-plein (occupe toute la page).
 * Tout est local : aucun appel reseau hors des fichiers de ce dossier.
 */
(function () {
  'use strict';
  var script = document.currentScript;
  var base = script.src.replace(/[^/]*$/, '');
  var plein = script.hasAttribute('data-plein');
  var CLE = 'specdb:' + base;
  var moteur = null, enChargement = null, contexte = {}, fil = [];

  function el(nom, classe, texte) {
    var e = document.createElement(nom);
    if (classe) e.className = classe;
    if (texte != null) e.textContent = texte;
    return e;
  }
  function charger(src) {
    return new Promise(function (ok, ko) {
      var s = document.createElement('script');
      s.src = base + src;
      s.onload = ok;
      s.onerror = function () { ko(new Error('Fichier introuvable : ' + src)); };
      document.head.appendChild(s);
    });
  }
  function lire(cle, defaut) { try { return JSON.parse(sessionStorage.getItem(cle)) || defaut; } catch (e) { return defaut; } }
  function ecrire(cle, v) { try { sessionStorage.setItem(cle, JSON.stringify(v)); } catch (e) { /* stockage indisponible */ } }
  function journal() { try { return JSON.parse(localStorage.getItem(CLE + ':journal')) || []; } catch (e) { return []; } }
  function noter(entree) {
    try {
      var j = journal(); j.push(entree);
      localStorage.setItem(CLE + ':journal', JSON.stringify(j.slice(-500)));
    } catch (e) { /* stockage indisponible */ }
  }

  var css = document.createElement('link');
  css.rel = 'stylesheet'; css.href = base + 'chatbot.css';
  document.head.appendChild(css);

  var bulle = el('button', 'specdb-bulle', '?');
  bulle.title = 'Poser une question sur les spécifications';
  bulle.setAttribute('aria-label', bulle.title);
  var panneau = el('div', 'specdb-panneau' + (plein ? ' specdb-plein' : ''));
  panneau.hidden = true;
  var entete = el('div', 'specdb-entete');
  var titre = el('div', 'specdb-titre', 'Spécifications');
  var sousTitre = el('div', 'specdb-soustitre', '');
  var blocTitre = el('div'); blocTitre.appendChild(titre); blocTitre.appendChild(sousTitre);
  var bExport = el('button', 'specdb-lien', 'Exporter mes questions');
  var bEffacer = el('button', 'specdb-lien', 'Effacer');
  var bFermer = el('button', 'specdb-fermer', '×');
  bFermer.setAttribute('aria-label', 'Fermer');
  entete.appendChild(blocTitre); entete.appendChild(bExport); entete.appendChild(bEffacer);
  if (!plein) entete.appendChild(bFermer);
  var messages = el('div', 'specdb-messages');
  var puce = el('div', 'specdb-contexte'); puce.hidden = true;
  var zone = el('form', 'specdb-saisie');
  var champ = el('input', 'specdb-champ');
  champ.type = 'text'; champ.placeholder = 'Ta question...'; champ.autocomplete = 'off';
  champ.setAttribute('aria-label', 'Question');
  var envoyer = el('button', 'specdb-envoyer', 'Envoyer'); envoyer.type = 'submit';
  var sugg = el('div', 'specdb-suggestions'); sugg.hidden = true;
  zone.appendChild(champ); zone.appendChild(envoyer);
  var pied = el('div', 'specdb-pied', 'Réponses tirées des spécifications, sans IA. Tes questions restent sur ce poste.');
  panneau.appendChild(entete); panneau.appendChild(messages); panneau.appendChild(puce);
  panneau.appendChild(sugg); panneau.appendChild(zone); panneau.appendChild(pied);

  function majContexte() {
    puce.textContent = '';
    if (!contexte || !contexte.objet) { puce.hidden = true; return; }
    puce.hidden = false;
    puce.appendChild(el('span', null, 'Sujet en cours : ' + contexte.objet.code));
    var x = el('button', 'specdb-lien', 'oublier');
    x.type = 'button';
    x.onclick = function () { contexte = {}; ecrire(CLE + ':ctx', contexte); majContexte(); };
    puce.appendChild(x);
  }

  function rendreTableau(b) {
    var boite = el('div', 'specdb-tableau');
    var t = el('table'), th = el('tr');
    if (b.colonnes.some(function (c) { return c; })) {
      b.colonnes.forEach(function (c) { th.appendChild(el('th', null, c)); });
      var head = el('thead'); head.appendChild(th); t.appendChild(head);
    }
    var corps = el('tbody'), LIMITE = 20;
    function ajouter(lignes) {
      lignes.forEach(function (l) {
        var tr = el('tr');
        l.forEach(function (c) { tr.appendChild(el('td', null, c == null ? '' : String(c))); });
        corps.appendChild(tr);
      });
    }
    ajouter(b.lignes.slice(0, LIMITE));
    t.appendChild(corps); boite.appendChild(t);
    if (b.lignes.length > LIMITE) {
      var plus = el('button', 'specdb-lien', 'Tout voir (' + b.lignes.length + ' lignes)');
      plus.type = 'button';
      plus.onclick = function () { ajouter(b.lignes.slice(LIMITE)); plus.remove(); };
      boite.appendChild(plus);
    }
    return boite;
  }

  function rendre(res, question) {
    var m = el('div', 'specdb-msg specdb-bot');
    res.blocs.forEach(function (b) {
      if (b.type === 'tableau') m.appendChild(rendreTableau(b));
      else if (b.type === 'choix') {
        var g = el('div', 'specdb-choix');
        b.options.forEach(function (o) {
          var bt = el('button', 'specdb-option', o.label);
          bt.type = 'button';
          bt.onclick = function () {
            if (o.question) poser(o.question);
            else poser(o.objet.code, { objet: o.objet, intention: o.intention || null }, o.label);
          };
          g.appendChild(bt);
        });
        m.appendChild(g);
      } else if (b.type === 'citation') {
        var c = el('blockquote', 'specdb-citation', b.texte);
        if (b.source) c.appendChild(el('cite', null, b.source));
        m.appendChild(c);
      } else if (b.type === 'lien') {
        if (/^(https?:|\.{0,2}\/|[\w-]+\/|[\w-]+\.html?)/i.test(b.url) && !/^javascript:/i.test(b.url)) {
          var a = el('a', 'specdb-lien', b.texte); a.href = b.url; a.target = '_blank'; a.rel = 'noopener';
          m.appendChild(a);
        }
      } else m.appendChild(el('p', b.type === 'note' ? 'specdb-note' : b.type === 'alerte' ? 'specdb-alerte' : null, b.texte));
    });
    if (question) {
      var avis = el('button', 'specdb-avis', 'Réponse incorrecte ?');
      avis.type = 'button';
      avis.onclick = function () {
        noter({ date: new Date().toISOString().slice(0, 10), question: question, etat: res.etat, intention: res.intention || null, avis: 'ko' });
        avis.textContent = 'Signalé, merci.'; avis.disabled = true;
      };
      m.appendChild(avis);
    }
    messages.appendChild(m);
    messages.scrollTop = messages.scrollHeight;
  }
  function rendreQuestion(texte) {
    messages.appendChild(el('div', 'specdb-msg specdb-moi', texte));
    messages.scrollTop = messages.scrollHeight;
  }

  function preparer() {
    if (moteur) return Promise.resolve(moteur);
    if (enChargement) return enChargement;
    var attente = el('div', 'specdb-msg specdb-bot', 'Chargement des spécifications...');
    messages.appendChild(attente);
    enChargement = charger('config.js').then(function () { return charger('data.js'); })
      .then(function () { return charger('lib/sqljs.js'); })
      .then(function () { return charger('lib/minisearch.js'); })
      .then(function () { return charger('moteur.js'); })
      .then(function () { return window.initSqlJs(); })
      .then(function (SQL) {
        var bin = atob(window.SPECDB_DATA.base64), octets = new Uint8Array(bin.length);
        for (var i = 0; i < bin.length; i++) octets[i] = bin.charCodeAt(i);
        var config = window.SPECDB_CONFIG || {};
        moteur = window.SpecdbMoteur.creer({ SQL: SQL, MiniSearch: window.MiniSearch, base: octets, config: config });
        attente.remove();
        titre.textContent = config.titre || moteur.infos.projet || 'Spécifications';
        sousTitre.textContent = (moteur.infos.version ? 'Version ' + moteur.infos.version + ' · ' : '') + moteur.infos.objets + ' objets' +
          (window.SPECDB_DATA.genere ? ' · généré le ' + window.SPECDB_DATA.genere : '');
        fil = lire(CLE + ':fil', []);
        contexte = lire(CLE + ':ctx', {});
        if (fil.length) fil.forEach(function (f) { rendreQuestion(f.q); rendre(f.r); });
        else {
          rendre({ blocs: [{ type: 'texte', texte: config.accueil || 'Pose une question sur les spécifications.' }]
            .concat(config.exemples ? [{ type: 'choix', options: config.exemples.map(function (e) { return { label: e, question: e }; }) }] : []) });
        }
        majContexte();
        return moteur;
      }).catch(function (e) {
        attente.textContent = 'Impossible de charger le chatbot : ' + e.message;
        enChargement = null;
        throw e;
      });
    return enChargement;
  }

  function poser(question, force, affichage) {
    question = (question || '').trim();
    if (!question) return;
    sugg.hidden = true;
    preparer().then(function (m) {
      rendreQuestion(affichage || question);
      var res = m.repondre(question, contexte, force);
      contexte = res.contexte || {};
      rendre(res, affichage || question);
      fil.push({ q: affichage || question, r: { blocs: res.blocs, etat: res.etat } });
      fil = fil.slice(-30);
      ecrire(CLE + ':fil', fil); ecrire(CLE + ':ctx', contexte);
      noter({ date: new Date().toISOString().slice(0, 10), question: affichage || question, etat: res.etat, intention: res.intention || null, avis: null });
      majContexte();
    }).catch(function () {});
  }

  zone.onsubmit = function (e) { e.preventDefault(); var v = champ.value; champ.value = ''; poser(v); };
  champ.oninput = function () {
    sugg.textContent = '';
    if (!moteur || champ.value.trim().length < 2) { sugg.hidden = true; return; }
    var liste = moteur.suggestions(champ.value, 6);
    liste.forEach(function (s) {
      var b = el('button', 'specdb-suggestion');
      b.type = 'button';
      b.appendChild(el('strong', null, s.code));
      b.appendChild(el('span', null, ' ' + s.libelle + ' · ' + s.type));
      b.onclick = function () {
        var mots = champ.value.split(/\s+/); mots.pop(); mots.push(s.code);
        champ.value = mots.join(' ') + ' '; sugg.hidden = true; champ.focus();
      };
      sugg.appendChild(b);
    });
    sugg.hidden = !liste.length;
  };
  bEffacer.onclick = function () {
    fil = []; contexte = {}; ecrire(CLE + ':fil', fil); ecrire(CLE + ':ctx', contexte);
    messages.textContent = ''; majContexte();
    if (moteur) rendre({ blocs: [{ type: 'texte', texte: 'Conversation effacée.' }] });
  };
  bExport.onclick = function () {
    var blob = new Blob([JSON.stringify(journal(), null, 2)], { type: 'application/json' });
    var a = el('a'); a.href = URL.createObjectURL(blob); a.download = 'mes_questions.json';
    document.body.appendChild(a); a.click(); a.remove();
  };
  function ouvrir() {
    panneau.hidden = false; bulle.hidden = true; preparer().catch(function () {});
    // dans un cadre (aperçu de l'appli), on ne prend pas le curseur a la page qui nous contient
    if (window.self === window.top) champ.focus();
  }
  function fermer() { panneau.hidden = true; bulle.hidden = false; }
  bulle.onclick = ouvrir; bFermer.onclick = fermer;

  function installer() {
    document.body.appendChild(bulle); document.body.appendChild(panneau);
    if (plein || script.hasAttribute('data-ouvert')) ouvrir();
  }
  if (document.body) installer(); else document.addEventListener('DOMContentLoaded', installer);
  window.SpecdbChatbot = { ouvrir: ouvrir, fermer: fermer, poser: poser };
})();
