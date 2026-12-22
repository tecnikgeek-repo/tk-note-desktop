"""Scheda lavori dentro una nota: testata del settore, righe con quantità e prezzo, totale, note; stampa, PDF nella
cartella del cliente, invio e conto da incassare. Più la scelta del settore e il modulo dei campi.
Gemello di lib/schermate/scheda.dart del telefono."""
import html
import os
import re
import tempfile
import time
from urllib.parse import quote

from PySide6.QtCore import QDate, QMarginsF, QSize, Qt
from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDateEdit, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QVBoxLayout,
                               QWidget)

from tknote import ACCENTO_SCURO
from tknote.campi_cliente import leggi_intestazione
from tknote.comuni import apri_url, copia_testo, svuota
from tknote.conto import Conto, centesimi_da, euro, giorno_scritto, importo_nel_campo
from tknote.grafica import GRIGIO_500, NAVY, ROSSO, Cliccabile, LayoutFluido, campo_data, TkDialog, avviso, conferma, ic, mini, pulsante, scegli
from tknote.scheda import MODELLI_PRONTI, Modello, RigaScheda, Scheda, Campo, numero_da, numero_scritto, tutti_i_modelli


# ── settori ──

def modelli(imp):
    return tutti_i_modelli(Modello.leggi(imp.value("modelli_personali", "[]")))


def modello_scelto(imp):
    id_ = imp.value("settore", "") or ""
    if not id_:
        return None
    l = modelli(imp)
    return next((m for m in l if m.id == id_), l[0])


def salva_modello(imp, m):
    l = [x for x in Modello.leggi(imp.value("modelli_personali", "[]")) if x.id != m.id] + [m]
    imp.setValue("modelli_personali", Modello.scrivi(l))


def togli_modello(imp, id_):
    l = [x for x in Modello.leggi(imp.value("modelli_personali", "[]")) if x.id != id_]
    imp.setValue("modelli_personali", Modello.scrivi(l))


def scegli_settore(ctx, primo_avvio=False):
    """«Di cosa ti occupi?»: il settore dà i campi già pronti alle schede lavori. None = chiusa senza scegliere."""
    imp = ctx.impostazioni
    l = modelli(imp)
    d = TkDialog(ctx.finestra, 520)
    d.testa(None, "Di cosa ti occupi?", "Le schede lavori nascono con i campi giusti per il tuo lavoro (per l'officina:"
                                        " targa, km, ricambi). Puoi cambiarli e aggiungerne quando vuoi.")
    lista = QListWidget()
    lista.setObjectName("settori")
    lista.setMinimumHeight(380)
    lista.setStyleSheet("QListWidget#settori { background:transparent; border:none; color:#e2e8f0; font-size:14px; }"
                        " QListWidget#settori::item { padding:8px 6px; border-radius:8px; }"
                        " QListWidget#settori::item:hover { background:rgba(255,255,255,.08); }"
                        " QListWidget#settori::item:selected { background:rgba(234,88,12,.35); color:#fff; }")
    attuale = imp.value("settore", "")
    for m in l:
        it = QListWidgetItem(f"{m.settore}\n{' · '.join([m.nome_scheda] + m.campi)}")
        it.setData(Qt.ItemDataRole.UserRole, m.id)
        it.setIcon(ic("attrezzi", "#fdba74" if m.id == attuale else "#cbd5e1", 18))
        lista.addItem(it)
        if m.id == attuale:
            lista.setCurrentItem(it)
    it = QListWidgetItem("Il mio settore non c'è: lo creo io")
    it.setData(Qt.ItemDataRole.UserRole, "+")
    it.setIcon(ic("piu", "#fdba74", 18))
    lista.addItem(it)
    d.corpo.addWidget(lista)
    esito = {"v": None}

    def scelto(item=None):
        item = item or lista.currentItem()
        if item is None:
            return
        esito["v"] = item.data(Qt.ItemDataRole.UserRole)
        d.accept()
    lista.itemDoubleClicked.connect(scelto)
    voci = [("Salta (scheda generica)", "ghost", lambda: (esito.__setitem__("v", "generico"), d.accept()))] \
        if primo_avvio else [("Annulla", "ghost", d.reject)]
    d.pulsanti(voci + [("Scegli", "accento", lambda: scelto())])
    d.exec()
    v = esito["v"]
    if v is None:
        return None
    if v == "+":
        nuovo = Modello(f"mio-{int(time.time() * 1000)}", "", "Scheda lavori", ["Oggetto"], ["Descrizione"])
        m = finestra_modello(ctx, nuovo, nuovo=True)
        if m is None:
            return None
        imp.setValue("settore", m.id)
        return m
    imp.setValue("settore", v)
    return modello_scelto(imp)


def modello_del_settore(ctx):
    """Il modello del settore scelto, chiedendolo la prima volta (per l'accettazione)."""
    return modello_scelto(ctx.impostazioni) or scegli_settore(ctx)


def modello_per_nuova(ctx):
    """Il modello per una scheda nuova: quello del settore o, se l'utente ha delle schede preferite, quella che
    sceglie. None = annullato."""
    base = modello_del_settore(ctx)
    mie = ctx.archivio.preferite
    if base is None or not mie:
        return base
    k = scegli(ctx.finestra, "Quale scheda?", [(m.id, "preventivo", m.nome_scheda) for m in mie] +
               [("", "attrezzi", f"{base.nome_scheda} (campi del settore)")])
    return None if k is None else next((m for m in mie if m.id == k), base)


