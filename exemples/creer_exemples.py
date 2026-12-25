"""Fabrique les deux projets d'exemple, entierement inventes (une mediatheque).

  python exemples/creer_exemples.py

- exemples/mediatheque_base : une base existante "une photo par version",
  avec ses codes d'action, comme source ;
- exemples/mediatheque_docs : les memes informations sous forme d'un Excel
  et d'un Word, pour le parcours "depuis zero".
"""
import os
import shutil
import sqlite3
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))

from specdb.base import ecrire_json  # noqa: E402
from specdb.ecrire import ecrire_xlsx, ecrire_docx  # noqa: E402

VERSIONS = ["V1", "V2", "V3", "V4"]

# code, libelle, type, longueur, ddv, description, evenements {version: (action, commentaire, changements)}
DONNEES = [
    ("ADH_ID", "Identifiant adhérent", "NUM", "8", None, "Numéro unique attribué à l'inscription.", {}),
    ("ADH_NOM", "Nom de l'adhérent", "CHAR", "30", None, "Nom de famille.",
     {"V3": ("M", "demande accueil", {"longueur": "40"})}),
    ("ADH_STATUT", "Statut de l'adhérent", "CHAR", "2", "ddv_statut", "Situation du compte adhérent.", {}),
    ("ADH_DT_INSCR", "Date d'inscription", "DATE", "8", None, "Date de première inscription.", {}),
    ("ADH_TEL", "Téléphone de l'adhérent", "CHAR", "10", None, "Numéro utilisé pour les rappels.",
     {"V2": ("A", "besoin rappel téléphonique", {}), "V3": ("S", "conformité données personnelles", {})}),
    ("OUV_ID", "Identifiant ouvrage", "NUM", "10", None, "Numéro d'inventaire.", {}),
    ("OUV_TITRE", "Titre de l'ouvrage", "CHAR", "120", None, "Titre principal.", {}),
    ("OUV_GENRE", "Genre de l'ouvrage", "CHAR", "3", "ddv_genre", "Classement du catalogue.",
     {"V2": ("A", "projet CAT", {})}),
    ("EMP_ID", "Identifiant emprunt", "NUM", "12", None, "Numéro de l'emprunt.", {}),
    ("EMP_DT_RETOUR", "Date de retour", "DATE", "8", None, "Date limite de restitution.",
     {"V4": ("M", "clarification projet RELANCE", {"libelle": "Date de retour prévue"})}),
    ("EMP_TAUX_PENALITE", "Taux de pénalité à la date de retour", "NUM", "5", None,
     "Taux appliqué en cas de retard.", {"V3": ("A", "projet RELANCE", {})}),
    ("EMP_NB_RELANCES", "Nombre de relances", "NUM", "2", None, "Compteur des rappels envoyés.",
     {"V3": ("A", "projet RELANCE", {})}),
    ("OUV_CATEGORIE_REVUE", "Catégorie de revue", "CHAR", "4", None, "Classement des périodiques.",
     {"V2": ("A", "ajout catégorie revue", {})}),
]

TABLES = [("ADHERENT", "Adhérents", "Personnes inscrites."),
          ("OUVRAGE", "Ouvrages", "Catalogue des documents."),
          ("EMPRUNT", "Emprunts", "Prêts en cours et passés."),
          ("RESERVATION", "Réservations", "Demandes de mise de côté.")]

# table, donnee, rang, obligatoire, evenements
COMPO = [
    ("ADHERENT", "ADH_ID", 1, "O", {}), ("ADHERENT", "ADH_NOM", 2, "O", {}),
    ("ADHERENT", "ADH_STATUT", 3, "O", {}), ("ADHERENT", "ADH_DT_INSCR", 4, "N", {}),
    ("ADHERENT", "ADH_TEL", 5, "N", {"V2": ("A", "besoin rappel téléphonique", {}),
                                     "V3": ("S", "conformité données personnelles", {})}),
    ("OUVRAGE", "OUV_ID", 1, "O", {}), ("OUVRAGE", "OUV_TITRE", 2, "O", {}),
    ("OUVRAGE", "OUV_GENRE", 3, "N", {"V2": ("A", "projet CAT", {})}),
    ("OUVRAGE", "OUV_CATEGORIE_REVUE", 4, "N", {"V2": ("A", "ajout catégorie revue", {})}),
    ("EMPRUNT", "EMP_ID", 1, "O", {}), ("EMPRUNT", "ADH_ID", 2, "O", {}), ("EMPRUNT", "OUV_ID", 3, "O", {}),
    ("EMPRUNT", "EMP_DT_RETOUR", 4, "O", {}),
    ("EMPRUNT", "EMP_TAUX_PENALITE", 5, "N", {"V3": ("A", "projet RELANCE", {})}),
    ("EMPRUNT", "EMP_NB_RELANCES", 6, "N", {"V3": ("A", "projet RELANCE", {})}),
    ("RESERVATION", "ADH_ID", 1, "O", {"V3": ("A", "ouverture des réservations", {})}),
    ("RESERVATION", "OUV_ID", 2, "O", {"V3": ("A", "ouverture des réservations", {})}),
]

