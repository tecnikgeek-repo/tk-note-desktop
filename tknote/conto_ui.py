"""Conto da incassare dentro una nota: numero e importo della fattura, i pagamenti con la data, le eventuali
rate con le scadenze (che avvisano da sole) e quanto resta da avere; il riepilogo si manda al cliente. Gemello di lib/schermate/conto.dart."""
from datetime import date
from urllib.parse import quote

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QComboBox, QDateEdit, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from tknote import ACCENTO_SCURO
from tknote.comuni import apri_url, copia_testo, svuota
from tknote.conto import Pagamento, Rata, centesimi_da, euro_mostrato, giorno_mostrato, importo_nel_campo, piu_mesi
from tknote.lingua import T, formato_data, plurale
from tknote.dati import GIORNI_PRIMA_SCADENZA
from tknote.grafica import GRIGIO_500, NAVY, ROSSO, TkDialog, avviso, campo_data, conferma, etichetta, ic, pulsante, scegli

VERDE = "#16a34a"


def manda_riepilogo(ctx, conto, cliente):
    """Il riepilogo al cliente: WhatsApp, email o copiato per incollarlo dove si vuole."""
    t = conto.riepilogo(cliente)
    k = scegli(ctx.finestra, T("Manda il riepilogo al cliente"), [
        ("whatsapp", "telefono", T("Con WhatsApp")),
        ("email", "posta", T("Per email")),
        ("copia", "copia", T("Copia il testo")),
    ])
    if k == "whatsapp":
        apri_url("https://api.whatsapp.com/send?text=" + quote(t))
    elif k == "email":
        oggetto = T("Riepilogo pagamenti") + (" · " + T("Fattura n. {0}", conto.fattura.strip()) if conto.fattura.strip() else "")
        apri_url(f"mailto:?subject={quote(oggetto)}&body={quote(t.replace('*', ''))}")
    elif k == "copia":
        copia_testo(t)
        ctx.avvisa(T("Riepilogo copiato: incollalo nel messaggio"))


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
        for testo, campo in ((T("Numero della fattura"), "fattura"), (T("Importo della fattura (€)"), "importo")):
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(_titoletto(testo))
            e = QLineEdit()
            col.addWidget(e)
            g.addLayout(col, 1)
            setattr(self, "e_" + campo, e)
        self.e_fattura.setText(conto.fattura)
        self.e_fattura.setPlaceholderText(T("es. 123 del 04/12/2026"))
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
        c1, self.l_fattura = _cifra(T("Fattura"), NAVY)
        c2, self.l_pagato = _cifra(T("Pagato"), VERDE)
        c3, self.l_resta = _cifra(T("Resta da avere"), ACCENTO_SCURO, grande=True)
        self.l_resta_tit = c3.itemAt(0).widget()
        for c in (c1, c2):
            h.addLayout(c)
        h.addStretch(1)
        h.addLayout(c3)
        self.p_saldato = QLabel(T("SALDATO"))
        self.p_saldato.setStyleSheet(f"background:{VERDE}; color:#fff; border-radius:10px; padding:3px 10px;"
                                     " font-size:11.5px; font-weight:800;")
        h.addWidget(self.p_saldato, 0, Qt.AlignmentFlag.AlignVCenter)
        v.addWidget(cifre)

        testa = QHBoxLayout()
        testa.addWidget(_titoletto(T("Rate e scadenze")))
        testa.addStretch(1)
        self.l_quante_rate = _titoletto("0")
        testa.addWidget(self.l_quante_rate)
        v.addLayout(testa)
        self.elenco_rate = QVBoxLayout()
        self.elenco_rate.setSpacing(6)
        v.addLayout(self.elenco_rate)
        self.l_differenza = etichetta("", "piccolo", True)
        self.l_differenza.setStyleSheet(f"color:{ROSSO}; background:transparent; font-weight:700;")
        v.addWidget(self.l_differenza)
        bottoni = QHBoxLayout()
        bottoni.setSpacing(10)
        bottoni.addWidget(pulsante(T("Dividi in rate"), self._dividi, "calendario"))
        bottoni.addWidget(pulsante(T("Aggiungi una scadenza"), lambda: self._rata(), "piu"))
        bottoni.addStretch(1)
        v.addLayout(bottoni)

        testa = QHBoxLayout()
        testa.addWidget(_titoletto(T("Pagamenti")))
        testa.addStretch(1)
        self.l_quanti = _titoletto("0")
        testa.addWidget(self.l_quanti)
        v.addLayout(testa)
        self.elenco = QVBoxLayout()
        self.elenco.setSpacing(6)
        v.addLayout(self.elenco)

        bottoni = QHBoxLayout()
        bottoni.setSpacing(10)
        bottoni.addWidget(pulsante(T("Aggiungi un pagamento"), lambda: self._pagamento(), "piu", "accento", "#ffffff"))
        self.b_manda = pulsante(T("Manda il riepilogo al cliente"), self._manda, "posta")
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
        self.l_errore.setText(T("Scrivi solo l'importo, es. 1000 o 1.250,50"))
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
        self.l_fattura.setText(euro_mostrato(c.importo))
        self.l_pagato.setText(euro_mostrato(c.pagato))
        self.l_resta_tit.setText((T("Pagato in più") if resta < 0 else T("Resta da avere")).upper())
        colore = NAVY if c.importo == 0 else (VERDE if resta <= 0 else ACCENTO_SCURO)
        self.l_resta.setText(euro_mostrato(abs(resta)))
        self.l_resta.setStyleSheet(f"color:{colore}; font-size:30px; font-weight:900; background:transparent;")
        self.p_saldato.setVisible(c.saldato)
        self.l_quanti.setText(str(len(c.pagamenti)))
        self.b_manda.setEnabled(bool(c.importo or c.pagamenti))
        self._ridisegna_rate()
        svuota(self.elenco)
        if not c.pagamenti:
            l = etichetta(T("Ogni volta che il cliente ti dà qualcosa, aggiungi il pagamento: il resto si calcola da solo."),
                          "piccolo", True)
            l.setStyleSheet(f"color:{GRIGIO_500}; background:transparent; font-size:13px;")
            self.elenco.addWidget(l)
        for p in c.pagamenti:
            self.elenco.addWidget(self._riga(p))

    def _ridisegna_rate(self):
        c = self.c
        svuota(self.elenco_rate)
        self.l_quante_rate.setText(str(len(c.rate)))
        if not c.rate:
            l = etichetta(T("Il cliente paga a rate? Scrivi quante sono e quando scadono: ti avviso io prima di ogni "
                          "scadenza."), "piccolo", True)
            l.setStyleSheet(f"color:{GRIGIO_500}; background:transparent; font-size:13px;")
            self.elenco_rate.addWidget(l)
        for r, manca in zip(list(c.rate), c.mancanti):
            self.elenco_rate.addWidget(self._riga_rata(r, 0 if c.saldato else manca))
        d = c.importo - c.totale_rate
        self.l_differenza.setVisible(bool(c.rate and c.importo and d))
        self.l_differenza.setText(
            T("Le rate fanno {0}: mancano {1} per arrivare alla fattura.", euro_mostrato(c.totale_rate), euro_mostrato(d))
            if d > 0 else
            T("Le rate fanno {0}: {1} in più della fattura.", euro_mostrato(c.totale_rate), euro_mostrato(-d)))

    def _riga_rata(self, r, manca):
        fra = (r.giorno - date.today()).days
        vicina = fra <= GIORNI_PRIMA_SCADENZA
        if manca == 0:
            stato, tinta = T("PAGATA"), VERDE
        elif fra < 0:
            stato, tinta = T("SCADUTA"), ROSSO
        else:
            stato = T("OGGI") if fra == 0 else (T("DOMANI") if fra == 1 else T("FRA {0} GIORNI", fra))
            tinta = ACCENTO_SCURO if vicina else GRIGIO_500
        pill = QLabel(stato)
        pill.setStyleSheet((f"background:{tinta}; color:#fff;" if manca == 0 or vicina else
                            f"background:#f1f5f9; color:{tinta};") +
                           " border-radius:10px; padding:3px 10px; font-size:11px; font-weight:800;")
        testi = [(euro_mostrato(r.centesimi), f"color:{NAVY}; font-weight:800; font-size:14px;"),
                 (giorno_mostrato(r.giorno), f"color:{GRIGIO_500}; font-weight:700;")]
        if 0 < manca < r.centesimi:
            testi.append((T("mancano {0}", euro_mostrato(manca)), f"color:{ACCENTO_SCURO}; font-weight:700;"))
        return self._riga(r, ("spunta", VERDE) if manca == 0 else ("calendario", self.colore), testi,
                          T("Cambia o togli la scadenza"), self._rata, pill)

    def _riga(self, p, icona=None, testi=None, tip=T("Cambia o togli il pagamento"), apri=None, pill=None):
        b = QPushButton()
        b.setObjectName("rigapagamento")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip(tip)
        b.setStyleSheet("QPushButton#rigapagamento { background:#fff; border:1px solid rgba(15,23,42,.08);"
                        " border-radius:12px; min-height:46px; text-align:left; padding:0 14px; }"
                        f"QPushButton#rigapagamento:hover {{ border-color:{self.colore}; }}")
        h = QHBoxLayout(b)
        h.setContentsMargins(14, 6, 14, 6)
        h.setSpacing(12)
        ico = QLabel()
        nome, tinta = icona or ("spunta", self.colore)
        ico.setPixmap(ic(nome, tinta, 18).pixmap(18, 18))
        ico.setStyleSheet("background:transparent;")
        ico.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h.addWidget(ico)
        for testo, stile in testi or ((euro_mostrato(p.centesimi), f"color:{NAVY}; font-weight:800; font-size:14px;"),
                                      (giorno_mostrato(p.giorno), f"color:{GRIGIO_500}; font-weight:700;")):
            l = QLabel(testo)
            l.setStyleSheet(stile + " background:transparent;")
            l.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h.addWidget(l)
        h.addStretch(1)
        if pill is not None:
            pill.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h.addWidget(pill, 0, Qt.AlignmentFlag.AlignVCenter)
        m = QLabel()
        m.setPixmap(ic("modifica", "#94a3b8", 16).pixmap(16, 16))
        m.setStyleSheet("background:transparent;")
        m.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        h.addWidget(m)
        b.clicked.connect(lambda _=False, x=p: (apri or self._pagamento)(x))
        return b

    # ── rate ──
    def _rate_cambiate(self, avvisa):
        self.c.ordina()
        self.cambiato()
        self._ridisegna()
        if avvisa:
            self.ctx.avvisa(T("Ti avviso {0} giorni prima e il giorno della scadenza, alle 9", GIORNI_PRIMA_SCADENZA))

    def _rata(self, r=None):
        c = self.c
        if r is None:
            inizio = Rata(piu_mesi(c.rate[-1].giorno if c.rate else date.today(), 1), max(0, c.importo - c.totale_rate))
        else:
            inizio = r
        e = finestra_pagamento(self.ctx.finestra, inizio, rata=True, nuova=r is None)
        if e is None:
            return
        if e == "togli":
            if not conferma(self.ctx.finestra, T("Togliere questa scadenza?"),
                            f"{giorno_mostrato(r.giorno)} — {euro_mostrato(r.centesimi)}", T("Togli")):
                return
            c.rate.remove(r)
        elif r is None:
            c.rate.append(Rata(*e))
        else:
            r.giorno, r.centesimi = e
        self._rate_cambiate(e != "togli")

    def _dividi(self):
        if self.c.importo <= 0:
            avviso(self.ctx.finestra, T("Prima scrivi l'importo della fattura."))
            return
        e = finestra_rate(self.ctx.finestra, self.c.importo, bool(self.c.rate))
        if e is not None:
            self.c.dividi(*e)
            self._rate_cambiate(True)

    # ── pagamenti ──
    def _pagamento(self, p=None):
        r = finestra_pagamento(self.ctx.finestra, p)
        if r is None:
            return
        if r == "togli":
            if not conferma(self.ctx.finestra, T("Togliere questo pagamento?"),
                            f"{giorno_mostrato(p.giorno)} — {euro_mostrato(p.centesimi)}", T("Togli")):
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
            if conferma(self.ctx.finestra, T("Conto saldato!") if saldato else T("Pagamento salvato"),
                        T("Mandi il riepilogo al cliente? Così vede anche lui quanto ha dato e che è tutto saldato.")
                        if saldato else
                        T("Mandi il riepilogo al cliente? Così vede anche lui quanto ha dato e quanto resta."), T("Manda")):
                self._manda()

    def _manda(self):
        manda_riepilogo(self.ctx, self.c, self.cliente())