_VIETATI = re.compile(r"[:|•\n]")


def _nome_pulito(t):
    return _VIETATI.sub(" ", t or "").strip()


def finestra_modello(ctx, m, nuovo=False, per_scheda=False, preferita=False):
    """Nome della scheda, campi in alto, colonne delle righe, nome della quantità. Modello nuovo o None.
    per_scheda: si cambia la scheda aperta, con le caselle per salvarlo fra le preferite o come campi del settore.
    preferita: si cambia o si crea una scheda preferita."""
    m = m.copia()
    d = TkDialog(ctx.finestra, 560)
    d.testa(None, ("Nuova scheda preferita" if nuovo else "Scheda preferita") if preferita else
            "Nuovo settore" if nuovo else ("Campi della scheda" if per_scheda else "Campi del settore"),
            "Doppio clic su un nome per cambiarlo.")
    e_settore = QLineEdit(m.settore)
    e_settore.setPlaceholderText("Settore (es. Officina, Edilizia)")
    if not per_scheda and not preferita:
        d.corpo.addWidget(e_settore)
    e_scheda = QLineEdit(m.nome_scheda)
    e_scheda.setPlaceholderText("Nome della scheda (es. Manutenzione auto)")
    d.corpo.addWidget(e_scheda)

    def elenco(titolo, voci, aggiungi):
        t = QLabel(titolo)
        t.setStyleSheet("color:#fdba74; font-size:12px; font-weight:800; letter-spacing:1px;")
        d.corpo.addWidget(t)
        riga = QHBoxLayout()
        l = QListWidget()
        l.setFixedHeight(130)
        l.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        l.setStyleSheet("QListWidget { background:rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.12);"
                        " border-radius:10px; color:#f1f5f9; font-size:14px; padding:4px; }"
                        " QListWidget::item { padding:4px; }"
                        " QListWidget::item:selected { background:rgba(234,88,12,.35); }")
        for v in voci:
            it = QListWidgetItem(v)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsEditable)
            l.addItem(it)
        riga.addWidget(l, 1)
        col = QVBoxLayout()
        col.setSpacing(6)

        def piu():
            it = QListWidgetItem(aggiungi)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsEditable)
            l.addItem(it)
            l.setCurrentItem(it)
            l.editItem(it)

        def su():
            r = l.currentRow()
            if r > 0:
                l.insertItem(r - 1, l.takeItem(r))
                l.setCurrentRow(r - 1)

        def togli():
            r = l.currentRow()
            if r >= 0:
                l.takeItem(r)
        for testo, f in (("Aggiungi", piu), ("Più su", su), ("Togli", togli)):
            b = QPushButton(testo)
            b.setObjectName("ghost")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(f)
            col.addWidget(b)
        col.addStretch(1)
        riga.addLayout(col)
        d.corpo.addLayout(riga)
        return l

    l_campi = elenco("CAMPI IN ALTO (targa, km, indirizzo…)", m.campi, "Campo nuovo")
    l_colonne = elenco("COLONNE DELLE RIGHE (prima di quantità e prezzo)", m.colonne, "Colonna nuova")
    e_quantita = QLineEdit(m.quantita)
    e_quantita.setPlaceholderText("Come si chiama la quantità (Quantità, Ore, Mq, Giorni…)")
    d.corpo.addWidget(e_quantita)
    fra_preferite = QCheckBox("Salvala fra le schede preferite, con il nome scritto in alto")
    fra_preferite.setToolTip("La scegli quando aggiungi una scheda. Se c'è già una preferita con questo nome, si aggiorna.")
    anche = QCheckBox("Usali come campi del settore (quando non scegli una preferita)")
    for c in (fra_preferite, anche):
        c.setStyleSheet("color:#e2e8f0; font-weight:700;")
        if per_scheda:
            d.corpo.addWidget(c)
    esito = {"v": None}

    def nomi(l):
        out = []
        for i in range(l.count()):
            t = _nome_pulito(l.item(i).text())
            if t and t not in out:
                out.append(t)
        return out

    def salva():
        if preferita and not _nome_pulito(e_scheda.text()):
            avviso(ctx.finestra, "Scrivi il nome della scheda, es. Manutenzione auto.")
            e_scheda.setFocus()
            return
        m.nome_scheda = _nome_pulito(e_scheda.text()) or "Scheda lavori"
        m.settore = e_settore.text().strip() or m.nome_scheda
        m.quantita = _nome_pulito(e_quantita.text()) or "Quantità"
        m.campi = nomi(l_campi)
        m.colonne = nomi(l_colonne) or ["Descrizione"]
        if preferita:
            ctx.archivio.salva_preferita(m)
        elif not per_scheda or anche.isChecked():
            salva_modello(ctx.impostazioni, m)
        if per_scheda and fra_preferite.isChecked():
            ctx.archivio.salva_preferita(m.copia("-"))
            ctx.avvisa(f"«{m.nome_scheda}» è fra le preferite: la trovi quando aggiungi una scheda")
        esito["v"] = m
        d.accept()
    d.pulsanti([("Annulla", "ghost", d.reject), ("Salva", "accento", salva)])
    d.exec()
    return esito["v"]