DDV = [("ddv_statut", "01", "Actif"), ("ddv_statut", "02", "Suspendu"), ("ddv_statut", "03", "Radié"),
       ("ddv_genre", "ROM", "Roman"), ("ddv_genre", "BD", "Bande dessinée"), ("ddv_genre", "DOC", "Documentaire")]

LIENS = [("EMPRUNT", "ADHERENT", "ADH_ID", "N-1"), ("EMPRUNT", "OUVRAGE", "OUV_ID", "N-1"),
         ("RESERVATION", "ADHERENT", "ADH_ID", "N-1"), ("RESERVATION", "OUVRAGE", "OUV_ID", "N-1")]

RG = [
    ("RG_001", "Blocage des emprunts", "Si ADH_STATUT = 02, aucun nouvel emprunt n'est autorisé.", ["ADH_STATUT"], {}),
    ("RG_002", "Pénalité après relances", "EMP_TAUX_PENALITE est obligatoire si EMP_NB_RELANCES > 2.",
     ["EMP_TAUX_PENALITE", "EMP_NB_RELANCES"],
     {"V3": ("A", "projet RELANCE", {}), "V4": ("M", "passage à facultatif", {
         "texte": "EMP_TAUX_PENALITE est facultatif, renseigné si EMP_NB_RELANCES > 2."})}),
    ("RG_003", "Téléphone pour les rappels", "ADH_TEL est obligatoire pour envoyer un rappel.", ["ADH_TEL"],
     {"V2": ("A", "besoin rappel téléphonique", {})}),
]


def photos(base, evenements):
    """Deroule un objet sur toutes les versions : _ par defaut, HS apres une suppression."""
    lignes = []
    etat = dict(base)
    debut = next((v for v in VERSIONS if evenements.get(v, ("",))[0] == "A"), VERSIONS[0])
    supprime = False
    for v in VERSIONS[VERSIONS.index(debut):]:
        action, commentaire, changements = evenements.get(v, ("HS" if supprime else "_", None, {}))
        etat.update(changements)
        if action == "S":
            supprime = True
        lignes.append((v, action, commentaire, dict(etat)))
    return lignes


