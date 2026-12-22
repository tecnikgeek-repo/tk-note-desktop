"""Le schermate di tk-note per computer: Note, Cartelle, una cartella, Calendario, Cerca, Archivio, Cestino,
Impostazioni. Stesse funzioni dell'app per telefono (lib/schermate/*.dart)."""
import os
from datetime import date, datetime

from PySide6.QtCore import QDate, QLocale, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QTextCharFormat
from PySide6.QtWidgets import (QCalendarWidget, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout, QWidget)

from tknote import ACCENTO_CHIARO, ACCENTO_SCURO, dati
from tknote.comuni import (CardCartella, CardNota, ElencoNote, Pagina, RigaDocumento, aggiungi_documenti, apri_url,
                           azioni_cartella, chiedi_pin, copia_testo, dialogo_cartella, imposta_pin, svuota,
                           titolo_sezione)
from tknote.dati import Cartella, Nota, quanti
from tknote.grafica import (COLORI_NOTA, NAVY, Cliccabile, StatoVuoto, avviso, colore_nota, conferma, etichetta, ic,
                            mini, pulsante, riquadro_icona)
from tknote.grafica import card, colonne, descrizione, info_riga, titolo_card
from tknote import tk_coppia_nuvola as nuvola
from tknote.grafica import ROSSO
from tknote.link import url_mappa


def _vista_griglia(ctx):
    return ctx.impostazioni.value("vista", "righe") == "griglia"


# ───────────────────────── Note ─────────────────────────

class PaginaNote(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, "Note")
        self.filtro = None  # colore scelto, None = tutte
        self.solo_oggi = True  # all'apertura solo le note di oggi (se ce ne sono); «Tutte le note» mostra il resto
        self.ordine = QComboBox()
        for k, t in dati.ORDINI:
            self.ordine.addItem(t, k)
        i = self.ordine.findData(ctx.impostazioni.value("ordine", "modifica"))
        self.ordine.setCurrentIndex(max(0, i))
        self.ordine.currentIndexChanged.connect(self._cambia_ordine)
        # l'Archivio a portata di mano anche qui, come nell'app (oltre che nel menu a sinistra)
        self.b_archivio = pulsante("Archivio", lambda: ctx.sezione("archivio"), "archivio")
        self.azioni.addWidget(self.b_archivio)
        self.azioni.addWidget(self.ordine)
        # pastiglie dei colori
        self.pastiglie = QHBoxLayout()
        self.pastiglie.setSpacing(6)
        self.layout().insertLayout(1, self.pastiglie)

    def _cambia_ordine(self):
        self.ctx.impostazioni.setValue("ordine", self.ordine.currentData())
        self.ctx.aggiorna_tutto()

    def _pastiglie(self, note, n_oggi=0):
        svuota(self.pastiglie)
        usati = sorted({n.colore for n in note})
        if len(usati) < 2:
            self.filtro = None
        if len(usati) < 2 and not n_oggi:
            return

        def p(testo, valore, colore=None):
            b = QPushButton(testo)
            b.setObjectName("pastiglia")
            b.setCheckable(True)
            b.setChecked(self.filtro == valore)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if colore:
                b.setIcon(_pallino(colore))
            b.clicked.connect(lambda _=False, v=valore: self._filtra(v))
            self.pastiglie.addWidget(b)
        if n_oggi:
            p(f"Oggi ({n_oggi})", "oggi", ACCENTO_SCURO)
        p("Tutte", None)
        for c in (usati if len(usati) > 1 else []):
            nome, _, striscia = colore_nota(c)
            p(nome, c, striscia)
        self.pastiglie.addStretch(1)

    def _filtra(self, v):
        if v == "oggi":
            self.solo_oggi, self.filtro = True, None
        else:
            self.solo_oggi, self.filtro = False, v
        self.aggiorna()

    def tutte(self):
        self.solo_oggi = False
        self.aggiorna()

    def riempi(self):
        a = self.ctx.archivio
        from tknote.coppia import riquadro_arrivo, riquadro_sapevi
        arrivo = riquadro_arrivo(self.ctx)  # arrivato da tk-clienti su un altro dispositivo
        if arrivo is not None:
            self.corpo.addWidget(arrivo)
        sapevi = riquadro_sapevi(self.ctx)  # «Lo sapevi che…» se tk-clienti non c'è da nessuna parte
        if sapevi is not None:
            self.corpo.addWidget(sapevi)
        tutte = a.note
        n_arch = len(a.archiviate)
        self.b_archivio.setText(f"Archivio ({n_arch})" if n_arch else "Archivio")
        g = date.today()
        n_oggi = len([n for n in tutte + a.archiviate if dati.cade_il(n, g)])
        if self.solo_oggi and n_oggi:
            # all'apertura: solo gli appuntamenti di oggi
            svuota(self.pastiglie)
            self.l_sotto.setText("Oggi: " + quanti(n_oggi, "appuntamento", "appuntamenti"))
            self.corpo.addWidget(riquadro_oggi(self.ctx, tutte + a.archiviate))
            r = QHBoxLayout()
            r.addWidget(pulsante(f"Tutte le note ({len(tutte)})", self.tutte, "nota"))
            r.addStretch(1)
            self.corpo.addLayout(r)
            return
        self._pastiglie(tutte, n_oggi)
        note = dati.ordina([n for n in tutte if self.filtro is None or n.colore == self.filtro],
                           self.ctx.impostazioni.value("ordine", "modifica"))
        self.l_sotto.setText(quanti(len(tutte), "nota", "note"))
        if not tutte:
            self.corpo.addWidget(StatoVuoto("nota", "Nessuna nota", "Crea la prima con «Nuova nota» o «Nuova lista» "
                                                                    "qui in alto (Ctrl+N)."))
            return
        self.corpo.addWidget(ElencoNote(self.ctx, note, _vista_griglia(self.ctx)))


_GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
_MESI_LUNGHI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
                "ottobre", "novembre", "dicembre"]


def riquadro_oggi(ctx, note):
    """In cima alle note: gli appuntamenti di oggi, ripetuti compresi, in ordine d'orario (None se non ce ne sono)."""
    g = date.today()
    # le rate da incassare che scadono oggi (non quelle in Archivio)
    oggi = [n for n in note if dati.cade_il(n, g) or (not n.archiviata and dati.scade_il(n, g))]
    if not oggi:
        return None
    def minuti(n):
        if not dati.cade_il(n, g):
            return -1  # la scadenza di una rata non ha un orario: in cima
        d = datetime.fromtimestamp(n.promemoria / 1000)
        return d.hour * 60 + d.minute
    oggi.sort(key=minuti)
    w = QWidget(objectName="oggi")
    w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    w.setStyleSheet("QWidget#oggi { background:#ffffff; border-radius:16px; }")
    v = QVBoxLayout(w)
    v.setContentsMargins(14, 12, 14, 14)
    v.setSpacing(10)
    h = QHBoxLayout()
    h.setSpacing(8)
    i = QLabel()
    i.setPixmap(ic("calendario", ACCENTO_SCURO, 20).pixmap(20, 20))
    i.setStyleSheet("background:transparent; border:none;")
    h.addWidget(i)
    t = QLabel("Oggi")
    t.setStyleSheet(f"color:{NAVY}; font-size:16px; font-weight:800; background:transparent; border:none;")
    h.addWidget(t)
    d = QLabel(f"{_GIORNI[g.weekday()]} {g.day} {_MESI_LUNGHI[g.month - 1]}")
    d.setStyleSheet("color:#64748b; font-size:13px; background:transparent; border:none;")
    h.addWidget(d)
    h.addStretch(1)
    q = QLabel(quanti(len(oggi), "appuntamento", "appuntamenti"))
    q.setStyleSheet(f"color:{NAVY}; font-size:12.5px; font-weight:700; background:transparent; border:none;")
    h.addWidget(q)
    v.addLayout(h)
    v.addWidget(ElencoNote(ctx, oggi, False))
    return w


def _pallino(colore):
    from PySide6.QtGui import QIcon, QPainter, QPixmap
    pm = QPixmap(24, 24)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(colore))
    p.drawEllipse(4, 4, 16, 16)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


# ───────────────────────── Cartelle ─────────────────────────

def nuova_cartella(ctx, padre=None, cliente=False):
    c = Cartella(padre=padre, cliente=cliente)
    if dialogo_cartella(ctx.finestra, c, "Nuovo cliente" if cliente else "Nuova cartella", ctx.impostazioni):
        ctx.archivio.salva_cartella(c)
        return c
    return None


class PaginaCartelle(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, "Cartelle")
        from tknote.accettazione import accettazione, scheda_di_un_cliente, titolo_dati
        self.azioni.addWidget(pulsante("Accettazione", lambda: accettazione(ctx), "preventivo",
                                       tip="Arriva un cliente: i suoi dati e i lavori richiesti, la cartella nasce da sola"))
        # dritti alla scheda dei lavori («Manutenzione auto» per l'officina), senza passare dalla cartella del cliente
        self.b_scheda = pulsante(_nome_scheda(ctx), lambda: scheda_di_un_cliente(ctx), "attrezzi",
                                 tip="La scheda dei lavori: scegli il cliente e la sua vettura"
                                 if titolo_dati(ctx.impostazioni) == "Vettura" else "La scheda dei lavori di un cliente")
        self.azioni.addWidget(self.b_scheda)
        self.azioni.addWidget(pulsante("Nuovo cliente", lambda: nuova_cartella(ctx, cliente=True), "persona"))
        self.azioni.addWidget(pulsante("Nuova cartella", lambda: nuova_cartella(ctx), "cartella", "accento", "#ffffff"))

    def riempi(self):
        a = self.ctx.archivio
        # il settore si cambia dalle Impostazioni; un nome lungo scritto a mano spingerebbe fuori gli altri tasti
        nome = _nome_scheda(self.ctx)
        self.b_scheda.setText(nome if len(nome) <= 24 else "Scheda lavori")
        radice = a.cartelle_in(None)
        clienti = [c for c in radice if c.cliente]
        altre = [c for c in radice if not c.cliente]
        self.l_sotto.setText(quanti(len(a.cartelle), "cartella", "cartelle"))
        if not radice:
            self.corpo.addWidget(StatoVuoto("cartella", "Nessuna cartella",
                                            "Una cartella per ogni cliente, lavoro o argomento: dentro ci vanno note, "
                                            "liste, documenti e altre cartelle."))
            return
        # su due colonne, come i clienti di tk-clienti
        for titolo, elenco in (("Clienti", clienti), ("Altre cartelle" if clienti else "Cartelle", altre)):
            if not elenco:
                continue
            self.corpo.addWidget(titolo_sezione(titolo))
            w, cols = colonne(1, 1)
            for i, c in enumerate(elenco):
                cols[i % 2].addWidget(CardCartella(self.ctx, c))
            self.corpo.addWidget(w)