def schede_preferite(ctx):
    """Le schede salvate col nome che vuole l'utente: si aggiungono, si cambiano, si eliminano."""
    while True:
        mie = ctx.archivio.preferite
        k = scegli(ctx.finestra, "Schede preferite", [(m.id, "preventivo", m.nome_scheda) for m in mie] +
                   [("+", "piu", "Aggiungi una scheda preferita")])
        if k is None:
            return
        if k == "+":
            # si parte dai campi del settore: di solito ne cambiano pochi
            m = (modello_scelto(ctx.impostazioni) or modelli(ctx.impostazioni)[0]).copia("-")
            m.nome_scheda = ""
            finestra_modello(ctx, m, nuovo=True, preferita=True)
            continue
        m = next((x for x in mie if x.id == k), None)
        if m is None:
            continue
        f = scegli(ctx.finestra, m.nome_scheda, [("cambia", "modifica", "Cambia nome e campi"),
                                                 ("elimina", "cestino", "Elimina")])
        if f == "cambia":
            finestra_modello(ctx, m, preferita=True)
        elif f == "elimina" and conferma(ctx.finestra, f"Eliminare «{m.nome_scheda}»?",
                                         "Le schede già fatte restano come sono.", "Elimina"):
            ctx.archivio.elimina_preferita(m.id)


# ── stampa e PDF ──

def html_scheda(s, cliente="", contatti=(), intestazione=None):
    e = html.escape
    i = intestazione or {}
    # intestazione dell'attività (Impostazioni → La tua attività), titolo e cliente
    p = ["<html><body style='font-family:Segoe UI, Arial, sans-serif; color:#0f172a;'>",
         _html_testa(i, s.titolo, f"Data: {giorno_scritto(s.data)}", cliente, contatti)]
    campi = [c for c in s.campi if c.valore.strip()]
    if campi:
        p.append("<table cellspacing='0' cellpadding='4'><tr>")
        p += [f"<td style='padding-right:18px'><div style='font-size:7pt; color:#64748b; font-weight:bold;'>"
              f"{e(c.nome.upper())}</div><div style='font-size:11pt; font-weight:bold;'>{e(c.valore.strip())}</div></td>"
              for c in campi]
        p.append("</tr></table><br>")
    # l'accettazione si stampa da riempire a penna: il problema del cliente, righe vuote, prezzi a zero in bianco
    acc = s.accettazione
    if acc:
        p.append("<div style='font-size:7.5pt; color:#64748b; font-weight:bold;'>PROBLEMA RIFERITO DAL CLIENTE</div>"
                 "<table width='100%' cellspacing='0' cellpadding='8' style='border:1px solid #cbd5e1;'><tr>"
                 f"<td height='54' valign='top' style='font-size:10pt;'>{e(s.note.strip()).replace(chr(10), '<br>')}"
                 "</td></tr></table><br>"
                 "<div style='font-size:7.5pt; color:#64748b; font-weight:bold;'>LAVORI E RICAMBI</div>")

    piene = sum(1 for r in s.righe if not r.vuota)
    p.append(_html_righe(s, (12 - piene if piene < 10 else 2) if acc else 0))
    if acc and s.totale == 0:
        # senza prezzi il totale resta in bianco, da scrivere a penna
        p.append("</table><br><table width='100%'><tr><td></td><td width='240' style='border:1px solid #0f172a; "
                 "font-size:14pt; font-weight:bold; padding:6px;'>&nbsp;Totale</td></tr></table>")
    else:
        p.append("</table><br><table width='100%'>")
        if s.iva > 0:
            p += [f"<tr><td align='right' style='font-size:10.5pt;'>{n} &nbsp;<b>{euro(x)}</b> &nbsp;</td></tr>"
                  for n, x in (("Imponibile", s.imponibile), ("IVA", s.iva))]
        p.append("<tr><td align='right'>"
                 f"<span style='background:#0f172a; color:#ffffff; font-size:14pt; font-weight:bold;'>"
                 f"&nbsp; Totale &nbsp;{euro(s.totale)} &nbsp;</span></td></tr></table>")
    if not acc and s.note.strip():
        p.append("<br><div style='font-size:7.5pt; color:#64748b; font-weight:bold;'>NOTE</div>"
                 f"<div style='font-size:10pt;'>{e(s.note.strip()).replace(chr(10), '<br>')}</div>")
    if s.accettazione:
        # l'accettazione si firma: il cliente lascia il veicolo (o l'oggetto) per i lavori scritti sopra
        p.append("<br><br><br><table width='100%'><tr><td></td><td width='240' align='center'>"
                 "<div style='border-top:1px solid #0f172a;'>&nbsp;</div>"
                 "<div style='font-size:8.5pt; color:#475569;'>Firma del cliente per accettazione</div></td></tr></table>")
    piede = [f"IBAN {i['iban'].strip()}" if str(i.get("iban") or "").strip() else "", str(i.get("noteFooter") or "").strip()]
    p += [f"<br><div style='font-size:8.5pt; color:#475569;'>{e(r).replace(chr(10), '<br>')}</div>" for r in piede if r]
    p.append("</body></html>")
    return "".join(p)