def creer_base(chemin):
    if os.path.exists(chemin):
        os.remove(chemin)
    con = sqlite3.connect(chemin)
    con.executescript("""
      CREATE TABLE T_DICO(VERS TEXT, ACT TEXT, COMM TEXT, COD TEXT, LIB TEXT, TYP TEXT, LNG TEXT, DDV TEXT, DESCR TEXT);
      CREATE TABLE T_TABLES(COD TEXT, LIB TEXT, DESCR TEXT);
      CREATE TABLE T_COMPO(VERS TEXT, ACT TEXT, COMM TEXT, TAB TEXT, DON TEXT, RANG INTEGER, OBLIG TEXT);
      CREATE TABLE T_DDV(DDV TEXT, VAL TEXT, LIB TEXT);
      CREATE TABLE T_LIENS(SRC TEXT, CIBLE TEXT, CLE TEXT, CARD TEXT);
      CREATE TABLE T_RG(VERS TEXT, ACT TEXT, COMM TEXT, COD TEXT, LIB TEXT, TXT TEXT);
      CREATE TABLE T_RG_DON(RG TEXT, DON TEXT);
      CREATE TABLE T_REPRISE(ANCIEN TEXT, NOUVEAU TEXT, COND TEXT);
      CREATE TABLE T_FICHE_METIER(COD TEXT, LNG TEXT, NOTE TEXT);""")
    # reprise des statuts de l'ancien logiciel : Z part vers un code qui n'existe pas (anomalie voulue)
    con.executemany("INSERT INTO T_REPRISE VALUES(?,?,?)", [("A", "01", None), ("B", "02", "si un retard est en cours"),
                                                            ("X", "03", None), ("Z", "09", None)])
    # une seconde source, moins fiable : elle complete une note et contredit une longueur (desaccord voulu)
    con.executemany("INSERT INTO T_FICHE_METIER VALUES(?,?,?)", [("ADH_NOM", "35", None),
                                                                 ("EMP_ID", "12", "Affiché sur le ticket de prêt.")])
    for code, lib, typ, lng, ddv, descr, ev in DONNEES:
        for v, a, c, e in photos(dict(libelle=lib, longueur=lng), ev):
            con.execute("INSERT INTO T_DICO VALUES(?,?,?,?,?,?,?,?,?)", (v, a, c, code, e["libelle"], typ, e["longueur"], ddv, descr))
    con.executemany("INSERT INTO T_TABLES VALUES(?,?,?)", TABLES)
    for tab, don, rang, oblig, ev in COMPO:
        for v, a, c, _ in photos({}, ev):
            con.execute("INSERT INTO T_COMPO VALUES(?,?,?,?,?,?,?)", (v, a, c, tab, don, rang, oblig))
    con.executemany("INSERT INTO T_DDV VALUES(?,?,?)", DDV)
    con.executemany("INSERT INTO T_LIENS VALUES(?,?,?,?)", LIENS)
    for code, lib, txt, dons, ev in RG:
        for v, a, c, e in photos(dict(texte=txt), ev):
            con.execute("INSERT INTO T_RG VALUES(?,?,?,?,?,?)", (v, a, c, code, lib, e["texte"]))
        con.executemany("INSERT INTO T_RG_DON VALUES(?,?)", [(code, d) for d in dons])
    con.commit()
    con.close()


CORRESPONDANCE_BASE = {
    "versions": {"tri": "numerique"},
    "actions": {"ajout": ["A"], "modification": ["M"], "inchange": ["_", ""], "suppression": ["S"], "deja_supprime": ["HS"]},
    "objets": [
        {"type": "donnee", "mode": "photos",
         "sql": "SELECT VERS AS version, ACT AS action, COMM AS commentaire_evolution, COD AS code, LIB AS libelle, "
                "TYP AS format, LNG AS longueur, DDV AS domaine, DESCR AS description FROM T_DICO"},
        {"type": "table", "mode": "etat", "sql": "SELECT COD AS code, LIB AS libelle, DESCR AS description FROM T_TABLES"},
        {"type": "donnee", "mode": "etat", "source": "fiche métier", "niveau": "complement",
         "sql": "SELECT COD AS code, LNG AS longueur, NOTE AS commentaire FROM T_FICHE_METIER"},
        {"type": "regle", "mode": "photos",
         "sql": "SELECT VERS AS version, ACT AS action, COMM AS commentaire_evolution, COD AS code, LIB AS libelle, "
                "TXT AS description FROM T_RG"},
    ],
    "presences": [
        {"conteneur_type": "table", "objet_type": "donnee", "mode": "photos",
         "sql": "SELECT VERS AS version, ACT AS action, COMM AS commentaire_evolution, TAB AS conteneur, DON AS objet, "
                "RANG AS ordre, OBLIG AS obligatoire FROM T_COMPO"}
    ],
    "valeurs": [{"mode": "etat", "sql": "SELECT DDV AS domaine, VAL AS code, LIB AS libelle FROM T_DDV"}],
    "relations": [
        {"nature": "jointure", "de_type": "table", "vers_type": "table",
         "sql": "SELECT SRC AS de, CIBLE AS vers, CLE AS champs, CARD AS cardinalite FROM T_LIENS"},
        {"nature": "concerne", "de_type": "regle", "vers_type": "donnee", "sql": "SELECT RG AS de, DON AS vers FROM T_RG_DON"},
    ],
    "correspondances": [
        {"nom": "Reprise des statuts", "domaine": "ddv_statut",
         "sql": "SELECT ANCIEN AS de, NOUVEAU AS vers, COND AS condition FROM T_REPRISE"}
    ],
}