class PaginaCartella(Pagina):
    """Una cartella: contatti (se è un cliente), sottocartelle, documenti e note. Si possono trascinarci file."""

    def __init__(self, ctx, c):
        super().__init__(ctx, c.nome, indietro=True)
        self.cid = c.id
        self.setAcceptDrops(True)
        agg = pulsante("Aggiungi", None, "piu", "accento", "#ffffff")
        agg.clicked.connect(self._menu_aggiungi)
        self.azioni.addWidget(agg)
        from tknote import coppia
        self.b_preventivo = pulsante("Preventivo con tk-clienti", lambda: coppia.fai_preventivo(ctx, self.c), "doc", "",
                                     tip="Apre tk-clienti con i dati di questo cliente")
        self.b_preventivo.setVisible(c.cliente)
        self.azioni.insertWidget(0, self.b_preventivo)
        from tknote.accettazione import archivio_mezzi, cliente_di, titolo_mezzi
        # le vetture del cliente anche dalle sue sottocartelle (es. «Manutenzione veicolo»)
        self.b_mezzi = pulsante(titolo_mezzi(ctx.impostazioni),
                                lambda: archivio_mezzi(ctx, cliente_di(ctx.archivio, self.cid)), "attrezzi", "",
                                tip="L'archivio del cliente: aggiungi, cambia o togli")
        self.b_mezzi.setVisible(cliente_di(ctx.archivio, c.id) is not None)
        self.azioni.insertWidget(1, self.b_mezzi)
        from tknote.accettazione import storico_lavori
        self.b_storico = pulsante("Storico lavori", lambda: storico_lavori(ctx, cliente_di(ctx.archivio, self.cid)),
                                  "ripristina", "", tip="Tutti i lavori fatti per il cliente, con il totale")
        self.azioni.insertWidget(2, self.b_storico)
        self._storico()
        self.azioni.addWidget(mini("altro", "Modifica, sposta, elimina",
                                   lambda: azioni_cartella(ctx, self, self.c, None)))

    @property
    def c(self):
        return self.ctx.archivio.cartella(self.cid)

    def _storico(self):
        """«Storico lavori (2) · 192,97 €»: solo nella cartella di un cliente con dei lavori."""
        from tknote.accettazione import cliente_di, lavori_del_cliente
        from tknote.conto import euro
        cl = cliente_di(self.ctx.archivio, self.cid)
        l = lavori_del_cliente(self.ctx.archivio, cl.id) if cl is not None else []
        self.b_storico.setVisible(bool(l))
        if l:
            self.b_storico.setText(f"Storico lavori ({len(l)}) · {euro(sum(s.totale for _, s in l))}")

    def _menu_aggiungi(self):
        from tknote.comuni import _menu
        from tknote.modifica_foglio import nuovo_foglio
        from tknote.accettazione import accettazione, cliente_di
        ctx = self.ctx
        # il cliente anche da una sua sottocartella: lì si fa tutto come nella sua cartella
        cl = cliente_di(ctx.archivio, self.cid)
        _menu(self, ([("preventivo", "Accettazione (dati del cliente e lavori richiesti)",
                       lambda: accettazione(ctx, cl, self.cid))] if cl is not None else []) + [
            ("nota", "Nota", lambda: ctx.nuova_nota(False, self.cid)),
            ("lista", "Lista", lambda: ctx.nuova_nota(True, self.cid)),
            ("attrezzi", f"{_nome_scheda(ctx)} (righe, totale, PDF)", lambda: ctx.nuova_scheda(self.cid)),
            ("spunta", "Conto da incassare (fattura e pagamenti)", lambda: ctx.nuova_nota(False, self.cid, conto=True)),
            ("cartella", "Sottocartella", lambda: nuova_cartella(ctx, self.cid)),
            ("tabella", "Nuovo foglio Excel da compilare", lambda: nuovo_foglio(ctx, self.cid)),
            ("allegato", "Documento dal computer…", self._scegli_file),
        ], None)

    def _scegli_file(self):
        files, _ = QFileDialog.getOpenFileNames(self.ctx.finestra, "Aggiungi documenti")
        if files:
            aggiungi_documenti(self.ctx, self.cid, files)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if files:
            aggiungi_documenti(self.ctx, self.cid, files)
            e.acceptProposedAction()

    def riempi(self):
        a = self.ctx.archivio
        c = self.c
        if c is None or a.cartella_nascosta(self.cid):
            QTimer.singleShot(0, self.ctx.indietro)
            return
        self.l_titolo.setText(c.nome)
        self.b_preventivo.setVisible(c.cliente)
        from tknote.accettazione import cliente_di
        self.b_mezzi.setVisible(cliente_di(a, c.id) is not None)
        self._storico()
        percorso = a.percorso(c.padre)
        self.l_sotto.setText(" › ".join(["Cartelle"] + [x.nome for x in percorso]))
        if c.cliente and (c.telefono or c.email or c.indirizzo):
            self.corpo.addWidget(self._contatti(c))
        sotto = a.cartelle_in(self.cid)
        doc = a.documenti_in(self.cid)
        note = dati.ordina(a.note_in(self.cid), self.ctx.impostazioni.value("ordine", "modifica"))
        if not (sotto or doc or note):
            self.corpo.addWidget(StatoVuoto("cartella", "Cartella vuota",
                                            "Premi «Aggiungi» per metterci note, liste, sottocartelle e documenti. "
                                            "Puoi anche trascinare qui i file dal computer."))
            return
        if sotto:
            self.corpo.addWidget(titolo_sezione("Cartelle"))
            for s in sotto:
                self.corpo.addWidget(CardCartella(self.ctx, s))
        if doc:
            # più foto o documenti insieme: per email come allegati, oppure copiati da incollare
            from tknote.invia import invia_documenti
            r = QHBoxLayout()
            r.addWidget(titolo_sezione("Documenti"), 1)
            r.addWidget(pulsante("Invia o copia", lambda _=False, x=doc: invia_documenti(self.ctx, x, self.c.nome),
                                 "condividi", tip="Scegli i documenti e mandali tutti insieme per email"),
                        0, Qt.AlignmentFlag.AlignBottom)
            self.corpo.addLayout(r)
            for d in doc:
                self.corpo.addWidget(RigaDocumento(self.ctx, d))
        if note:
            self.corpo.addWidget(titolo_sezione("Note"))
            self.corpo.addWidget(ElencoNote(self.ctx, note, _vista_griglia(self.ctx), mostra_cartella=False))

    def _contatti(self, c):
        f = QFrame(objectName="contatto")
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        v.setSpacing(4)
        voci = []
        if c.telefono:
            voci.append(("telefono", c.telefono, "tel:" + "".join(ch for ch in c.telefono if ch.isdigit() or ch == "+")))
        if c.email:
            voci.append(("posta", c.email, "mailto:" + c.email))
        if c.indirizzo:
            voci.append(("mappa", c.indirizzo, url_mappa(c.indirizzo)))
        for icona, testo, url in voci:
            r = QHBoxLayout()
            r.setSpacing(10)
            l = QLabel()
            l.setPixmap(ic(icona, ACCENTO_SCURO, 18).pixmap(18, 18))
            r.addWidget(l)
            t = QLabel(testo)
            t.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            t.setStyleSheet("font-size:14px; font-weight:700;")
            r.addWidget(t, 1)
            r.addWidget(mini("copia", "Copia", lambda _=False, x=testo: (copia_testo(x), self.ctx.avvisa("Copiato")),
                             stile="trasp"))
            if icona == "telefono":
                from tknote.coppia import contatta
                r.addWidget(mini("esterno", "Chiama, WhatsApp o SMS", lambda _=False: contatta(self.ctx, c.telefono),
                                 stile="trasp"))
            else:
                r.addWidget(mini("esterno", {"posta": "Scrivi", "mappa": "Apri la mappa"}[icona],
                                 lambda _=False, u=url: apri_url(u), stile="trasp"))
            v.addLayout(r)
        # tutta l'intestazione insieme (nome, indirizzo con la posizione, telefono, email): per mandare una squadra
        from tknote.invia import condividi_cliente
        r = QHBoxLayout()
        r.setContentsMargins(0, 6, 0, 2)
        r.addWidget(pulsante("Condividi i dati del cliente", lambda _=False: condividi_cliente(self.ctx, self.c),
                             "condividi"))
        r.addStretch(1)
        v.addLayout(r)
        return f