def _html_righe(s, vuote=0):
    """La tabella delle righe di una scheda (anche nello storico). Sconto e IVA solo se qualche riga li ha: le schede
    di sempre restano come prima. Nell'accettazione i prezzi a zero restano in bianco e ci sono [vuote] righe da
    riempire a penna."""
    from tknote.scheda import numero_scritto
    e = html.escape
    acc = s.accettazione
    sc, iv = s.con_sconto, s.con_iva
    bordo = "border-bottom:1px solid #cbd5e1"

    def prezzo(c):
        return "" if acc and c == 0 else euro(c)

    def per_cento(x):
        return f"{numero_scritto(x)}%" if x > 0 else ""
    p = ["<table width='100%' cellspacing='0' cellpadding='5' style='border-collapse:collapse; font-size:9.5pt;'>"
         "<tr style='background:#f1f5f9; font-weight:bold;'>"]
    p += [f"<td>{e(c)}</td>" for c in s.colonne]
    p += [f"<td align='right'>{e(s.nome_quantita)}</td>", "<td align='right'>Prezzo</td>"]
    p += ["<td align='right'>Sconto</td>"] if sc else []
    p += ["<td align='right'>IVA</td>"] if iv else []
    p.append("<td align='right'>Importo</td></tr>")
    for r in s.righe:
        if r.vuota:
            continue
        p.append("<tr>" + "".join(f"<td style='{bordo}'>{e(r.testi[k] if k < len(r.testi) else '')}</td>"
                                  for k in range(len(s.colonne))))
        p += [f"<td align='right' style='{bordo}'>{numero_scritto(r.quante)}</td>",
              f"<td align='right' style='{bordo}'>{prezzo(r.prezzo)}</td>"]
        p += [f"<td align='right' style='{bordo}'>{per_cento(r.sconto)}</td>"] if sc else []
        p += [f"<td align='right' style='{bordo}'>{per_cento(r.iva)}</td>"] if iv else []
        p.append(f"<td align='right' style='{bordo}'>{prezzo(r.importo)}</td></tr>")
    p += ["<tr>" + "".join(f"<td height='18' style='{bordo}'>&nbsp;</td>"
                           for _ in range(len(s.colonne) + 3 + sc + iv)) + "</tr>"] * vuote
    p.append("</table>")
    return "".join(p)


def _html_testa(i, titolo, sotto, cliente, contatti):
    """Intestazione dell'attività, titolo a sinistra e cliente a destra, poi la riga arancione."""
    from tknote.campi_cliente import righe_intestazione
    e = html.escape
    p = []
    attivita, righe_att = righe_intestazione(i)
    if attivita or righe_att:
        if attivita:
            p.append(f"<div style='font-size:14pt; font-weight:bold;'>{e(attivita)}</div>")
        p += [f"<div style='font-size:8.5pt; color:#475569;'>{e(r)}</div>" for r in righe_att]
        p.append("<hr style='border:0; height:1px; background:#cbd5e1; color:#cbd5e1;'><br>")
    p += ["<table width='100%' cellspacing='0' cellpadding='0'><tr><td valign='top'>",
          f"<div style='font-size:20pt; font-weight:bold;'>{e(titolo)}</div>",
          f"<div style='font-size:10.5pt;'>{e(sotto)}</div></td>"]
    if cliente.strip():
        p.append("<td valign='top' align='right'><div style='font-size:7.5pt; color:#64748b; font-weight:bold;'>"
                 f"CLIENTE</div><div style='font-size:12pt; font-weight:bold;'>{e(cliente.strip())}</div>")
        p += [f"<div style='font-size:9pt;'>{e(c.strip())}</div>" for c in contatti if c and c.strip()]
        p.append("</td>")
    p.append("</tr></table><hr style='border:0; height:2px; background:#ea580c; color:#ea580c;'>")
    return "".join(p)


def html_storico(lavori, cliente="", contatti=(), intestazione=None, oggi=None):
    """Lo storico dei lavori di un cliente in un solo PDF: ogni scheda con data, dati, righe e totale, poi il totale
    di tutte. Come pdfStorico dell'app."""
    import datetime
    e = html.escape
    i = intestazione or {}
    imponibile = sum(s.imponibile for s in lavori)
    iva = sum(s.iva for s in lavori)
    quanti = "1 lavoro" if len(lavori) == 1 else f"{len(lavori)} lavori"
    p = ["<html><body style='font-family:Segoe UI, Arial, sans-serif; color:#0f172a;'>",
         _html_testa(i, "Storico lavori", f"{quanti} · al {giorno_scritto(oggi or datetime.date.today())}", cliente,
                     contatti)]
    for s in lavori:
        p.append("<br><table width='100%' cellspacing='0' cellpadding='0'><tr>"
                 f"<td style='font-size:12pt; font-weight:bold;'>{e(giorno_scritto(s.data) + ' · ' + s.titolo)}</td>"
                 f"<td align='right' style='font-size:12pt; font-weight:bold;'>{euro(s.totale)}</td></tr></table>")
        campi = [c for c in s.campi if c.valore.strip()]
        if campi:
            p.append("<div style='font-size:9pt; color:#475569;'>"
                     + " &nbsp; ".join(e(f"{c.nome}: {c.valore.strip()}") for c in campi) + "</div>")
        if any(not r.vuota for r in s.righe):
            p.append(_html_righe(s))
        if s.iva > 0:
            p.append(f"<div align='right' style='font-size:9pt; color:#475569;'>Imponibile {euro(s.imponibile)} · "
                     f"IVA {euro(s.iva)} · Totale {euro(s.totale)}</div>")
    p.append("<br><table width='100%'>")
    if iva > 0:
        p += [f"<tr><td align='right' style='font-size:10.5pt;'>{n} &nbsp;<b>{euro(x)}</b> &nbsp;</td></tr>"
              for n, x in (("Imponibile", imponibile), ("IVA", iva))]
    p.append("<tr><td align='right'><span style='background:#0f172a; color:#ffffff; font-size:14pt; font-weight:bold;'>"
             f"&nbsp; Totale di tutti i lavori &nbsp;{euro(imponibile + iva)} &nbsp;</span></td></tr></table>")
    p.append("</body></html>")
    return "".join(p)


