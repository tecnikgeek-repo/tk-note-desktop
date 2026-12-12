"""Accettazione: quando un cliente arriva (la macchina entra in officina) si scrivono qui nome, contatti, i suoi
dati (Vettura, Targa, Km…) e i lavori richiesti. La cartella del cliente nasce o si aggiorna, dentro c'è la scheda
dell'accettazione da stampare e far firmare. Porting di lib/schermate/accettazione.dart: stesse regole.
Ogni accettazione ha il suo numero: uno nuovo = un'accettazione (e un PDF) in più; lo stesso numero = la stessa
accettazione corretta, il PDF si sovrascrive. Dall'accettazione nasce la scheda dei lavori, con lo stesso numero.

Qui anche i dati del cliente da compilare (EditorCampi) e «La tua attività», l'intestazione delle stampe."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QCompleter, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from tknote.campi_cliente import (leggi_campi, leggi_intestazione, leggi_mezzi, nome_mezzo, salva_intestazione,
                                  salva_mezzo, scrivi_campi, scrivi_mezzi, chiave_mezzo, dato_della_visita)
from tknote.conto import giorno_scritto
from tknote.dati import Cartella, Nota
from tknote.grafica import ACCENTO_2, NAVY_3, TkDialog, chiedi_testo, etichetta, mini, pulsante, titolo_sezione
from tknote.scheda import Campo, RigaScheda, Scheda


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


def _area(d):
    """La parte che scorre della finestra, trasparente sul suo sfondo."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.Shape.NoFrame)
    area.setStyleSheet("QScrollArea { background:transparent; }")
    area.viewport().setAutoFillBackground(False)
    area.viewport().setStyleSheet("background:transparent;")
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


def lavori_sul_mezzo(archivio, c, mezzo):
    """Le schede di quella vettura nella cartella del cliente (la targa fra i loro dati), dalla più recente."""
    import re
    k = chiave_mezzo(mezzo)
    if not k or c is None:
        return []
    l = []
    for n in archivio.tutte_note:
        if n.cartella == c.id and n.scheda and n.cestinata == 0:
            s = Scheda.da_testo(n.testo)
            if any(re.sub(r"[\s.\-]", "", x.valore.lower()) == k for x in s.campi):
                l.append((n, s))
    return sorted(l, key=lambda x: x[1].data, reverse=True)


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
    for n in archivio.tutte_note:
        if n.scheda and n.cestinata == 0 and n.cartella == cartella:
            s = Scheda.da_testo(n.testo)
            if not s.accettazione and s.numero.strip() == numero:
                return n
    return None


def accettazioni_da_lavorare(archivio, cartella):
    """Le accettazioni di un cliente che non hanno ancora la loro scheda dei lavori, dalla più recente."""
    l = [x for x in accettazioni(archivio) if x[0].cartella == cartella and x[0].cestinata == 0
         and scheda_lavori_numero(archivio, cartella, x[1].numero) is None]
    return sorted(l, key=lambda x: x[1].data, reverse=True)


def scheda_da_accettazione(ctx, acc):
    """La scheda dei lavori dall'accettazione: stesso numero, stessi dati della vettura, i lavori richiesti come
    righe. Se c'è già, si apre quella."""
    from tknote.scheda_ui import modello_scelto, modelli
    ar = ctx.archivio
    a = Scheda.da_testo(acc.testo)
    n = scheda_lavori_numero(ar, acc.cartella, a.numero)
    if n is None:
        m = modello_scelto(ctx.impostazioni) or modelli(ctx.impostazioni)[0]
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
            righe.append(RigaScheda(testi, r.quantita, r.prezzo))
        if righe:
            s.righe = righe
        if a.note.strip():
            s.note = f"Problema riferito dal cliente: {a.note.strip()}"
        n = Nota(cartella=acc.cartella, colore=acc.colore, scheda=True)
        n.testo = s.testo
        ar.salva_nota(n)
    ctx.apri_nota(n)
    return n


def accettazione(ctx, cartella=None):
    """Finestra dell'accettazione; alla conferma apre la scheda appena salvata nella cartella del cliente."""
    from tknote.coppia import trova_cartella_del_cliente
    from tknote.scheda_ui import modello_per_nuova
    m = modello_per_nuova(ctx)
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
        cl = a.cartella(x[0].cartella) if x[0].cartella else None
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
    editor = EditorCampi(campi_da_mostrare(imp, ""))
    v.addWidget(editor)
    storia = etichetta("", "sotto")
    storia.setWordWrap(True)
    v.addWidget(storia)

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
        righe = [f"{giorno_scritto(s.data)} · {s.nome}"
                 + (" — " + ", ".join(" ".join(t for t in r.testi if t.strip()) for r in s.righe if not r.vuota)
                    if any(not r.vuota for r in s.righe) else "") for _, s in fatti[:8]]
        storia.setText(("Lavori già fatti:\n" + "\n".join(righe)) if righe else "")
        storia.setVisible(bool(righe))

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
                        f"Non compare più fra quelli di {c.nome}. Le schede dei lavori già fatti restano nella "
                        "cartella.", si="Togli"):
            return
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
        # la vettura: quella scelta si aggiorna (i km cambiano), una nuova si aggiunge all'archivio del cliente
        c.campi = salva_mezzo(c.campi, indice() if c is stato["cliente"] else None, editor.campi)
        a.salva_cartella(c)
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
        n = gia[0] if gia else Nota(cartella=c.id, colore=int(imp.value("colore_nuove", 2)), scheda=True)
        n.cartella = c.id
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