# ───────────────────────── Calendario ─────────────────────────

class PaginaCalendario(Pagina):
    def vai_a_oggi(self):
        oggi = QDate.currentDate()
        self.cal.setSelectedDate(oggi)
        self.cal.setCurrentPage(oggi.year(), oggi.month())

    def __init__(self, ctx):
        super().__init__(ctx, "Calendario", scorre=False)
        self.l_sotto.setText("I promemoria delle note e le scadenze dei conti, giorno per giorno")
        riga = QHBoxLayout()
        riga.setSpacing(16)
        sinistra = QFrame(objectName="cardfissa")
        sv = QVBoxLayout(sinistra)
        sv.setContentsMargins(10, 10, 10, 10)
        from tknote.grafica import CalendarioTk
        self.cal = CalendarioTk()
        self.cal.setLocale(QLocale(QLocale.Language.Italian, QLocale.Country.Italy))
        self.cal.setMinimumSize(420, 380)
        self.cal.selectionChanged.connect(self.aggiorna)
        self.cal.currentPageChanged.connect(lambda *_: self._segna_giorni())
        sv.addWidget(self.cal)
        # torna al giorno di oggi (il calendario riparte da oggi anche a ogni apertura della sezione)
        self.b_oggi = pulsante("Oggi", self.vai_a_oggi, "calendario")
        sv.addWidget(self.b_oggi, 0, Qt.AlignmentFlag.AlignHCenter)
        sv.addStretch(1)
        sinistra.setMinimumWidth(self.cal.minimumWidth() + 22)  # mai tagliato: si stringe l'elenco a destra
        riga.addWidget(sinistra, 0)
        destra = QVBoxLayout()
        destra.setSpacing(8)
        testa = QVBoxLayout()  # uno sotto l'altro: affiancati si tagliavano nelle finestre medie
        testa.setSpacing(8)
        self.l_giorno = etichetta("", "nome")
        self.l_giorno.setStyleSheet("font-size:16px; font-weight:800;")
        self.l_giorno.setWordWrap(True)
        testa.addWidget(self.l_giorno)
        testa.addWidget(pulsante("Promemoria per questo giorno", self._nuova, "sveglia"), 0,
                        Qt.AlignmentFlag.AlignLeft)
        destra.addLayout(testa)
        from PySide6.QtWidgets import QScrollArea
        self.scroll_giorno = QScrollArea()
        self.scroll_giorno.setWidgetResizable(True)
        self.scroll_giorno.setFrameShape(QFrame.Shape.NoFrame)
        w = QWidget()
        w.setObjectName("pagina")
        self.elenco = QVBoxLayout(w)
        self.elenco.setContentsMargins(0, 0, 8, 8)
        self.elenco.setSpacing(8)
        self.scroll_giorno.setWidget(w)
        destra.addWidget(self.scroll_giorno, 1)
        riga.addLayout(destra, 1)
        self.corpo.addLayout(riga, 1)

    def _segna_giorni(self):
        # il puntino sotto i giorni con un promemoria (anche quelli ripetuti)
        anno, mese = self.cal.yearShown(), self.cal.monthShown()
        note = [n for n in self.ctx.archivio.note if n.promemoria]
        scadenze = {r.giorno for n in self.ctx.archivio.note for r in dati.rate_aperte(n)}
        import calendar
        self.cal.segna(date(anno, mese, g) for g in range(1, calendar.monthrange(anno, mese)[1] + 1)
                       if date(anno, mese, g) in scadenze or any(dati.cade_il(n, date(anno, mese, g)) for n in note))

    def aggiorna(self):
        self._segna_giorni()
        g = self.cal.selectedDate().toPython()
        oggi = date.today()
        nome = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"][g.weekday()]
        self.l_giorno.setText(("Oggi, " if g == oggi else "") + f"{nome} {g.day} {dati.MESI_LUNGHI[g.month - 1]}"
                              + (f" {g.year}" if g.year != oggi.year else ""))
        svuota(self.elenco)
        note = [n for n in self.ctx.archivio.note if dati.scade_il(n, g)]  # prima le rate, che non hanno un orario
        note += sorted((n for n in self.ctx.archivio.note if dati.cade_il(n, g) and n not in note),
                       key=lambda n: datetime.fromtimestamp(n.promemoria / 1000).time())
        if not note:
            self.elenco.addWidget(StatoVuoto("calendario", "Niente in programma",
                                             "Aggiungi un promemoria a una nota, o premi «Promemoria per questo "
                                             "giorno»."))
        for n in note:
            self.elenco.addWidget(CardNota(self.ctx, n))
        self.elenco.addStretch(1)
        self.sporca = False

    def _nuova(self):
        g = self.cal.selectedDate().toPython()
        q = datetime(g.year, g.month, g.day, 9, 0)
        self.ctx.nuova_nota(False, None, int(q.timestamp() * 1000))


