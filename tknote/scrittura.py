"""Scrive i fogli fatti o cambiati dentro tk-note: Excel (.xlsx) e CSV.
Gemello di lib/dati/scrittura.dart del telefono: stesso file, stessa firma.

L'xlsx è il minimo che Excel, LibreOffice e Google Fogli aprono senza lamentarsi: testi, numeri, larghezza delle
colonne. Formule, colori e bordi non ci sono.
"""
import io
import re
import zipfile

from tknote.lettura import Foglio

# scritta nei file fatti qui: così si sa che si possono riscrivere senza perdere niente
FIRMA = "<Application>tk-note</Application>"


def scritto_da_tk_note(b):
    try:
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            return FIRMA in z.read("docProps/app.xml").decode("utf-8", errors="replace")
    except Exception:
        return False


def numero_da(s):
    """(valore, decimali) di un numero all'italiana («1.250,50», «-3», «0,5») o col punto («12.5»); None se è un
    testo: anche i codici con lo zero davanti («00123», telefoni) restano testi."""
    t = s.strip()
    if not t or len(t) > 18 or re.match(r"^-?0\d", t):
        return None
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", t) or re.fullmatch(r"-?\d+,\d+", t):
        return float(t.replace(".", "").replace(",", ".")), True
    if re.fullmatch(r"-?\d+(\.\d+)?", t):
        return float(t), False
    return None


def _x(s):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    return re.sub(r"[\x00-\x08\x0B\x0C\x0E-\x1F]", "", s)


def nome_colonna(k):
    n, s = k + 1, ""
    while n > 0:
        r = (n - 1) % 26
        s = chr(65 + r) + s
        n = (n - 1) // 26
    return s


def potate(righe):
    """Toglie le righe e le colonne vuote in fondo."""
    r = [list(x) for x in righe]
    for x in r:
        while x and not x[-1].strip():
            x.pop()
    while r and not r[-1]:
        r.pop()
    return r


def _numero_scritto(x):
    if x == int(x) and abs(x) < 1e15:
        return str(int(x))
    return repr(x)


def scrivi_xlsx(fogli):
    if not fogli:
        fogli = [Foglio("Foglio1", [])]
    testa = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    nomi = []
    for i, f in enumerate(fogli):
        # nomi dei fogli: unici, al massimo 31 caratteri, senza i simboli che Excel rifiuta
        n = re.sub(r"[\\/*?:\[\]]", " ", f.nome).strip() or f"Foglio{i + 1}"
        n = n[:31]
        u, k = n, 2
        while any(x.lower() == u.lower() for x in nomi):
            u = f"{n[:27]} ({k})"
            k += 1
        nomi.append(u)
    q = len(fogli)
    parti = {
        "[Content_Types].xml": testa + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                  for i in range(1, q + 1)) +
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        '</Types>',
        "_rels/.rels": testa + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        '</Relationships>',
        "docProps/app.xml": testa + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        + FIRMA + '</Properties>',
        "xl/workbook.xml": testa + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
        + "".join(f'<sheet name="{_x(n)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(nomi)) +
        '</sheets></workbook>',
        "xl/_rels/workbook.xml.rels": testa + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                  for i in range(1, q + 1)) +
        f'<Relationship Id="rId{q + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>',
        # stile 0 = normale, stile 1 = numero con i decimali e il separatore delle migliaia (#,##0.00)
        "xl/styles.xml": testa + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="4" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        '</styleSheet>',
    }
    for i, f in enumerate(fogli):
        righe = potate(f.righe)
        colonne = max((len(r) for r in righe), default=0)
        b = [testa, '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
        if colonne:
            b.append("<cols>")
            for k in range(colonne):
                m = max((len(r[k]) for r in righe if k < len(r)), default=0)
                b.append(f'<col min="{k + 1}" max="{k + 1}" width="{min(60, max(9, m + 2))}" customWidth="1"/>')
            b.append("</cols>")
        b.append("<sheetData>")
        for n, r in enumerate(righe):
            if not r:
                continue
            b.append(f'<row r="{n + 1}">')
            for k, v in enumerate(r):
                if not v:
                    continue
                rif = f"{nome_colonna(k)}{n + 1}"
                numero = numero_da(v)
                if numero is not None:
                    stile = ' s="1"' if numero[1] else ""
                    b.append(f'<c r="{rif}"{stile}><v>{_numero_scritto(numero[0])}</v></c>')
                else:
                    b.append(f'<c r="{rif}" t="inlineStr"><is><t xml:space="preserve">{_x(v)}</t></is></c>')
            b.append("</row>")
        b.append("</sheetData></worksheet>")
        parti[f"xl/worksheets/sheet{i + 1}.xml"] = "".join(b)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, testo in parti.items():
            z.writestr(nome, testo.encode("utf-8"))
    return out.getvalue()


def scrivi_csv(righe):
    """CSV col punto e virgola, come lo vuole Excel in italiano."""
    def cella(v):
        return '"' + v.replace('"', '""') + '"' if re.search(r'[;"\n\r]', v) else v
    t = "\r\n".join(";".join(cella(v) for v in r) for r in potate(righe))
    return ("﻿" + t + "\r\n").encode("utf-8")
