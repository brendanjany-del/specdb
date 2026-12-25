"""Controles de coherence sur une base au format commun.

Chaque ecart devient une ligne de la table `anomalies` (niveau : erreur,
avertissement ou info). Aucun appel exterieur, aucune IA.
"""

REQUETES = [
    ("avertissement", "domaine_inexistant", """
        SELECT o.type, o.code, 'Reference le domaine ' || o.domaine || ' qui n''a aucune valeur connue.'
        FROM objets o WHERE o.domaine IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM valeurs v WHERE v.domaine = o.domaine)"""),
    ("avertissement", "relation_vers_inconnu", """
        SELECT r.vers_type, r.vers, 'Relation ' || r.nature || ' depuis ' || r.de || ' vers un objet inconnu.'
        FROM relations r WHERE NOT EXISTS (SELECT 1 FROM objets o WHERE o.code = r.vers
              AND (r.vers_type IS NULL OR o.type = r.vers_type))"""),
    ("avertissement", "relation_depuis_inconnu", """
        SELECT r.de_type, r.de, 'Relation ' || r.nature || ' vers ' || r.vers || ' depuis un objet inconnu.'
        FROM relations r WHERE NOT EXISTS (SELECT 1 FROM objets o WHERE o.code = r.de
              AND (r.de_type IS NULL OR o.type = r.de_type))"""),
    ("avertissement", "actif_lie_a_hs", """
        SELECT a.type, a.code, 'Objet actif lie (' || r.nature || ') a ' || b.code || ', qui est supprime'
               || COALESCE(' depuis ' || b.supprime_en, '') || '.'
        FROM relations r
        JOIN objets a ON a.code = r.de AND (r.de_type IS NULL OR a.type = r.de_type)
        JOIN objets b ON b.code = r.vers AND (r.vers_type IS NULL OR b.type = r.vers_type)
        WHERE a.statut = 'ACTIF' AND b.statut = 'HS'"""),
    ("avertissement", "presence_active_objet_hs", """
        SELECT p.objet_type, p.objet, 'Encore present dans ' || p.conteneur || ' alors que l''objet est supprime.'
        FROM presences p JOIN objets o ON o.type = p.objet_type AND o.code = p.objet
        WHERE p.statut = 'ACTIF' AND o.statut = 'HS'"""),
    ("avertissement", "presence_dans_conteneur_hs", """
        SELECT p.objet_type, p.objet, 'Present dans ' || p.conteneur || ', qui est supprime.'
        FROM presences p JOIN objets c ON c.type = p.conteneur_type AND c.code = p.conteneur
        WHERE p.statut = 'ACTIF' AND c.statut = 'HS'"""),
    ("avertissement", "transco_hors_domaine", """
        SELECT 'correspondance', c.nom, 'La valeur d''arrivee ' || c.vers || ' (pour ' || c.de || ') n''existe pas dans le domaine ' || c.domaine || '.'
        FROM correspondances c WHERE c.domaine IS NOT NULL AND c.vers IS NOT NULL
          AND EXISTS (SELECT 1 FROM valeurs v WHERE v.domaine = c.domaine)
          AND NOT EXISTS (SELECT 1 FROM valeurs v WHERE v.domaine = c.domaine AND v.code = c.vers)"""),
    ("avertissement", "transco_vers_valeur_hs", """
        SELECT 'correspondance', c.nom, 'La valeur d''arrivee ' || c.vers || ' (pour ' || c.de || ') est supprimee dans le domaine ' || c.domaine || '.'
        FROM correspondances c JOIN valeurs v ON v.domaine = c.domaine AND v.code = c.vers WHERE v.statut = 'HS'"""),
    ("avertissement", "transco_en_double", """
        SELECT 'correspondance', c.nom, 'La valeur de depart ' || c.de || ' a plusieurs arrivees sans condition : ' || GROUP_CONCAT(COALESCE(c.vers, 'vide'), ', ') || '.'
        FROM correspondances c WHERE c.condition IS NULL GROUP BY c.nom, c.de HAVING COUNT(DISTINCT COALESCE(c.vers, '')) > 1"""),
    ("info", "domaine_inutilise", """
        SELECT 'domaine', v.domaine, 'Domaine de ' || COUNT(*) || ' valeurs utilise par aucun objet.'
        FROM valeurs v WHERE NOT EXISTS (SELECT 1 FROM objets o WHERE o.domaine = v.domaine)
        GROUP BY v.domaine"""),
    ("info", "libelle_en_double", """
        SELECT type, MIN(code), 'Libelle "' || libelle || '" porte par ' || COUNT(*) || ' objets : '
               || GROUP_CONCAT(code, ', ') || '.'
        FROM objets WHERE libelle IS NOT NULL AND statut = 'ACTIF'
        GROUP BY type, LOWER(libelle) HAVING COUNT(*) > 1"""),
    ("info", "sans_libelle", """
        SELECT type, NULL, COUNT(*) || ' objets de type ' || type || ' sans libelle.'
        FROM objets WHERE libelle IS NULL GROUP BY type"""),
    ("info", "objet_isole", """
        SELECT o.type, o.code, 'Present dans aucun conteneur.'
        FROM objets o WHERE o.statut = 'ACTIF'
          AND o.type IN (SELECT DISTINCT objet_type FROM presences)
          AND NOT EXISTS (SELECT 1 FROM presences p WHERE p.objet_type = o.type AND p.objet = o.code)"""),
]


def controler(con):
    """Ajoute les anomalies trouvees et renvoie leur nombre."""
    n = 0
    for niveau, categorie, sql in REQUETES:
        for r in con.execute(sql).fetchall():
            con.execute("INSERT INTO anomalies VALUES(?,?,?,?,?)", (niveau, categorie, r[0], r[1], r[2]))
            n += 1
    return n