CONFIG = {
    "titre": "Médiathèque - spécifications",
    "accueil": "Pose une question sur les données, les tables, les domaines de valeurs, les règles ou les évolutions.",
    "types": {
        "donnee": {"nom": "donnée", "pluriel": "données", "mots": ["donnee", "champ", "zone", "rubrique", "attribut", "colonne"]},
        "table": {"nom": "table", "pluriel": "tables", "mots": ["table", "entite"], "conteneur": True},
        "domaine": {"nom": "domaine de valeurs", "pluriel": "domaines", "mots": ["domaine", "ddv", "liste de valeurs", "nomenclature"]},
        "regle": {"nom": "règle de gestion", "pluriel": "règles de gestion", "mots": ["regle", "rg", "regle de gestion"]},
    },
    "synonymes": {"tel": "telephone", "dt": "date", "nb": "nombre", "adh": "adherent", "emp": "emprunt", "ouv": "ouvrage"},
    "exemples": ["Longueur de ADH_NOM ?", "Dans quelles tables est ADH_ID ?", "Valeurs de ddv_statut",
                 "Évolutions liées à RELANCE", "Chemin entre ADHERENT et OUVRAGE"],
}

CAS = [
    {"id": 1, "question": "Quelle est la longueur de ADH_NOM ?", "intention": "format", "objet": "ADH_NOM", "contient": ["40", "CHAR"]},
    {"id": 2, "question": "cb de car pour adh nom", "intention": "format", "objet": "ADH_NOM", "contient": ["40"]},
    {"id": 3, "question": "c'est quoi le type du titre de l'ouvrage", "intention": "format", "objet": "OUV_TITRE", "contient": ["120", "CHAR"]},
    {"id": 4, "question": "je voudrais savoir à partir de quelle version a été créé le champ du taux de pénalité à la date de retour ?",
     "intention": "creation", "objet": "EMP_TAUX_PENALITE", "contient": ["V3"]},
    {"id": 5, "question": "depuis quand existe ADH_ID", "intention": "creation", "objet": "ADH_ID", "contient": ["au moins", "V1"]},
    {"id": 6, "question": "version de création de OUV_GENRE", "intention": "creation", "objet": "OUV_GENRE", "contient": ["V2"]},
    {"id": 7, "question": "Dans quelles tables est ADH_ID et depuis quand ?", "intention": "presence", "objet": "ADH_ID",
     "contient": ["ADHERENT", "EMPRUNT", "RESERVATION", "V3"]},
    {"id": 8, "question": "ou trouve t on l'identifiant ouvrage", "intention": "presence", "objet": "OUV_ID", "contient": ["OUVRAGE", "EMPRUNT"]},
    {"id": 9, "question": "Quelles sont les valeurs de ddv_statut ?", "intention": "valeurs", "objet": "ddv_statut", "contient": ["01", "Actif", "Radié"]},
    {"id": 10, "question": "valeurs possibles pour le statut de l'adhérent", "intention": "valeurs", "objet": "ADH_STATUT", "contient": ["02", "Suspendu"]},
    {"id": 11, "question": "ça veut dire quoi 02 dans ADH_STATUT", "intention": "valeurs", "objet": "ADH_STATUT", "contient": ["Suspendu"]},
    {"id": 12, "question": "valeurs ddv genre", "intention": "valeurs", "objet": "ddv_genre", "contient": ["BD", "Roman"]},
    {"id": 13, "question": "Donne-moi toutes les évolutions liées à RELANCE", "intention": "evolutions", "theme": "relance",
     "contient": ["EMP_TAUX_PENALITE", "EMP_NB_RELANCES", "EMP_DT_RETOUR", "RG_002"]},
    {"id": 14, "question": "évolutions liées à CAT", "intention": "evolutions", "theme": "cat", "contient": ["OUV_GENRE"], "absent": ["OUV_CATEGORIE_REVUE"]},
    {"id": 15, "question": "historique de ADH_NOM", "intention": "evolutions", "objet": "ADH_NOM", "contient": ["V3", "30", "40", "demande accueil"]},
    {"id": 16, "question": "qu'est-ce qui a changé en V4", "intention": "evolutions", "contient": ["EMP_DT_RETOUR", "RG_002", "passage à facultatif"]},
    {"id": 17, "question": "quelles evolutions depuis la V3 sur la table EMPRUNT", "intention": "evolutions", "objet": "EMPRUNT", "contient": ["EMP_NB_RELANCES"]},
    {"id": 18, "question": "Quels liens a la table EMPRUNT ?", "intention": "liens", "objet": "EMPRUNT", "contient": ["ADHERENT", "OUVRAGE", "ADH_ID"]},
    {"id": 19, "question": "Comment aller de ADHERENT à OUVRAGE ?", "intention": "chemin", "contient": ["EMPRUNT", "ADH_ID", "OUV_ID"]},
    {"id": 20, "question": "contenu de la table OUVRAGE", "intention": "contenu", "objet": "OUVRAGE", "contient": ["OUV_ID", "OUV_TITRE", "OUV_GENRE"]},
    {"id": 21, "question": "combien de données dans ADHERENT", "intention": "contenu", "objet": "ADHERENT", "contient": ["5", "HS"]},
    {"id": 22, "question": "description de EMP_NB_RELANCES", "intention": "description", "objet": "EMP_NB_RELANCES", "contient": ["Compteur des rappels"]},
    {"id": 23, "question": "Longueur de ADH_TEL ?", "intention": "format", "objet": "ADH_TEL", "contient": ["10", "HS", "V3"]},
    {"id": 24, "question": "ADH_TEL existe encore ?", "objet": "ADH_TEL", "contient": ["HS", "V3"]},
    {"id": 25, "question": "quelles données sont supprimées", "intention": "ensemble", "contient": ["ADH_TEL"]},
    {"id": 26, "question": "Quelles règles s'appliquent à EMP_TAUX_PENALITE ?", "intention": "regles", "objet": "EMP_TAUX_PENALITE", "contient": ["RG_002", "facultatif"]},
    {"id": 27, "question": "c'est quoi la RG_001", "objet": "RG_001", "contient": ["aucun nouvel emprunt"]},
    {"id": 28, "question": "qui utilise ddv_statut", "intention": "utilisateurs", "objet": "ddv_statut", "contient": ["ADH_STATUT"]},
    {"id": 29, "question": "longueur de ADH_PRENOM", "etat": "INTROUVABLE"},
    {"id": 30, "question": "longueur du champ identifiant", "etat": "AMBIGU", "contient": ["ADH_ID", "OUV_ID", "EMP_ID"]},
    {"id": 31, "question": "quel temps fait-il demain", "etat": "NON_COMPRIS"},
    {"id": 32, "question": "longeur de EMP_NB_RELANCE", "intention": "format", "objet": "EMP_NB_RELANCES", "contient": ["2"]},
    {"id": 33, "question": "OUV_GENRE", "intention": "fiche", "objet": "OUV_GENRE", "contient": ["Genre de l'ouvrage", "ddv_genre", "V2"]},
    {"id": 34, "question": "date d'inscription", "objet": "ADH_DT_INSCR", "contient": ["DATE"]},
    {"id": 35, "question": "liste des tables", "intention": "inventaire", "contient": ["4 tables", "RESERVATION"]},
    {"id": 36, "question": "combien de données", "intention": "inventaire", "contient": ["13 données", "dont 1 HS"]},
    {"id": 37, "question": "valeurs de ddv_genre", "intention": "valeurs", "objet": "ddv_genre", "contient": ["3 valeurs", "ROM", "DOC"]},
    {"id": 38, "question": "longueur de ADH_NOM en V2", "intention": "format", "objet": "ADH_NOM", "contient": ["30", "État en V2"]},
    {"id": 39, "question": "longueur de EMP_NB_RELANCES en version 1", "intention": "format", "objet": "EMP_NB_RELANCES", "contient": ["n'existait pas encore", "V3"]},
    {"id": 41, "question": "données de la table EMPRUNT modifiées depuis V3", "intention": "ensemble", "contient": ["EMP_DT_RETOUR", "libelle"], "absent": ["EMP_ID", "ADH_NOM"]},
    {"id": 42, "question": "combien de données obligatoires dans ADHERENT", "intention": "ensemble", "contient": ["3 données", "ADH_STATUT"], "absent": ["ADH_DT_INSCR"]},
    {"id": 43, "question": "quelles données ont été ajoutées en V3 ?", "intention": "ensemble", "contient": ["EMP_TAUX_PENALITE", "EMP_NB_RELANCES"], "absent": ["ADH_ID", "OUV_GENRE"]},
    {"id": 44, "question": "données numériques de moins de 10 caractères", "intention": "ensemble", "contient": ["ADH_ID", "EMP_NB_RELANCES"], "absent": ["OUV_ID", "ADH_NOM"]},
    {"id": 45, "question": "données de ADHERENT qui ne sont pas dans EMPRUNT", "intention": "ensemble", "contient": ["ADH_NOM", "ADH_STATUT"], "absent": ["ADH_ID |"]},
    {"id": 46, "question": "données présentes dans ADHERENT et EMPRUNT", "intention": "ensemble", "contient": ["1 donnée", "ADH_ID"]},
    {"id": 47, "question": "quelles règles ont changé en V4", "intention": "ensemble", "contient": ["RG_002", "passage à facultatif"], "absent": ["RG_001"]},
    {"id": 48, "question": "données qui utilisent ddv_statut", "intention": "utilisateurs", "contient": ["ADH_STATUT"], "absent": ["OUV_GENRE"]},
    {"id": 49, "question": "données qui parlent de relance", "intention": "ensemble", "contient": ["EMP_NB_RELANCES"], "absent": ["ADH_NOM"]},
    {"id": 50, "question": "données sans domaine dans OUVRAGE", "intention": "ensemble", "contient": ["OUV_TITRE", "OUV_ID"], "absent": ["OUV_GENRE"]},
    {"id": 51, "question": "pourquoi ADH_TEL a été supprimé ?", "intention": "pourquoi", "objet": "ADH_TEL", "contient": ["V3", "conformité données personnelles"]},
    {"id": 52, "question": "pourquoi la longueur de ADH_NOM a changé", "intention": "pourquoi", "objet": "ADH_NOM", "contient": ["30", "40", "demande accueil"]},
    {"id": 53, "question": "quel impact si je modifie ADH_ID ?", "intention": "impact", "objet": "ADH_ID", "contient": ["3 emplacements", "2 jointures", "RESERVATION"]},
    {"id": 54, "question": "impact d'un changement sur ADH_STATUT", "intention": "impact", "objet": "ADH_STATUT", "contient": ["RG_001", "ddv_statut", "Reprise des statuts"]},
    {"id": 55, "question": "compare V2 et V4", "intention": "comparer", "contient": ["De V2 à V4", "RG_002", "EMP_DT_RETOUR"], "absent": ["OUV_GENRE"]},
    {"id": 56, "question": "différence entre ADHERENT et EMPRUNT", "intention": "comparer", "contient": ["1 en commun", "ADH_ID"]},
    {"id": 57, "question": "compare ADH_NOM et OUV_TITRE", "intention": "comparer", "contient": ["Longueur", "40", "120", "différent"]},
    {"id": 58, "question": "B devient quoi ?", "intention": "transco", "contient": ["B → 02", "Suspendu", "si un retard est en cours"]},
    {"id": 59, "question": "qu'est-ce qui donne 03 dans la reprise", "intention": "transco", "contient": ["X → 03", "Radié"]},
    {"id": 60, "question": "Z devient quoi", "intention": "transco", "contient": ["Z → 09", "n'existe pas dans le domaine"]},
    {"id": 61, "question": "table de correspondance des statuts", "intention": "transco", "contient": ["4 lignes", "absent du domaine"]},
    {"id": 62, "question": "contenu de ADHERENT en V1", "intention": "contenu", "objet": "ADHERENT", "contient": ["4 éléments en V1"], "absent": ["ADH_TEL"]},
    {"id": 63, "question": "longueur de ADH_NOM", "intention": "format", "objet": "ADH_NOM", "contient": ["40", "Sources en désaccord", "35", "fiche métier"]},
    {"id": 64, "question": "bonjour", "intention": "aide", "contient": ["Je connais cette spécification"]},
    {"id": 65, "question": "merci", "intention": "aide", "contient": ["Avec plaisir"]},
    {"id": 66, "question": "EMP_DT_RETOUR", "intention": "fiche", "objet": "EMP_DT_RETOUR", "contient": ["À savoir", "V4", "clarification projet RELANCE"]},
    {"id": 40, "question": "champs de plus de 30 caractères", "intention": "ensemble", "contient": ["OUV_TITRE", "ADH_NOM"], "absent": ["ADH_TEL"]},
]


