"""Adaptateur generique : base existante -> format commun, pilote par correspondance.json.

Rien de propre a une specification ici. Tout ce qui est particulier (tables,
colonnes, codes d'action) est decrit dans correspondance.json sous forme de
requetes SELECT dont les colonnes portent les noms attendus (voir FORMAT.md).

Deux modes par section :
- "etat"   : la requete renvoie l'etat courant, une ligne par objet ;
- "photos" : la requete renvoie une ligne par objet ET par version, avec une
             colonne "version" et une colonne "action". L'historique (depuis
             quand, supprime quand, evolutions, avant/apres) est alors deduit.
"""
import json
import os
import re
from collections import defaultdict

from .base import (creer_base, ouvrir_lecture, cle_version, texte_ou_none, lire_json, normaliser,
                   COLS_OBJET, COLS_PRESENCE, COLS_VALEUR)

ACTIONS_DEFAUT = {
    "ajout": ["A"],
    "modification": ["M"],
    "inchange": ["_", "", "="],
    "suppression": ["S"],
    "deja_supprime": ["HS"],
}
LETTRE = {"ajout": "A", "modification": "M", "suppression": "S"}
RESERVEES = {"version", "action", "commentaire_evolution"}
# niveau de confiance d'une source : plus le rang est petit, plus elle fait foi
RANG = {"reference": 0, "complement": 1, "contexte": 2}


class ErreurCorrespondance(Exception):
    pass


def _lignes(con, sql, section):
    try:
        cur = con.execute(sql)
    except Exception as e:
        raise ErreurCorrespondance("Requete invalide dans '%s' : %s\n%s" % (section, e, sql))
    cols = [d[0].lower() for d in cur.description]
    return [dict(zip(cols, [texte_ou_none(v) for v in r])) for r in cur]


def _exiger(lignes, colonnes, section):
    if not lignes:
        return
    manquantes = [c for c in colonnes if c not in lignes[0]]
    if manquantes:
        raise ErreurCorrespondance(
            "Section '%s' : colonne(s) attendue(s) absente(s) du SELECT : %s (colonnes renvoyees : %s)"
            % (section, ", ".join(manquantes), ", ".join(lignes[0].keys())))