def nome_file_storico(c):
    """Il PDF dello storico: uno per cliente, salvato di nuovo si aggiorna."""
    return re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|]', " ", f"Storico lavori {c.nome}")).strip() + ".pdf"


def pdf_da_html(h, percorso, titolo):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(percorso)
    printer.setDocName(titolo)
    _a4(printer)
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setHtml(h)
    doc.print_(printer)


def stampa_html(ctx, h, titolo):
    """Finestra della stampante, poi stampa. False = annullata."""
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setDocName(titolo)
    _a4(printer)
    dlg = QPrintDialog(printer, ctx.finestra)
    dlg.setWindowTitle(f"Stampa «{titolo}»")
    if dlg.exec() != QPrintDialog.DialogCode.Accepted:
        return False
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setHtml(h)
    doc.print_(printer)
    return True


def _documento(s, cliente, contatti, intestazione=None):
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    doc.setHtml(html_scheda(s, cliente, contatti, intestazione))
    return doc


def _a4(printer):
    printer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                      QMarginsF(14, 14, 14, 14), QPageLayout.Unit.Millimeter))


def pdf_scheda(s, percorso, cliente="", contatti=(), intestazione=None):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(percorso)
    printer.setDocName(s.titolo)
    _a4(printer)
    _documento(s, cliente, contatti, intestazione).print_(printer)


# ── pannello ──

def _titoletto(t):
    l = QLabel(t.upper())
    l.setStyleSheet(f"color:{GRIGIO_500}; font-size:11px; font-weight:800; letter-spacing:1px; background:transparent;")
    return l


def nome_file_scheda(s):
    """Il nome del PDF: con il numero («Accettazione n. 12 AB123CD.pdf») resta lo stesso anche se si corregge, così il
    PDF si sovrascrive; senza numero nome, oggetto e data come prima."""
    pezzi = (s.titolo, s.oggetto) if s.numero.strip() else (s.nome, s.oggetto, giorno_scritto(s.data).replace("/", "-"))
    pezzi = [p for p in pezzi if p.strip()]
    return re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|]', " ", " ".join(pezzi))).strip() + ".pdf"


def salva_pdf_scheda(ctx, nota, s):
    """Il PDF della scheda nella cartella del cliente: se c'è già (stesso nome) si sovrascrive. True = aggiornato,
    None = la nota non è in una cartella."""
    from tknote.accettazione import cliente_di
    a = ctx.archivio
    dove = a.cartella(nota.cartella) if nota.cartella else None
    if dove is None:
        return None
    # intestato al cliente anche da una sua sottocartella; il PDF resta nella cartella della scheda
    c = cliente_di(a, nota.cartella) or dove
    nome = nome_file_scheda(s)
    with tempfile.TemporaryDirectory() as tmp:
        f = os.path.join(tmp, nome)
        pdf_scheda(s, f, c.nome, [c.telefono, c.email, c.indirizzo], leggi_intestazione(ctx.impostazioni))
        uguale = next((d for d in a.documenti_in(dove.id) if d.nome.lower() == nome.lower()), None)
        if uguale is not None:
            a.sostituisci_documento(uguale, f)
        else:
            a.aggiungi_documento(dove.id, nome, f)
    return uguale is not None