def creer_docs(dossier):
    """Les memes informations, etat courant seulement, dans un Excel et un Word."""
    actuelles = []
    for code, lib, typ, lng, ddv, descr, ev in DONNEES:
        e = photos(dict(libelle=lib, longueur=lng), ev)[-1]
        if e[1] in ("S", "HS"):
            continue
        cree = next((v for v in VERSIONS if ev.get(v, ("",))[0] == "A"), "")
        tables = ", ".join(t for t, d, _, _, pev in COMPO if d == code)
        actuelles.append([code, e[3]["libelle"], typ, e[3]["longueur"], ddv or "", cree, tables, descr])
    ecrire_xlsx(os.path.join(dossier, "dictionnaire.xlsx"), [
        {"nom": "Données", "lignes": [["Dictionnaire des données - Médiathèque"], [],
                                     ["Code", "Libellé", "Type", "Longueur", "Domaine", "Créée en", "Tables", "Description"]] + actuelles},
        {"nom": "Domaines", "lignes": [["Domaine", "Valeur", "Libellé"]] + [list(d) for d in DDV]},
        {"nom": "Composition", "lignes": [["Table", "Donnée", "Rang", "Obligatoire"]] + [
            [t, d, r, o] for t, d, r, o, pev in COMPO if d != "ADH_TEL"]},
    ])
    with open(os.path.join(dossier, "tables.csv"), "w", encoding="utf-8", newline="") as f:
        f.write("Code;Libellé;Description\n" + "\n".join(";".join(t) for t in TABLES) + "\n")
    ecrire_docx(os.path.join(dossier, "procedure_prets.docx"), [
        {"type": "titre", "niveau": 1, "texte": "Procédure de gestion des prêts"},
        {"type": "texte", "texte": "Ce document décrit le fonctionnement des prêts à la médiathèque."},
        {"type": "titre", "niveau": 2, "texte": "Durée et prolongation"},
        {"type": "texte", "texte": "La durée d'un prêt est de 21 jours. Un prêt peut être prolongé une seule fois, pour 14 jours, tant que l'ouvrage n'est pas réservé par un autre adhérent."},
        {"type": "titre", "niveau": 2, "texte": "Retards"},
        {"type": "texte", "texte": "Un premier rappel est envoyé 3 jours après la date de retour prévue. Au-delà de deux relances sans réponse, le compte de l'adhérent est suspendu."},
        {"type": "texte", "texte": "Le délai de clôture d'un dossier de retard est de 30 jours après la restitution de l'ouvrage."},
        {"type": "titre", "niveau": 2, "texte": "Reprise de l'ancien système"},
        {"type": "texte", "texte": "Les statuts de l'ancien logiciel sont repris selon la table ci-dessous. Les comptes sans statut sont repris comme actifs."},
        {"type": "tableau", "lignes": [["Ancien statut", "Nouveau code", "Condition"], ["A", "01", ""],
                                       ["B", "02", "si un retard est en cours"], ["X", "03", ""], ["Z", "09", ""]]},
    ])


