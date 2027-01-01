"""Accettazione: quando un cliente arriva (la macchina entra in officina) si scrivono qui nome, contatti, i suoi
dati (Vettura, Targa, Km…) e i lavori richiesti. La cartella del cliente nasce o si aggiorna, dentro c'è la scheda
dell'accettazione da stampare e far firmare. Porting di lib/schermate/accettazione.dart: stesse regole.
Ogni accettazione ha il suo numero: uno nuovo = un'accettazione (e un PDF) in più; lo stesso numero = la stessa
accettazione corretta, il PDF si sovrascrive. Dall'accettazione nasce la scheda dei lavori, con lo stesso numero.

Qui anche i dati del cliente da compilare (EditorCampi) e «La tua attività», l'intestazione delle stampe."""
from datetime import datetime

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QCompleter, QDateEdit, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from tknote.campi_cliente import (leggi_campi, leggi_intestazione, leggi_mezzi, nome_mezzo, salva_intestazione,
                                  salva_mezzo, scrivi_campi, scrivi_mezzi, chiave_mezzo, dato_della_visita)
from tknote.conto import giorno_scritto
from tknote.dati import ANNO, DUE_ANNI, MAI, RIPETI, Cartella, Nota, prossima
from tknote.grafica import (ACCENTO_2, NAVY_3, TkDialog, campo_data, chiedi_testo, etichetta, mini, pulsante,
                            titolo_sezione)
from tknote.scadenze import (ORA_SCADENZA_MEZZO, RIPETI_SCADENZA, con_scadenze, leggi_scadenze, note_per_scadenze,
                             targa_di)
from tknote.scheda import IVA_RIGHE, Campo, RigaScheda, Scheda


def _chiave(s):
    return " ".join((s or "").lower().split())


def nomi_dati_cliente(imp):
    """I dati del cliente che il settore chiede (Targa, Modello, Km per l'officina)."""
    from tknote.scheda_ui import modello_scelto
    m = modello_scelto(imp)
    return list(m.campi) if m else []


def campi_da_mostrare(imp, campi):
    """I dati di un cliente: i suoi, più quelli del settore che non ha ancora."""
    l = leggi_campi(campi)
    for n in nomi_dati_cliente(imp):
        if not any(_chiave(c.nome) == _chiave(n) for c in l):
            l.append(Campo(n))
    return l


def titolo_dati(imp):
    from tknote.scheda_ui import modello_scelto
    m = modello_scelto(imp)
    return "Vettura" if m and m.icona == "auto" else "Altri dati"


class EditorCampi(QWidget):
    """Un campo per ogni dato, «Aggiungi un dato», nome cambiato o tolto dal menu. Lavora sulla lista che riceve."""

    def __init__(self, campi, parent=None):
        super().__init__(parent)
        self.campi = campi
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(6)
        self.ridisegna()

    def ridisegna(self, campi=None):
        if campi is not None:
            self.campi = campi
        while self.v.count():
            it = self.v.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
            elif it.layout() is not None:
                lay = it.layout()
                while lay.count():
                    x = lay.takeAt(0).widget()
                    if x is not None:
                        x.deleteLater()
        for c in self.campi:
            r = QHBoxLayout()
            r.setSpacing(6)
            nome = QLabel(c.nome)
            nome.setMinimumWidth(110)
            nome.setStyleSheet("font-weight:700;")
            r.addWidget(nome)
            e = QLineEdit(c.valore)
            e.setPlaceholderText(c.nome)
            e.textChanged.connect(lambda t, x=c: setattr(x, "valore", t))
            r.addWidget(e, 1)
            r.addWidget(mini("altro", "Rinomina o togli", lambda _=False, x=c: self._menu(x), "#cbd5e1", "ghost"))
            self.v.addLayout(r)
        agg = QHBoxLayout()
        agg.addWidget(pulsante("Aggiungi un dato", self._aggiungi, "piu", "ghost", "#ffffff"))
        agg.addStretch(1)
        self.v.addLayout(agg)

    def _aggiungi(self):
        t = chiedi_testo(self.window(), "Nuovo dato", "", "Nome del dato (es. Telaio, Colore)")
        t = (t or "").replace(":", " ").strip()
        if t and not any(_chiave(c.nome) == _chiave(t) for c in self.campi):
            self.campi.append(Campo(t))
            self.ridisegna()

    def _menu(self, c):
        from tknote.comuni import _menu

        def rinomina():
            t = chiedi_testo(self.window(), "Rinomina il dato", c.nome, "Nome del dato")
            t = (t or "").replace(":", " ").strip()
            if t:
                c.nome = t
                self.ridisegna()

        def togli():
            self.campi.remove(c)
            self.ridisegna()
        _menu(self, [("modifica", "Rinomina", rinomina), ("cestino", "Togli", togli)], None)


def salva_scadenze(ctx, cartella, mezzo, scadenze):
    """Le scadenze della vettura diventano note con il promemoria nella cartella del cliente."""
    a = ctx.archivio
    salva, togli = note_per_scadenze(scadenze, cartella, mezzo, int(ctx.impostazioni.value("colore_nuove", 2)))
    for n in salva:
        a.salva_nota(n)
    for n in togli:
        a.cestina(n)


def togli_scadenze(a, cartella, mezzo):
    """La vettura esce dall'archivio del cliente: le sue scadenze non devono più suonare."""
    for s in leggi_scadenze(a.tutte_note, cartella, targa_di(mezzo)):
        if s.nota is not None:
            a.cestina(s.nota)