class PannelloScheda(QWidget):
    def __init__(self, ctx, scheda, nota, colore, cambiato):
        """cambiato(): la scheda è cambiata (si salva)."""
        super().__init__()
        self.ctx, self.s, self.nota, self.colore, self.cambiato = ctx, scheda, nota, colore, cambiato
        self.setObjectName("pannelloscheda")
        self.setStyleSheet("QWidget#pannelloscheda { background:transparent; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 4, 0, 4)
        v.setSpacing(12)

        self.testata = QFrame(objectName="cardfissa")
        self.l_testata = QVBoxLayout(self.testata)
        self.l_testata.setContentsMargins(16, 12, 16, 14)
        self.l_testata.setSpacing(8)
        v.addWidget(self.testata)

        # i lavori già fatti sulla stessa vettura: si vedono mentre si scrive la manutenzione, un clic li apre
        self.storia_f = QFrame(objectName="cardfissa")
        self.l_storia = QVBoxLayout(self.storia_f)
        self.l_storia.setContentsMargins(16, 12, 16, 10)
        self.l_storia.setSpacing(2)
        self.storia_tutta = False
        self._storia_vista = None
        v.addWidget(self.storia_f)

        testa = QHBoxLayout()
        testa.addWidget(_titoletto("Righe"))
        testa.addStretch(1)
        self.l_quante = _titoletto("0")
        testa.addWidget(self.l_quante)
        v.addLayout(testa)
        self.righe_f = QFrame(objectName="cardfissa")
        self.griglia = QGridLayout(self.righe_f)
        self.griglia.setContentsMargins(14, 10, 10, 10)
        self.griglia.setHorizontalSpacing(8)
        self.griglia.setVerticalSpacing(6)
        v.addWidget(self.righe_f)

        tot = QFrame(objectName="cardfissa")
        h = QHBoxLayout(tot)
        h.setContentsMargins(18, 12, 18, 12)
        h.addWidget(pulsante("Aggiungi una riga", self._aggiungi_riga, "piu"))
        h.addStretch(1)
        self.l_conto = QLabel()
        self.l_conto.setStyleSheet(f"color:{GRIGIO_500}; font-size:13px; font-weight:700; background:transparent;")
        h.addWidget(self.l_conto)
        h.addSpacing(14)
        h.addWidget(_titoletto("Totale"))
        self.l_totale = QLabel()
        self.l_totale.setStyleSheet(f"color:{NAVY}; font-size:28px; font-weight:900; background:transparent;")
        h.addWidget(self.l_totale)
        v.addWidget(tot)

        nf = QFrame(objectName="cardfissa")
        nv = QVBoxLayout(nf)
        nv.setContentsMargins(16, 12, 16, 12)
        nv.addWidget(_titoletto("Problema riferito dal cliente" if scheda.accettazione
                                else "Note (garanzia, prossimo controllo…)"))
        self.e_note = QPlainTextEdit(scheda.note)
        self.e_note.setFixedHeight(80)
        self.e_note.textChanged.connect(self._note)
        nv.addWidget(self.e_note)
        v.addWidget(nf)

        # vanno a capo se la finestra è stretta: mai la scheda più larga della finestra
        bw = QWidget()
        bw.setStyleSheet("background:transparent;")
        bottoni = LayoutFluido(bw, 10)
        if scheda.accettazione and nota.cartella:
            from tknote.accettazione import scheda_lavori_numero
            gia = scheda_lavori_numero(ctx.archivio, nota.cartella, scheda.numero)
            bottoni.addWidget(pulsante("Apri la scheda dei lavori" if gia else "Crea la scheda dei lavori",
                                       self.scheda_lavori, "attrezzi", "accento", "#ffffff"))
        bottoni.addWidget(pulsante("Manda al cliente", self.manda, "posta", "accento", "#ffffff"))
        bottoni.addWidget(pulsante("Stampa", self.stampa, "stampa"))
        bottoni.addWidget(pulsante("Salva il PDF nella cartella", self.salva_pdf, "pdf"))
        bottoni.addWidget(pulsante("Crea il conto da incassare", self.crea_conto, "spunta"))
        v.addWidget(bw)
        v.addStretch(1)
        self._costruisci()

    # ── disegno ──
    def _costruisci(self):
        s = self.s
        svuota(self.l_testata)
        riga = QHBoxLayout()
        t = QLabel(s.titolo.upper())
        t.setStyleSheet(f"color:{self.colore}; font-size:12px; font-weight:900; letter-spacing:1px; background:transparent;")
        riga.addWidget(t)
        riga.addStretch(1)
        riga.addWidget(pulsante("Campi", self.cambia_campi, "modifica"))
        self.l_testata.addLayout(riga)
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(4)
        data = QDateEdit(QDate(s.data.year, s.data.month, s.data.day))
        campo_data(data)
        data.setDisplayFormat("dd/MM/yyyy")
        data.setMinimumHeight(38)
        data.dateChanged.connect(self._data)
        voci = [("Data del lavoro", data)]
        for c in s.campi:
            e = QLineEdit(c.valore)
            e.textEdited.connect(lambda t, x=c: self._campo(x, t))
            voci.append((c.nome, e))
        for i, (nome, w) in enumerate(voci):
            r, k = divmod(i, 3)
            g.addWidget(_titoletto(nome), r * 2, k)
            g.addWidget(w, r * 2 + 1, k)
        for k in range(3):
            g.setColumnStretch(k, 1)
        self.l_testata.addLayout(g)
        self._storia()
        self._costruisci_righe()

    def _storia(self):
        """«Lavori già fatti»: i tre più recenti, gli altri con «Mostra tutti»."""
        from tknote.accettazione import descrivi_lavoro, lavori_precedenti
        l = lavori_precedenti(self.ctx.archivio, self.nota, self.s)
        vista = (self.storia_tutta, [(n.id, n.testo) for n, _ in l])
        if vista == self._storia_vista:
            return
        self._storia_vista = vista
        svuota(self.l_storia)
        self.storia_f.setVisible(bool(l))
        if not l:
            return
        self.l_storia.addWidget(_titoletto(f"Lavori già fatti ({len(l)})"))
        for n, s in (l if self.storia_tutta else l[:3]):
            r = Cliccabile("lavorofatto")
            r.setToolTip("Apri")
            h = QHBoxLayout(r)
            h.setContentsMargins(0, 5, 0, 5)
            t = QLabel(descrivi_lavoro(s))
            t.setTextFormat(Qt.TextFormat.PlainText)
            t.setWordWrap(True)
            t.setStyleSheet(f"color:{NAVY}; font-size:13px; font-weight:600; background:transparent;")
            h.addWidget(t, 1)
            f = QLabel()
            f.setStyleSheet("background:transparent;")
            f.setPixmap(ic("avanti", GRIGIO_500, 16).pixmap(16, 16))
            h.addWidget(f, 0, Qt.AlignmentFlag.AlignVCenter)
            r.clic.connect(lambda x=n: self.ctx.apri_nota(x))
            self.l_storia.addWidget(r)
        if len(l) > 3:
            riga = QHBoxLayout()
            riga.addWidget(pulsante("Mostra meno" if self.storia_tutta else f"Mostra tutti ({len(l)})",
                                    self._storia_apri))
            riga.addStretch(1)
            self.l_storia.addLayout(riga)

    def _storia_apri(self):
        self.storia_tutta = not self.storia_tutta
        self._storia()

    def _costruisci_righe(self):
        s = self.s
        svuota(self.griglia)
        intest = s.colonne + [s.nome_quantita, "Prezzo €", "Sconto %", "IVA %", "Importo"]
        for k, nome in enumerate(intest):
            l = _titoletto(nome)
            if k >= len(s.colonne):
                l.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.griglia.addWidget(l, 0, k)
        self.importi = []
        for i, r in enumerate(s.righe, start=1):
            for k in range(len(s.colonne)):
                e = QLineEdit(r.testi[k] if k < len(r.testi) else "")
                e.textEdited.connect(lambda t, x=r, kk=k: self._testo(x, kk, t))
                self.griglia.addWidget(e, i, k)
            q = QLineEdit(r.quantita)
            q.setFixedWidth(70)
            q.setAlignment(Qt.AlignmentFlag.AlignRight)
            q.textEdited.connect(lambda t, x=r: self._quantita(x, t))
            self.griglia.addWidget(q, i, len(s.colonne))
            p = QLineEdit(importo_nel_campo(r.prezzo))
            p.setFixedWidth(96)
            p.setAlignment(Qt.AlignmentFlag.AlignRight)
            p.setPlaceholderText("0,00")
            p.textEdited.connect(lambda t, x=r, w=p: self._prezzo(x, t, w))
            self.griglia.addWidget(p, i, len(s.colonne) + 1)
            for j, (nome, val) in enumerate((("sconto", r.sconto), ("iva", r.iva))):
                x = QLineEdit(numero_scritto(val) if val > 0 else "")
                x.setFixedWidth(64)
                x.setAlignment(Qt.AlignmentFlag.AlignRight)
                x.setPlaceholderText("0")
                x.setObjectName(nome)
                x.textEdited.connect(lambda t, rr=r, n=nome, w=x: self._per_cento(rr, n, t, w))
                self.griglia.addWidget(x, i, len(s.colonne) + 2 + j)
            imp = QLabel()
            imp.setMinimumWidth(84)
            imp.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            imp.setStyleSheet(f"color:{NAVY}; font-weight:800; background:transparent;")
            self.importi.append((r, imp))
            self.griglia.addWidget(imp, i, len(s.colonne) + 4)
            self.griglia.addWidget(mini("chiudi", "Togli la riga", lambda _=False, x=r: self._togli(x), "#94a3b8"),
                                   i, len(s.colonne) + 5)
        for k in range(len(s.colonne)):
            self.griglia.setColumnStretch(k, 3 if s.colonne[k].lower().startswith(("desc", "lavoraz", "prodott", "serviz"))
                                          or len(s.colonne) == 1 else 1)
        self._ridisegna()

    def _ridisegna(self):
        for r, l in self.importi:
            l.setText(euro(r.importo))
            l.setToolTip(f"+ IVA {euro(r.importo_iva)}" if r.importo_iva else "")
        self.l_totale.setText(euro(self.s.totale))
        self.l_conto.setText(f"Imponibile {euro(self.s.imponibile)}  ·  IVA {euro(self.s.iva)}" if self.s.iva > 0 else "")
        self.l_conto.setVisible(self.s.iva > 0)
        self.l_quante.setText(str(sum(1 for r in self.s.righe if not r.vuota)))

    # ── campi ──
    def _data(self, q):
        self.s.data = q.toPython()
        self.cambiato()

    def _campo(self, c, t):
        c.valore = t
        self.cambiato()
        self._storia()

    def _testo(self, r, k, t):
        while len(r.testi) < len(self.s.colonne):
            r.testi.append("")
        r.testi[k] = t
        self.cambiato()
        self._ridisegna()

    def _quantita(self, r, t):
        r.quantita = t.strip() or "1"
        self.cambiato()
        self._ridisegna()

    def _prezzo(self, r, t, w):
        x = 0 if not t.strip() else centesimi_da(t)
        w.setStyleSheet(f"border-color:{ROSSO};" if x is None else "")
        w.setToolTip("Solo il prezzo, es. 12,50" if x is None else "")
        if x is not None:
            r.prezzo = x
            self.cambiato()
        self._ridisegna()

    def _per_cento(self, r, nome, t, w):
        x = 0 if not t.strip() else numero_da(t.replace("%", ""))
        ok = x is not None and 0 <= x <= 100
        w.setStyleSheet("" if ok else f"border-color:{ROSSO};")
        w.setToolTip("" if ok else "Un numero da 0 a 100, es. 22")
        if ok:
            setattr(r, nome, float(x))
            self.cambiato()
        self._ridisegna()

    def _note(self):
        self.s.note = self.e_note.toPlainText()
        self.cambiato()

    def _aggiungi_riga(self):
        self.s.righe.append(RigaScheda.nuova(len(self.s.colonne)))
        self.cambiato()
        self._costruisci_righe()

    def _togli(self, r):
        if not r.vuota and not conferma(self.ctx.finestra, "Togliere questa riga?",
                                        " — ".join(t for t in r.testi if t.strip()), "Togli"):
            return
        self.s.righe.remove(r)
        if not self.s.righe:
            self.s.righe.append(RigaScheda.nuova(len(self.s.colonne)))
        self.cambiato()
        self._costruisci_righe()

    def cambia_campi(self):
        s, imp = self.s, self.ctx.impostazioni
        scelto = modello_scelto(imp)
        base = Modello(scelto.id if scelto else "generico", scelto.settore if scelto else "Generico", s.nome,
                       [c.nome for c in s.campi], s.colonne, s.nome_quantita, scelto.icona if scelto else "lavoro")
        m = finestra_modello(self.ctx, base, per_scheda=True)
        if m is None:
            return
        # i valori seguono il loro campo per nome; quelli dei campi tolti restano nelle note, mai persi
        vecchi = {c.nome: c.valore for c in s.campi}
        persi = [f"{c.nome}: {c.valore.strip()}" for c in s.campi if c.nome not in m.campi and c.valore.strip()]
        for r in s.righe:
            r.testi = [r.testi[s.colonne.index(n)] if n in s.colonne and s.colonne.index(n) < len(r.testi) else ""
                       for n in m.colonne]
        s.nome, s.colonne, s.nome_quantita = m.nome_scheda, list(m.colonne), m.quantita
        s.campi = [Campo(n, vecchi.get(n, "")) for n in m.campi]
        if persi:
            s.note = "\n".join(x for x in [s.note.strip()] + persi if x)
            self.e_note.blockSignals(True)
            self.e_note.setPlainText(s.note)
            self.e_note.blockSignals(False)
        self.cambiato()
        self._costruisci()

    # ── azioni ──
    def _cartella(self):
        return self.ctx.archivio.cartella(self.nota.cartella) if self.nota.cartella else None

    def _cliente(self):
        from tknote.accettazione import cliente_di
        c = cliente_di(self.ctx.archivio, self.nota.cartella) or self._cartella()
        return (c.nome if c else "", [c.telefono, c.email, c.indirizzo] if c else [])

    def _nome_file(self):
        return nome_file_scheda(self.s)

    def scheda_lavori(self):
        from tknote.accettazione import scheda_da_accettazione
        scheda_da_accettazione(self.ctx, self.nota)

    def stampa(self):
        try:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setDocName(self.s.titolo)
            _a4(printer)
            dlg = QPrintDialog(printer, self.ctx.finestra)
            dlg.setWindowTitle(f"Stampa «{self.s.titolo}»")
            if dlg.exec() != QPrintDialog.DialogCode.Accepted:
                return
            nome, contatti = self._cliente()
            _documento(self.s, nome, contatti, leggi_intestazione(self.ctx.impostazioni)).print_(printer)
            self.ctx.avvisa("Mandata alla stampante")
        except Exception:  # noqa: BLE001
            avviso(self.ctx.finestra, "Non sono riuscito a stampare la scheda. Riprova.")

    def salva_pdf(self):
        c = self._cartella()
        if c is None:
            avviso(self.ctx.finestra, "Questa scheda non è nella cartella di un cliente: spostala in una cartella e "
                                      "riprova.")
            return
        try:
            # la stessa scheda salvata di nuovo: il PDF di prima si aggiorna, non se ne aggiunge un altro
            aggiornato = salva_pdf_scheda(self.ctx, self.nota, self.s)
            self.ctx.avvisa(f"PDF {'aggiornato' if aggiornato else 'salvato'} nella cartella di {c.nome}")
        except Exception:  # noqa: BLE001
            avviso(self.ctx.finestra, "Non sono riuscito a salvare il PDF. Riprova.")

    def manda(self):
        nome, _ = self._cliente()
        t = self.s.riepilogo(nome)
        k = scegli(self.ctx.finestra, "Manda la scheda al cliente", [
            ("whatsapp", "telefono", "Con WhatsApp (testo)"),
            ("email", "posta", "Per email (testo)"),
            ("copia", "copia", "Copia il testo"),
            ("pdf", "pdf", "Salva il PDF nella cartella, da allegare"),
        ])
        if k == "whatsapp":
            apri_url("https://api.whatsapp.com/send?text=" + quote(t))
        elif k == "email":
            apri_url(f"mailto:?subject={quote(self.s.nome)}&body={quote(t.replace('*', ''))}")
        elif k == "copia":
            copia_testo(t)
            self.ctx.avvisa("Scheda copiata: incollala nel messaggio")
        elif k == "pdf":
            self.salva_pdf()

    def crea_conto(self):
        s, a = self.s, self.ctx.archivio
        if s.totale <= 0:
            avviso(self.ctx.finestra, "Prima scrivi i prezzi: il conto parte dal totale della scheda.")
            return
        from tknote.dati import Nota
        titolo = " ".join(p for p in (s.nome, s.oggetto, f"del {giorno_scritto(s.data)}") if p.strip())
        gia = next((n for n in a.note_in(self.nota.cartella) if n.conto and n.titolo.strip() == titolo), None) \
            if self.nota.cartella else None
        if gia is not None:
            if not conferma(self.ctx.finestra, "C'è già il conto di questa scheda",
                            f"Aggiorno l'importo a {euro(s.totale)}?", "Aggiorna"):
                return
            c = Conto.da_testo(gia.testo)
            c.importo = s.totale
            gia.testo = c.testo
            a.salva_nota(gia)
        else:
            a.salva_nota(Nota(conto=True, cartella=self.nota.cartella, titolo=titolo, colore=self.nota.colore,
                              testo=Conto(importo=s.totale).testo))
        self.ctx.avvisa(f"Conto da incassare di {euro(s.totale)} {'aggiornato' if gia else 'creato'} nella cartella")