# ───────────────────────── Cerca ─────────────────────────

class PaginaCerca(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, "Cerca")
        self.campo = QLineEdit()
        self.campo.setPlaceholderText("Cerca in note, liste, cartelle, clienti e documenti…")
        self.campo.setClearButtonEnabled(True)
        self.campo.setMinimumHeight(44)
        self.campo.addAction(ic("cerca", "#64748b", 18), QLineEdit.ActionPosition.LeadingPosition)
        self.campo.setStyleSheet("font-size:15px; background:#fff;")
        self._attesa = QTimer(self, singleShot=True, interval=200, timeout=self.aggiorna)
        self.campo.textChanged.connect(lambda: self._attesa.start())
        self.layout().insertWidget(1, self.campo)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.campo.setFocus)

    def riempi(self):
        q = self.campo.text().strip().lower()
        a = self.ctx.archivio
        if not q:
            self.l_sotto.setText("")
            self.corpo.addWidget(StatoVuoto("cerca", "Cosa cerchi?",
                                            "Scrivi una parola, un nome, un numero di telefono o un indirizzo."))
            return
        parole = q.split()

        def trova(*testi):
            t = " ".join(x for x in testi if x).lower()
            return all(p in t for p in parole)
        cartelle = sorted((c for c in a.cartelle if c.cestinata == 0 and
                           trova(c.nome, c.telefono, c.email, c.indirizzo)), key=lambda c: c.nome.lower())
        note = dati.ordina([n for n in a.note + a.archiviate
                            if trova(n.titolo, "" if n.protetta else n.come_testo)], "modifica")
        doc = sorted((d for d in a.documenti if trova(d.nome)), key=lambda d: d.nome.lower())
        tot = len(cartelle) + len(note) + len(doc)
        self.l_sotto.setText("Nessun risultato" if not tot else quanti(tot, "risultato", "risultati"))
        if not tot:
            self.corpo.addWidget(StatoVuoto("cerca", "Nessun risultato", f"Niente contiene «{q}»."))
            return
        if cartelle:
            self.corpo.addWidget(titolo_sezione("Cartelle e clienti"))
            for c in cartelle:
                self.corpo.addWidget(CardCartella(self.ctx, c))
        if doc:
            self.corpo.addWidget(titolo_sezione("Documenti"))
            for d in doc:
                self.corpo.addWidget(RigaDocumento(self.ctx, d))
        if note:
            self.corpo.addWidget(titolo_sezione("Note"))
            self.corpo.addWidget(ElencoNote(self.ctx, note, False))


# ───────────────────────── Archivio e Cestino ─────────────────────────

class PaginaArchivio(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, "Archivio")

    def riempi(self):
        note = dati.ordina(self.ctx.archivio.archiviate, self.ctx.impostazioni.value("ordine", "modifica"))
        self.l_sotto.setText("Note messe da parte" if not note else quanti(len(note), "nota", "note"))
        if not note:
            self.corpo.addWidget(StatoVuoto("archivio", "Archivio vuoto", "Qui trovi le note che archivi."))
            return
        self.corpo.addWidget(ElencoNote(self.ctx, note, _vista_griglia(self.ctx)))


