"""Lecture de Word (.docx), Markdown et texte brut, sans dependance externe.

Renvoie une liste de blocs dans l'ordre du document :
  {"type": "titre", "niveau": 1, "texte": "..."}
  {"type": "texte", "texte": "..."}
  {"type": "tableau", "lignes": [[...], ...]}
"""
import re
import zipfile
import xml.etree.ElementTree as ET

from ..base import lire_texte

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _w(nom):
    return "{%s}%s" % (W, nom)


def _texte_paragraphe(p):
    morceaux = []
    for e in p.iter():
        # le texte supprime en suivi des modifications (w:delText) est ignore
        if e.tag == _w("t"):
            morceaux.append(e.text or "")
        elif e.tag == _w("tab"):
            morceaux.append(" ")
        elif e.tag in (_w("br"), _w("cr")):
            morceaux.append("\n")
    return "".join(morceaux).strip()


def _styles_titres(z):
    niveaux = {}
    if "word/styles.xml" not in z.namelist():
        return niveaux
    racine = ET.fromstring(z.read("word/styles.xml"))
    for s in racine.findall(_w("style")):
        sid = s.get(_w("styleId")) or ""
        nom = s.find(_w("name"))
        nom = (nom.get(_w("val")) if nom is not None else "") or ""
        m = re.match(r"(?i)^(heading|titre)\s*(\d)$", nom.strip()) or re.match(r"(?i)^(heading|titre)(\d)$", sid)
        if m:
            niveaux[sid] = int(m.group(2))
        else:
            o = s.find("%s/%s" % (_w("pPr"), _w("outlineLvl")))
            if o is not None and (o.get(_w("val")) or "").isdigit() and int(o.get(_w("val"))) < 9:
                niveaux[sid] = int(o.get(_w("val"))) + 1
        if nom.strip().lower() in ("title", "titre") and sid not in niveaux:
            niveaux[sid] = 1
    return niveaux


def _tableau(tbl):
    lignes = []
    for tr in tbl.findall(_w("tr")):
        ligne = []
        for tc in tr.findall(_w("tc")):
            texte = "\n".join(t for t in (_texte_paragraphe(p) for p in tc.iter(_w("p"))) if t)
            pr = tc.find(_w("tcPr"))
            largeur = 1
            fusion_v = False
            if pr is not None:
                g = pr.find(_w("gridSpan"))
                if g is not None and (g.get(_w("val")) or "").isdigit():
                    largeur = int(g.get(_w("val")))
                vm = pr.find(_w("vMerge"))
                if vm is not None and (vm.get(_w("val")) or "continue") != "restart":
                    fusion_v = True
            if fusion_v and lignes and len(ligne) < len(lignes[-1]):
                texte = lignes[-1][len(ligne)]
            ligne += [texte] * largeur
        if any(c.strip() for c in ligne):
            lignes.append(ligne)
    return lignes


def _parcourir(el):
    """Paragraphes et tableaux dans l'ordre, y compris dans les controles de contenu. Le sommaire est saute."""
    for e in list(el):
        if e.tag in (_w("p"), _w("tbl")):
            yield e
        elif e.tag == _w("sdt"):
            galerie = e.find("%s/%s/%s" % (_w("sdtPr"), _w("docPartObj"), _w("docPartGallery")))
            if galerie is not None and "table of contents" in (galerie.get(_w("val")) or "").lower():
                continue
            contenu = e.find(_w("sdtContent"))
            if contenu is not None:
                for x in _parcourir(contenu):
                    yield x
        elif e.tag in (_w("ins"), _w("customXml"), _w("smartTag")):
            for x in _parcourir(e):
                yield x


TITRE_NUMEROTE = re.compile(r"^(\d+(?:\.\d+)*)[.)]?\s+[A-Z\u00C0-\u00DC]")


def _titres_numerotes(blocs):
    """Document sans styles de titre : les lignes courtes du type "1.2 Contexte" deviennent des titres."""
    if any(b["type"] == "titre" for b in blocs):
        return blocs
    for b in blocs:
        t = b.get("texte") or ""
        m = TITRE_NUMEROTE.match(t) if b["type"] == "texte" else None
        if m and len(t) <= 90 and "\n" not in t and t[-1] not in ".;:,":
            b["type"] = "titre"
            b["niveau"] = min(6, m.group(1).count(".") + 1)
    return blocs


def lire_docx(chemin):
    z = zipfile.ZipFile(chemin)
    niveaux = _styles_titres(z)
    corps = ET.fromstring(z.read("word/document.xml")).find(_w("body"))
    blocs = []
    for e in _parcourir(corps):
        if e.tag == _w("p"):
            texte = _texte_paragraphe(e)
            if not texte:
                continue
            style = e.find("%s/%s" % (_w("pPr"), _w("pStyle")))
            sid = style.get(_w("val")) if style is not None else None
            if sid and re.match(r"(?i)^(toc|tm)\d$", sid):
                continue   # ligne de sommaire
            niveau = niveaux.get(sid)
            if niveau is None:
                o = e.find("%s/%s" % (_w("pPr"), _w("outlineLvl")))
                if o is not None and (o.get(_w("val")) or "").isdigit() and int(o.get(_w("val"))) < 9:
                    niveau = int(o.get(_w("val"))) + 1
            if niveau:
                blocs.append({"type": "titre", "niveau": niveau, "texte": texte})
            else:
                blocs.append({"type": "texte", "texte": texte})
        elif e.tag == _w("tbl"):
            lignes = _tableau(e)
            if lignes:
                blocs.append({"type": "tableau", "lignes": lignes})
    return blocs


def lire_markdown(chemin):
    blocs = []
    tampon = []
    table = []

    def vider():
        if tampon:
            blocs.append({"type": "texte", "texte": "\n".join(tampon).strip()})
            tampon[:] = []
        if table:
            lignes = [l for l in table if not all(re.fullmatch(r":?-{2,}:?", c.strip() or "-") for c in l)]
            if lignes:
                blocs.append({"type": "tableau", "lignes": lignes})
            table[:] = []

    for ligne in lire_texte(chemin).splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", ligne)
        if m:
            vider()
            blocs.append({"type": "titre", "niveau": len(m.group(1)), "texte": m.group(2).strip()})
        elif ligne.strip().startswith("|") and ligne.strip().endswith("|") and ligne.count("|") >= 2:
            if tampon:
                blocs.append({"type": "texte", "texte": "\n".join(tampon).strip()})
                tampon[:] = []
            table.append([c.strip() for c in ligne.strip().strip("|").split("|")])
        elif not ligne.strip():
            vider()
        else:
            if table:
                vider()
            tampon.append(ligne.rstrip())
    vider()
    return [b for b in blocs if b.get("texte") or b.get("lignes")]


def lire(chemin):
    if chemin.lower().endswith(".docx"):
        return _titres_numerotes(lire_docx(chemin))
    return _titres_numerotes(lire_markdown(chemin))
