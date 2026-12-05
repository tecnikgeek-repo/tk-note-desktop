"""Conto da incassare dentro una nota: numero e importo della fattura, i pagamenti con la data e quanto resta da
avere, ricalcolato a ogni pagamento; il riepilogo si manda al cliente. Gemello di lib/schermate/conto.dart."""
from datetime import date
from urllib.parse import quote

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QDateEdit, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from tknote import ACCENTO_SCURO
from tknote.comuni import apri_url, copia_testo, svuota
from tknote.conto import Pagamento, centesimi_da, euro, giorno_scritto, importo_nel_campo
from tknote.grafica import GRIGIO_500, NAVY, ROSSO, TkDialog, campo_data, conferma, etichetta, ic, pulsante, scegli

VERDE = "#16a34a"


def manda_riepilogo(ctx, conto, cliente):
    """Il riepilogo al cliente: WhatsApp, email o copiato per incollarlo dove si vuole."""
    t = conto.riepilogo(cliente)
    k = scegli(ctx.finestra, "Manda il riepilogo al cliente", [
        ("whatsapp", "telefono", "Con WhatsApp"),
        ("email", "posta", "Per email"),
        ("copia", "copia", "Copia il testo"),
    ])
    if k == "whatsapp":
        apri_url("https://api.whatsapp.com/send?text=" + quote(t))
    elif k == "email":
        oggetto = "Riepilogo pagamenti" + (f" fattura n. {conto.fattura.strip()}" if conto.fattura.strip() else "")
        apri_url(f"mailto:?subject={quote(oggetto)}&body={quote(t.replace('*', ''))}")
    elif k == "copia":
        copia_testo(t)
        ctx.avvisa("Riepilogo copiato: incollalo nel messaggio")


def _titoletto(t):
    l = QLabel(t.upper())
    l.setStyleSheet(f"color:{GRIGIO_500}; font-size:11px; font-weight:800; letter-spacing:1px; background:transparent;")
    return l


def _cifra(etichetta_, colore, grande=False):
    col = QVBoxLayout()
    col.setSpacing(2)
    col.addWidget(_titoletto(etichetta_))
    v = QLabel()
    v.setStyleSheet(f"color:{colore}; font-size:{30 if grande else 18}px; font-weight:{900 if grande else 800};"
                    " background:transparent;")
    col.addWidget(v)
    return col, v


