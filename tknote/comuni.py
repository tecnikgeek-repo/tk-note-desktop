"""Pezzi comuni delle schermate di tk-note per computer: PIN, card di note/cartelle/documenti, menu delle azioni,
finestre per cartelle e promemoria, pagina di base. Gemello di lib/schermate/comuni.dart del telefono."""
import hashlib
import os
import secrets
import shutil
from datetime import datetime, timedelta

from PySide6.QtCore import QDateTime, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateTimeEdit, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QMenu, QPushButton, QScrollArea, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from tknote import ACCENTO_SCURO, dati
from tknote.dati import Cartella, quanti
from tknote.grafica import (ASPETTO_DOC, COLORI_NOTA, GRIGIO_500, NAVY, ROSSO, Cliccabile, LayoutFluido, TkDialog,
                            avviso, colore_nota, conferma, etichetta, ic, mini, riquadro_icona)


def svuota(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif it.layout() is not None:
            svuota(it.layout())


def apri_url(url):
    QDesktopServices.openUrl(QUrl(url))


def copia_testo(t):
    QGuiApplication.clipboard().setText(t)


# ───────────────────────── PIN ─────────────────────────

class Sicurezza:
    """PIN delle note protette: si salva solo l'impronta «sale:sha256(sale:pin)» nel portachiavi (come il telefono)."""
    VOCE = "pin"

    def __init__(self, vault):
        self.vault = vault

    def _valore(self):
        try:
            return self.vault.get_secret(self.VOCE) or ""
        except Exception:
            return ""

    @property
    def ha_pin(self):
        return bool(self._valore())

    @staticmethod
    def _impronta(sale, pin):
        return hashlib.sha256(f"{sale}:{pin}".encode()).hexdigest()

    def verifica(self, pin):
        v = self._valore()
        if ":" not in v:
            return False
        sale, h = v.split(":", 1)
        return secrets.compare_digest(self._impronta(sale, pin), h)

    def imposta(self, pin):
        sale = secrets.token_hex(16)
        self.vault.set_secret(self.VOCE, f"{sale}:{self._impronta(sale, pin)}")

    def rimuovi(self):
        try:
            self.vault.delete_secret(self.VOCE)
        except Exception:
            pass


def _campo_pin(segnaposto):
    c = QLineEdit()
    c.setEchoMode(QLineEdit.EchoMode.Password)
    c.setPlaceholderText(segnaposto)
    c.setMaxLength(12)
    return c


def chiedi_pin(parent, sicurezza, titolo="Nota protetta"):
    """Vero se l'utente scrive il PIN giusto."""
    if not sicurezza.ha_pin:
        return True
    d = TkDialog(parent, 380)
    d.testa(None, titolo, "Scrivi il PIN")
    campo = _campo_pin("PIN")
    d.corpo.addWidget(campo)
    errore = etichetta("", "errore")
    d.corpo.addWidget(errore)
    esito = {"ok": False}

    def prova():
        if sicurezza.verifica(campo.text().strip()):
            esito["ok"] = True
            d.accept()
        else:
            errore.setText("PIN sbagliato, riprova.")
            campo.selectAll()
            campo.setFocus()
    campo.returnPressed.connect(prova)
    d.pulsanti([("Annulla", "ghost", d.reject), ("Apri", "accento", prova)])
    campo.setFocus()
    d.exec()
    return esito["ok"]


def imposta_pin(parent, sicurezza):
    """Nuovo PIN (almeno 4 cifre), scritto due volte. Vero se salvato."""
    d = TkDialog(parent, 400)
    d.testa(None, "Imposta un PIN", "Serve per proteggere le note. Resta su questo computer.")
    a, b = _campo_pin("Nuovo PIN (almeno 4 cifre)"), _campo_pin("Scrivilo di nuovo")
    d.corpo.addWidget(a)
    d.corpo.addWidget(b)
    errore = etichetta("", "errore")
    d.corpo.addWidget(errore)
    esito = {"ok": False}

    def salva():
        p = a.text().strip()
        if len(p) < 4 or not p.isdigit():
            errore.setText("Il PIN deve avere almeno 4 cifre (solo numeri).")
            return
        if p != b.text().strip():
            errore.setText("I due PIN non sono uguali.")
            return
        try:
            sicurezza.imposta(p)
        except Exception:
            errore.setText("Non sono riuscito a salvare il PIN nel portachiavi del computer.")
            return
        esito["ok"] = True
        d.accept()
    b.returnPressed.connect(salva)
    d.pulsanti([("Annulla", "ghost", d.reject), ("Salva", "accento", salva)])
    a.setFocus()
    d.exec()
    return esito["ok"]


# ───────────────────────── scelte ─────────────────────────

def _icona_albero(nome, colore):
    """Icona dell'albero: col suo colore, bianca sulla riga scelta (sul fondo arancione non sparisce)."""
    i = ic(nome, colore, 18)
    i.addPixmap(ic(nome, "#ffffff", 18).pixmap(36, 36), QIcon.Mode.Selected)
    return i


def scegli_cartella(parent, archivio, attuale=None, escludi=None, titolo="Dove la metto?"):
    """Albero delle cartelle con «Nessuna cartella» in cima. Ritorna (id,) — id None = nessuna — oppure None."""
    d = TkDialog(parent, 420)
    d.testa(None, titolo)
    albero = QTreeWidget()
    albero.setHeaderHidden(True)
    albero.setIndentation(18)
    albero.setIconSize(QSize(18, 18))
    albero.setMinimumHeight(320)
    vietate = archivio.con_discendenti(escludi) if escludi is not None else set()
    radice = QTreeWidgetItem(["Nessuna cartella"])
    radice.setIcon(0, _icona_albero("nota", "#cbd5e1"))
    radice.setData(0, Qt.ItemDataRole.UserRole, None)
    albero.addTopLevelItem(radice)
    if attuale is None:
        albero.setCurrentItem(radice)

    def aggiungi(padre_item, padre_id):
        for c in archivio.cartelle_in(padre_id):
            if c.id in vietate:
                continue
            it = QTreeWidgetItem([c.nome])
            it.setIcon(0, _icona_albero("persona" if c.cliente else "cartella", colore_nota(c.colore)[2]))
            it.setData(0, Qt.ItemDataRole.UserRole, c.id)
            if padre_item is None:
                albero.addTopLevelItem(it)
            else:
                padre_item.addChild(it)
            if c.id == attuale:
                albero.setCurrentItem(it)
            aggiungi(it, c.id)
    aggiungi(None, None)
    albero.expandAll()
    d.corpo.addWidget(albero)
    esito = {"v": None}

    def ok():
        it = albero.currentItem()
        if it is not None:
            esito["v"] = (it.data(0, Qt.ItemDataRole.UserRole),)
            d.accept()
    albero.itemDoubleClicked.connect(lambda *_: ok())
    d.pulsanti([("Annulla", "ghost", d.reject), ("Sposta qui", "accento", ok)])
    d.exec()
    return esito["v"]


def dialogo_cartella(parent, c, titolo):
    """Nome, colore, «È un cliente» e contatti. Vero se confermato (c è già aggiornata)."""
    d = TkDialog(parent, 440)
    d.testa(None, titolo)
    nome = QLineEdit(c.nome)
    nome.setPlaceholderText("Nome")
    d.corpo.addWidget(nome)
    riga = QHBoxLayout()
    riga.setSpacing(6)
    scelto = {"i": c.colore}
    bottoni = []

    def segna():
        for i, b in enumerate(bottoni):
            spessore = 3 if i == scelto["i"] else 0
            b.setStyleSheet(f"QPushButton {{ background:{COLORI_NOTA[i][2]}; border:{spessore}px solid #fff;"
                            f" border-radius:14px; min-width:28px; max-width:28px; min-height:28px; max-height:28px;"
                            f" padding:0; }}")
    for i, (n, _, _) in enumerate(COLORI_NOTA):
        b = QPushButton()
        b.setToolTip(n)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _=False, k=i: (scelto.__setitem__("i", k), segna()))
        bottoni.append(b)
        riga.addWidget(b)
    riga.addStretch(1)
    segna()
    d.corpo.addLayout(riga)
    cliente = QCheckBox("È un cliente (con telefono, email e indirizzo)")
    cliente.setChecked(c.cliente)
    d.corpo.addWidget(cliente)
    campi = QWidget()
    cv = QVBoxLayout(campi)
    cv.setContentsMargins(0, 0, 0, 0)
    cv.setSpacing(8)
    tel, mail, ind = QLineEdit(c.telefono), QLineEdit(c.email), QLineEdit(c.indirizzo)
    for w, t in ((tel, "Telefono"), (mail, "Email"), (ind, "Indirizzo")):
        w.setPlaceholderText(t)
        cv.addWidget(w)
    campi.setVisible(c.cliente)
    cliente.toggled.connect(campi.setVisible)
    d.corpo.addWidget(campi)
    errore = etichetta("", "errore")
    d.corpo.addWidget(errore)
    esito = {"ok": False}

    def salva():
        if not nome.text().strip():
            errore.setText("Scrivi il nome.")
            return
        c.nome, c.colore, c.cliente = nome.text().strip(), scelto["i"], cliente.isChecked()
        c.telefono, c.email, c.indirizzo = tel.text().strip(), mail.text().strip(), ind.text().strip()
        esito["ok"] = True
        d.accept()
    nome.returnPressed.connect(salva)
    d.pulsanti([("Annulla", "ghost", d.reject), ("Salva", "accento", salva)])
    nome.setFocus()
    d.exec()
    return esito["ok"]


