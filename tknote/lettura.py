"""Legge il contenuto dei documenti (Excel, Word, testi) per mostrarlo dentro tk-note.
Gemella di lib/dati/lettura.dart dell'app per telefono: stessi formati, stesse regole."""
import io
import re
import zipfile
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET
from tknote.lingua import T

RIGHE_MASSIME, COLONNE_MASSIME = 5000, 80


class Foglio:
    def __init__(self, nome, righe):
        self.nome, self.righe = nome, righe


def leggi_documento(est, b):
    """Elenco di Foglio (fogli di calcolo) o testo, secondo l'estensione. Lancia se il formato non si legge."""
    if est in ("xlsx", "xlsm"):
        return _xlsx(b)
    if est == "ods":
        return _ods(b)
    if est == "csv":
        return [Foglio("", leggi_csv(_testo(b)))]
    if est == "docx":
        return _docx(b)
    if est == "odt":
        return _odt(b)
    if est == "rtf":
        return leggi_rtf(b.decode("latin-1"))
    return _testo(b)


def _testo(b):
    if b[:2] == b"\xff\xfe":
        return b[2:].decode("utf-16-le", errors="replace")
    try:
        t = b.decode("utf-8")
        return t[1:] if t.startswith("﻿") else t
    except UnicodeDecodeError:
        return b.decode("latin-1")


def _locale(tag):
    return tag.rsplit("}", 1)[-1]


def _xml(z, nome):
    try:
        return ET.fromstring(z.read(nome))
    except KeyError:
        return None


def _tutti(n, nome):
    return [e for e in n.iter() if _locale(e.tag) == nome]


def _figli(n, nome):
    return [e for e in n if _locale(e.tag) == nome]


def _attr(e, nome):
    for k, v in e.attrib.items():
        if _locale(k) == nome:
            return v
    return None


def _testo_dentro(e):
    return "".join(e.itertext())


# ───────────────────────── Excel ─────────────────────────

def _xlsx(b):
    z = zipfile.ZipFile(io.BytesIO(b))
    comuni = _xml(z, "xl/sharedStrings.xml")

    def scritte(si):
        fuori = {id(t) for rph in _tutti(si, "rPh") for t in _tutti(rph, "t")}
        return "".join((t.text or "") for t in _tutti(si, "t") if id(t) not in fuori)

    testi = [scritte(s) for s in _figli(comuni, "si")] if comuni is not None else []
    stili = _xml(z, "xl/styles.xml")
    formati, stili_celle = {}, []
    if stili is not None:
        for f in _tutti(stili, "numFmt"):
            try:
                formati[int(_attr(f, "numFmtId") or -1)] = _attr(f, "formatCode") or ""
            except ValueError:
                pass
        for x in _tutti(stili, "cellXfs")[:1]:
            stili_celle = [int(_attr(e, "numFmtId") or 0) for e in _figli(x, "xf")]
    libro = _xml(z, "xl/workbook.xml")
    date1904 = any(_attr(e, "date1904") in ("1", "true") for e in _tutti(libro, "workbookPr"))
    rel = _xml(z, "xl/_rels/workbook.xml.rels")
    legami = {_attr(e, "Id"): _attr(e, "Target") or "" for e in _tutti(rel, "Relationship")} if rel is not None else {}
    fogli = []
    for s in _tutti(libro, "sheet"):
        if _attr(s, "state") not in (None, "visible"):
            continue
        rid = next((v for k, v in s.attrib.items() if _locale(k) == "id" and k.startswith("{")), None)
        dove = legami.get(rid, "")
        dove = dove[1:] if dove.startswith("/") else "xl/" + dove
        x = _xml(z, dove)
        if x is None:
            continue
        righe = []
        for r in _tutti(x, "row"):
            try:
                n = int(_attr(r, "r") or len(righe) + 1) - 1
            except ValueError:
                n = len(righe)
            if n >= RIGHE_MASSIME:
                break
            while len(righe) < n:
                righe.append([])
            riga = []
            for c in _figli(r, "c"):
                k = _colonna(_attr(c, "r"))
                k = len(riga) if k is None else k
                if k >= COLONNE_MASSIME:
                    break
                while len(riga) < k:
                    riga.append("")
                v = next((e.text or "" for e in _figli(c, "v")), "")
                t = _attr(c, "t")
                if t == "s":
                    try:
                        riga.append(testi[int(v)])
                    except (ValueError, IndexError):
                        riga.append("")
                elif t == "inlineStr":
                    riga.append(scritte(c))
                elif t == "b":
                    riga.append(T("VERO") if v == "1" else T("FALSO"))
                elif t in ("str", "e"):
                    riga.append(v)
                else:
                    try:
                        st = stili_celle[int(_attr(c, "s") or 0)]
                    except (ValueError, IndexError):
                        st = 0
                    riga.append(_numero(v, st, formati, date1904))
            righe.append(riga)
        fogli.append(Foglio(_attr(s, "name") or "", righe))
    return fogli