class EditorScadenze(QWidget):
    """Revisione e bollo: il giorno e ogni quanto. Quel giorno alle 9 arriva l'avviso, sul computer e sul telefono.
    Lavora sulla lista che riceve: si salva con la vettura."""

    def __init__(self, scadenze, parent=None):
        super().__init__(parent)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(6)
        self.ridisegna(scadenze)

    def ridisegna(self, scadenze=None):
        if scadenze is not None:
            self.scadenze = scadenze
        while self.v.count():
            it = self.v.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        for s in self.scadenze:
            r = QWidget()
            h = QHBoxLayout(r)
            h.setContentsMargins(0, 0, 0, 0)
            t = QLabel(f"Scadenza {s.tipo.lower()}\n{self.quando(s)}")
            t.setStyleSheet("font-weight:700; color:#fff;")
            t.setWordWrap(True)
            h.addWidget(t, 1)
            h.addWidget(pulsante("Cambia" if s.giorno else "Metti la data", lambda _=False, x=s: self._cambia(x),
                                 "calendario", "ghost"))
            self.v.addWidget(r)
        spiega = etichetta("Il giorno della scadenza, alle 9, ti arriva l'avviso (anche sul telefono).", "sotto")
        spiega.setWordWrap(True)
        self.v.addWidget(spiega)

    @staticmethod
    def quando(s):
        if s.giorno is None:
            return "nessuna data"
        inizio = datetime(s.giorno.year, s.giorno.month, s.giorno.day, ORA_SCADENZA_MEZZO)
        p = prossima(inizio, s.ripeti, datetime.now()) or inizio
        return giorno_scritto(p) + ("" if s.ripeti == MAI else " · " + RIPETI[s.ripeti].lower())

    def _cambia(self, s):
        d = TkDialog(self.window(), 400)
        d.testa(None, f"Scadenza {s.tipo.lower()}", "Il giorno della scadenza e ogni quanto ti serve l'avviso.")
        g = s.giorno or datetime.now()
        data = QDateEdit(QDate(g.year, g.month, g.day))
        campo_data(data)
        data.setDisplayFormat("dddd d MMMM yyyy")
        oggi = datetime.now()
        data.setMinimumDate(QDate(oggi.year - 10, 1, 1))
        data.setMaximumDate(QDate(oggi.year + 20, 12, 31))
        d.corpo.addWidget(data)
        d.corpo.addWidget(etichetta("La notifica ti serve…", "sotto"))
        quante = QComboBox()
        for _, t in RIPETI_SCADENZA:
            quante.addItem(t)
        attuale = s.ripeti if s.giorno else (DUE_ANNI if s.tipo == "Revisione" else ANNO)
        quante.setCurrentIndex(next((i for i, (r, _) in enumerate(RIPETI_SCADENZA) if r == attuale), 0))
        d.corpo.addWidget(quante)
        errore = etichetta("", "errore")
        errore.setWordWrap(True)
        d.corpo.addWidget(errore)

        def salva():
            q = data.date().toPython()
            r = RIPETI_SCADENZA[quante.currentIndex()][0]
            if r == MAI and datetime(q.year, q.month, q.day, ORA_SCADENZA_MEZZO) < datetime.now():
                errore.setText("Questa data è già passata: scegline una più avanti, o fai ripetere l'avviso.")
                return
            s.giorno, s.ripeti = datetime(q.year, q.month, q.day), r
            d.accept()

        def togli():
            s.giorno = None
            d.accept()
        voci = [("Annulla", "ghost", d.reject), ("Salva", "accento", salva)]
        if s.giorno:
            voci.insert(0, ("Togli", "ghost", togli))
        d.pulsanti(voci)
        d.exec()
        self.ridisegna()


