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


DATES_INTEGREES = set(range(14, 23)) | set(range(27, 37)) | {45, 46, 47} | set(range(50, 59))
HEURES_SEULES = {18, 19, 20, 21, 45, 46, 47}


def _formats_dates(z, noms):
    """Pour chaque style de cellule : None, 'date' ou 'heure', d'apres xl/styles.xml."""
    if "xl/styles.xml" not in noms:
        return []
    racine = ET.fromstring(z.read("xl/styles.xml"))
    perso = {}
    nf = racine.find("m:numFmts", NS)
    for f in (nf.findall("m:numFmt", NS) if nf is not None else []):
        code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", f.get("formatCode") or "").lower()
        if re.search(r"[dy]", code) or re.search(r"m", code):
            perso[int(f.get("numFmtId"))] = "heure" if not re.search(r"[dy]", code) and re.search(r"[hs]", code) else "date"
    res = []
    xfs = racine.find("m:cellXfs", NS)
    for xf in (xfs.findall("m:xf", NS) if xfs is not None else []):
        n = int(xf.get("numFmtId") or 0)
        res.append(perso.get(n) or ("heure" if n in HEURES_SEULES else "date" if n in DATES_INTEGREES else None))
    return res


def _date(v, genre, base1904):
    """Numero de serie Excel -> texte lisible (AAAA-MM-JJ, avec l'heure s'il y en a une)."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return v
    if genre == "heure" and x < 1:
        s = int(round(x * 86400))
        return "%02d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)
    if x < 1 or x > 2958465:
        return _nombre(v)
    import datetime
    d = (datetime.datetime(1904, 1, 1) if base1904 else datetime.datetime(1899, 12, 30)) + datetime.timedelta(days=x)
    d = d.replace(microsecond=0) + datetime.timedelta(seconds=1 if d.microsecond >= 500000 else 0)
    return d.strftime("%Y-%m-%d") if (d.hour, d.minute, d.second) == (0, 0, 0) else d.strftime("%Y-%m-%d %H:%M")


def lire_xlsx(chemin):
    z = zipfile.ZipFile(chemin)
    noms = z.namelist()
    styles = _formats_dates(z, noms)
    partages = []
    if "xl/sharedStrings.xml" in noms:
        racine = ET.fromstring(z.read("xl/sharedStrings.xml"))
        partages = [_texte_si(si) for si in racine.findall("m:si", NS)]
    classeur = ET.fromstring(z.read("xl/workbook.xml"))
    pr = classeur.find("m:workbookPr", NS)
    base1904 = pr is not None and pr.get("date1904") in ("1", "true")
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
                brut = v.text if v is not None else None
                si = c.get("s")
                genre = styles[int(si)] if si and si.isdigit() and int(si) < len(styles) else None
                val = _date(brut, genre, base1904) if genre and brut else _nombre(brut)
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