class PaginaCestino(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, "Cestino")
        self.b_svuota = pulsante("Svuota", self._svuota, "cestino", colore_icona="#dc2626")
        self.azioni.addWidget(self.b_svuota)

    def _svuota(self):
        a = self.ctx.archivio
        if any(isinstance(o, Nota) and o.protetta for o in a.cestino) and \
                not chiedi_pin(self.ctx.finestra, self.ctx.sicurezza, "Note protette"):
            return
        if conferma(self.ctx.finestra, "Svuotare il cestino?", "Quello che c'è nel cestino non si potrà più "
                                                               "recuperare.", "Svuota", "cestino"):
            a.svuota_cestino()

    def riempi(self):
        a = self.ctx.archivio
        tutto = a.cestino
        self.b_svuota.setVisible(bool(tutto))
        self.l_sotto.setText("Recupera quello che hai eliminato" if not tutto else quanti(len(tutto), "elemento",
                                                                                         "elementi"))
        if not tutto:
            self.corpo.addWidget(StatoVuoto("cestino", "Cestino vuoto", "Qui trovi quello che elimini."))
            return
        for o in tutto:
            self.corpo.addWidget(self._riga(o))

    def _riga(self, o):
        f = QFrame(objectName="cardfissa")
        h = QHBoxLayout(f)
        h.setContentsMargins(12, 9, 10, 9)
        h.setSpacing(12)
        if isinstance(o, Cartella):
            icona, colore, nome = ("persona" if o.cliente else "cartella"), colore_nota(o.colore)[2], o.nome
        elif isinstance(o, Nota):
            icona, colore, nome = ("lista" if o.lista else "nota"), colore_nota(o.colore)[2], o.nome_visibile
        else:
            from tknote.grafica import ASPETTO_DOC
            (icona, colore), nome = ASPETTO_DOC[o.tipo], o.nome
        h.addWidget(riquadro_icona(icona, colore, 40))
        col = QVBoxLayout()
        col.setSpacing(1)
        l = QLabel(nome)
        l.setObjectName("nome")
        l.setTextFormat(Qt.TextFormat.PlainText)
        col.addWidget(l)
        col.addWidget(etichetta(f"Eliminato: {dati.data_breve(dati.quando_cestinato(o))}", "piccolo"))
        h.addLayout(col, 1)
        h.addWidget(pulsante("Ripristina", lambda _=False, x=o: self._ripristina(x), "ripristina"))
        h.addWidget(mini("cestino", "Elimina per sempre", lambda _=False, x=o: self._elimina(x), "#dc2626"))
        return f

    def _ripristina(self, o):
        if not self.ctx.archivio.ripristina(o):
            avviso(self.ctx.finestra, "Prima ripristina la cartella che conteneva questo documento.")
        else:
            self.ctx.avvisa("Ripristinato")

    def _elimina(self, o):
        if isinstance(o, Nota) and o.protetta and not chiedi_pin(self.ctx.finestra, self.ctx.sicurezza):
            return
        nome = o.nome if not isinstance(o, Nota) else o.nome_visibile
        testo = (f"«{nome}» e tutto quello che contiene non si potranno più recuperare." if isinstance(o, Cartella)
                 else f"«{nome}» non si potrà più recuperare.")
        if conferma(self.ctx.finestra, "Eliminare per sempre?", testo, "Elimina", "cestino"):
            self.ctx.archivio.elimina(o)


# ───────────────────────── Impostazioni ─────────────────────────

def _nome_scheda(ctx):
    """Come chiamare le schede nei menu: col nome del settore o, quando c'è da scegliere, in generale."""
    if ctx.archivio.preferite:
        return "Scheda lavori"
    from tknote.scheda_ui import modello_scelto
    m = modello_scelto(ctx.impostazioni)
    return m.nome_scheda if m else "Scheda lavori"