CORRESPONDANCE_DOCS = {
    "objets": [
        {"type": "donnee", "mode": "etat",
         "sql": "SELECT code, libelle, type AS format, longueur, NULLIF(domaine, '') AS domaine, description, "
                "NULLIF(creee_en, '') AS depuis FROM dictionnaire__donnees"},
        {"type": "table", "mode": "etat", "sql": "SELECT code, libelle, description FROM tables"},
    ],
    "presences": [{"conteneur_type": "table", "objet_type": "donnee", "mode": "etat",
                   "sql": "SELECT \"table\" AS conteneur, donnee AS objet, rang AS ordre, obligatoire FROM dictionnaire__composition"}],
    "valeurs": [{"mode": "etat", "sql": "SELECT domaine, valeur AS code, libelle FROM dictionnaire__domaines"}],
    "correspondances": [
        {"nom": "Reprise des statuts", "domaine": "ddv_statut",
         "sql": "SELECT ancien_statut AS de, nouveau_code AS vers, condition FROM procedure_prets__tableau_1"}
    ],
}

FAITS_DOCS = [
    {"passage": 2, "type": "regle", "texte": "La durée d'un prêt est de 21 jours.", "citation": "La durée d'un prêt est de 21 jours",
     "concerne": ["prêt"], "questions": [{"question": "Combien de temps dure un prêt ?", "reponse": "21 jours"},
                                         {"question": "Quelle est la durée d'un emprunt ?", "reponse": "21 jours"}]},
    {"passage": 2, "type": "regle", "texte": "Un prêt peut être prolongé une seule fois, pour 14 jours.",
     "citation": "Un prêt peut être prolongé une seule fois, pour 14 jours",
     "questions": [{"question": "Peut-on prolonger un prêt ?", "reponse": "Oui, une seule fois, pour 14 jours, si l'ouvrage n'est pas réservé."}]},
    {"passage": 3, "type": "regle", "texte": "Le délai de clôture d'un dossier de retard est de 30 jours après la restitution.",
     "citation": "Le délai de clôture d'un dossier de retard est de 30 jours",
     "questions": [{"question": "Quel est le délai de clôture d'un dossier de retard ?", "reponse": "30 jours après la restitution de l'ouvrage"}]},
    {"passage": 3, "type": "regle", "texte": "Ceci est une citation inventée pour vérifier le contrôle.",
     "citation": "Le prêt est gratuit pour tous", "questions": []},
]


