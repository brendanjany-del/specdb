"""Ecriture minimale de fichiers .xlsx et .docx, sans dependance externe.

Sert aux exports des outils et a la fabrication des exemples.
"""
import zipfile
from xml.sax.saxutils import escape


class _Zip(zipfile.ZipFile):
    """Archive a dates fixes : le meme contenu donne toujours le meme fichier, a l'octet pres."""

    def writestr(self, nom, contenu):
        info = zipfile.ZipInfo(nom, date_time=(2020, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        zipfile.ZipFile.writestr(self, info, contenu)


def _lettre(i):
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def ecrire_xlsx(chemin, feuilles):
    """feuilles : [{"nom": "Donnees", "lignes": [[...], ...]}]. Tout est ecrit en texte."""
    z = _Zip(chemin, "w", zipfile.ZIP_DEFLATED)
    types = ['<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>']
    rels, sheets = [], []
    for i, f in enumerate(feuilles, 1):
        types.append('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i)
        rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (i, i))
        sheets.append('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(f["nom"][:31], {'"': "&quot;"}), i, i))
        lignes = []
        for li, l in enumerate(f["lignes"], 1):
            cells = []
            for ci, v in enumerate(l):
                if v is None or v == "":
                    continue
                cells.append('<c r="%s%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                             % (_lettre(ci), li, escape(str(v))))
            lignes.append('<row r="%d">%s</row>' % (li, "".join(cells)))
        z.writestr("xl/worksheets/sheet%d.xml" % i,
                   '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<sheetData>%s</sheetData></worksheet>' % "".join(lignes))
    z.writestr("[Content_Types].xml", "".join(types) + "</Types>")
    z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' % "".join(rels))
    z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>%s</sheets></workbook>' % "".join(sheets))
    z.close()


def ecrire_docx(chemin, blocs):
    """blocs : meme forme que les lecteurs (titre / texte / tableau)."""
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    corps = []
    for b in blocs:
        if b["type"] == "titre":
            corps.append('<w:p><w:pPr><w:pStyle w:val="Titre%d"/></w:pPr><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>'
                         % (b["niveau"], escape(b["texte"])))
        elif b["type"] == "texte":
            corps.append('<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % escape(b["texte"]))
        else:
            lignes = "".join("<w:tr>%s</w:tr>" % "".join(
                '<w:tc><w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p></w:tc>' % escape(str(c)) for c in l)
                for l in b["lignes"])
            corps.append("<w:tbl>%s</w:tbl>" % lignes)
    styles = "".join('<w:style w:type="paragraph" w:styleId="Titre%d"><w:name w:val="heading %d"/></w:style>' % (i, i)
                     for i in range(1, 7))
    z = _Zip(chemin, "w", zipfile.ZIP_DEFLATED)
    z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
               '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
               '<Default Extension="xml" ContentType="application/xml"/>'
               '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
               '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
    z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    z.writestr("word/_rels/document.xml.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
    z.writestr("word/styles.xml", '<?xml version="1.0" encoding="UTF-8"?><w:styles %s>%s</w:styles>' % (w, styles))
    z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document %s><w:body>%s</w:body></w:document>' % (w, "".join(corps)))
    z.close()