class Constructeur:
    def __init__(self, corr, con_src, con_dst, tables_sources=None):
        self.tables_sources = tables_sources or {}
        self._section = (None, "reference")
        self._origines = {}
        self._niveau_objet = {}
        self.corr = corr
        self.src = con_src
        self.dst = con_dst
        self.anomalies = []
        actions = dict(ACTIONS_DEFAUT)
        actions.update(corr.get("actions") or {})
        self.classe_action = {}
        for classe, valeurs in actions.items():
            for v in valeurs if isinstance(valeurs, list) else [valeurs]:
                self.classe_action[(v or "").strip().upper()] = classe
        self.ordre = {}
        self.premiere = None

    def anomalie(self, niveau, categorie, objet_type, objet, message):
        self.anomalies.append((niveau, categorie, objet_type, objet, message))

    def classer(self, brut, ou=""):
        cle = (brut or "").strip().upper()
        if cle in self.classe_action:
            return self.classe_action[cle]
        self.anomalie("erreur", "action_inconnue", None, ou,
                      "Code d'action inconnu '%s' : traite comme inchange. A ajouter dans 'actions'." % brut)
        self.classe_action[cle] = "inchange"
        return "inchange"

    # ---------------------------------------------------------------- versions
    def versions(self, toutes_photos):
        v = self.corr.get("versions") or {}
        codes = []
        if v.get("liste"):
            codes = [str(c) for c in v["liste"]]
        else:
            if v.get("sql"):
                ls = _lignes(self.src, v["sql"], "versions")
                _exiger(ls, ["code"], "versions")
                codes = [l["code"] for l in ls if l["code"]]
            vus = set(codes)
            for l in toutes_photos:
                if l.get("version") and l["version"] not in vus:
                    vus.add(l["version"])
                    codes.append(l["version"])
            if v.get("tri") == "alpha":
                codes.sort()
            elif v.get("tri") != "aucun":
                codes.sort(key=cle_version)
        self.ordre = {c: i for i, c in enumerate(codes)}
        self.premiere = codes[0] if codes else None
        self.dst.executemany("INSERT OR REPLACE INTO versions VALUES(?,?)", list(self.ordre.items()))
        if codes:
            self.dst.execute("INSERT OR REPLACE INTO meta VALUES('version_reference', ?)", (codes[-1],))
        return codes

    # ------------------------------------------------------- derivation photos
    def deriver(self, lignes, cles, attributs, objet_type, etiquette):
        """Regroupe les photos par cle et deduit etat, dates et evolutions."""
        groupes = defaultdict(list)
        for l in lignes:
            if l.get("version") is None:
                continue
            groupes[tuple(l.get(c) for c in cles)].append(l)
        resultats = []
        for cle, ls in groupes.items():
            if any(c is None for c in cle):
                continue
            nom = " / ".join(cle)
            ls.sort(key=lambda l: self.ordre.get(l["version"], 10 ** 9))
            prec = None
            depuis = None
            certain = 1
            supprime = False
            supprime_en = None
            supprime_certain = 1
            evos = []
            dernier_actif = None
            for l in ls:
                v = l["version"]
                c = self.classer(l.get("action"), nom)
                com = l.get("commentaire_evolution")
                diff = {}
                if prec is not None:
                    for a in attributs:
                        if a in l and (prec.get(a) or "") != (l.get(a) or ""):
                            diff[a] = (prec.get(a), l.get(a))
                if prec is None:
                    depuis = v
                    if c == "ajout":
                        certain = 1
                    else:
                        certain = 0
                        if v != self.premiere and c != "deja_supprime":
                            self.anomalie("avertissement", "apparition_sans_ajout", objet_type, nom,
                                          "%s apparait en %s sans action d'ajout." % (etiquette, v))
                if c == "ajout":
                    if prec is not None and not supprime:
                        self.anomalie("avertissement", "ajout_existant", objet_type, nom,
                                      "%s : action d'ajout en %s alors qu'il existait deja." % (etiquette, v))
                    supprime = False
                    supprime_en = None
                    evos.append((v, "A", None, None, None, com))
                elif c == "modification":
                    if supprime:
                        self.anomalie("erreur", "modif_apres_suppression", objet_type, nom,
                                      "%s : modification en %s apres suppression." % (etiquette, v))
                    if diff:
                        for a, (av, ap) in diff.items():
                            evos.append((v, "M", a, av, ap, com))
                    else:
                        evos.append((v, "M", None, None, None, com))
                elif c == "suppression":
                    supprime = True
                    supprime_en = v
                    supprime_certain = 1
                    evos.append((v, "S", None, None, None, com))
                elif c == "deja_supprime":
                    if not supprime:
                        if prec is not None:
                            self.anomalie("avertissement", "hs_sans_suppression", objet_type, nom,
                                          "%s : deja supprime en %s sans ligne de suppression avant." % (etiquette, v))
                        supprime = True
                        supprime_en = v
                        supprime_certain = 0
                    elif diff or (com and prec is not None and com != prec.get("commentaire_evolution")):
                        self.anomalie("info", "hs_modifie", objet_type, nom,
                                      "%s : ligne deja supprimee mais differente en %s." % (etiquette, v))
                else:
                    if supprime:
                        self.anomalie("erreur", "actif_apres_suppression", objet_type, nom,
                                      "%s : note inchange en %s alors qu'il a ete supprime en %s."
                                      % (etiquette, v, supprime_en))
                    if diff:
                        self.anomalie("avertissement", "modif_non_tracee", objet_type, nom,
                                      "%s : %s change en %s sans action de modification."
                                      % (etiquette, ", ".join(diff), v))
                        for a, (av, ap) in diff.items():
                            evos.append((v, "?", a, av, ap, com))
                if not supprime:
                    dernier_actif = l
                prec = l
            etat = dernier_actif or ls[-1]
            resultats.append(dict(cle=cle, etat=etat, statut="HS" if supprime else "ACTIF",
                                  depuis=depuis, depuis_certain=certain,
                                  supprime_en=supprime_en if supprime else None,
                                  supprime_certain=supprime_certain, evolutions=evos))
        return resultats

    # ------------------------------------------------------------------ objets
    def objets(self):
        for i, sec in enumerate(self.corr.get("objets") or []):
            nom_sec = "objets[%d] (%s)" % (i, sec.get("type"))
            typ = sec.get("type")
            self._definir_section(sec)
            if not typ or not sec.get("sql"):
                raise ErreurCorrespondance("%s : 'type' et 'sql' sont obligatoires." % nom_sec)
            ls = self._photos.get(("objets", i)) or _lignes(self.src, sec["sql"], nom_sec)
            _exiger(ls, ["code"], nom_sec)
            if sec.get("mode") == "photos":
                _exiger(ls, ["version", "action"], nom_sec)
                attrs = [c for c in (ls[0].keys() if ls else []) if c not in RESERVEES and c != "code"]
                for r in self.deriver(ls, ["code"], attrs, typ, "L'objet"):
                    self._ecrire_objet(typ, r["etat"], r["statut"], r["depuis"], r["depuis_certain"],
                                       r["supprime_en"], r["supprime_certain"])
                    for (v, a, att, av, ap, com) in r["evolutions"]:
                        self.dst.execute("INSERT INTO evolutions VALUES(?,?,?,?,?,?,?,?,?)",
                                         (v, typ, r["cle"][0], None, a, att, av, ap, com))
            else:
                vus = set()
                for l in ls:
                    if not l.get("code"):
                        continue
                    if l["code"] in vus:
                        self.anomalie("avertissement", "code_en_double", typ, l["code"],
                                      "Le code %s apparait plusieurs fois dans la source : seule la derniere ligne est gardee." % l["code"])
                    vus.add(l["code"])
                    statut = (l.get("statut") or "ACTIF").upper()
                    self._ecrire_objet(typ, l, "HS" if statut in ("HS", "SUPPRIME", "INACTIF") else "ACTIF",
                                       l.get("depuis"), 1, l.get("supprime_en"), 1)

    def _ecrire_objet(self, typ, l, statut, depuis, certain, supprime_en, supprime_certain):
        """Ecrit un objet. S'il existe deja (autre source), fusionne selon le niveau de confiance."""
        source, niveau = self._section
        connues = set(COLS_OBJET) | RESERVEES | {"code", "statut", "depuis", "supprime_en"}
        extra = {k: v for k, v in l.items() if k not in connues and v is not None}
        attributs = COLS_OBJET[:7]
        cle = (typ, l["code"])
        origine = self._origines.get(cle)
        if origine is None:
            self.dst.execute(
                "INSERT OR REPLACE INTO objets(type, code, libelle, description, commentaire, format, longueur, "
                "obligatoire, domaine, statut, depuis, depuis_certain, supprime_en, supprime_certain, url, source, extra) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [typ, l["code"]] + [l.get(c) for c in attributs] +
                [statut, depuis, certain, supprime_en, supprime_certain, l.get("url"), l.get("source") or source,
                 json.dumps(extra, ensure_ascii=False) if extra else None])
            self._origines[cle] = {c: (source, niveau) for c in attributs if l.get(c) is not None}
            self._niveau_objet[cle] = niveau
            return
        r = self.dst.execute("SELECT %s, depuis, extra FROM objets WHERE type=? AND code=?" % ", ".join(attributs), cle).fetchone()
        ancien = dict(zip(attributs, r))
        maj = {}
        for c in attributs:
            v, o = l.get(c), ancien[c]
            if v is None or (o is not None and str(o) == str(v)):
                continue
            if o is None:
                maj[c] = v
                origine[c] = (source, niveau)
                continue
            so, no = origine.get(c, (None, "reference"))
            if RANG[niveau] < RANG[no]:
                maj[c] = v
                origine[c] = (source, niveau)
                retenu, autre = (v, source, niveau), (o, so, no)
            else:
                retenu, autre = (o, so, no), (v, source, niveau)
            self.dst.execute("INSERT INTO divergences VALUES(?,?,?,?,?,?,?,?,?)", (typ, l["code"], c) + retenu + autre)
            self.anomalie("avertissement" if RANG[niveau] == RANG[no] else "info", "sources_en_desaccord", typ, l["code"],
                          "%s : %s retenu (%s, %s), %s dans %s (%s)%s." % (
                              c, retenu[0], retenu[1] or "source non nommee", retenu[2], autre[0],
                              autre[1] or "une autre source", autre[2],
                              " - meme niveau de confiance, a trancher" if RANG[niveau] == RANG[no] else ""))
        if RANG[niveau] < RANG[self._niveau_objet[cle]]:
            # une source plus fiable arrive apres : c'est elle qui fixe le statut et les dates
            maj.update(statut=statut, depuis=depuis, depuis_certain=certain, supprime_en=supprime_en,
                       supprime_certain=supprime_certain)
            self._niveau_objet[cle] = niveau
        elif r[7] is None and depuis:
            maj.update(depuis=depuis, depuis_certain=certain)
        if extra:
            fusion = dict(extra)
            fusion.update(json.loads(r[8]) if r[8] else {})
            maj["extra"] = json.dumps(fusion, ensure_ascii=False)
        if maj:
            self.dst.execute("UPDATE objets SET %s WHERE type=? AND code=?" % ", ".join("%s=?" % k for k in maj),
                             list(maj.values()) + list(cle))

    def _definir_section(self, sec):
        """Nom et niveau de confiance de la source d'une section (declares, ou deduits du fichier d'origine)."""
        source, niveau = sec.get("source"), sec.get("niveau")
        if not source or not niveau:
            for table, (fichier, niv) in self.tables_sources.items():
                if re.search(r'(?<![A-Za-z0-9_])"?%s"?(?![A-Za-z0-9_])' % re.escape(table), sec.get("sql") or ""):
                    source, niveau = source or fichier, niveau or niv
                    break
        niveau = normaliser(niveau or "reference")
        self._section = (source, niveau if niveau in RANG else "reference")

    def correspondances(self):
        for i, sec in enumerate(self.corr.get("correspondances") or []):
            nom_sec = "correspondances[%d]" % i
            self._definir_section(sec)
            ls = _lignes(self.src, sec["sql"], nom_sec)
            _exiger(ls, ["de", "vers"], nom_sec)
            for l in ls:
                if l.get("de") is None:
                    continue
                self.dst.execute("INSERT INTO correspondances VALUES(?,?,?,?,?,?,?)",
                                 (sec.get("nom") or l.get("nom") or "correspondance %d" % (i + 1), l["de"], l.get("vers"),
                                  l.get("condition"), l.get("commentaire"), sec.get("domaine") or l.get("domaine"),
                                  self._section[0]))

    # --------------------------------------------------------------- presences
    def presences(self):
        for i, sec in enumerate(self.corr.get("presences") or []):
            nom_sec = "presences[%d]" % i
            ct, ot = sec.get("conteneur_type"), sec.get("objet_type")
            if not ct or not ot or not sec.get("sql"):
                raise ErreurCorrespondance("%s : 'conteneur_type', 'objet_type' et 'sql' sont obligatoires." % nom_sec)
            ls = self._photos.get(("presences", i)) or _lignes(self.src, sec["sql"], nom_sec)
            _exiger(ls, ["conteneur", "objet"], nom_sec)
            ins = ("INSERT OR REPLACE INTO presences(conteneur_type, conteneur, objet_type, objet, ordre, obligatoire, "
                   "commentaire, statut, depuis, depuis_certain, supprime_en, supprime_certain) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)")
            if sec.get("mode") == "photos":
                _exiger(ls, ["version", "action"], nom_sec)
                attrs = [c for c in (ls[0].keys() if ls else []) if c in COLS_PRESENCE]
                for r in self.deriver(ls, ["conteneur", "objet"], attrs, ot, "La presence"):
                    e = r["etat"]
                    self.dst.execute(ins, (ct, r["cle"][0], ot, r["cle"][1], e.get("ordre"), e.get("obligatoire"),
                                           e.get("commentaire"), r["statut"], r["depuis"], r["depuis_certain"],
                                           r["supprime_en"], r["supprime_certain"]))
                    for (v, a, att, av, ap, com) in r["evolutions"]:
                        self.dst.execute("INSERT INTO evolutions VALUES(?,?,?,?,?,?,?,?,?)",
                                         (v, ot, r["cle"][1], r["cle"][0], a, att, av, ap, com))
            else:
                for l in ls:
                    if not l.get("conteneur") or not l.get("objet"):
                        continue
                    statut = (l.get("statut") or "ACTIF").upper()
                    self.dst.execute(ins, (ct, l["conteneur"], ot, l["objet"], l.get("ordre"), l.get("obligatoire"),
                                           l.get("commentaire"), "HS" if statut in ("HS", "SUPPRIME", "INACTIF") else "ACTIF",
                                           l.get("depuis"), 1, l.get("supprime_en"), 1))

    # ----------------------------------------------------------------- valeurs
    def valeurs(self):
        for i, sec in enumerate(self.corr.get("valeurs") or []):
            nom_sec = "valeurs[%d]" % i
            ls = self._photos.get(("valeurs", i)) or _lignes(self.src, sec["sql"], nom_sec)
            _exiger(ls, ["domaine", "code"], nom_sec)
            ins = "INSERT OR REPLACE INTO valeurs(domaine, code, libelle, ordre, statut, depuis, supprime_en) VALUES(?,?,?,?,?,?,?)"
            if sec.get("mode") == "photos":
                _exiger(ls, ["version", "action"], nom_sec)
                attrs = [c for c in (ls[0].keys() if ls else []) if c in COLS_VALEUR]
                for r in self.deriver(ls, ["domaine", "code"], attrs, "valeur", "La valeur"):
                    e = r["etat"]
                    self.dst.execute(ins, (r["cle"][0], r["cle"][1], e.get("libelle"), e.get("ordre"),
                                           r["statut"], r["depuis"], r["supprime_en"]))
                    for (v, a, att, av, ap, com) in r["evolutions"]:
                        self.dst.execute("INSERT INTO evolutions VALUES(?,?,?,?,?,?,?,?,?)",
                                         (v, "valeur", r["cle"][1], r["cle"][0], a, att, av, ap, com))
            else:
                for n, l in enumerate(ls):
                    if not l.get("domaine") or l.get("code") is None:
                        continue
                    self.dst.execute(ins, (l["domaine"], l["code"], l.get("libelle"), l.get("ordre") or str(n + 1),
                                           (l.get("statut") or "ACTIF").upper(), l.get("depuis"), l.get("supprime_en")))

    # --------------------------------------------------------------- relations
    def relations(self):
        for i, sec in enumerate(self.corr.get("relations") or []):
            nom_sec = "relations[%d]" % i
            ls = _lignes(self.src, sec["sql"], nom_sec)
            _exiger(ls, ["de", "vers"], nom_sec)
            for l in ls:
                if not l.get("de") or not l.get("vers"):
                    continue
                self.dst.execute(
                    "INSERT INTO relations VALUES(?,?,?,?,?,?,?,?,?)",
                    (sec.get("nature") or l.get("nature") or "lien",
                     sec.get("de_type") or l.get("de_type"), l["de"],
                     sec.get("vers_type") or l.get("vers_type"), l["vers"],
                     l.get("champs"), l.get("cardinalite"),
                     sec.get("certitude") or l.get("certitude") or "sur", l.get("commentaire")))

    def evolutions_directes(self):
        for i, sec in enumerate(self.corr.get("evolutions") or []):
            nom_sec = "evolutions[%d]" % i
            ls = _lignes(self.src, sec["sql"], nom_sec)
            _exiger(ls, ["version", "objet", "action"], nom_sec)
            for l in ls:
                classe = self.classer(l.get("action"), l.get("objet") or "")
                if classe not in LETTRE:
                    continue
                self.dst.execute("INSERT INTO evolutions VALUES(?,?,?,?,?,?,?,?,?)",
                                 (l["version"], sec.get("objet_type") or l.get("objet_type"), l["objet"],
                                  l.get("conteneur"), LETTRE[classe], l.get("attribut"), l.get("avant"),
                                  l.get("apres"), l.get("commentaire")))

    def vocabulaire(self):
        for v in self.corr.get("vocabulaire") or []:
            if isinstance(v, dict) and v.get("sql"):
                for l in _lignes(self.src, v["sql"], "vocabulaire"):
                    self.dst.execute("INSERT INTO vocabulaire VALUES(?,?,?)",
                                     (l.get("terme"), l.get("equivalent"), l.get("type")))
            elif isinstance(v, dict) and v.get("terme"):
                self.dst.execute("INSERT INTO vocabulaire VALUES(?,?,?)",
                                 (v["terme"], v.get("equivalent"), v.get("type")))

    # -------------------------------------------------------------- completion
    def completer(self):
        """Cree les objets references mais non declares, pour que rien ne pointe dans le vide."""
        d = self.dst
        for ct, c in d.execute("SELECT DISTINCT conteneur_type, conteneur FROM presences").fetchall():
            if not d.execute("SELECT 1 FROM objets WHERE type=? AND code=?", (ct, c)).fetchone():
                d.execute("INSERT INTO objets(type, code) VALUES(?,?)", (ct, c))
                self.anomalie("info", "objet_deduit", ct, c, "Conteneur '%s' cree d'apres les presences (non declare)." % c)
        for ot, o in d.execute("SELECT DISTINCT objet_type, objet FROM presences").fetchall():
            if not d.execute("SELECT 1 FROM objets WHERE type=? AND code=?", (ot, o)).fetchone():
                d.execute("INSERT INTO objets(type, code) VALUES(?,?)", (ot, o))
                self.anomalie("avertissement", "objet_inconnu", ot, o,
                              "'%s' est present dans un conteneur mais absent de la liste des objets." % o)
        for (dom,) in d.execute("SELECT DISTINCT domaine FROM valeurs").fetchall():
            if not d.execute("SELECT 1 FROM objets WHERE type='domaine' AND code=?", (dom,)).fetchone():
                d.execute("INSERT INTO objets(type, code) VALUES('domaine', ?)", (dom,))

    def executer(self):
        # Les sections "photos" sont lues une fois : elles servent aussi a trouver les versions.
        self._photos = {}
        toutes = []
        for nom in ("objets", "presences", "valeurs"):
            for i, sec in enumerate(self.corr.get(nom) or []):
                if sec.get("mode") == "photos":
                    ls = _lignes(self.src, sec["sql"], "%s[%d]" % (nom, i))
                    self._photos[(nom, i)] = ls
                    toutes += ls
        self.versions(toutes)
        self.objets()
        self.presences()
        self.valeurs()
        self.relations()
        self.evolutions_directes()
        self.correspondances()
        self.vocabulaire()
        self.completer()
        for k, v in (self.corr.get("meta") or {}).items():
            self.dst.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))
        self.dst.executemany("INSERT INTO anomalies VALUES(?,?,?,?,?)", self.anomalies)
        self.dst.commit()