def _colonna(rif):
    if not rif:
        return None
    n = 0
    for ch in rif:
        if not "A" <= ch <= "Z":
            break
        n = n * 26 + ord(ch) - 64
    return n - 1 if n else None


def _numero(v, formato, formati, date1904):
    try:
        n = float(v)
    except ValueError:
        return v
    codice = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", formati.get(formato, "")).split(";")[0].lower()
    nativo = 14 <= formato <= 22 or 45 <= formato <= 47
    e_data = nativo or (codice and codice != "general" and re.search("[ymdhs]", codice))
    if e_data and 0 <= n < 2958466:
        t = (datetime(1904, 1, 1) if date1904 else datetime(1899, 12, 30)) + timedelta(seconds=round(n * 86400))
        giorno, ora = f"{t.day:02d}/{t.month:02d}/{t.year}", f"{t.hour:02d}:{t.minute:02d}"
        solo_ora = 18 <= formato <= 21 or 45 <= formato <= 47 or (not nativo and not re.search("[yd]", codice))
        if solo_ora:
            return ora
        return giorno if n == int(n) else f"{giorno} {ora}"
    if formato in (9, 10) or "%" in codice:
        m = re.search(r"\.(0+)", codice)
        return f"{_italiano(n * 100, 2 if formato == 10 else (len(m.group(1)) if m else 0))}%"
    valuta = re.search("[€$£]", formati.get(formato, ""))
    if formato in (2, 4, 39, 40) or "0.00" in codice or valuta:
        t = _italiano(n, 2 if ("." in codice or formato < 164) else 0)
        return t if not valuta else f"{t} {valuta.group(0)}"
    if n == int(n) and abs(n) < 1e15:
        return str(int(n))
    return re.sub(r"\.?0+$", "", f"{n:.10f}").replace(".", ",")


def _italiano(n, decimali):
    t = f"{abs(n):.{decimali}f}".split(".")
    interi = re.sub(r"(\d)(?=(\d{3})+$)", r"\1.", t[0])
    return ("-" if n < 0 else "") + interi + ("," + t[1] if len(t) > 1 else "")


def _ods(b):
    x = _xml(zipfile.ZipFile(io.BytesIO(b)), "content.xml")
    fogli = []
    for sp in _tutti(x, "spreadsheet"):
        for t in _figli(sp, "table"):
            fogli.append(Foglio(_attr(t, "name") or "", _righe_ods(t)))
    return fogli


def _righe_ods(t):
    righe = []
    for r in _tutti(t, "table-row"):
        riga = []
        for c in r:
            if _locale(c.tag) not in ("table-cell", "covered-table-cell"):
                continue
            testo = "\n".join(_testo_dentro(p) for p in _figli(c, "p"))
            volte = max(1, min(int(_attr(c, "number-columns-repeated") or 1), COLONNE_MASSIME))
            for _ in range(volte):
                if len(riga) >= COLONNE_MASSIME:
                    break
                riga.append(testo)
        while riga and not riga[-1]:
            riga.pop()
        volte = max(1, min(int(_attr(r, "number-rows-repeated") or 1), RIGHE_MASSIME))
        for _ in range(volte):
            if len(righe) >= RIGHE_MASSIME:
                break
            righe.append(riga)
    while righe and not righe[-1]:
        righe.pop()
    return righe


