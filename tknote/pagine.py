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
from tknote.sincro import RICOLLEGA
from tknote.grafica import ROSSO
from tknote.link import url_mappa
from tknote.lingua import LINGUA, QT, T, giorno_mese, mostra


def _vista_griglia(ctx):
    return ctx.impostazioni.value("vista", "righe") == "griglia"


# ───────────────────────── Note ─────────────────────────

class PaginaNote(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Note"))
        self.filtro = None  # colore scelto, None = tutte
        self.solo_oggi = True  # all'apertura solo le note di oggi (se ce ne sono); «Tutte le note» mostra il resto
        self.ordine = QComboBox()
        for k, t in dati.ORDINI:
            self.ordine.addItem(t, k)
        i = self.ordine.findData(ctx.impostazioni.value("ordine", "modifica"))
        self.ordine.setCurrentIndex(max(0, i))
        self.ordine.currentIndexChanged.connect(self._cambia_ordine)
        # l'Archivio a portata di mano anche qui, come nell'app (oltre che nel menu a sinistra)
        self.b_archivio = pulsante(T("Archivio"), lambda: ctx.sezione("archivio"), "archivio")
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
            p(T("Oggi ({0})", n_oggi), "oggi", ACCENTO_SCURO)
        p(T("Tutte"), None)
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
        self.b_archivio.setText(T("Archivio ({0})", n_arch) if n_arch else T("Archivio"))
        g = date.today()
        n_oggi = len([n for n in tutte + a.archiviate if dati.cade_il(n, g)])
        if self.solo_oggi and n_oggi:
            # all'apertura: solo gli appuntamenti di oggi
            svuota(self.pastiglie)
            self.l_sotto.setText(T("Oggi: {0}", quanti(n_oggi, "appuntamento", "appuntamenti")))
            self.corpo.addWidget(riquadro_oggi(self.ctx, tutte + a.archiviate))
            r = QHBoxLayout()
            r.addWidget(pulsante(T("Tutte le note ({0})", len(tutte)), self.tutte, "nota"))
            r.addStretch(1)
            self.corpo.addLayout(r)
            return
        self._pastiglie(tutte, n_oggi)
        note = dati.ordina([n for n in tutte if self.filtro is None or n.colore == self.filtro],
                           self.ctx.impostazioni.value("ordine", "modifica"))
        self.l_sotto.setText(quanti(len(tutte), "nota", "note"))
        if not tutte:
            self.corpo.addWidget(StatoVuoto("nota", T("Nessuna nota"), T("Crea la prima con «Nuova nota» o «Nuova lista» "
                                                                    "qui in alto (Ctrl+N).")))
            return
        self.corpo.addWidget(ElencoNote(self.ctx, note, _vista_griglia(self.ctx)))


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
    t = QLabel(T("Oggi"))
    t.setStyleSheet(f"color:{NAVY}; font-size:16px; font-weight:800; background:transparent; border:none;")
    h.addWidget(t)
    d = QLabel(giorno_mese(g, settimana=True))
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
    if dialogo_cartella(ctx.finestra, c, T("Nuovo cliente") if cliente else T("Nuova cartella"), ctx.impostazioni):
        ctx.archivio.salva_cartella(c)
        return c
    return None


class PaginaCartelle(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Cartelle"))
        from tknote.accettazione import accettazione, scheda_di_un_cliente, _vetture
        self.azioni.addWidget(pulsante(T("Accettazione"), lambda: accettazione(ctx), "preventivo",
                                       tip=T("Arriva un cliente: i suoi dati e i lavori richiesti, la cartella nasce da sola")))
        # dritti alla scheda dei lavori («Manutenzione auto» per l'officina), senza passare dalla cartella del cliente
        self.b_scheda = pulsante(_nome_scheda(ctx), lambda: scheda_di_un_cliente(ctx), "attrezzi",
                                 tip=T("La scheda dei lavori: scegli il cliente e la sua vettura")
                                 if _vetture(ctx.impostazioni) else T("La scheda dei lavori di un cliente"))
        self.azioni.addWidget(self.b_scheda)
        self.azioni.addWidget(pulsante(T("Nuovo cliente"), lambda: nuova_cartella(ctx, cliente=True), "persona"))
        self.azioni.addWidget(pulsante(T("Nuova cartella"), lambda: nuova_cartella(ctx), "cartella", "accento", "#ffffff"))

    def riempi(self):
        a = self.ctx.archivio
        # il settore si cambia dalle Impostazioni; un nome lungo scritto a mano spingerebbe fuori gli altri tasti
        nome = _nome_scheda(self.ctx)
        self.b_scheda.setText(nome if len(nome) <= 24 else T("Scheda lavori"))
        radice = a.cartelle_in(None)
        clienti = [c for c in radice if c.cliente]
        altre = [c for c in radice if not c.cliente]
        self.l_sotto.setText(quanti(len(a.cartelle), "cartella", "cartelle"))
        if not radice:
            self.corpo.addWidget(StatoVuoto("cartella", T("Nessuna cartella"),
                                            T("Una cartella per ogni cliente, lavoro o argomento: dentro ci vanno note, "
                                            "liste, documenti e altre cartelle.")))
            return
        # su due colonne, come i clienti di tk-clienti
        for titolo, elenco in ((T("Clienti"), clienti), (T("Altre cartelle") if clienti else T("Cartelle"), altre)):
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
        agg = pulsante(T("Aggiungi"), None, "piu", "accento", "#ffffff")
        agg.clicked.connect(self._menu_aggiungi)
        self.azioni.addWidget(agg)
        from tknote import coppia
        self.b_preventivo = pulsante(T("Preventivo con tk-clienti"), lambda: coppia.fai_preventivo(ctx, self.c), "doc", "",
                                     tip=T("Apre tk-clienti con i dati di questo cliente"))
        self.b_preventivo.setVisible(c.cliente)
        self.azioni.insertWidget(0, self.b_preventivo)
        from tknote.accettazione import archivio_mezzi, cliente_di, titolo_mezzi
        # le vetture del cliente anche dalle sue sottocartelle (es. «Manutenzione veicolo»)
        self.b_mezzi = pulsante(titolo_mezzi(ctx.impostazioni),
                                lambda: archivio_mezzi(ctx, cliente_di(ctx.archivio, self.cid)), "attrezzi", "",
                                tip=T("L'archivio del cliente: aggiungi, cambia o togli"))
        self.b_mezzi.setVisible(cliente_di(ctx.archivio, c.id) is not None)
        self.azioni.insertWidget(1, self.b_mezzi)
        self.azioni.addWidget(mini("altro", T("Modifica, sposta, elimina"),
                                   lambda: azioni_cartella(ctx, self, self.c, None)))

    @property
    def c(self):
        return self.ctx.archivio.cartella(self.cid)

    def _menu_aggiungi(self):
        from tknote.comuni import _menu
        from tknote.modifica_foglio import nuovo_foglio
        from tknote.accettazione import accettazione, cliente_di
        ctx = self.ctx
        # il cliente anche da una sua sottocartella: lì si fa tutto come nella sua cartella
        cl = cliente_di(ctx.archivio, self.cid)
        _menu(self, ([("preventivo", T("Accettazione (dati del cliente e lavori richiesti)"),
                       lambda: accettazione(ctx, cl, self.cid))] if cl is not None else []) + [
            ("nota", T("Nota"), lambda: ctx.nuova_nota(False, self.cid)),
            ("lista", T("Lista"), lambda: ctx.nuova_nota(True, self.cid)),
            ("attrezzi", T("{0} (righe, totale, PDF)", _nome_scheda(ctx)), lambda: ctx.nuova_scheda(self.cid)),
            ("spunta", T("Conto da incassare (fattura e pagamenti)"), lambda: ctx.nuova_nota(False, self.cid, conto=True)),
            ("cartella", T("Sottocartella"), lambda: nuova_cartella(ctx, self.cid)),
            ("tabella", T("Nuovo foglio Excel da compilare"), lambda: nuovo_foglio(ctx, self.cid)),
            ("allegato", T("Documento dal computer…"), self._scegli_file),
        ], None)

    def _scegli_file(self):
        files, _ = QFileDialog.getOpenFileNames(self.ctx.finestra, T("Aggiungi documenti"))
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
        percorso = a.percorso(c.padre)
        self.l_sotto.setText(" › ".join([T("Cartelle")] + [x.nome for x in percorso]))
        if c.cliente and (c.telefono or c.email or c.indirizzo):
            self.corpo.addWidget(self._contatti(c))
        sotto = a.cartelle_in(self.cid)
        doc = a.documenti_in(self.cid)
        note = dati.ordina(a.note_in(self.cid), self.ctx.impostazioni.value("ordine", "modifica"))
        if not (sotto or doc or note):
            self.corpo.addWidget(StatoVuoto("cartella", T("Cartella vuota"),
                                            T("Premi «Aggiungi» per metterci note, liste, sottocartelle e documenti. "
                                            "Puoi anche trascinare qui i file dal computer.")))
            return
        if sotto:
            self.corpo.addWidget(titolo_sezione(T("Cartelle")))
            for s in sotto:
                self.corpo.addWidget(CardCartella(self.ctx, s))
        if doc:
            # più foto o documenti insieme: per email come allegati, oppure copiati da incollare
            from tknote.invia import invia_documenti
            r = QHBoxLayout()
            r.addWidget(titolo_sezione(T("Documenti")), 1)
            r.addWidget(pulsante(T("Invia o copia"), lambda _=False, x=doc: invia_documenti(self.ctx, x, self.c.nome),
                                 "condividi", tip=T("Scegli i documenti e mandali tutti insieme per email")),
                        0, Qt.AlignmentFlag.AlignBottom)
            self.corpo.addLayout(r)
            for d in doc:
                self.corpo.addWidget(RigaDocumento(self.ctx, d))
        if note:
            self.corpo.addWidget(titolo_sezione(T("Note")))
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
            r.addWidget(mini("copia", T("Copia"), lambda _=False, x=testo: (copia_testo(x), self.ctx.avvisa(T("Copiato"))),
                             stile="trasp"))
            if icona == "telefono":
                from tknote.coppia import contatta
                r.addWidget(mini("esterno", T("Chiama, WhatsApp o SMS"), lambda _=False: contatta(self.ctx, c.telefono),
                                 stile="trasp"))
            else:
                r.addWidget(mini("esterno", {"posta": T("Scrivi"), "mappa": T("Apri la mappa")}[icona],
                                 lambda _=False, u=url: apri_url(u), stile="trasp"))
            v.addLayout(r)
        # tutta l'intestazione insieme (nome, indirizzo con la posizione, telefono, email): per mandare una squadra
        from tknote.invia import condividi_cliente
        r = QHBoxLayout()
        r.setContentsMargins(0, 6, 0, 2)
        r.addWidget(pulsante(T("Condividi i dati del cliente"), lambda _=False: condividi_cliente(self.ctx, self.c),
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
        super().__init__(ctx, T("Calendario"), scorre=False)
        self.l_sotto.setText(T("I promemoria delle note e le scadenze dei conti, giorno per giorno"))
        riga = QHBoxLayout()
        riga.setSpacing(16)
        sinistra = QFrame(objectName="cardfissa")
        sv = QVBoxLayout(sinistra)
        sv.setContentsMargins(10, 10, 10, 10)
        from tknote.grafica import CalendarioTk
        self.cal = CalendarioTk()
        self.cal.setLocale(QLocale(QT[LINGUA]))
        self.cal.setMinimumSize(420, 380)
        self.cal.selectionChanged.connect(self.aggiorna)
        self.cal.currentPageChanged.connect(lambda *_: self._segna_giorni())
        sv.addWidget(self.cal)
        # torna al giorno di oggi (il calendario riparte da oggi anche a ogni apertura della sezione)
        self.b_oggi = pulsante(T("Oggi"), self.vai_a_oggi, "calendario")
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
        testa.addWidget(pulsante(T("Promemoria per questo giorno"), self._nuova, "sveglia"), 0,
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
        nome = giorno_mese(g, anno=g.year != oggi.year, settimana=True)
        self.l_giorno.setText(T("Oggi, {0}", nome) if g == oggi else nome)
        svuota(self.elenco)
        note = [n for n in self.ctx.archivio.note if dati.scade_il(n, g)]  # prima le rate, che non hanno un orario
        note += sorted((n for n in self.ctx.archivio.note if dati.cade_il(n, g) and n not in note),
                       key=lambda n: datetime.fromtimestamp(n.promemoria / 1000).time())
        if not note:
            self.elenco.addWidget(StatoVuoto("calendario", T("Niente in programma"),
                                             T("Aggiungi un promemoria a una nota, o premi «Promemoria per questo "
                                             "giorno».")))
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
        super().__init__(ctx, T("Cerca"))
        self.campo = QLineEdit()
        self.campo.setPlaceholderText(T("Cerca in note, liste, cartelle, clienti e documenti…"))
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
            self.corpo.addWidget(StatoVuoto("cerca", T("Cosa cerchi?"),
                                            T("Scrivi una parola, un nome, un numero di telefono o un indirizzo.")))
            return
        parole = q.split()

        def trova(*testi):
            t = " ".join(x for x in testi if x).lower()
            return all(p in t for p in parole)
        cartelle = sorted((c for c in a.cartelle if c.cestinata == 0 and
                           trova(c.nome, c.telefono, c.email, c.indirizzo)), key=lambda c: c.nome.lower())
        note = dati.ordina([n for n in a.note + a.archiviate
                            if trova(n.titolo, "" if n.protetta else n.come_testo, "" if n.protetta else n.testo_mostrato)], "modifica")
        doc = sorted((d for d in a.documenti if trova(d.nome)), key=lambda d: d.nome.lower())
        tot = len(cartelle) + len(note) + len(doc)
        self.l_sotto.setText(T("Nessun risultato") if not tot else quanti(tot, "risultato", "risultati"))
        if not tot:
            self.corpo.addWidget(StatoVuoto("cerca", T("Nessun risultato"), T("Niente contiene «{0}».", q)))
            return
        if cartelle:
            self.corpo.addWidget(titolo_sezione(T("Cartelle e clienti")))
            for c in cartelle:
                self.corpo.addWidget(CardCartella(self.ctx, c))
        if doc:
            self.corpo.addWidget(titolo_sezione(T("Documenti")))
            for d in doc:
                self.corpo.addWidget(RigaDocumento(self.ctx, d))
        if note:
            self.corpo.addWidget(titolo_sezione(T("Note")))
            self.corpo.addWidget(ElencoNote(self.ctx, note, False))


# ───────────────────────── Archivio e Cestino ─────────────────────────

class PaginaArchivio(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Archivio"))

    def riempi(self):
        note = dati.ordina(self.ctx.archivio.archiviate, self.ctx.impostazioni.value("ordine", "modifica"))
        self.l_sotto.setText(T("Note messe da parte") if not note else quanti(len(note), "nota", "note"))
        if not note:
            self.corpo.addWidget(StatoVuoto("archivio", T("Archivio vuoto"), T("Qui trovi le note che archivi.")))
            return
        self.corpo.addWidget(ElencoNote(self.ctx, note, _vista_griglia(self.ctx)))


class PaginaCestino(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Cestino"))
        self.b_svuota = pulsante(T("Svuota"), self._svuota, "cestino", colore_icona="#dc2626")
        self.azioni.addWidget(self.b_svuota)

    def _svuota(self):
        a = self.ctx.archivio
        if any(isinstance(o, Nota) and o.protetta for o in a.cestino) and \
                not chiedi_pin(self.ctx.finestra, self.ctx.sicurezza, T("Note protette")):
            return
        if conferma(self.ctx.finestra, T("Svuotare il cestino?"), T("Quello che c'è nel cestino non si potrà più "
                                                               "recuperare."), T("Svuota"), "cestino"):
            a.svuota_cestino()

    def riempi(self):
        a = self.ctx.archivio
        tutto = a.cestino
        self.b_svuota.setVisible(bool(tutto))
        self.l_sotto.setText(T("Recupera quello che hai eliminato") if not tutto else quanti(len(tutto), "elemento",
                                                                                         "elementi"))
        if not tutto:
            self.corpo.addWidget(StatoVuoto("cestino", T("Cestino vuoto"), T("Qui trovi quello che elimini.")))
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
        col.addWidget(etichetta(T("Eliminato: {0}", dati.data_breve(dati.quando_cestinato(o))), "piccolo"))
        h.addLayout(col, 1)
        h.addWidget(pulsante(T("Ripristina"), lambda _=False, x=o: self._ripristina(x), "ripristina"))
        h.addWidget(mini("cestino", T("Elimina per sempre"), lambda _=False, x=o: self._elimina(x), "#dc2626"))
        return f

    def _ripristina(self, o):
        if not self.ctx.archivio.ripristina(o):
            avviso(self.ctx.finestra, T("Prima ripristina la cartella che conteneva questo documento."))
        else:
            self.ctx.avvisa(T("Ripristinato"))

    def _elimina(self, o):
        if isinstance(o, Nota) and o.protetta and not chiedi_pin(self.ctx.finestra, self.ctx.sicurezza):
            return
        nome = o.nome if not isinstance(o, Nota) else o.nome_visibile
        testo = (T("«{0}» e tutto quello che contiene non si potranno più recuperare.", nome) if isinstance(o, Cartella)
                 else T("«{0}» non si potrà più recuperare.", nome))
        if conferma(self.ctx.finestra, T("Eliminare per sempre?"), testo, T("Elimina"), "cestino"):
            self.ctx.archivio.elimina(o)


# ───────────────────────── Impostazioni ─────────────────────────

def _nome_scheda(ctx):
    from tknote.scheda_ui import modello_scelto
    m = modello_scelto(ctx.impostazioni)
    return mostra(m.nome_scheda) if m else T("Scheda lavori")


class PaginaImpostazioni(Pagina):
    def __init__(self, ctx):
        super().__init__(ctx, T("Impostazioni"))
        self.l_sotto.setText(T("Sincronizzazione, PIN e copie di sicurezza"))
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
            v.addWidget(descrizione(T("Le tue note uguali su tutti i computer e i telefoni, e al sicuro se cambi computer. "
                                    "Si sincronizzano da sole.")))
            v.addWidget(pulsante(T("Collega Google Drive"), self._collega, "nuvola", "accento", "#ffffff"))
        else:
            v.addWidget(descrizione(T("Note, liste, cartelle e documenti si sincronizzano da soli.")))
            if imp.value("drive_account", ""):
                v.addWidget(info_riga(T("Account"), imp.value("drive_account")))
            from tknote import cartella_drive
            v.addWidget(info_riga(T("Cartella"), cartella_drive.nome_cartella(imp)))
            v.addWidget(info_riga(T("Stato"), T("Sto sincronizzando…") if reg.in_corso else (reg.esito or "—")))
            ultima = int(imp.value("ultima_sync", 0) or 0)
            v.addWidget(info_riga(T("Ultima volta"), nuvola.data_ora_coppia(ultima) if ultima else "—"))
            altri, ultimo = int(imp.value("altri", -1)), int(imp.value("ultimo_altri", 0) or 0)
            v.addWidget(info_riga(T("Altri dispositivi"), "—" if altri < 0 else
                                  T("nessuno: collega gli altri con la stessa email") if altri == 0 else
                                  T("{0}, ultimo invio {1}", altri, nuvola.data_ora_coppia(ultimo)) if ultimo else f"{altri}"))
            if reg.esito in RICOLLEGA:
                v.addWidget(pulsante(T("Ricollega Google Drive"), self._collega, "esci", "accento", "#ffffff"))
            b = QHBoxLayout()
            b.setSpacing(8)
            b.addWidget(pulsante(T("Sincronizza adesso"), reg.subito, "aggiorna", "accento", "#ffffff",
                                 T("Sincronizza adesso (F5)")))
            b.addWidget(pulsante(T("Scollega"), self._scollega, "chiudi", ""))
            v.addLayout(b)
            v.addWidget(pulsante(T("Scegli la cartella"), lambda: cartella_drive.scegli_cartella(ctx.finestra), "cartella", ""))
            v.addWidget(pulsante(T("Scollega e cancella i dati su Google Drive"), lambda: self._scollega(True), "cestino",
                                 "", ROSSO))
            if reg.in_corso:
                for x in v.parentWidget().findChildren(QWidget):
                    if hasattr(x, "clicked"):
                        x.setEnabled(False)
        # In coppia con tk-clienti (uguale a tk-note in tk-clienti)
        from tknote.coppia import card_in_coppia
        sx.addWidget(card_in_coppia(ctx))
        # Le tue note
        v = self._card(sx, T("Le tue note"), "griglia")
        vista = QComboBox()
        vista.addItem(T("In righe"), "righe")
        vista.addItem(T("In griglia"), "griglia")
        vista.setCurrentIndex(1 if imp.value("vista", "righe") == "griglia" else 0)
        vista.currentIndexChanged.connect(lambda: (imp.setValue("vista", vista.currentData()), ctx.aggiorna_tutto()))
        self._voce(v, "griglia", T("Come mostrare le note"), None, destra=vista)
        colore = QComboBox()
        for i, (nome, _, striscia) in enumerate(COLORI_NOTA):
            colore.addItem(_pallino(striscia), nome, i)
        colore.setCurrentIndex(int(imp.value("colore_nuove", 2)))
        colore.currentIndexChanged.connect(lambda: imp.setValue("colore_nuove", colore.currentData()))
        self._voce(v, "colore", T("Colore delle note nuove"), None, destra=colore)
        # Lingua (cambia alla prossima apertura)
        from tknote import lingua
        v = self._card(sx, T("Lingua"), "sito")
        scelta_lingua = QComboBox()
        for codice, nome in (("auto", T("Automatica")),) + lingua.LINGUE:
            scelta_lingua.addItem(nome, codice)
        scelta_lingua.setCurrentIndex(max(0, scelta_lingua.findData(lingua.scelta())))
        scelta_lingua.currentIndexChanged.connect(lambda: self._lingua(scelta_lingua.currentData()))
        self._voce(v, "sito", T("Lingua di tk-note"), T("Automatica = la stessa del computer"), destra=scelta_lingua)
        # Schede lavori
        from tknote.scheda import MODELLI_PRONTI, Modello
        from tknote.scheda_ui import modello_scelto
        v = self._card(dx, T("Schede lavori"), "attrezzi", T("Le schede dei lavori con i campi del tuo settore, da stampare "
                                                         "o mandare in PDF."))
        m = modello_scelto(imp)
        self._voce(v, "attrezzi", T("Settore: {0}", mostra(m.settore) if m else T("da scegliere")),
                   T("I campi già pronti per le schede nuove"), self._settore)
        from tknote.accettazione import la_tua_attivita
        from tknote.campi_cliente import leggi_intestazione
        nome_att = leggi_intestazione(imp).get("ragioneSociale") or T("Intestazione delle stampe da compilare")
        self._voce(v, "valigetta", T("La tua attività"), nome_att, lambda: la_tua_attivita(self.ctx) and self.aggiorna())
        self._voce(v, "modifica", T("Campi del settore"), " · ".join(mostra(x) for x in [m.nome_scheda] + m.campi) if m else None,
                   self._campi_settore)
        if m and any(x.id == m.id for x in Modello.leggi(imp.value("modelli_personali", "[]"))):
            pronto = any(p.id == m.id for p in MODELLI_PRONTI)
            self._voce(v, "ripristina", T("Rimetti i campi di serie") if pronto else T("Elimina questo settore"), None,
                       self._togli_settore, colore="#64748b")
        # Sicurezza
        v = self._card(dx, T("Sicurezza"), "lucchetto", T("Un PIN protegge le note che scegli tu."))
        self._voce(v, "pin", T("Cambia PIN") if sic.ha_pin else T("Imposta un PIN"), T("Serve per proteggere le note"),
                   self._imposta_pin)
        if sic.ha_pin:
            casella = QCheckBox()
            casella.setChecked(bool(imp.value("pin_apertura", False)))
            casella.toggled.connect(self._pin_apertura)
            self._voce(v, "lucchetto", T("Chiedi il PIN all'apertura di tk-note"), None, destra=casella)
            self._voce(v, "lucchetto-aperto", T("Togli il PIN"), None, self._togli_pin, colore="#64748b")
        # Copia di sicurezza
        v = self._card(dx, T("Copia di sicurezza"), "salva")
        self._voce(v, "salva", T("Crea una copia"), T("Un file con tutto: note, cartelle e documenti. Chi ha il file può "
                                                 "leggerlo, anche le note protette."), self._copia)
        self._voce(v, "ripristina", T("Rimetti una copia"), T("Sostituisce quello che c'è su questo computer con una copia "
                                                         "fatta qui o sul telefono."), self._ripristina)

    # ── azioni ──
    def _lingua(self, codice):
        from tknote import lingua
        if codice == lingua.scelta():
            return
        lingua.scegli(codice)
        # il messaggio nella lingua appena scelta, così lo capisce chi l'ha scelta
        avviso(self.ctx.finestra, lingua.in_lingua("La lingua cambia alla prossima apertura di tk-note.",
                                                   lingua.effettiva(codice)), tipo="ok")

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

    def _togli_settore(self):
        from tknote.scheda import MODELLI_PRONTI
        from tknote.scheda_ui import modello_scelto, togli_modello
        imp = self.ctx.impostazioni
        m = modello_scelto(imp)
        pronto = any(p.id == m.id for p in MODELLI_PRONTI)
        if not conferma(self.ctx.finestra, T("Rimettere i campi di serie?") if pronto else T("Eliminare questo settore?"),
                        T("Le schede già fatte restano come sono."), T("Rimetti") if pronto else T("Elimina")):
            return
        togli_modello(imp, m.id)
        if not pronto:
            imp.setValue("settore", "generico")
        self.aggiorna()

    def _imposta_pin(self):
        sic = self.ctx.sicurezza
        if sic.ha_pin and not chiedi_pin(self.ctx.finestra, sic, T("Cambia PIN")):
            return
        if imposta_pin(self.ctx.finestra, sic):
            self.ctx.avvisa(T("PIN salvato"))
            self.aggiorna()

    def _pin_apertura(self, si):
        if not chiedi_pin(self.ctx.finestra, self.ctx.sicurezza, T("Scrivi il PIN")):
            self.aggiorna()
            return
        self.ctx.impostazioni.setValue("pin_apertura", si)

    def _togli_pin(self):
        a = self.ctx.archivio
        if any(n.protetta for n in a.tutte_note):
            avviso(self.ctx.finestra, T("Prima togli la protezione alle note protette."))
            return
        if not chiedi_pin(self.ctx.finestra, self.ctx.sicurezza, T("Togli il PIN")):
            return
        self.ctx.sicurezza.rimuovi()
        self.ctx.impostazioni.setValue("pin_apertura", False)
        self.aggiorna()

    def _copia(self):
        sic = self.ctx.sicurezza
        if sic.ha_pin and not chiedi_pin(self.ctx.finestra, sic, T("Copia di sicurezza")):
            return
        d = datetime.now()
        nome = f"tk-note-{d.year}-{d.month:02d}-{d.day:02d}.zip"
        dest, _ = QFileDialog.getSaveFileName(self.ctx.finestra, T("Crea una copia"),
                                              os.path.join(os.path.expanduser("~"), nome), T("Copia di tk-note (*.zip)"))
        if not dest:
            return
        try:
            self.ctx.archivio.crea_copia(dest)
            self.ctx.avvisa(T("Copia creata"))
        except Exception:
            avviso(self.ctx.finestra, T("Copia non riuscita: controlla che la cartella scelta si possa scrivere."))

    def _ripristina(self):
        ctx = self.ctx
        if ctx.sicurezza.ha_pin and not chiedi_pin(ctx.finestra, ctx.sicurezza, T("Rimetti una copia")):
            return
        f, _ = QFileDialog.getOpenFileName(ctx.finestra, T("Rimetti una copia"), os.path.expanduser("~"),
                                           T("Copia di tk-note (*.zip)"))
        if not f:
            return
        if not conferma(ctx.finestra, T("Rimettere questa copia?"),
                        T("Tutte le note, le cartelle e i documenti di questo computer vengono sostituiti da "
                          "quelli di «{0}». Non si può annullare.", os.path.basename(f)), T("Sostituisci")):
            return
        if ctx.regista.in_corso:
            avviso(ctx.finestra, T("Sto sincronizzando: riprova fra poco."))
            return
        try:
            ctx.archivio.ripristina_copia(f)
            ctx.avvisa(T("Copia rimessa"))
        except ValueError as e:
            avviso(ctx.finestra, str(e) or T("Non sono riuscito a rimettere la copia."))
        except Exception:
            avviso(ctx.finestra, T("Non sono riuscito a rimettere la copia."))

    def _collega(self):
        self.ctx.finestra.collega_drive()

    def _scollega(self, cancella=False):
        self.ctx.finestra.scollega_drive(cancella)