class PaginaImpostazioni(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, "Impostazioni")
        self.l_sotto.setText("Sincronizzazione, PIN e copie di sicurezza")
        ctx.regista.cambiato.connect(self._regista_cambiato)

    def _regista_cambiato(self):
        if self.isVisible():
            self.aggiorna()

    def _card(self, colonna, titolo, icona, testo=None):
        """Card con titolo e icona (come in tk-clienti); restituisce il layout interno."""
        k, v = card()
        v.addLayout(titolo_card(titolo, icona))
        if testo:
            v.addWidget(descrizione(testo))
        colonna.addWidget(k)
        return v

    def _voce(self, lay, icona, titolo, sotto, f=None, destra=None, colore=None):
        w = Cliccabile("voceimp") if f else QWidget()
        w.setStyleSheet("QFrame#voceimp { border-radius:10px; background:transparent; }"
                        " QFrame#voceimp:hover { background:#f1f5f9; }")
        h = QHBoxLayout(w)
        h.setContentsMargins(4, 6, 6, 6)
        h.setSpacing(12)
        h.addWidget(riquadro_icona(icona, colore or ACCENTO_SCURO, 34))
        col = QVBoxLayout()
        col.setSpacing(1)
        t = etichetta(titolo, "nome")
        col.addWidget(t)
        if sotto:
            col.addWidget(etichetta(sotto, "piccolo", True))
        h.addLayout(col, 1)
        if destra is not None:
            h.addWidget(destra)
        if f:
            w.clic.connect(f)
        lay.addWidget(w)
        return w

    def riempi(self):
        ctx = self.ctx
        imp, sic, reg = ctx.impostazioni, ctx.sicurezza, ctx.regista
        w, (sx, dx) = colonne(1, 1)
        self.corpo.addWidget(w)
        # Google Drive (uguale a tk-clienti)
        v = self._card(sx, "Google Drive", "nuvola")
        if not reg.attiva:
            v.addWidget(descrizione("Le tue note uguali su tutti i computer e i telefoni, e al sicuro se cambi computer. "
                                    "Si sincronizzano da sole."))
            v.addWidget(pulsante("Collega Google Drive", self._collega, "nuvola", "accento", "#ffffff"))
        else:
            v.addWidget(descrizione("Note, liste, cartelle e documenti si sincronizzano da soli."))
            if imp.value("drive_account", ""):
                v.addWidget(info_riga("Account", imp.value("drive_account")))
            from tknote import cartella_drive
            v.addWidget(info_riga("Cartella", cartella_drive.nome_cartella(imp)))
            v.addWidget(info_riga("Stato", "Sto sincronizzando…" if reg.in_corso else (reg.esito or "—")))
            ultima = int(imp.value("ultima_sync", 0) or 0)
            v.addWidget(info_riga("Ultima volta", nuvola.data_ora_coppia(ultima) if ultima else "—"))
            altri, ultimo = int(imp.value("altri", -1)), int(imp.value("ultimo_altri", 0) or 0)
            v.addWidget(info_riga("Altri dispositivi", "—" if altri < 0 else
                                  "nessuno: collega gli altri con la stessa email" if altri == 0 else
                                  f"{altri}" + (f", ultimo invio {nuvola.data_ora_coppia(ultimo)}" if ultimo else "")))
            if reg.esito.startswith("Ricollega"):
                v.addWidget(pulsante("Ricollega Google Drive", self._collega, "esci", "accento", "#ffffff"))
            b = QHBoxLayout()
            b.setSpacing(8)
            b.addWidget(pulsante("Sincronizza adesso", reg.subito, "aggiorna", "accento", "#ffffff",
                                 "Sincronizza adesso (F5)"))
            b.addWidget(pulsante("Scollega", self._scollega, "chiudi", ""))
            v.addLayout(b)
            v.addWidget(pulsante("Scegli la cartella", lambda: cartella_drive.scegli_cartella(ctx.finestra), "cartella", ""))
            v.addWidget(pulsante("Scollega e cancella i dati su Google Drive", lambda: self._scollega(True), "cestino",
                                 "", ROSSO))
            if reg.in_corso:
                for x in v.parentWidget().findChildren(QWidget):
                    if hasattr(x, "clicked"):
                        x.setEnabled(False)
        # In coppia con tk-clienti (uguale a tk-note in tk-clienti)
        from tknote.coppia import card_in_coppia
        sx.addWidget(card_in_coppia(ctx))
        # Le tue note
        v = self._card(sx, "Le tue note", "griglia")
        vista = QComboBox()
        vista.addItem("In righe", "righe")
        vista.addItem("In griglia", "griglia")
        vista.setCurrentIndex(1 if imp.value("vista", "righe") == "griglia" else 0)
        vista.currentIndexChanged.connect(lambda: (imp.setValue("vista", vista.currentData()), ctx.aggiorna_tutto()))
        self._voce(v, "griglia", "Come mostrare le note", None, destra=vista)
        colore = QComboBox()
        for i, (nome, _, striscia) in enumerate(COLORI_NOTA):
            colore.addItem(_pallino(striscia), nome, i)
        colore.setCurrentIndex(int(imp.value("colore_nuove", 2)))
        colore.currentIndexChanged.connect(lambda: imp.setValue("colore_nuove", colore.currentData()))
        self._voce(v, "colore", "Colore delle note nuove", None, destra=colore)
        # Schede lavori
        from tknote.scheda import MODELLI_PRONTI, Modello
        from tknote.scheda_ui import modello_scelto
        v = self._card(dx, "Schede lavori", "attrezzi", "Le schede dei lavori con i campi del tuo settore, da stampare "
                                                         "o mandare in PDF.")
        m = modello_scelto(imp)
        self._voce(v, "attrezzi", f"Settore: {m.settore if m else 'da scegliere'}",
                   "I campi già pronti per le schede nuove", self._settore)
        from tknote.accettazione import la_tua_attivita
        from tknote.campi_cliente import leggi_intestazione
        nome_att = leggi_intestazione(imp).get("ragioneSociale") or "Intestazione delle stampe da compilare"
        self._voce(v, "valigetta", "La tua attività", nome_att, lambda: la_tua_attivita(self.ctx) and self.aggiorna())
        self._voce(v, "modifica", "Campi del settore", " · ".join([m.nome_scheda] + m.campi) if m else None,
                   self._campi_settore)
        iva = QComboBox()
        for x in (22, 10, 5, 4, 0):
            iva.addItem(f"{x}%" if x else "Senza IVA", float(x))
        k = iva.findData(float(imp.value("iva_righe", 22)))
        iva.setCurrentIndex(k if k >= 0 else 0)
        iva.currentIndexChanged.connect(lambda: self._iva_righe(iva.currentData()))
        self._voce(v, "percentuale", "IVA sulle righe nuove", "La riga la può cambiare, come lo sconto", destra=iva)
        self._voce(v, "preventivo", "Schede preferite", " · ".join(x.nome_scheda for x in self.ctx.archivio.preferite)
                   or "I tuoi campi, salvati con il nome che vuoi", self._preferite)
        if m and any(x.id == m.id for x in Modello.leggi(imp.value("modelli_personali", "[]"))):
            pronto = any(p.id == m.id for p in MODELLI_PRONTI)
            self._voce(v, "ripristina", "Rimetti i campi di serie" if pronto else "Elimina questo settore", None,
                       self._togli_settore, colore="#64748b")
        # Sicurezza
        v = self._card(dx, "Sicurezza", "lucchetto", "Un PIN protegge le note che scegli tu.")
        self._voce(v, "pin", "Cambia PIN" if sic.ha_pin else "Imposta un PIN", "Serve per proteggere le note",
                   self._imposta_pin)
        if sic.ha_pin:
            casella = QCheckBox()
            casella.setChecked(bool(imp.value("pin_apertura", False)))
            casella.toggled.connect(self._pin_apertura)
            self._voce(v, "lucchetto", "Chiedi il PIN all'apertura di tk-note", None, destra=casella)
            self._voce(v, "lucchetto-aperto", "Togli il PIN", None, self._togli_pin, colore="#64748b")
        # Copia di sicurezza
        v = self._card(dx, "Copia di sicurezza", "salva")
        self._voce(v, "salva", "Crea una copia", "Un file con tutto: note, cartelle e documenti. Chi ha il file può "
                                                 "leggerlo, anche le note protette.", self._copia)
        self._voce(v, "ripristina", "Rimetti una copia", "Sostituisce quello che c'è su questo computer con una copia "
                                                         "fatta qui o sul telefono.", self._ripristina)

    # ── azioni ──
    def _iva_righe(self, x):
        from tknote.scheda import IVA_RIGHE
        self.ctx.impostazioni.setValue("iva_righe", x)
        IVA_RIGHE["nuove"] = float(x)

    def _settore(self):
        from tknote.scheda_ui import scegli_settore
        scegli_settore(self.ctx)
        self.aggiorna()

    def _campi_settore(self):
        from tknote.scheda_ui import finestra_modello, modello_scelto, scegli_settore
        m = modello_scelto(self.ctx.impostazioni) or scegli_settore(self.ctx)
        if m is not None:
            finestra_modello(self.ctx, m)
        self.aggiorna()

    def _preferite(self):
        from tknote.scheda_ui import schede_preferite
        schede_preferite(self.ctx)
        self.aggiorna()

    def _togli_settore(self):
        from tknote.scheda import MODELLI_PRONTI
        from tknote.scheda_ui import modello_scelto, togli_modello
        imp = self.ctx.impostazioni
        m = modello_scelto(imp)
        pronto = any(p.id == m.id for p in MODELLI_PRONTI)
        if not conferma(self.ctx.finestra, "Rimettere i campi di serie?" if pronto else "Eliminare questo settore?",
                        "Le schede già fatte restano come sono.", "Rimetti" if pronto else "Elimina"):
            return
        togli_modello(imp, m.id)
        if not pronto:
            imp.setValue("settore", "generico")
        self.aggiorna()

    def _imposta_pin(self):
        sic = self.ctx.sicurezza
        if sic.ha_pin and not chiedi_pin(self.ctx.finestra, sic, "Cambia PIN"):
            return
        if imposta_pin(self.ctx.finestra, sic):
            self.ctx.avvisa("PIN salvato")
            self.aggiorna()

    def _pin_apertura(self, si):
        if not chiedi_pin(self.ctx.finestra, self.ctx.sicurezza, "Scrivi il PIN"):
            self.aggiorna()
            return
        self.ctx.impostazioni.setValue("pin_apertura", si)

    def _togli_pin(self):
        a = self.ctx.archivio
        if any(n.protetta for n in a.tutte_note):
            avviso(self.ctx.finestra, "Prima togli la protezione alle note protette.")
            return
        if not chiedi_pin(self.ctx.finestra, self.ctx.sicurezza, "Togli il PIN"):
            return
        self.ctx.sicurezza.rimuovi()
        self.ctx.impostazioni.setValue("pin_apertura", False)
        self.aggiorna()

    def _copia(self):
        sic = self.ctx.sicurezza
        if sic.ha_pin and not chiedi_pin(self.ctx.finestra, sic, "Copia di sicurezza"):
            return
        d = datetime.now()
        nome = f"tk-note-{d.year}-{d.month:02d}-{d.day:02d}.zip"
        dest, _ = QFileDialog.getSaveFileName(self.ctx.finestra, "Crea una copia",
                                              os.path.join(os.path.expanduser("~"), nome), "Copia di tk-note (*.zip)")
        if not dest:
            return
        try:
            self.ctx.archivio.crea_copia(dest)
            self.ctx.avvisa("Copia creata")
        except Exception:
            avviso(self.ctx.finestra, "Copia non riuscita: controlla che la cartella scelta si possa scrivere.")

    def _ripristina(self):
        ctx = self.ctx
        if ctx.sicurezza.ha_pin and not chiedi_pin(ctx.finestra, ctx.sicurezza, "Rimetti una copia"):
            return
        f, _ = QFileDialog.getOpenFileName(ctx.finestra, "Rimetti una copia", os.path.expanduser("~"),
                                           "Copia di tk-note (*.zip)")
        if not f:
            return
        if not conferma(ctx.finestra, "Rimettere questa copia?",
                        f"Tutte le note, le cartelle e i documenti di questo computer vengono sostituiti da quelli di "
                        f"«{os.path.basename(f)}». Non si può annullare.", "Sostituisci"):
            return
        if ctx.regista.in_corso:
            avviso(ctx.finestra, "Sto sincronizzando: riprova fra poco.")
            return
        try:
            ctx.archivio.ripristina_copia(f)
            ctx.avvisa("Copia rimessa")
        except ValueError as e:
            avviso(ctx.finestra, str(e) or "Non sono riuscito a rimettere la copia.")
        except Exception:
            avviso(ctx.finestra, "Non sono riuscito a rimettere la copia.")

    def _collega(self):
        self.ctx.finestra.collega_drive()

    def _scollega(self, cancella=False):
        self.ctx.finestra.scollega_drive(cancella)