class PannelloConto(QWidget):
    def __init__(self, ctx, conto, colore, cambiato, cliente):
        """cambiato(): il conto è cambiato (si salva); cliente(): il titolo della nota, letto quando serve."""
        super().__init__()
        self.ctx, self.c, self.colore, self.cambiato, self.cliente = ctx, conto, colore, cambiato, cliente
        self.setObjectName("pannelloconto")
        self.setStyleSheet("QWidget#pannelloconto { background:transparent; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 4, 0, 4)
        v.setSpacing(12)

        dati_f = QFrame(objectName="cardfissa")
        g = QHBoxLayout(dati_f)
        g.setContentsMargins(16, 14, 16, 14)
        g.setSpacing(12)
        for testo, campo in (("Numero della fattura", "fattura"), ("Importo della fattura (€)", "importo")):
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(_titoletto(testo))
            e = QLineEdit()
            col.addWidget(e)
            g.addLayout(col, 1)
            setattr(self, "e_" + campo, e)
        self.e_fattura.setText(conto.fattura)
        self.e_fattura.setPlaceholderText("es. 123 del 04/12/2026")
        self.e_fattura.textEdited.connect(self._nuova_fattura)
        self.e_importo.setText(importo_nel_campo(conto.importo))
        self.e_importo.setPlaceholderText("es. 1.250,50")
        self.e_importo.textEdited.connect(self._nuovo_importo)
        v.addWidget(dati_f)
        self.l_errore = etichetta("", "piccolo")
        self.l_errore.setStyleSheet(f"color:{ROSSO}; background:transparent; font-weight:700;")
        self.l_errore.hide()
        v.addWidget(self.l_errore)

        cifre = QFrame(objectName="cardfissa")
        h = QHBoxLayout(cifre)
        h.setContentsMargins(18, 14, 18, 14)
        h.setSpacing(24)
        c1, self.l_fattura = _cifra("Fattura", NAVY)
        c2, self.l_pagato = _cifra("Pagato", VERDE)
        c3, self.l_resta = _cifra("Resta da avere", ACCENTO_SCURO, grande=True)
        self.l_resta_tit = c3.itemAt(0).widget()
        for c in (c1, c2):
            h.addLayout(c)
        h.addStretch(1)
        h.addLayout(c3)
        self.p_saldato = QLabel("SALDATO")
        self.p_saldato.setStyleSheet(f"background:{VERDE}; color:#fff; border-radius:10px; padding:3px 10px;"
                                     " font-size:11.5px; font-weight:800;")
        h.addWidget(self.p_saldato, 0, Qt.AlignmentFlag.AlignVCenter)
        v.addWidget(cifre)

        testa = QHBoxLayout()
        testa.addWidget(_titoletto("Pagamenti"))
        testa.addStretch(1)
        self.l_quanti = _titoletto("0")
        testa.addWidget(self.l_quanti)
        v.addLayout(testa)
        self.elenco = QVBoxLayout()
        self.elenco.setSpacing(6)
        v.addLayout(self.elenco)

        bottoni = QHBoxLayout()
        bottoni.setSpacing(10)
        bottoni.addWidget(pulsante("Aggiungi un pagamento", lambda: self._pagamento(), "piu", "accento", "#ffffff"))
        self.b_manda = pulsante("Manda il riepilogo al cliente", self._manda, "posta")
        bottoni.addWidget(self.b_manda)
        bottoni.addStretch(1)
        v.addLayout(bottoni)
        v.addStretch(1)
        self._ridisegna()

    # ── campi ──
    def _nuova_fattura(self, t):
        self.c.fattura = t.strip()
        self.cambiato()

    def _nuovo_importo(self, t):
        x = 0 if not t.strip() else centesimi_da(t)
        self.l_errore.setText("Scrivi solo l'importo, es. 1000 o 1.250,50")
        self.l_errore.setVisible(x is None)
        if x is None:
            return
        self.c.importo = x
        self.cambiato()
        self._ridisegna()

    # ── disegno ──
    def _ridisegna(self):
        c = self.c
        resta = c.resta
        self.l_fattura.setText(euro(c.importo))
        self.l_pagato.setText(euro(c.pagato))
        self.l_resta_tit.setText("PAGATO IN PIÙ" if resta < 0 else "RESTA DA AVERE")
        colore = NAVY if c.importo == 0 else (VERDE if resta <= 0 else ACCENTO_SCURO)
        self.l_resta.setText(euro(abs(resta)))
        self.l_resta.setStyleSheet(f"color:{colore}; font-size:30px; font-weight:900; background:transparent;")
        self.p_saldato.setVisible(c.saldato)
        self.l_quanti.setText(str(len(c.pagamenti)))
        self.b_manda.setEnabled(bool(c.importo or c.pagamenti))
        svuota(self.elenco)
        if not c.pagamenti:
            l = etichetta("Ogni volta che il cliente ti dà qualcosa, aggiungi il pagamento: il resto si calcola da solo.",
                          "piccolo", True)
            l.setStyleSheet(f"color:{GRIGIO_500}; background:transparent; font-size:13px;")
            self.elenco.addWidget(l)
        for p in c.pagamenti:
            self.elenco.addWidget(self._riga(p))

    def _riga(self, p):
        b = QPushButton()
        b.setObjectName("rigapagamento")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip("Cambia o togli il pagamento")
        b.setStyleSheet("QPushButton#rigapagamento { background:#fff; border:1px solid rgba(15,23,42,.08);"
                        " border-radius:12px; min-height:46px; text-align:left; padding:0 14px; }"
                        f"QPushButton#rigapagamento:hover {{ border-color:{self.colore}; }}")
        h = QHBoxLayout(b)
        h.setContentsMargins(14, 6, 14, 6)
        h.setSpacing(12)
        ico = QLabel()
        ico.setPixmap(ic("spunta", self.colore, 18).pixmap(18, 18))
        ico.setStyleSheet("background:transparent;")
        ico.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h.addWidget(ico)
        for testo, stile in ((euro(p.centesimi), f"color:{NAVY}; font-weight:800; font-size:14px;"),
                             (giorno_scritto(p.giorno), f"color:{GRIGIO_500}; font-weight:700;")):
            l = QLabel(testo)
            l.setStyleSheet(stile + " background:transparent;")
            l.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h.addWidget(l)
        h.addStretch(1)
        m = QLabel()
        m.setPixmap(ic("modifica", "#94a3b8", 16).pixmap(16, 16))
        m.setStyleSheet("background:transparent;")
        m.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h.addWidget(m)
        b.clicked.connect(lambda _=False, x=p: self._pagamento(x))
        return b

    # ── pagamenti ──
    def _pagamento(self, p=None):
        r = finestra_pagamento(self.ctx.finestra, p)
        if r is None:
            return
        if r == "togli":
            if not conferma(self.ctx.finestra, "Togliere questo pagamento?",
                            f"{giorno_scritto(p.giorno)} — {euro(p.centesimi)}", "Togli"):
                return
            self.c.pagamenti.remove(p)
        elif p is None:
            self.c.pagamenti.append(Pagamento(*r))
        else:
            p.giorno, p.centesimi = r
        self.c.ordina()
        self.cambiato()
        self._ridisegna()
        if p is None and r != "togli":
            # appena arrivati i soldi: il riepilogo al cliente, così ha anche lui il promemoria
            saldato = self.c.saldato
            if conferma(self.ctx.finestra, "Conto saldato!" if saldato else "Pagamento salvato",
                        "Mandi il riepilogo al cliente? Così vede anche lui quanto ha dato e " +
                        ("che è tutto saldato." if saldato else "quanto resta."), "Manda"):
                self._manda()

    def _manda(self):
        manda_riepilogo(self.ctx, self.c, self.cliente())


def finestra_pagamento(parent, p=None):
    """(giorno, centesimi) da salvare; «togli»; None se annullato."""
    d = TkDialog(parent, 400)
    d.testa(None, "Nuovo pagamento" if p is None else "Pagamento")
    campo = QLineEdit(importo_nel_campo(p.centesimi) if p else "")
    campo.setPlaceholderText("Quanto ti ha dato, es. 200 o 150,50")
    d.corpo.addWidget(campo)
    errore = QLabel("Scrivi quanto ti ha dato, es. 200 o 150,50")
    errore.setStyleSheet("color:#fca5a5; font-weight:700; background:transparent;")
    errore.hide()
    d.corpo.addWidget(errore)
    g = p.giorno if p else date.today()
    giorno = QDateEdit(QDate(g.year, g.month, g.day))
    campo_data(giorno)
    giorno.setDisplayFormat("dddd d MMMM yyyy")
    d.corpo.addWidget(giorno)
    esito = {"v": None}

    def salva():
        x = centesimi_da(campo.text())
        if x is None or x <= 0:
            errore.show()
            return
        esito["v"] = (giorno.date().toPython(), x)
        d.accept()
    campo.returnPressed.connect(salva)
    campo.textEdited.connect(lambda _: errore.hide())
    voci = [("Annulla", "ghost", d.reject), ("Salva", "accento", salva)]
    if p is not None:
        voci.insert(0, ("Togli", "ghost", lambda: (esito.__setitem__("v", "togli"), d.accept())))
    d.pulsanti(voci)
    campo.setFocus()
    d.exec()
    return esito["v"]
