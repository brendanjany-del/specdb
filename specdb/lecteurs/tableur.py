"""Lecture de fichiers CSV et Excel (.xlsx) sans dependance externe.

Renvoie une liste de feuilles : [{"nom": ..., "lignes": [[cellule, ...], ...]}].
Toutes les cellules sont rendues en texte, pour ne pas abimer les codes ("01").
"""
import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "p": "http://schemas.openxmlformats.org/package/2006/relationships"}


def lire_csv(chemin):
    brut = open(chemin, "rb").read()
    texte = None
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texte = brut.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    echantillon = texte[:5000]
    try:
        dialecte = csv.Sniffer().sniff(echantillon, delimiters=";,\t|")
        sep = dialecte.delimiter
    except Exception:
        sep = ";" if echantillon.count(";") >= echantillon.count(",") else ","
    lignes = [[c.strip() for c in l] for l in csv.reader(io.StringIO(texte), delimiter=sep)]
    return [{"nom": "", "lignes": [l for l in lignes if any(l)]}]


def _col(ref):
    lettres = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for c in lettres:
        n = n * 26 + (ord(c) - 64)
    return n - 1


def _texte_si(si):
    return "".join(t.text or "" for t in si.iter("{%s}t" % NS["m"]))


def _nombre(v):
    if v is None:
        return ""
    if re.fullmatch(r"-?\d+\.0+", v):
        return v.split(".")[0]
    if re.fullmatch(r"-?\d+\.\d+", v):
        try:
            return repr(round(float(v), 10)).rstrip("0").rstrip(".")
        except ValueError:
            return v
    return v


def lire_xlsx(chemin):
    z = zipfile.ZipFile(chemin)
    noms = z.namelist()
    partages = []
    if "xl/sharedStrings.xml" in noms:
        racine = ET.fromstring(z.read("xl/sharedStrings.xml"))
        partages = [_texte_si(si) for si in racine.findall("m:si", NS)]
    classeur = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    cible = {r.get("Id"): r.get("Target") for r in rels.findall("p:Relationship", NS)}
    feuilles = []
    for s in classeur.find("m:sheets", NS).findall("m:sheet", NS):
        rid = s.get("{%s}id" % NS["r"])
        chemin_f = cible.get(rid, "")
        chemin_f = chemin_f.lstrip("/") if chemin_f.startswith("/") else "xl/" + chemin_f
        if chemin_f not in noms or "chartsheet" in chemin_f:
            continue
        racine = ET.fromstring(z.read(chemin_f))
        grille = {}
        nb_l = nb_c = 0
        for c in racine.iter("{%s}c" % NS["m"]):
            ref = c.get("r")
            if not ref:
                continue
            li = int(re.search(r"\d+", ref).group(0)) - 1
            co = _col(ref)
            t = c.get("t")
            v = c.find("m:v", NS)
            if t == "s" and v is not None:
                val = partages[int(v.text)] if v.text and int(v.text) < len(partages) else ""
            elif t == "inlineStr":
                is_ = c.find("m:is", NS)
                val = _texte_si(is_) if is_ is not None else ""
            elif t == "b":
                val = "VRAI" if v is not None and v.text == "1" else "FAUX"
            elif t in ("str", "e"):
                val = v.text if v is not None else ""
            else:
                val = _nombre(v.text if v is not None else None)
            val = (val or "").strip()
            if val != "":
                grille[(li, co)] = val
                nb_l = max(nb_l, li + 1)
                nb_c = max(nb_c, co + 1)
        # cellules fusionnees : la valeur du coin haut-gauche est recopiee
        for mc in racine.iter("{%s}mergeCell" % NS["m"]):
            ref = mc.get("ref") or ""
            if ":" not in ref:
                continue
            a, b = ref.split(":")
            l1, c1 = int(re.search(r"\d+", a).group(0)) - 1, _col(a)
            l2, c2 = int(re.search(r"\d+", b).group(0)) - 1, _col(b)
            v = grille.get((l1, c1))
            if v is None or (l2 - l1 + 1) * (c2 - c1 + 1) > 5000:
                continue
            for li in range(l1, l2 + 1):
                for co in range(c1, c2 + 1):
                    grille.setdefault((li, co), v)
            nb_l, nb_c = max(nb_l, l2 + 1), max(nb_c, c2 + 1)
        lignes = []
        for li in range(nb_l):
            l = [grille.get((li, co), "") for co in range(nb_c)]
            if any(l):
                lignes.append(l)
        feuilles.append({"nom": s.get("name") or "", "lignes": lignes})
    return feuilles


def lire(chemin):
    if chemin.lower().endswith((".xlsx", ".xlsm")):
        return lire_xlsx(chemin)
    return lire_csv(chemin)