CAS_DOCS = [
    {"id": 8, "question": "B devient quoi ?", "intention": "transco", "contient": ["B → 02", "Suspendu", "si un retard est en cours"]},
    {"id": 9, "question": "données obligatoires de ADHERENT", "intention": "ensemble", "contient": ["ADH_ID", "ADH_NOM"], "absent": ["ADH_DT_INSCR"]},
    {
        "id": 1,
        "question": "Combien de temps dure un prêt ?",
        "intention": "faq",
        "contient": [
            "21 jours"
        ]
    },
    {
        "id": 2,
        "question": "quel est le délai de clôture d'un dossier de retard",
        "intention": "faq",
        "contient": [
            "30 jours"
        ]
    },
    {
        "id": 3,
        "question": "peut on prolonger un pret",
        "intention": "faq",
        "contient": [
            "14 jours"
        ]
    },
    {
        "id": 4,
        "question": "que se passe-t-il après deux relances sans réponse",
        "etat": "EXTRAITS",
        "contient": [
            "suspendu"
        ]
    },
    {
        "id": 5,
        "question": "longueur de ADH_NOM",
        "intention": "format",
        "objet": "ADH_NOM",
        "contient": [
            "40"
        ]
    },
    {
        "id": 6,
        "question": "valeurs du statut de l'adhérent",
        "intention": "valeurs",
        "objet": "ADH_STATUT",
        "contient": [
            "Suspendu"
        ]
    },
    {
        "id": 7,
        "question": "reprise des statuts de l'ancien logiciel",
        "intention": "transco",
        "contient": [
            "Reprise des statuts",
            "4 lignes"
        ]
    }
]