def leggi_csv(t):
    """CSV con virgola, punto e virgola o tabulazione; le virgolette possono contenere a capo."""
    prima = t.split("\n")[0]
    sep = max([";", "\t", ","], key=lambda s: prima.count(s))
    righe, riga, cella, dentro = [], [], [], False
    i = 0
    while i < len(t) and len(righe) < RIGHE_MASSIME:
        c = t[i]
        if dentro:
            if c != '"':
                cella.append(c)
            elif i + 1 < len(t) and t[i + 1] == '"':
                cella.append('"')
                i += 1
            else:
                dentro = False
        elif c == '"' and not cella:
            dentro = True
        elif c == sep:
            riga.append("".join(cella))
            cella = []
        elif c == "\n":
            riga.append("".join(cella))
            cella = []
            righe.append(riga)
            riga = []
        elif c != "\r":
            cella.append(c)
        i += 1
    if cella or riga:
        riga.append("".join(cella))
        righe.append(riga)
    return righe


# ───────────────────────── Word ─────────────────────────

def _docx(b):
    x = _xml(zipfile.ZipFile(io.BytesIO(b)), "word/document.xml")
    out = []

    def paragrafo(p):
        if _tutti(p, "numPr"):
            out.append("• ")
        for r in _tutti(p, "r"):
            for e in r:
                nome = _locale(e.tag)
                if nome == "t":
                    out.append(e.text or "")
                elif nome == "tab":
                    out.append("\t")
                elif nome in ("br", "cr"):
                    out.append("\n")

    def blocchi(n):
        for e in n:
            nome = _locale(e.tag)
            if nome == "p":
                paragrafo(e)
                out.append("\n")
            elif nome == "tbl":
                for r in _figli(e, "tr"):
                    out.append("  |  ".join(" ".join("".join(t.text or "" for t in _tutti(p, "t"))
                                                      for p in _tutti(c, "p")) for c in _figli(r, "tc")) + "\n")
            elif nome in ("sdt", "sdtContent", "body"):
                blocchi(e)

    blocchi(x)
    return "".join(out).strip()


def _odt(b):
    x = _xml(zipfile.ZipFile(io.BytesIO(b)), "content.xml")
    testi = _tutti(x, "text")[:1]
    righe = [_testo_dentro(e) for t in testi for e in t.iter() if _locale(e.tag) in ("p", "h")]
    return "\n".join(righe).strip()


def leggi_rtf(t):
    """Il testo di un RTF, senza grassetti e colori."""
    out = []
    salta = [False]
    vuoti = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "themedata", "datastore",
             "listtable", "generator"}
    pezzi = re.compile(r"\\'([0-9a-fA-F]{2})|\\([a-z]+)(-?\d+)? ?|\\(.)|([{}])|([^\\{}]+)", re.S)
    unicode = 0
    speciali = {0x80: "€", 0x92: "’", 0x93: "“", 0x94: "”", 0x96: "–"}
    for m in pezzi.finditer(t):
        g = m.groups()
        if g[4] == "{":
            salta.append(salta[-1])
        elif g[4] == "}":
            if len(salta) > 1:
                salta.pop()
        elif g[3] == "*" or g[1] in vuoti:
            salta[-1] = True
        elif salta[-1]:
            continue
        elif g[0] is not None:
            if unicode > 0:
                unicode -= 1
            else:
                c = int(g[0], 16)
                out.append(speciali.get(c, chr(c)))
        elif g[1] in ("par", "line", "row"):
            out.append("\n")
        elif g[1] in ("tab", "cell"):
            out.append("\t")
        elif g[1] == "u" and g[2] is not None:
            out.append(chr(int(g[2]) & 0xFFFF))
            unicode = 1
        elif g[3] is not None:
            if g[3] in "\\{}":
                out.append(g[3])
            if g[3] == "~":
                out.append(" ")
        elif g[5] is not None:
            s = re.sub(r"[\r\n]", "", g[5])
            if unicode > 0 and s:
                s = s[1:]
                unicode -= 1
            out.append(s)
    return "".join(out).strip()