def dialogo_promemoria(parent, n):
    """(ms, ripeti) da salvare; (0, 0) = togli; None = annullato."""
    d = TkDialog(parent, 400)
    d.testa(None, "Promemoria", "Ti avviso mentre tk-note è aperto, e sul telefono con una notifica.")
    if n.promemoria:
        inizio = datetime.fromtimestamp(n.promemoria / 1000)
    else:
        domani = datetime.now() + timedelta(days=1)
        inizio = domani.replace(hour=9, minute=0, second=0, microsecond=0)
    quando = QDateTimeEdit(QDateTime(inizio.year, inizio.month, inizio.day, inizio.hour, inizio.minute, 0))
    quando.setCalendarPopup(True)
    quando.setDisplayFormat("dddd d MMMM yyyy   HH:mm")
    d.corpo.addWidget(quando)
    ripeti = QComboBox()
    ripeti.addItems(dati.RIPETI)
    ripeti.setCurrentIndex(n.ripeti)
    d.corpo.addWidget(ripeti)
    esito = {"v": None}

    def salva():
        q = quando.dateTime().toPython()
        esito["v"] = (int(q.timestamp() * 1000), ripeti.currentIndex())
        d.accept()
    voci = [("Annulla", "ghost", d.reject), ("Salva", "accento", salva)]
    if n.promemoria:
        voci.insert(0, ("Togli", "ghost", lambda: (esito.__setitem__("v", (0, 0)), d.accept())))
    d.pulsanti(voci)
    d.exec()
    return esito["v"]