def finestra_rate(parent, importo, sostituisce):
    """(quante, giorno della prima) oppure None: le altre vengono una al mese."""
    d = TkDialog(parent, 400)
    d.testa(None, T("Dividi in rate"))
    quante = QComboBox()
    quante.addItems([plurale(i, "rata", "rate") for i in range(2, 37)])
    d.corpo.addWidget(quante)
    g = piu_mesi(date.today(), 1)
    giorno = QDateEdit(QDate(g.year, g.month, g.day))
    campo_data(giorno)
    giorno.setDisplayFormat(formato_data(T("La prima scade")))
    d.corpo.addWidget(giorno)
    nota = QLabel()
    nota.setWordWrap(True)
    nota.setStyleSheet("color:#cbd5e1; background:transparent; font-size:13px;")
    d.corpo.addWidget(nota)

    def scrivi():
        nota.setText(T("{0} l'una, una al mese. Poi clicca una rata per cambiarne giorno o importo.", euro_mostrato(importo // (quante.currentIndex() + 2))) + (T(" Le scadenze di adesso vengono sostituite.") if sostituisce else ""))
    quante.currentIndexChanged.connect(lambda _: scrivi())
    scrivi()
    d.pulsanti([(T("Annulla"), "ghost", d.reject), (T("Dividi"), "accento", d.accept)])
    if not d.exec():
        return None
    return quante.currentIndex() + 2, giorno.date().toPython()


def finestra_pagamento(parent, p=None, rata=False, nuova=None):
    """(giorno, centesimi) da salvare; «togli»; None se annullato. Serve ai pagamenti e alle rate."""
    nuova = p is None if nuova is None else nuova
    esempio = T("Importo della rata, es. 250") if rata else T("Quanto ti ha dato, es. 200 o 150,50")
    d = TkDialog(parent, 400)
    if rata:
        d.testa(None, T("Nuova scadenza") if nuova else T("Scadenza"))
    else:
        d.testa(None, T("Nuovo pagamento") if nuova else T("Pagamento"))
    campo = QLineEdit(importo_nel_campo(p.centesimi) if p else "")
    campo.setPlaceholderText(esempio)
    d.corpo.addWidget(campo)
    errore = QLabel(T("Scrivi quanto deve darti, es. 250") if rata else T("Scrivi quanto ti ha dato, es. 200 o 150,50"))
    errore.setStyleSheet("color:#fca5a5; font-weight:700; background:transparent;")
    errore.hide()
    d.corpo.addWidget(errore)
    g = p.giorno if p else date.today()
    giorno = QDateEdit(QDate(g.year, g.month, g.day))
    campo_data(giorno)
    giorno.setDisplayFormat(formato_data(T("Scade")) if rata else formato_data())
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
    voci = [(T("Annulla"), "ghost", d.reject), (T("Salva"), "accento", salva)]
    if not nuova:
        voci.insert(0, (T("Togli"), "ghost", lambda: (esito.__setitem__("v", "togli"), d.accept())))
    d.pulsanti(voci)
    campo.setFocus()
    d.exec()
    return esito["v"]