def principal():
    d1 = os.path.join(ICI, "mediatheque_base")
    d2 = os.path.join(ICI, "mediatheque_docs")
    for d in (d1, d2):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(os.path.join(d, "sources"))
        os.makedirs(os.path.join(d, "tests"))
    creer_base(os.path.join(d1, "sources", "base_existante.sqlite"))
    ecrire_json(os.path.join(d1, "projet.json"), {
        "id": "mediatheque_base", "nom": "Médiathèque (base existante)",
        "description": "Exemple inventé : une base avec une photo par version.",
        "base_source": "sources/base_existante.sqlite", "sources": []})
    ecrire_json(os.path.join(d1, "correspondance.json"), CORRESPONDANCE_BASE)
    ecrire_json(os.path.join(d1, "config.json"), CONFIG)
    ecrire_json(os.path.join(d1, "tests", "cas.json"), CAS)
    creer_docs(os.path.join(d2, "sources"))
    ecrire_json(os.path.join(d2, "projet.json"), {
        "id": "mediatheque_docs", "nom": "Médiathèque (Excel et Word)",
        "description": "Exemple inventé : un dictionnaire Excel, un CSV et une procédure Word.",
        "base_source": None,
        "sources": [{"fichier": "dictionnaire.xlsx", "description": "Dictionnaire des données, un onglet par sujet. L'en-tête de l'onglet Données est en ligne 3.", "niveau": "reference", "ligne_entete": None},
                    {"fichier": "tables.csv", "description": "Liste des tables.", "niveau": "reference", "ligne_entete": None},
                    {"fichier": "procedure_prets.docx", "description": "Procédure métier, avec une table de reprise des statuts.", "niveau": "complement", "ligne_entete": None}]})
    ecrire_json(os.path.join(d2, "correspondance.json"), CORRESPONDANCE_DOCS)
    cfg = dict(CONFIG)
    cfg["titre"] = "Médiathèque - documents"
    ecrire_json(os.path.join(d2, "config.json"), cfg)
    ecrire_json(os.path.join(d2, "faits.json"), FAITS_DOCS)
    ecrire_json(os.path.join(d2, "tests", "cas.json"), CAS_DOCS)
    print("Exemples crees dans", ICI)


if __name__ == "__main__":
    principal()