def prossimo_promemoria(n, da=None):
    if not n.promemoria:
        return None
    return dati.prossima(datetime.fromtimestamp(n.promemoria / 1000), n.ripeti, da or datetime.now())


def testo_conteggio(archivio, c):
    nc, nn, nd = archivio.conteggio(c.id)
    parti = [quanti(nc, "cartella", "cartelle") if nc else "", quanti(nn, "nota", "note") if nn else "",
             quanti(nd, "documento", "documenti") if nd else ""]
    return " · ".join(p for p in parti if p) or "Vuota"


# ───────────────────────── card ─────────────────────────

class CardNota(Cliccabile):
    """Una nota: fondo del suo colore con la striscia a sinistra, titolo, anteprima, data e promemoria."""

    def __init__(self, ctx, n, griglia=False, mostra_cartella=True):
        super().__init__("notacard")
        self.ctx, self.n = ctx, n
        _, self._fondo, self._striscia = colore_nota(n.colore)
        self._sopra = False
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 12, 14, 12)
        v.setSpacing(5)
        testa = QHBoxLayout()
        testa.setSpacing(6)
        titolo = QLabel(n.nome_visibile)
        titolo.setWordWrap(True)
        titolo.setTextFormat(Qt.TextFormat.PlainText)
        f = titolo.font()
        f.setPointSizeF(f.pointSizeF() + 1.5)
        f.setBold(True)
        f.setStrikeOut(n.fatta)
        titolo.setFont(f)
        titolo.setStyleSheet(f"color:{GRIGIO_500 if n.fatta else NAVY}; background:transparent;")
        testa.addWidget(titolo, 1)
        for cond, nome in ((n.protetta, "lucchetto"), (n.fatta, "spunta")):
            if cond:
                l = QLabel()
                l.setPixmap(ic(nome, self._striscia, 16).pixmap(16, 16))
                l.setStyleSheet("background:transparent;")
                testa.addWidget(l, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(testa)
        anteprima = self._anteprima(griglia)
        if anteprima:
            a = QLabel(anteprima)
            a.setWordWrap(True)
            a.setTextFormat(Qt.TextFormat.PlainText)
            a.setStyleSheet("color:#334155; background:transparent; font-size:13px;")
            if n.protetta:
                a.setStyleSheet("color:#64748b; background:transparent; font-size:13px; font-style:italic;")
            v.addWidget(a)
        if griglia:
            v.addStretch(1)
        piede = QHBoxLayout()
        piede.setSpacing(8)
        dove = ctx.archivio.nome_percorso(n.cartella) if mostra_cartella and n.cartella else ""
        info = dati.data_breve(n.modificata) + (f"  ·  {dove}" if dove else "")
        li = QLabel(info)
        li.setStyleSheet("color:#64748b; background:transparent; font-size:11.5px; font-weight:600;")
        piede.addWidget(li, 1)
        p = prossimo_promemoria(n)
        if p is not None:
            pill = QLabel(f"{dati.data_breve(int(p.timestamp() * 1000))}" +
                          (f" {dati.ora(p)}" if p.date() != datetime.now().date() else ""))
            pill.setStyleSheet(f"background:rgba(255,255,255,.75); color:{ACCENTO_SCURO}; border-radius:9px;"
                               f" padding:2px 8px; font-size:11.5px; font-weight:800;")
            piede.addWidget(pill)
        v.addLayout(piede)
        if griglia:
            self.setFixedSize(258, 190)
        self.clic.connect(lambda: ctx.apri_nota(n))
        self.menu.connect(lambda pos: azioni_nota(ctx, self, n, pos))

    def _anteprima(self, griglia):
        n = self.n
        if n.protetta:
            return "Contenuto protetto dal PIN"
        if n.scheda:
            from tknote.conto import euro, giorno_scritto
            from tknote.scheda import Scheda
            s = Scheda.da_testo(n.testo)
            prima = " · ".join(x for x in ((s.nome if n.titolo.strip() else ""), s.oggetto, giorno_scritto(s.data)) if x)
            return prima + (f"\nTotale {euro(s.totale)}" if s.totale else "")
        if n.conto:
            from tknote.conto import Conto, euro
            c = Conto.da_testo(n.testo)
            fattura = f"Fattura n. {c.fattura}\n" if c.fattura else ""
            if c.saldato:
                return fattura + "Saldato"
            if c.resta < 0:
                return fattura + f"Pagato in più {euro(-c.resta)}"
            return fattura + f"Resta da avere {euro(c.resta)}"
        massimo = 6 if griglia else 3
        if n.lista:
            righe = [r for r in n.righe if r.testo.strip()]
            fuori = righe[massimo:]
            t = "\n".join(("✓ " if r.fatta else "○ ") + r.testo.strip() for r in righe[:massimo])
            return t + (f"\n+ altre {len(fuori)}" if fuori else "")
        righe = [r for r in n.testo.strip().split("\n") if r.strip()]
        if not n.titolo.strip():
            righe = righe[1:]
        t = "\n".join(righe[:massimo])
        return t[:400]

    def enterEvent(self, e):
        self._sopra = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._sopra = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)
        fondo = QColor(self._fondo)
        p.fillPath(path, fondo.darker(104) if self._sopra else fondo)
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(0, 0, 6, self.height()), QColor(self._striscia))
        p.restore()
        p.setPen(QPen(QColor(15, 23, 42, 60 if self._sopra else 26), 1))
        p.drawPath(path)


