"""Stampa di un documento dal lettore: PDF, foto, fogli di calcolo e testi, con la finestra di stampa del computer.
Gemello di lib/schermate/stampa.dart del telefono."""
import html

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QImage, QImageReader, QPageLayout, QPageSize, QPainter, QTextDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter

from tknote import dati, lettura
from tknote.grafica import avviso
from tknote.lingua import T

LEGGIBILI_STAMPA = {"xlsx", "xlsm", "ods", "csv", "docx", "odt", "rtf", "txt", "md", "log", "json", "xml", "ini",
                    "cfg", "tsv"}


def _html_fogli(fogli):
    parti = ["<html><body style='font-family:Segoe UI, Microsoft YaHei, Arial, sans-serif;'>"]
    for k, f in enumerate(fogli):
        righe = f.righe
        colonne = max((len(r) for r in righe), default=0)
        if not colonne:
            continue
        if k:
            parti.append("<div style='page-break-before:always'></div>")
        if len(fogli) > 1 and f.nome:
            parti.append(f"<p style='font-weight:bold; font-size:11pt'>{html.escape(f.nome)}</p>")
        dim = "6.5pt" if colonne > 12 else "8.5pt"
        parti.append(f"<table border='1' cellspacing='0' cellpadding='3' style='border-collapse:collapse;"
                     f" border-color:#cbd5e1; font-size:{dim}'>")
        for r in righe:
            parti.append("<tr>" + "".join(f"<td>{html.escape(r[c]) if c < len(r) else ''}</td>"
                                          for c in range(colonne)) + "</tr>")
        parti.append("</table>")
    if len(parti) == 1:
        parti.append("<p>" + T("Il foglio è vuoto") + "</p>")
    parti.append("</body></html>")
    return "".join(parti)


def _stampa_pdf(printer, f):
    import pymupdf as fitz
    doc = fitz.open(f)
    try:
        if doc.needs_pass:
            raise ValueError("protetto")
        da, a = printer.fromPage(), printer.toPage()
        pagine = range((da or 1) - 1, min(doc.page_count, a or doc.page_count))
        dpi = min(300, max(150, printer.resolution()))
        p = QPainter(printer)
        try:
            for n, i in enumerate(pagine):
                if n:
                    printer.newPage()
                pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
                img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
                _disegna_adattata(p, printer, img)
        finally:
            p.end()
    finally:
        doc.close()


def _disegna_adattata(p, printer, img):
    area = printer.pageLayout().paintRectPixels(printer.resolution())
    area = QRectF(0, 0, area.width(), area.height())
    s = img.size().scaled(area.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
    dest = QRectF((area.width() - s.width()) / 2, 0, s.width(), s.height())
    p.drawImage(dest, img)


def stampa_documento(ctx, d, letto=None):
    """Apre la finestra di stampa del computer. letto = fogli o testo già letti dal lettore, se ci sono."""
    f = ctx.archivio.file_di(d)
    if d.tipo not in (dati.PDF, dati.IMMAGINE) and d.estensione not in LEGGIBILI_STAMPA:
        avviso(ctx.finestra, T("Questo tipo di file si stampa dal programma che lo apre: usa «Apri con un altro "
                             "programma»."))
        return
    try:
        contenuto = letto
        if d.tipo not in (dati.PDF, dati.IMMAGINE) and contenuto is None:
            with open(f, "rb") as fh:
                contenuto = lettura.leggi_documento(d.estensione, fh.read(20 * 1024 * 1024))
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setDocName(d.nome)
        orizzontale = isinstance(contenuto, list) and max(
            (len(r) for fg in contenuto for r in fg.righe), default=0) > 5
        printer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                                          QPageLayout.Orientation.Landscape if orizzontale else
                                          QPageLayout.Orientation.Portrait, QMarginsF(12, 12, 12, 12),
                                          QPageLayout.Unit.Millimeter))
        dlg = QPrintDialog(printer, ctx.finestra)
        dlg.setWindowTitle(T("Stampa «{0}»", d.nome))
        if dlg.exec() != QPrintDialog.DialogCode.Accepted:
            return
        if d.tipo == dati.PDF:
            _stampa_pdf(printer, f)
        elif d.tipo == dati.IMMAGINE:
            r = QImageReader(f)
            r.setAutoTransform(True)
            img = r.read()
            if img.isNull():
                raise ValueError("immagine")
            p = QPainter(printer)
            try:
                _disegna_adattata(p, printer, img)
            finally:
                p.end()
        else:
            doc = QTextDocument()
            doc.setDocumentMargin(0)
            if isinstance(contenuto, list):
                doc.setHtml(_html_fogli(contenuto))
            else:
                doc.setPlainText(contenuto)
                font = doc.defaultFont()
                font.setPointSizeF(10.5)
                doc.setDefaultFont(font)
            doc.print_(printer)
        ctx.avvisa(T("Mandato alla stampante"))
    except Exception:
        avviso(ctx.finestra, T("Non sono riuscito a stampare il documento. Prova con «Apri con un altro programma»."))