def chemin_source(dossier):
    """Base a lire : celle indiquee dans le projet, sinon la base intermediaire des documents."""
    projet = lire_json(os.path.join(dossier, "projet.json"), {}) or {}
    corr = lire_json(os.path.join(dossier, "correspondance.json"), {}) or {}
    src = corr.get("source") or projet.get("base_source")
    if src:
        return src if os.path.isabs(src) else os.path.join(dossier, src)
    return os.path.join(dossier, "base", "sources.sqlite")


def construire(dossier):
    """Construit base/spec.sqlite a partir de correspondance.json. Renvoie la connexion ouverte."""
    chemin_corr = os.path.join(dossier, "correspondance.json")
    cible = os.path.join(dossier, "base", "spec.sqlite")
    dst = creer_base(cible)
    corr = lire_json(chemin_corr)
    if corr is None:
        dst.commit()
        return dst
    src_chemin = chemin_source(dossier)
    if not os.path.exists(src_chemin):
        raise ErreurCorrespondance("Base source introuvable : %s" % src_chemin)
    src = ouvrir_lecture(src_chemin)
    # d'ou vient chaque table de la base intermediaire, et quel niveau de confiance l'utilisateur lui a donne
    tables_sources = {}
    niveaux = {x["fichier"]: x.get("niveau") or "reference"
               for x in (lire_json(os.path.join(dossier, "projet.json"), {}) or {}).get("sources") or []}
    try:
        for nom, fichier in src.execute("SELECT nom, fichier FROM _tables ORDER BY LENGTH(nom) DESC"):
            tables_sources[nom] = (fichier, niveaux.get(fichier, "reference"))
    except Exception:
        pass
    try:
        Constructeur(corr, src, dst, tables_sources).executer()
    finally:
        src.close()
    return dst