class CardCartella(Cliccabile):
    def __init__(self, ctx, c):
        super().__init__("card")
        self.setMinimumHeight(66)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 10, 14, 10)
        h.setSpacing(12)
        h.addWidget(riquadro_icona("persona" if c.cliente else "cartella", colore_nota(c.colore)[2]))
        col = QVBoxLayout()
        col.setSpacing(1)
        nome = QLabel(c.nome)
        nome.setObjectName("nome")
        nome.setTextFormat(Qt.TextFormat.PlainText)
        col.addWidget(nome)
        sotto = testo_conteggio(ctx.archivio, c)
        if c.cliente and c.telefono:
            sotto = f"{c.telefono}  ·  {sotto}"
        col.addWidget(etichetta(sotto, "piccolo"))
        h.addLayout(col, 1)
        f = QLabel()
        f.setPixmap(ic("avanti", "#94a3b8", 18).pixmap(18, 18))
        h.addWidget(f)
        self.clic.connect(lambda: ctx.apri_cartella(c))
        self.menu.connect(lambda pos: azioni_cartella(ctx, self, c, pos))


class RigaDocumento(Cliccabile):
    def __init__(self, ctx, d):
        super().__init__("card")
        self.setMinimumHeight(62)
        h = QHBoxLayout(self)
        h.setContentsMargins(12, 9, 8, 9)
        h.setSpacing(12)
        icona, colore = ASPETTO_DOC[d.tipo]
        h.addWidget(riquadro_icona(icona, colore, 40))
        col = QVBoxLayout()
        col.setSpacing(1)
        nome = QLabel(d.nome)
        nome.setObjectName("nome")
        nome.setTextFormat(Qt.TextFormat.PlainText)
        col.addWidget(nome)
        est = d.estensione.upper() or "FILE"
        col.addWidget(etichetta(f"{est}  ·  {dati.dimensione(d.dimensione)}  ·  {dati.data_breve(d.creata)}",
                                "piccolo"))
        h.addLayout(col, 1)
        h.addWidget(mini("altro", "Altro", lambda: azioni_documento(ctx, self, d, None), stile="trasp"))
        self.clic.connect(lambda: ctx.apri_documento(d))
        self.menu.connect(lambda pos: azioni_documento(ctx, self, d, pos))