def _area(d):
    """La parte che scorre della finestra, trasparente sul suo sfondo."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setStyleSheet("QScrollArea { background:transparent; }")
    area.viewport().setAutoFillBackground(False)
    # solo lei: senza il nome lo sfondo trasparente passa anche al menu delle vetture, che diventa bianco su bianco
    area.viewport().setObjectName("areavista")
    area.viewport().setStyleSheet("QWidget#areavista { background:transparent; }")
    dentro = QWidget()
    dentro.setObjectName("areadentro")
    dentro.setStyleSheet("QWidget#areadentro { background:transparent; }")
    v = QVBoxLayout(dentro)
    v.setContentsMargins(0, 0, 8, 0)
    v.setSpacing(8)
    area.setWidget(dentro)
    d.corpo.addWidget(area)
    return area, v


def _altezza(area, finestra):
    """Alta quanto il contenuto, ma non più del 70% della finestra del programma."""
    massimo = max(420, int(finestra.height() * 0.7))
    area.setMinimumHeight(min(area.widget().sizeHint().height() + 4, massimo))
    area.setMaximumHeight(massimo)


def _clienti(archivio):
    return [c for c in archivio.tutte_cartelle
            if c.cestinata == 0 and c.cliente and not archivio.cartella_nascosta(c.id)]


def cerca_clienti(archivio, testo=""):
    """I clienti per nome, telefono o dati della vettura (targa, modello); senza testo tutti, in ordine alfabetico."""
    t = _chiave(testo)
    k = t.replace(" ", "")
    l = [c for c in _clienti(archivio)
         if not t or t in _chiave(c.nome) or k in _chiave(c.telefono).replace(" ", "")
         or any(k in _chiave(x.valore).replace(" ", "") for m_ in leggi_mezzi(c.campi) for x in m_)]
    return sorted(l, key=lambda c: _chiave(c.nome))


def scegli_cliente(ctx, titolo):
    """Elenco dei clienti con la ricerca (nome, telefono, targa). Ritorna il cliente o None."""
    from PySide6.QtWidgets import QListWidget, QListWidgetItem
    d = TkDialog(ctx.finestra, 520)
    d.testa(None, titolo, "Di quale cliente? Poi scegli la vettura." if titolo_dati(ctx.impostazioni) == "Vettura"
            else "Di quale cliente?")
    cerca = QLineEdit()
    cerca.setPlaceholderText("Cerca per nome, telefono o targa" if titolo_dati(ctx.impostazioni) == "Vettura"
                             else "Cerca per nome o telefono")
    d.corpo.addWidget(cerca)
    elenco = QListWidget()
    elenco.setMinimumHeight(340)
    elenco.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    elenco.setStyleSheet("QListWidget { background:rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.12);"
                         " border-radius:10px; color:#f1f5f9; font-size:14px; padding:4px; }"
                         " QListWidget::item { padding:8px; border-radius:8px; color:#f1f5f9; }"
                         " QListWidget::item:selected { background:rgba(234,88,12,.45); color:#ffffff; }")
    d.corpo.addWidget(elenco)
    errore = etichetta("", "errore")
    errore.setWordWrap(True)
    d.corpo.addWidget(errore)
    esito = {"c": None}

    def riempi(*_):
        elenco.clear()
        for c in cerca_clienti(ctx.archivio, cerca.text()):
            it = QListWidgetItem(" · ".join([c.nome] + [nome_mezzo(m_) for m_ in leggi_mezzi(c.campi)]))
            it.setData(Qt.ItemDataRole.UserRole, c.id)
            elenco.addItem(it)
        if elenco.count():
            elenco.setCurrentRow(0)
        errore.setText("" if elenco.count() else "Nessun cliente trovato. Se è nuovo, parti da «Accettazione».")

    def ok(*_):
        it = elenco.currentItem()
        if it is not None:
            esito["c"] = ctx.archivio.cartella(it.data(Qt.ItemDataRole.UserRole))
            d.accept()
    cerca.textChanged.connect(riempi)
    elenco.itemDoubleClicked.connect(ok)
    riempi()
    d.pulsanti([("Annulla", "ghost", d.reject), ("Continua", "accento", ok)])
    cerca.setFocus()
    d.exec()
    return esito["c"]


def scheda_di_un_cliente(ctx):
    """Dalla prima pagina dritti alla scheda dei lavori: il cliente, poi la sua vettura (o un'accettazione)."""
    from tknote.scheda_ui import modello_per_nuova
    m = modello_per_nuova(ctx)
    if m is None:
        return
    c = scegli_cliente(ctx, m.nome_scheda)
    if c is not None:
        ctx.nuova_scheda(c.id, m)


def cliente_di(archivio, id):
    """Il cliente di una cartella: lei stessa o la prima cartella cliente sopra di lei (le sottocartelle del cliente,
    es. «Manutenzione veicolo», valgono come la sua cartella: accettazione, vetture, intestazione dei PDF)."""
    c = archivio.cartella(id) if id else None
    for _ in range(50):
        if c is None:
            return None
        if c.cliente:
            return c
        c = archivio.cartella(c.padre) if c.padre else None
    return None


def radice_cliente(archivio, id):
    """La cartella del cliente di una cartella (o lei stessa): schede e accettazioni di tutte le sottocartelle del
    cliente stanno insieme."""
    c = cliente_di(archivio, id)
    return c.id if c is not None else id


def lavori_sul_mezzo(archivio, c, mezzo):
    """Le schede di quella vettura nella cartella del cliente (la targa fra i loro dati), dalla più recente."""
    import re
    k = chiave_mezzo(mezzo)
    if not k or c is None:
        return []
    l = []
    for n in archivio.tutte_note:
        if n.scheda and n.cestinata == 0 and radice_cliente(archivio, n.cartella) == c.id:
            s = Scheda.da_testo(n.testo)
            if any(re.sub(r"[\s.\-]", "", x.valore.lower()) == k for x in s.campi):
                l.append((n, s))
    return sorted(l, key=lambda x: x[1].data, reverse=True)


def lavori_del_cliente(archivio, cliente):
    """Lo storico del cliente: tutte le sue schede dei lavori (senza le accettazioni), dalla più recente."""
    l = []
    for n in archivio.tutte_note:
        if n.scheda and n.cestinata == 0 and radice_cliente(archivio, n.cartella) == cliente:
            s = Scheda.da_testo(n.testo)
            if not s.accettazione:
                l.append((n, s))
    return sorted(l, key=lambda x: x[1].data, reverse=True)


def storico_lavori(ctx, c):
    """Lo storico dei lavori del cliente: ogni scheda con data, vettura e totale, e il totale di tutte. Un clic apre
    la scheda."""
    from tknote.conto import euro
    from tknote.grafica import Cliccabile
    l = lavori_del_cliente(ctx.archivio, c.id)
    d = TkDialog(ctx.finestra, 640)
    d.testa(None, f"Storico lavori di {c.nome}", ("1 lavoro" if len(l) == 1 else f"{len(l)} lavori")
            + f" · totale {euro(sum(s.totale for _, s in l))}")
    area, v = _area(d)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    if not l:
        v.addWidget(etichetta("Ancora nessun lavoro: qui trovi tutte le schede dei lavori fatte per questo cliente, "
                              "con il totale.", "sotto"))

    def apri(n):
        d.accept()
        ctx.apri_nota(n)
    for n, s in l:
        r = Cliccabile("lavorofatto")
        r.setToolTip("Apri la scheda")
        h = QHBoxLayout(r)
        h.setContentsMargins(0, 6, 0, 6)
        righe = ", ".join(" ".join(t.strip() for t in x.testi if t.strip()) for x in s.righe if not x.vuota)
        import html
        t = QLabel("<b>" + html.escape(" · ".join(x for x in (giorno_scritto(s.data), s.titolo, s.oggetto) if x.strip()))
                   + "</b>" + (f"<br><span style='color:#94a3b8;'>{html.escape(righe)}</span>" if righe else ""))
        t.setStyleSheet("color:#fff; background:transparent;")
        t.setWordWrap(True)
        t.setMinimumWidth(80)
        h.addWidget(t, 1)
        p = QLabel(euro(s.totale))
        p.setStyleSheet("font-weight:800; color:#fff; font-size:15px; background:transparent;")
        h.addWidget(p, 0, Qt.AlignmentFlag.AlignVCenter)
        r.clic.connect(lambda x=n: apri(x))
        v.addWidget(r)
    v.addStretch(1)
    _altezza(area, ctx.finestra)
    # un solo PDF con tutti i lavori e il totale, come nella scheda: al cliente o in stampa
    d.pulsanti(([("Stampa", "ghost", lambda: stampa_storico(ctx, c)),
                 ("Manda al cliente", "ghost", lambda: manda_storico(ctx, c))] if l else [])
               + [("Chiudi", "accento", d.reject)])
    d.exec()


def _html_storico(ctx, c):
    from tknote.campi_cliente import leggi_intestazione
    from tknote.scheda_ui import html_storico
    return html_storico([s for _, s in lavori_del_cliente(ctx.archivio, c.id)], c.nome,
                        [c.telefono, c.email, c.indirizzo], leggi_intestazione(ctx.impostazioni))


def stampa_storico(ctx, c):
    from tknote.grafica import avviso
    from tknote.scheda_ui import stampa_html
    try:
        if stampa_html(ctx, _html_storico(ctx, c), f"Storico lavori {c.nome}"):
            ctx.avvisa("Mandato alla stampante")
    except Exception:  # noqa: BLE001
        avviso(ctx.finestra, "Non sono riuscito a stampare lo storico. Riprova.")


def salva_pdf_storico(ctx, c):
    """Il PDF dello storico nella cartella del cliente: se c'è già (stesso nome) si sovrascrive. True = aggiornato."""
    import os
    import tempfile
    from tknote.scheda_ui import nome_file_storico, pdf_da_html
    a = ctx.archivio
    nome = nome_file_storico(c)
    with tempfile.TemporaryDirectory() as tmp:
        f = os.path.join(tmp, nome)
        pdf_da_html(_html_storico(ctx, c), f, f"Storico lavori {c.nome}")
        uguale = next((d for d in a.documenti_in(c.id) if d.nome.lower() == nome.lower()), None)
        if uguale is not None:
            a.sostituisci_documento(uguale, f)
        else:
            a.aggiungi_documento(c.id, nome, f)
    return uguale is not None


def manda_storico(ctx, c):
    """Come «Manda la scheda»: testo con WhatsApp, email o copiato, oppure il PDF salvato nella cartella."""
    from urllib.parse import quote
    from tknote.comuni import apri_url, copia_testo
    from tknote.grafica import avviso, scegli
    from tknote.scheda import riepilogo_storico
    t = riepilogo_storico(c.nome, [s for _, s in lavori_del_cliente(ctx.archivio, c.id)])
    k = scegli(ctx.finestra, "Manda lo storico al cliente", [
        ("whatsapp", "telefono", "Con WhatsApp (testo)"),
        ("email", "posta", "Per email (testo)"),
        ("copia", "copia", "Copia il testo"),
        ("pdf", "pdf", "Salva il PDF nella cartella, da allegare"),
    ])
    if k == "whatsapp":
        apri_url("https://api.whatsapp.com/send?text=" + quote(t))
    elif k == "email":
        apri_url(f"mailto:?subject={quote('Storico lavori')}&body={quote(t.replace('*', ''))}")
    elif k == "copia":
        copia_testo(t)
        ctx.avvisa("Storico copiato: incollalo nel messaggio")
    elif k == "pdf":
        try:
            aggiornato = salva_pdf_storico(ctx, c)
            ctx.avvisa(f"PDF {'aggiornato' if aggiornato else 'salvato'} nella cartella di {c.nome}")
        except Exception:  # noqa: BLE001
            avviso(ctx.finestra, "Non sono riuscito a salvare il PDF. Riprova.")


def descrivi_lavoro(s):
    """«15/12/2026 · Manutenzione auto n. 3 — Tagliando, Controllo freni»: una riga dei lavori già fatti."""
    righe = ", ".join(" ".join(t.strip() for t in r.testi if t.strip()) for r in s.righe if not r.vuota)
    return f"{giorno_scritto(s.data)} · {s.titolo}" + (f" — {righe}" if righe else "")


def lavori_precedenti(archivio, nota, s):
    """I lavori già fatti sulla vettura di una scheda aperta, senza lei stessa e senza la sua accettazione (o la sua
    scheda dei lavori): hanno lo stesso numero."""
    num = s.numero.strip()
    return [(n, x) for n, x in lavori_sul_mezzo(archivio, cliente_di(archivio, nota.cartella), s.campi)
            if n is not nota and (not nota.id or n.id != nota.id)
            and not (num and x.numero.strip() == num and x.accettazione != s.accettazione)]


def accettazioni(archivio):
    """Le accettazioni (anche quelle nel cestino: un numero già usato non si riusa)."""
    l = []
    for n in archivio.tutte_note:
        if n.scheda:
            s = Scheda.da_testo(n.testo)
            if s.accettazione:
                l.append((n, s))
    return l


def prossimo_numero(archivio):
    """Il numero della prossima accettazione: uno più del più alto usato."""
    alto = 0
    for _, s in accettazioni(archivio):
        try:
            alto = max(alto, int(s.numero.strip()))
        except ValueError:
            pass
    return str(alto + 1)


def accettazione_numero(archivio, numero):
    """L'accettazione con quel numero (fuori dal cestino), se c'è."""
    numero = (numero or "").strip()
    if not numero:
        return None
    return next((x for x in accettazioni(archivio) if x[0].cestinata == 0 and x[1].numero.strip() == numero), None)


def scheda_lavori_numero(archivio, cartella, numero):
    """La scheda dei lavori (non accettazione) di una cartella con quel numero."""
    numero = (numero or "").strip()
    if not numero:
        return None
    r = radice_cliente(archivio, cartella)
    for n in archivio.tutte_note:
        if n.scheda and n.cestinata == 0 and radice_cliente(archivio, n.cartella) == r:
            s = Scheda.da_testo(n.testo)
            if not s.accettazione and s.numero.strip() == numero:
                return n
    return None


def accettazioni_da_lavorare(archivio, cartella):
    """Le accettazioni di un cliente che non hanno ancora la loro scheda dei lavori, dalla più recente."""
    r = radice_cliente(archivio, cartella)
    l = [x for x in accettazioni(archivio) if radice_cliente(archivio, x[0].cartella) == r and x[0].cestinata == 0
         and scheda_lavori_numero(archivio, cartella, x[1].numero) is None]
    return sorted(l, key=lambda x: x[1].data, reverse=True)


def scheda_da_accettazione(ctx, acc, dove=None, modello=None):
    """La scheda dei lavori dall'accettazione: stesso numero, stessi dati della vettura, i lavori richiesti come
    righe. Se c'è già, si apre quella. dove = la cartella in cui nasce (es. la sottocartella aperta)."""
    from tknote.scheda_ui import modello_per_nuova
    ar = ctx.archivio
    a = Scheda.da_testo(acc.testo)
    n = scheda_lavori_numero(ar, acc.cartella, a.numero)
    nuova = n is None
    if nuova:
        m = modello or modello_per_nuova(ctx)
        if m is None:
            return None
        s = Scheda.da_modello(m)
        s.numero = a.numero
        for c in s.campi:
            x = next((k for k in a.campi if _chiave(k.nome) == _chiave(c.nome)), None)
            if x is not None:
                c.valore = x.valore
        for x in a.campi:
            if x.valore.strip() and not any(_chiave(k.nome) == _chiave(x.nome) for k in s.campi):
                s.campi.append(Campo(x.nome, x.valore))
        righe = []
        for r in a.righe:
            if r.vuota:
                continue
            testi = []
            for col in s.colonne:
                k = next((i for i, x in enumerate(a.colonne) if _chiave(x) == _chiave(col)), -1)
                testi.append(r.testi[k] if 0 <= k < len(r.testi) else "")
            # i lavori scritti in una colonna che la scheda non ha: nella prima, per non perderli
            if all(not t.strip() for t in testi) and testi:
                testi[0] = " ".join(t for t in r.testi if t.strip())
            righe.append(RigaScheda(testi, r.quantita, r.prezzo, r.sconto, r.iva or IVA_RIGHE["nuove"]))
        if righe:
            s.righe = righe
        if a.note.strip():
            s.note = f"Problema riferito dal cliente: {a.note.strip()}"
        n = Nota(cartella=dove or acc.cartella, colore=acc.colore, scheda=True)
        n.testo = s.testo
        ar.salva_nota(n)
    ctx.apri_nota(n, nuova=nuova)
    return n


def titolo_mezzi(imp):
    return "Vetture" if titolo_dati(imp) == "Vettura" else "Altri dati"


def scheda_da_mezzo(ctx, c, mezzo, m, dove=None):
    """Una scheda dei lavori nuova per una vettura dell'archivio: i suoi dati già scritti, i km vuoti (sono di oggi)."""
    s = Scheda.da_modello(m)
    for k in s.campi:
        x = next((v for v in mezzo if _chiave(v.nome) == _chiave(k.nome)), None)
        if x is not None and not dato_della_visita(x.nome):
            k.valore = x.valore
    for x in mezzo:
        if x.valore.strip() and not dato_della_visita(x.nome) and not any(_chiave(k.nome) == _chiave(x.nome)
                                                                           for k in s.campi):
            s.campi.append(Campo(x.nome, x.valore))
    n = Nota(cartella=dove or c.id, colore=int(ctx.impostazioni.value("colore_nuove", 2)), scheda=True)
    n.testo = s.testo
    ctx.archivio.salva_nota(n)
    ctx.apri_nota(n, nuova=True)
    return n


def modifica_mezzo(ctx, c, indice=None):
    """Una vettura dell'archivio del cliente: nuova (indice None) o da cambiare. True = salvata."""
    from tknote.grafica import avviso
    a, imp = ctx.archivio, ctx.impostazioni
    mezzi = leggi_mezzi(c.campi)
    vecchia = mezzi[indice] if indice is not None and indice < len(mezzi) else None
    d = TkDialog(ctx.finestra, 520)
    d.testa(None, titolo_dati(imp) if vecchia else f"Nuova {titolo_dati(imp).lower()}", c.nome)
    area, v = _area(d)
    editor = EditorCampi(campi_da_mostrare(imp, scrivi_campi(vecchia) if vecchia else ""))
    v.addWidget(editor)
    if vecchia:
        fatti = lavori_sul_mezzo(a, c, vecchia)
        if fatti:
            st = etichetta("Lavori già fatti:\n" + "\n".join(f"{giorno_scritto(s.data)} · {s.titolo}" for _, s in fatti[:8]),
                           "sotto")
            st.setWordWrap(True)
            v.addWidget(st)
    from tknote.scheda_ui import modello_scelto
    scad = None
    if con_scadenze(modello_scelto(imp)):
        v.addWidget(titolo_sezione("Scadenze"))
        scad = EditorScadenze(leggi_scadenze(a.tutte_note, c.id, targa_di(vecchia) if vecchia else ""))
        v.addWidget(scad)
    esito = {"ok": False}

    def salva():
        m_ = [Campo(x.nome, x.valore.strip()) for x in editor.campi]
        if not chiave_mezzo(m_):
            avviso(d, "Scrivi almeno la targa (o il primo dato).")
            return
        if vecchia is not None:
            mezzi[indice] = m_
        elif any(chiave_mezzo(x) == chiave_mezzo(m_) for x in mezzi):
            avviso(d, f"C'è già: {nome_mezzo(m_)}")
            return
        else:
            mezzi.append(m_)
        c.campi = scrivi_mezzi(mezzi)
        a.salva_cartella(c)
        if scad is not None:
            salva_scadenze(ctx, c.id, m_, scad.scadenze)
        esito["ok"] = True
        d.accept()
    _altezza(area, ctx.finestra)
    d.pulsanti([("Annulla", "ghost", d.reject), ("Salva", "accento", salva)])
    d.exec()
    return esito["ok"]


def archivio_mezzi(ctx, c):
    """L'archivio delle vetture del cliente: a parte, lo decide l'utente (aggiunge, cambia, toglie). Nell'accettazione
    e nelle schede dei lavori se ne sceglie una."""
    from tknote.grafica import conferma
    a, imp = ctx.archivio, ctx.impostazioni
    d = TkDialog(ctx.finestra, 600)
    d.testa(None, f"{titolo_mezzi(imp)} di {c.nome}", "Le scegli nell'accettazione e nelle schede dei lavori.")
    area, v = _area(d)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def disegna():
        while v.count():
            it = v.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        mezzi = leggi_mezzi(a.cartella(c.id).campi)
        if not mezzi:
            v.addWidget(etichetta(f"Nessuna {titolo_dati(imp).lower()}: aggiungila qui sotto.", "sotto"))
        for i, m_ in enumerate(mezzi):
            r = QWidget()
            h = QHBoxLayout(r)
            h.setContentsMargins(0, 0, 0, 0)
            quanti = len(lavori_sul_mezzo(a, c, m_))
            n_ = QLabel(f"{nome_mezzo(m_)}\n" + ("nessun lavoro" if quanti == 0 else "1 lavoro" if quanti == 1
                                                 else f"{quanti} lavori"))
            n_.setStyleSheet("font-weight:700; color:#fff;")
            n_.setWordWrap(True)
            n_.setMinimumWidth(80)
            h.addWidget(n_, 1)
            h.addWidget(pulsante("Modifica", lambda _=False, k=i: cambia(k), "modifica", "ghost"))
            h.addWidget(mini("cestino", "Togli dall'archivio", lambda _=False, k=i: togli(k), "#cbd5e1", "ghost"))
            v.addWidget(r)
        r = QWidget()
        h = QHBoxLayout(r)
        h.setContentsMargins(0, 6, 0, 0)
        h.addWidget(pulsante("Aggiungi", lambda: cambia(None), "piu", "ghost", "#ffffff"))
        h.addStretch(1)
        v.addWidget(r)

    def cambia(k):
        if modifica_mezzo(ctx, a.cartella(c.id), k):
            disegna()

    def togli(k):
        cc = a.cartella(c.id)
        mezzi = leggi_mezzi(cc.campi)
        if not conferma(d, f"Togliere {nome_mezzo(mezzi[k])}?", f"Non compare più fra quelli di {cc.nome} e le sue "
                        "scadenze si tolgono. Le schede dei lavori già fatti restano nella cartella.", si="Togli"):
            return
        togli_scadenze(a, cc.id, mezzi[k])
        del mezzi[k]
        cc.campi = scrivi_mezzi(mezzi)
        a.salva_cartella(cc)
        disegna()
    disegna()
    _altezza(area, ctx.finestra)
    d.pulsanti([("Chiudi", "accento", d.accept)])
    d.exec()


def accettazione(ctx, cartella=None, dove=None):
    """Finestra dell'accettazione; alla conferma apre la scheda appena salvata nella cartella del cliente.
    dove = la cartella aperta da cui nasce (es. una sottocartella del cliente): l'accettazione e il PDF vanno lì."""
    from tknote.coppia import trova_cartella_del_cliente
    from tknote.scheda_ui import modello_del_settore
    m = modello_del_settore(ctx)
    if m is None:
        return None
    imp, a = ctx.impostazioni, ctx.archivio
    d = TkDialog(ctx.finestra, 560)
    d.testa(None, "Accettazione", "Il cliente, i suoi dati, il problema e i lavori da fare: la cartella nasce da sola.")
    area, v = _area(d)

    stato = {"cliente": cartella}
    v.addWidget(titolo_sezione("Numero dell'accettazione"))
    numero = QLineEdit(prossimo_numero(a))
    numero.setPlaceholderText("Numero")
    v.addWidget(numero)
    spiega_numero = etichetta("", "sotto")
    spiega_numero.setWordWrap(True)
    v.addWidget(spiega_numero)

    def cambia_numero(*_):
        x = accettazione_numero(a, numero.text())
        if x is None:
            spiega_numero.setText("Una nuova ha il numero dopo l'ultimo. Lo stesso numero di una già fatta la corregge.")
            return
        cl = cliente_di(a, x[0].cartella) or (a.cartella(x[0].cartella) if x[0].cartella else None)
        spiega_numero.setText(f"C'è già l'accettazione n. {numero.text().strip()}{' di ' + cl.nome if cl else ''}: "
                              "salvando la correggi (si sovrascrive, PDF compreso).")
        if stato.get("caricata") != x[0].id:
            stato["caricata"] = x[0].id
            carica_accettazione(cl, x[1])
    numero.textChanged.connect(cambia_numero)
    v.addWidget(titolo_sezione("Cliente"))
    nome, tel, mail, ind = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
    for w, t in ((nome, "Nome e cognome (o ragione sociale)"), (tel, "Telefono"), (mail, "Email"), (ind, "Indirizzo")):
        w.setPlaceholderText(t)
        v.addWidget(w)
    clienti = _clienti(a)
    if clienti:
        comp = QCompleter(sorted({c.nome for c in clienti}, key=str.lower), nome)
        comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        comp.setFilterMode(Qt.MatchFlag.MatchContains)
        nome.setCompleter(comp)
    v.addWidget(titolo_sezione(titolo_dati(imp)))
    # le vetture del cliente (nascoste nella sua cartella): se ne sceglie una, o se ne scrive una nuova
    riga_mezzi = QWidget()
    rm = QHBoxLayout(riga_mezzi)
    rm.setContentsMargins(0, 0, 0, 0)
    scelta = QComboBox()
    rm.addWidget(scelta, 1)
    stato["mezzi"] = []
    togli = mini("cestino", "Togli dall'elenco del cliente", lambda: togli_mezzo(), "#cbd5e1", "ghost")
    rm.addWidget(togli)
    v.addWidget(riga_mezzi)
    # subito sotto la vettura scelta: in fondo ai dati restava fuori dalla finestra e non si vedeva
    storia = etichetta("", "sotto")
    storia.setWordWrap(True)
    storia.setTextFormat(Qt.TextFormat.PlainText)
    v.addWidget(storia)
    editor = EditorCampi(campi_da_mostrare(imp, ""))
    v.addWidget(editor)
    scad = None
    if con_scadenze(m):
        scad = EditorScadenze([])
        v.addWidget(scad)

    def indice():
        i = scelta.currentIndex()
        return i if 0 <= i < len(stato["mezzi"]) else None

    def cambia_mezzo(*_):
        i = indice()
        # i km (e gli altri dati della visita) restano vuoti: sono quelli di oggi, si riscrivono
        dati = campi_da_mostrare(imp, scrivi_campi(stato["mezzi"][i]) if i is not None else "")
        editor.ridisegna([Campo(x.nome) if dato_della_visita(x.nome) else x for x in dati])
        togli.setVisible(i is not None)
        fatti = lavori_sul_mezzo(a, stato["cliente"], stato["mezzi"][i]) if i is not None else []
        righe = [descrivi_lavoro(s) for _, s in fatti[:8]]
        if len(fatti) > 8:
            righe.append(f"e altri {len(fatti) - 8}, nella cartella del cliente")
        storia.setText(("Lavori già fatti:\n" + "\n".join(righe)) if righe else "")
        storia.setVisible(bool(righe))
        if scad is not None:
            cl = stato["cliente"]
            scad.ridisegna(leggi_scadenze(a.tutte_note, cl.id if cl else None,
                                          targa_di(stato["mezzi"][i]) if i is not None else ""))

    def carica_mezzi(c):
        stato["mezzi"] = leggi_mezzi(c.campi if c else "")
        scelta.blockSignals(True)
        scelta.clear()
        for m_ in stato["mezzi"]:
            scelta.addItem(nome_mezzo(m_))
        scelta.addItem("+ Aggiungi")
        scelta.setCurrentIndex(0)
        scelta.blockSignals(False)
        riga_mezzi.setVisible(bool(stato["mezzi"]))
        cambia_mezzo()

    def togli_mezzo():
        c, i = stato["cliente"], indice()
        if c is None or i is None:
            return
        from tknote.grafica import conferma
        if not conferma(d, f"Togliere {nome_mezzo(stato['mezzi'][i])}?",
                        f"Non compare più fra quelli di {c.nome} e le sue scadenze si tolgono. Le schede dei lavori "
                        "già fatti restano nella cartella.", si="Togli"):
            return
        togli_scadenze(a, c.id, stato["mezzi"][i])
        del stato["mezzi"][i]
        c.campi = scrivi_mezzi(stato["mezzi"])
        a.salva_cartella(c)
        carica_mezzi(c)
    scelta.currentIndexChanged.connect(cambia_mezzo)
    carica_mezzi(cartella)
    stile = (f"QPlainTextEdit {{ background:transparent; border:1px solid {NAVY_3}; color:#fff;"
             f" border-radius:10px; padding:6px 8px; selection-background-color:{ACCENTO_2}; }}"
             f" QPlainTextEdit:focus {{ border-color:{ACCENTO_2}; }}")
    v.addWidget(titolo_sezione("Problema riferito dal cliente"))
    problema = QPlainTextEdit()
    problema.setPlaceholderText("Cosa ha notato il cliente (es. rumore quando frena)")
    problema.setFixedHeight(80)
    problema.setStyleSheet(stile)
    v.addWidget(problema)
    v.addWidget(titolo_sezione("Lavori da fare"))
    lavori = QPlainTextEdit()
    lavori.setPlaceholderText("Un lavoro per riga (es. Tagliando, Controllo freni)")
    lavori.setFixedHeight(110)
    lavori.setStyleSheet(stile)
    v.addWidget(lavori)
    nota_lavori = etichetta("Quello che fai dopo (ricambi, ore, prezzi) lo scrivi nella scheda; sul foglio stampato ci "
                            "sono le righe vuote per scriverlo a penna.", "sotto")
    nota_lavori.setWordWrap(True)
    v.addWidget(nota_lavori)
    errore = etichetta("", "errore")
    d.corpo.addWidget(errore)

    def riempi(c):
        stato["cliente"] = c
        nome.setText(c.nome)
        tel.setText(c.telefono)
        mail.setText(c.email)
        ind.setText(c.indirizzo)
        carica_mezzi(c)

    def scelto(testo):
        c = next((x for x in clienti if x.nome == testo), None)
        if c is not None:
            riempi(c)
    if clienti:
        nome.completer().activated.connect(scelto)
    if cartella is not None:
        riempi(cartella)

    def carica_accettazione(cl, s):
        """Lo stesso numero di una già fatta: si ricaricano i suoi dati, da correggere."""
        if cl is not None:
            riempi(cl)
        k = chiave_mezzo(s.campi)
        i = next((j for j, m_ in enumerate(stato["mezzi"]) if chiave_mezzo(m_) == k), None) if k else None
        scelta.setCurrentIndex(i if i is not None else scelta.count() - 1)
        dati = [Campo(x.nome, x.valore) for x in s.campi]
        for x in campi_da_mostrare(imp, ""):
            if not any(_chiave(x.nome) == _chiave(y.nome) for y in dati):
                dati.append(x)
        editor.ridisegna(dati)
        problema.setPlainText(s.note)
        lavori.setPlainText("\n".join(" ".join(t for t in r.testi if t.strip()) for r in s.righe if not r.vuota))
    cambia_numero()
    esito = {"nota": None}

    def salva():
        n_ = nome.text().strip()
        if not n_:
            errore.setText("Scrivi il nome del cliente.")
            return
        num = numero.text().strip() or prossimo_numero(a)
        gia = accettazione_numero(a, num)
        c = stato["cliente"]
        if c is None or _chiave(c.nome) != _chiave(n_):
            c = trova_cartella_del_cliente(a, {"nome": n_, "telefono": tel.text().strip()})
        if c is None:
            c = Cartella(nome=n_, cliente=True, colore=int(imp.value("colore_nuove", 2)))
        c.nome, c.cliente = n_, True
        # quello scritto qui è il dato di oggi: sostituisce quello di prima (i km cambiano)
        if tel.text().strip():
            c.telefono = tel.text().strip()
        if mail.text().strip():
            c.email = mail.text().strip()
        if ind.text().strip():
            c.indirizzo = ind.text().strip()
        # l'archivio delle vetture lo decide l'utente: una vettura scelta non cambia (i km sono di questa visita,
        # stanno nella scheda); una nuova («+ Aggiungi») entra nell'archivio, senza i dati della visita
        if c is not stato["cliente"] or indice() is None:
            c.campi = salva_mezzo(c.campi, None, [Campo(x.nome) if dato_della_visita(x.nome) else x
                                                  for x in editor.campi])
        a.salva_cartella(c)
        # revisione e bollo: note con il promemoria nella cartella del cliente
        if scad is not None:
            salva_scadenze(ctx, c.id, editor.campi, scad.scadenze)
        # la scheda dell'accettazione nella sua cartella, con i dati di oggi e i lavori richiesti
        s = Scheda.da_modello(m)
        s.numero = num
        s.nome = f"Accettazione · {m.nome_scheda}"
        for campo in s.campi:
            x = next((k for k in editor.campi if _chiave(k.nome) == _chiave(campo.nome)), None)
            if x is not None:
                campo.valore = x.valore.strip()
        for x in editor.campi:
            if x.valore.strip() and not any(_chiave(k.nome) == _chiave(x.nome) for k in s.campi):
                s.campi.append(Campo(x.nome, x.valore.strip()))
        righe = [r.strip() for r in lavori.toPlainText().split("\n") if r.strip()]
        if righe:
            k = next((i for i, col in enumerate(s.colonne)
                      if col.lower().startswith("desc") or col.lower().startswith("lavor")), 0)
            s.righe = [RigaScheda([r if i == k else "" for i in range(len(s.colonne))]) for r in righe]
        # il problema che racconta il cliente: nelle note della scheda (nell'accettazione si chiamano così)
        s.note = problema.toPlainText().strip()
        # stesso numero = la stessa accettazione corretta: si sovrascrive, con il suo PDF
        # dove: la cartella aperta (anche una sottocartella del cliente), altrimenti la sua;
        # una correzione resta dov'era, se è dello stesso cliente
        qui = dove if dove and radice_cliente(a, dove) == c.id else c.id
        n = gia[0] if gia else Nota(cartella=qui, colore=int(imp.value("colore_nuove", 2)), scheda=True)
        n.cartella = gia[0].cartella if gia and radice_cliente(a, gia[0].cartella) == c.id else qui
        n.testo = s.testo
        a.salva_nota(n)
        try:
            from tknote.scheda_ui import salva_pdf_scheda
            salva_pdf_scheda(ctx, n, s)
        except Exception:  # noqa: BLE001
            pass  # il PDF si rifà dalla scheda («Salva il PDF nella cartella»)
        esito["nota"] = n
        esito["frase"] = f"Accettazione n. {num} {'corretta' if gia else 'salvata'} nella cartella di {c.nome}, " \
                         "con il PDF"
        d.accept()
    _altezza(area, ctx.finestra)
    d.pulsanti([("Annulla", "ghost", d.reject), ("Salva l'accettazione", "accento", salva)])
    nome.setFocus()
    d.exec()
    n = esito["nota"]
    if n is not None:
        ctx.avvisa(esito.get("frase") or "Accettazione salvata nella cartella del cliente")
        ctx.apri_nota(n)
    return n


_VOCI_ATTIVITA = [
    ("ragioneSociale", "Nome dell'attività (es. Officina Rossi)"), ("indirizzo", "Indirizzo"), ("cap", "CAP"),
    ("citta", "Città"), ("provincia", "Provincia"), ("piva", "Partita IVA"), ("codiceFiscale", "Codice fiscale"),
    ("telefono", "Telefono"), ("email", "Email"), ("pec", "PEC"), ("sito", "Sito"), ("iban", "IBAN"),
    ("noteFooter", "Note in fondo alle stampe"),
]


def la_tua_attivita(ctx):
    """L'intestazione stampata sulle schede: la stessa di tk-clienti, passa da sola fra le app."""
    imp = ctx.impostazioni
    i = leggi_intestazione(imp)
    d = TkDialog(ctx.finestra, 520)
    d.testa(None, "La tua attività", "Esce in alto nelle stampe e nei PDF. È la stessa di tk-clienti.")
    area, v = _area(d)
    caselle = {}
    for k, t in _VOCI_ATTIVITA:
        e = QLineEdit(i.get(k, ""))
        e.setPlaceholderText(t)
        e.setToolTip(t)
        caselle[k] = e
        v.addWidget(e)
    esito = {"ok": False}

    def salva():
        salva_intestazione(imp, {k: e.text() for k, e in caselle.items()})
        esito["ok"] = True
        d.accept()
    _altezza(area, ctx.finestra)
    d.pulsanti([("Annulla", "ghost", d.reject), ("Salva", "accento", salva)])
    d.exec()
    if esito["ok"]:
        ctx.avvisa("Intestazione salvata")
        r = getattr(ctx, "regista", None)
        if r is not None and hasattr(r, "fra_poco"):
            r.fra_poco()
    return esito["ok"]