class ElencoNote(QWidget):
    """Le note in righe (una sotto l'altra) o in griglia."""

    def __init__(self, ctx, note, griglia, mostra_cartella=True):
        super().__init__()
        if griglia:
            lay = LayoutFluido(self, 12)
        else:
            lay = QVBoxLayout(self)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(8)
        for n in note:
            lay.addWidget(CardNota(ctx, n, griglia, mostra_cartella))


def titolo_sezione(testo):
    l = etichetta(testo.upper(), "titolosezione")
    l.setContentsMargins(4, 8, 0, 2)
    return l


# ───────────────────────── menu delle azioni ─────────────────────────

def _menu(parent, voci, pos):
    """voci = [(icona, testo, funzione) | None per la riga]; pos None = sotto il cursore."""
    m = QMenu(parent)
    for v in voci:
        if v is None:
            m.addSeparator()
            continue
        icona, testo, f = v
        a = m.addAction(ic(icona, ROSSO if icona == "cestino" else NAVY, 18), testo)
        a.triggered.connect(f)
    from PySide6.QtGui import QCursor
    m.exec(pos if pos is not None else QCursor.pos())


def azioni_nota(ctx, parent, n, pos=None):
    a = ctx.archivio

    def fatta():
        n.fatta = not n.fatta
        a.salva_nota(n, toccata=False)

    def sposta():
        s = scegli_cartella(ctx.finestra, a, attuale=n.cartella)
        if s is not None:
            n.cartella = s[0]
            a.salva_nota(n, toccata=False)

    def protezione():
        if cambia_protezione(ctx, n):
            a.salva_nota(n, toccata=False)

    def copia():
        if n.protetta and not chiedi_pin(ctx.finestra, ctx.sicurezza):
            return
        copia_testo("\n\n".join(t for t in (n.titolo, n.come_testo) if t.strip()))
        ctx.avvisa("Testo copiato")

    def archivia():
        n.archiviata = not n.archiviata
        a.salva_nota(n, toccata=False)
        ctx.avvisa("Nota archiviata" if n.archiviata else "Nota tolta dall'archivio")

    def elimina():
        if n.protetta and not chiedi_pin(ctx.finestra, ctx.sicurezza):
            return
        cestina_con_annulla(ctx, n, "Nota spostata nel cestino")

    def riepilogo():
        if n.protetta and not chiedi_pin(ctx.finestra, ctx.sicurezza):
            return
        from tknote.conto import Conto
        from tknote.conto_ui import manda_riepilogo
        manda_riepilogo(ctx, Conto.da_testo(n.testo), n.titolo)

    def manda_scheda():
        if n.protetta and not chiedi_pin(ctx.finestra, ctx.sicurezza):
            return
        from tknote.scheda import Scheda
        from tknote.scheda_ui import PannelloScheda
        PannelloScheda(ctx, Scheda.da_testo(n.testo), n, "#ea580c", lambda: None).manda()

    _menu(parent, ([("posta", "Manda il riepilogo al cliente", riepilogo)] if n.conto else []) +
          ([("posta", "Manda al cliente", manda_scheda)] if n.scheda else []) + [
        ("spunta", "Segna da fare" if n.fatta else "Segna come fatta", fatta),
        ("sposta", "Sposta in una cartella", sposta),
        ("lucchetto-aperto" if n.protetta else "lucchetto",
         "Togli la protezione" if n.protetta else "Proteggi con il PIN", protezione),
        ("copia", "Copia il testo", copia),
        ("archivio", "Togli dall'archivio" if n.archiviata else "Archivia", archivia),
        None,
        ("cestino", "Elimina", elimina),
    ], pos)


def cambia_protezione(ctx, n):
    """Protegge una nota col PIN o le toglie la protezione. Vero se è cambiata."""
    if not n.protetta and not ctx.sicurezza.ha_pin:
        if not imposta_pin(ctx.finestra, ctx.sicurezza):
            return False
    elif not chiedi_pin(ctx.finestra, ctx.sicurezza, "Togli la protezione" if n.protetta else "Proteggi la nota"):
        return False
    n.protetta = not n.protetta
    return True


def cestina_con_annulla(ctx, o, testo):
    ctx.archivio.cestina(o)
    ctx.avvisa(testo, annulla=lambda: ctx.archivio.ripristina(o))


def azioni_cartella(ctx, parent, c, pos=None):
    a = ctx.archivio

    def modifica():
        copia = Cartella(**{k: getattr(c, k) for k in ("nome", "id", "uid", "agg", "padre", "colore", "cliente",
                                                         "telefono", "email", "indirizzo", "creata", "cestinata")})
        if dialogo_cartella(ctx.finestra, copia, "Modifica cartella"):
            for k in ("nome", "colore", "cliente", "telefono", "email", "indirizzo"):
                setattr(c, k, getattr(copia, k))
            a.salva_cartella(c)

    def sposta():
        s = scegli_cartella(ctx.finestra, a, attuale=c.padre, escludi=c.id, titolo="Dove la sposto?")
        if s is not None and not a.sposta_cartella(c, s[0]):
            avviso(ctx.finestra, "Una cartella non può andare dentro sé stessa.")

    def elimina():
        dentro = testo_conteggio(a, c)
        testo = ("La cartella va nel cestino." if dentro == "Vuota"
                 else f"Va nel cestino con tutto quello che contiene: {dentro}.")
        if conferma(ctx.finestra, f"Eliminare «{c.nome}»?", testo, "Elimina", "cestino"):
            cestina_con_annulla(ctx, c, "Cartella spostata nel cestino")

    _menu(parent, [("modifica", "Modifica", modifica), ("sposta", "Sposta", sposta), None,
                   ("cestino", "Elimina", elimina)], pos)


def apri_con_altro(ctx, d):
    try:
        f = ctx.archivio.copia_aperta(d)
    except Exception:
        avviso(ctx.finestra, "Non sono riuscito ad aprire il documento.")
        return
    if not QDesktopServices.openUrl(QUrl.fromLocalFile(f)):
        avviso(ctx.finestra, "Sul computer non c'è un programma che apre questo tipo di file.")


def salva_copia(ctx, d):
    dest, _ = QFileDialog.getSaveFileName(ctx.finestra, "Salva una copia",
                                          os.path.join(os.path.expanduser("~"), d.nome))
    if not dest:
        return
    try:
        shutil.copyfile(ctx.archivio.file_di(d), dest)
        ctx.avvisa("Copia salvata")
    except OSError:
        avviso(ctx.finestra, "Non sono riuscito a salvare la copia.")


def azioni_documento(ctx, parent, d, pos=None):
    a = ctx.archivio

    def sostituisci():
        f, _ = QFileDialog.getOpenFileName(ctx.finestra, "Scegli un file dello stesso tipo")
        if not f:
            return
        if os.path.splitext(f)[1].lower().lstrip(".") != d.estensione:
            avviso(ctx.finestra, "Scegli un file dello stesso tipo.")
            return
        if not conferma(ctx.finestra, f"Sostituire «{d.nome}»?",
                        f"Al suo posto va «{os.path.basename(f)}». Non si può annullare.", "Sostituisci"):
            return
        try:
            a.sostituisci_documento(d, f)
            ctx.avvisa("Documento sostituito")
        except Exception:
            avviso(ctx.finestra, "Non sono riuscito a sostituire il documento.")

    def rinomina():
        from tknote.grafica import chiedi_testo
        base, est = os.path.splitext(d.nome)
        t = chiedi_testo(ctx.finestra, "Rinomina", base, "Nome del documento")
        if t:
            d.nome = t + est
            a.salva_documento(d)

    def sposta():
        s = scegli_cartella(ctx.finestra, a, attuale=d.cartella, titolo="In quale cartella?")
        if s is None:
            return
        if s[0] is None:
            avviso(ctx.finestra, "I documenti stanno sempre dentro una cartella.")
            return
        d.cartella = s[0]
        a.salva_documento(d)

    _menu(parent, [
        ("doc", "Apri", lambda: ctx.apri_documento(d)),
        ("esterno", "Apri con un altro programma", lambda: apri_con_altro(ctx, d)),
        ("salva", "Salva una copia…", lambda: salva_copia(ctx, d)),
        ("aggiorna", "Sostituisci con un altro file", sostituisci),
        ("modifica", "Rinomina", rinomina),
        ("sposta", "Sposta", sposta),
        None,
        ("cestino", "Elimina", lambda: cestina_con_annulla(ctx, d, "Documento spostato nel cestino")),
    ], pos)


def aggiungi_documenti(ctx, cartella, percorsi):
    """Copia dentro tk-note i file scelti o trascinati sulla cartella."""
    fatti = 0
    for p in percorsi:
        if not os.path.isfile(p):
            continue
        try:
            ctx.archivio.aggiungi_documento(cartella, os.path.basename(p), p)
            fatti += 1
        except Exception:
            avviso(ctx.finestra, f"Non sono riuscito ad aggiungere «{os.path.basename(p)}».")
    if fatti:
        ctx.avvisa("Documento aggiunto" if fatti == 1 else f"{fatti} documenti aggiunti")


# ───────────────────────── pagina di base ─────────────────────────

class Pagina(QWidget):
    """Testata (indietro, titolo, sottotitolo, azioni) e contenuto che scorre; `riempi()` lo ricostruisce."""

    def __init__(self, ctx, titolo, indietro=False, scorre=True):
        super().__init__()
        self.setObjectName("pagina")
        self.ctx = ctx
        self.sporca = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        self.testa = QHBoxLayout()
        self.testa.setSpacing(10)
        if indietro:
            self.testa.addWidget(mini("indietro", "Indietro (Esc)", ctx.indietro))
        col = QVBoxLayout()
        col.setSpacing(0)
        self.l_titolo = etichetta(titolo, "titolopagina")
        self.l_titolo.setTextFormat(Qt.TextFormat.PlainText)
        self.l_sotto = etichetta("", "piccolo")
        self.l_sotto.setTextFormat(Qt.TextFormat.PlainText)
        col.addWidget(self.l_titolo)
        col.addWidget(self.l_sotto)
        self.testa.addLayout(col, 1)
        self.azioni = QHBoxLayout()
        self.azioni.setSpacing(8)
        self.testa.addLayout(self.azioni)
        v.addLayout(self.testa)
        if scorre:
            self.scroll = QScrollArea()
            self.scroll.setWidgetResizable(True)
            self.scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            w = QWidget()
            w.setObjectName("pagina")
            self.corpo = QVBoxLayout(w)
            self.corpo.setContentsMargins(2, 2, 10, 16)
            self.corpo.setSpacing(8)
            self.scroll.setWidget(w)
            v.addWidget(self.scroll, 1)
        else:
            self.scroll = None
            self.corpo = QVBoxLayout()
            self.corpo.setSpacing(10)
            v.addLayout(self.corpo, 1)

    def riempi(self):
        pass

    def aggiorna(self):
        barra = self.scroll.verticalScrollBar() if self.scroll else None
        y = barra.value() if barra else 0
        svuota(self.corpo)
        self.riempi()
        if self.scroll:
            self.corpo.addStretch(1)
            QTimer.singleShot(0, lambda: barra.setValue(y))
        self.sporca = False

    def lascia(self):
        """La pagina esce di scena (indietro o cambio di sezione)."""
