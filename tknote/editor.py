"""Editor delle note e delle liste, e lettore dei documenti (PDF, immagini, fogli di calcolo, testi).
Gemelli di lib/schermate/nota.dart e lettore.dart del telefono."""
import os

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap, QTextCharFormat
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPlainTextEdit,
                               QPushButton, QScrollArea, QTableView, QTabWidget, QTextEdit, QVBoxLayout, QWidget)

from tknote import ACCENTO_SCURO, dati, lettura
from tknote.conto import Conto
from tknote.comuni import (Pagina, apri_con_altro, apri_url, azioni_documento, cambia_protezione,
                           cestina_con_annulla, copia_testo, dialogo_promemoria, prossimo_promemoria,
                           scegli_cartella, svuota)
from tknote.dati import RigaLista
from tknote.grafica import (ASPETTO_DOC, COLORI_NOTA, GRIGIO_500, NAVY, LayoutFluido, StatoVuoto, colore_nota,
                            etichetta, ic, mini, pulsante, scelta)
from tknote.link import AZIONI, ICONE, trova_collegamenti
from tknote.lingua import T


class Foglio(QFrame):
    """Il foglio della nota: fondo del colore scelto con la striscia a sinistra (come le card)."""

    def __init__(self):
        super().__init__()
        self.fondo, self.striscia = "#ffffff", "#94a3b8"

    def colori(self, fondo, striscia):
        self.fondo, self.striscia = fondo, striscia
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.fillPath(path, QColor(self.fondo))
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(0, 0, 7, self.height()), QColor(self.striscia))
        p.restore()
        p.setPen(QPen(QColor(15, 23, 42, 28), 1))
        p.drawPath(path)


class RigaVoce(QWidget):
    """Una voce della lista: spunta, testo, su/giù, togli. Invio = voce nuova, Backspace su vuota = toglie."""

    def __init__(self, editor, riga):
        super().__init__()
        self.editor = editor
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.casella = QCheckBox()
        self.casella.setChecked(riga.fatta)
        self.casella.setCursor(Qt.CursorShape.PointingHandCursor)
        self.casella.toggled.connect(self._spunta)
        h.addWidget(self.casella)
        self.campo = QLineEdit(riga.testo)
        self.campo.setObjectName("voce")
        self.campo.setPlaceholderText(T("Voce"))
        self.campo.textEdited.connect(lambda _: editor.modificato())
        self.campo.installEventFilter(self)
        h.addWidget(self.campo, 1)
        for icona, tip, f in (("su", T("Sposta su (Alt+↑)"), lambda: editor.sposta_voce(self, -1)),
                              ("giu", T("Sposta giù (Alt+↓)"), lambda: editor.sposta_voce(self, 1)),
                              ("chiudi", T("Togli"), lambda: editor.togli_voce(self))):
            h.addWidget(mini(icona, tip, f, "#64748b", "trasp"))
        self._stile()

    def _spunta(self):
        self._stile()
        self.editor.modificato()

    def _stile(self):
        f = self.campo.font()
        f.setStrikeOut(self.casella.isChecked())
        self.campo.setFont(f)
        self.campo.setStyleSheet(f"color:{GRIGIO_500 if self.casella.isChecked() else NAVY};")

    @property
    def riga(self):
        return RigaLista(self.campo.text(), self.casella.isChecked())

    def eventFilter(self, o, e):
        if e.type() == QEvent.Type.KeyPress:
            k, alt = e.key(), bool(e.modifiers() & Qt.KeyboardModifier.AltModifier)
            if k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.editor.nuova_voce(dopo=self)
                return True
            if k == Qt.Key.Key_Backspace and not self.campo.text():
                self.editor.togli_voce(self, a_tastiera=True)
                return True
            if k in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                verso = -1 if k == Qt.Key.Key_Up else 1
                if alt:
                    self.editor.sposta_voce(self, verso)
                else:
                    self.editor.vai_voce(self, verso)
                return True
        return False


class EditorNota(Pagina):
    """Note e liste si salvano da sole. Una scheda o un conto appena creati (nuova) restano solo se lo decide l'utente:
    c'è il tasto «Salva», e uscendo senza averlo premuto si chiede. Intanto quello che si scrive è al sicuro
    nell'archivio (se il computer si spegne non si perde): «Non salvare» lo toglie."""

    def __init__(self, ctx, n, nuova=False):
        super().__init__(ctx, "", indietro=True, scorre=False)
        self.n = n
        self.voci = []
        self.testo = None
        self._scarta = False
        self.da_confermare = bool((n.scheda or n.conto) and (nuova or n.id == 0))
        self._toccata = False
        self._timer = QTimer(self, singleShot=True, interval=900, timeout=self.salva)
        self._timer_link = QTimer(self, singleShot=True, interval=350, timeout=self._collegamenti)
        self._salvata = self._istantanea() if n.id else None
        if n.uid:
            ctx.archivio.nota_aperta = n.uid
        self.b_colore = mini("colore", T("Colore"), self._menu_colore)
        self.b_prom = mini("sveglia", T("Promemoria"), self._promemoria)
        self.b_lock = mini("lucchetto", T("Proteggi con il PIN"), self._protezione)
        self.b_salva = pulsante(T("Salva"), self.conferma_salva, "spunta", "accento", "#ffffff",
                                T("Tienila nella cartella"))
        self.b_salva.setVisible(self.da_confermare)
        self.azioni.addWidget(self.b_salva)
        for b in (self.b_colore, self.b_prom, self.b_lock):
            self.azioni.addWidget(b)
        self.azioni.addWidget(mini("altro", T("Altro"), self._altro))
        self.foglio = Foglio()
        fv = QVBoxLayout(self.foglio)
        fv.setContentsMargins(30, 18, 26, 14)
        fv.setSpacing(6)
        self.titolo = QLineEdit(n.titolo)
        self.titolo.setObjectName("titolonota")
        self.titolo.setPlaceholderText(T("Cliente o descrizione") if n.conto else (T("Titolo (facoltativo)") if n.scheda else T("Titolo")))
        self.titolo.textEdited.connect(lambda _: self.modificato())
        self.titolo.returnPressed.connect(self._dopo_titolo)
        fv.addWidget(self.titolo)
        self.zona = QVBoxLayout()
        self.zona.setSpacing(4)
        fv.addLayout(self.zona, 1)
        self.chip_w = QWidget()
        self.chip_w.setStyleSheet("background:transparent;")
        self.chip = LayoutFluido(self.chip_w, 6)
        fv.addWidget(self.chip_w)
        self.info = QLabel()
        self.info.setStyleSheet("color:#64748b; font-size:11.5px; font-weight:600; background:transparent;")
        fv.addWidget(self.info)
        self.corpo.addWidget(self.foglio, 1)
        self._costruisci_zona()
        self._aspetto()
        QTimer.singleShot(0, self._fuoco_iniziale)

    # ── contenuto ──
    def _istantanea(self):
        n = self.n
        return (n.titolo, n.testo, tuple((r.testo, r.fatta) for r in n.righe), n.lista, n.colore, n.promemoria,
                n.ripeti, n.protetta, n.cartella, n.fatta, n.archiviata)

    def _costruisci_zona(self):
        svuota(self.zona)
        self.voci, self.testo, self.conto, self.scheda = [], None, None, None
        if self.n.scheda:
            from tknote.scheda import Scheda
            from tknote.scheda_ui import PannelloScheda
            self.scheda = Scheda.da_testo(self.n.testo)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }")
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.pannello = PannelloScheda(self.ctx, self.scheda, self.n, colore_nota(self.n.colore)[2], self.modificato)
            scroll.setWidget(self.pannello)
            self.zona.addWidget(scroll, 1)
        elif self.n.conto:
            from tknote.conto_ui import PannelloConto
            self.conto = Conto.da_testo(self.n.testo)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }")
            self.pannello = PannelloConto(self.ctx, self.conto, colore_nota(self.n.colore)[2], self.modificato,
                                          lambda: self.titolo.text())
            scroll.setWidget(self.pannello)
            self.zona.addWidget(scroll, 1)
        elif not self.n.lista:
            self.testo = QPlainTextEdit()
            self.testo.setObjectName("testonota")
            self.testo.setPlaceholderText(T("Scrivi qui…"))
            self.testo.setPlainText(self.n.testo)
            self.testo.textChanged.connect(self.modificato)
            self.zona.addWidget(self.testo, 1)
        else:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }")
            w = QWidget()
            self.l_voci = QVBoxLayout(w)
            self.l_voci.setContentsMargins(0, 4, 6, 4)
            self.l_voci.setSpacing(2)
            for r in (self.n.righe or [RigaLista("")]):
                self._metti_voce(RigaVoce(self, r))
            agg = pulsante(T("Aggiungi una voce"), lambda: self.nuova_voce(), "piu", "link", ACCENTO_SCURO)
            self.l_voci.addWidget(agg, 0, Qt.AlignmentFlag.AlignLeft)
            self.l_voci.addStretch(1)
            scroll.setWidget(w)
            self.zona.addWidget(scroll, 1)
        self._collegamenti()

    def _metti_voce(self, v, indice=None):
        if indice is None:
            indice = len(self.voci)
        self.voci.insert(indice, v)
        self.l_voci.insertWidget(indice, v)

    def _fuoco_iniziale(self):
        if self.n.id == 0 and not self.n.titolo:
            self.titolo.setFocus()
        elif self.testo is not None:
            self.testo.setFocus()
            c = self.testo.textCursor()
            c.movePosition(c.MoveOperation.End)
            self.testo.setTextCursor(c)

    def _dopo_titolo(self):
        if self.testo is not None:
            self.testo.setFocus()
        elif self.voci:
            self.voci[0].campo.setFocus()

    def nuova_voce(self, dopo=None):
        i = self.voci.index(dopo) + 1 if dopo in self.voci else len(self.voci)
        v = RigaVoce(self, RigaLista(""))
        self._metti_voce(v, i)
        v.campo.setFocus()
        self.modificato()

    def togli_voce(self, v, a_tastiera=False):
        if v not in self.voci:
            return
        i = self.voci.index(v)
        if a_tastiera and len(self.voci) == 1:
            return
        self.voci.remove(v)
        v.hide()
        v.deleteLater()
        if a_tastiera and self.voci:
            c = self.voci[max(0, i - 1)].campo
            c.setFocus()
            c.end(False)
        self.modificato()

    def sposta_voce(self, v, verso):
        i = self.voci.index(v)
        j = i + verso
        if not 0 <= j < len(self.voci):
            return
        self.voci.pop(i)
        self.l_voci.removeWidget(v)
        self._metti_voce(v, j)
        v.campo.setFocus()
        self.modificato()

    def vai_voce(self, v, verso):
        j = self.voci.index(v) + verso
        if 0 <= j < len(self.voci):
            self.voci[j].campo.setFocus()

    def _leggi(self):
        n = self.n
        n.titolo = self.titolo.text()
        if n.scheda and self.scheda is not None:
            n.testo = self.scheda.testo
        elif n.conto and self.conto is not None:
            n.testo = self.conto.testo
        elif n.lista:
            n.righe = [v.riga for v in self.voci]
        elif self.testo is not None:
            n.testo = self.testo.toPlainText()

    def modificato(self):
        self._toccata = True
        self._timer.start()
        self._timer_link.start()

    def salva(self):
        self._timer.stop()
        if self._scarta:
            return
        self._leggi()
        n = self.n
        if self._niente_da_salvare():
            return
        ist = self._istantanea()
        if ist == self._salvata:
            return
        contenuto = self._salvata is None or ist[:4] != self._salvata[:4]
        self.ctx.archivio.salva_nota(n, toccata=contenuto)
        self._salvata = ist
        self.ctx.archivio.nota_aperta = n.uid
        self._aspetto()

    def _niente_da_salvare(self):
        n = self.n
        return n.id == 0 and (n.vuota or (n.conto and not n.titolo.strip() and not self.conto.fattura
                                          and not self.conto.importo and not self.conto.pagamenti and not self.conto.rate))

    def conferma_salva(self):
        """Il tasto «Salva»: da qui in poi resta, e le modifiche dopo si salvano da sole."""
        if self.n.id == 0:
            self._leggi()
            if self._niente_da_salvare():
                self.ctx.avvisa(T("Scrivi prima il cliente o l'importo"))
                return
        self.da_confermare = False
        self.b_salva.hide()
        self.salva()
        self._aspetto()
        dove = self.ctx.archivio.nome_percorso(self.n.cartella) if self.n.cartella else ""
        self.ctx.avvisa(T("Salvata in «{0}»", dove) if dove and self.n.scheda else T("Salvato in «{0}»", dove) if dove
                        else T("Salvata") if self.n.scheda else T("Salvato"))

    def chiedi_se_tenere(self):
        """Uscendo da una scheda o un conto nuovo senza aver premuto «Salva»."""
        if not self.da_confermare or self._scarta:
            return
        self._leggi()
        self.da_confermare = False
        if self.n.id == 0 and (not self._toccata or self._niente_da_salvare()):
            self._butta()  # aperta e richiusa senza scrivere niente
            return
        nome = f"«{self.scheda.titolo_mostrato}»" if self.scheda is not None else T("il conto da incassare")
        # chiusa con Esc = si tiene: un lavoro scritto non si butta per sbaglio
        if scelta(self.ctx.finestra, T("Salvare {0}?", nome),
                  T("Se era solo una prova, premi «Non salvare» e non resta niente. Se salvi, resta nella cartella.")
                  if self.n.cartella else
                  T("Se era solo una prova, premi «Non salvare» e non resta niente. Se salvi, resta fra le note."),
                  [(T("Non salvare"), "ghost"), (T("Salva"), "accento")]) == 0:
            self._butta()

    def _butta(self):
        self._timer.stop()
        self._timer_link.stop()
        self._scarta = True
        if self.n.id:
            self.ctx.archivio.elimina(self.n)

    def lascia(self):
        self.chiedi_se_tenere()
        self.salva()
        self.ctx.archivio.nota_aperta = None

    def aggiorna(self):
        """L'archivio è cambiato: l'editor non si ricostruisce (la sincronizzazione non tocca la nota aperta)."""
        a = self.ctx.archivio
        if self.n.id and (a.nota(self.n.id) is None or self.n.cestinata):
            self._scarta = True
            QTimer.singleShot(0, self.ctx.indietro)
            return
        self._aspetto()
        self.sporca = False

    # ── aspetto ──
    def _aspetto(self):
        n, a = self.n, self.ctx.archivio
        _, fondo, striscia = colore_nota(n.colore)
        self.foglio.colori(fondo, striscia)
        tipo = (self.scheda.nome_mostrato if self.scheda else T("Scheda lavori")) if n.scheda else \
            (T("Conto da incassare") if n.conto else (T("Lista") if n.lista else T("Nota")))
        self.l_titolo.setText(tipo + (T("  ·  fatta") if n.fatta else ""))
        dove = a.nome_percorso(n.cartella) if n.cartella else T("Note")
        self.l_sotto.setText(dove + (T("  ·  nell'archivio") if n.archiviata else ""))
        self.b_colore.setIcon(ic("colore", striscia, 18))
        self.b_prom.setIcon(ic("sveglia", ACCENTO_SCURO if n.promemoria else NAVY, 18))
        self.b_lock.setIcon(ic("lucchetto" if n.protetta else "lucchetto-aperto",
                               ACCENTO_SCURO if n.protetta else NAVY, 18))
        self.b_lock.setToolTip(T("Togli la protezione") if n.protetta else T("Proteggi con il PIN"))
        parti = [T("Modificata {0}", dati.data_ora(n.modificata)) if n.id else T("Nuova: si salva da sola mentre scrivi")]
        if self.da_confermare:
            parti = [T("Nuova: premi «Salva» per tenerla") if n.scheda else T("Nuovo: premi «Salva» per tenerlo")]
        p = prossimo_promemoria(n)
        if p is not None:
            parti.append(T("Promemoria {0}", dati.data_ora(int(p.timestamp() * 1000))) +
                         (f", {dati.RIPETI[n.ripeti].lower()}" if n.ripeti else ""))
        elif n.promemoria:
            parti.append(T("Promemoria passato"))
        if n.protetta:
            parti.append(T("Protetta dal PIN"))
        self.info.setText("   ·   ".join(parti))

    def _collegamenti(self):
        svuota(self.chip)
        if self.testo is not None:
            t = self.testo.toPlainText()
        else:
            t = "\n".join(v.campo.text() for v in self.voci)
        trovati, visti = [], set()
        for c in trova_collegamenti(self.titolo.text() + "\n" + t):
            if (c.tipo, c.testo) not in visti:
                visti.add((c.tipo, c.testo))
                trovati.append(c)
        for c in trovati[:16]:
            b = QPushButton(c.testo if len(c.testo) < 42 else c.testo[:40] + "…")
            b.setObjectName("chip")
            b.setIcon(ic(ICONE[c.tipo], ACCENTO_SCURO, 16))
            b.setIconSize(QSize(16, 16))
            b.setToolTip(AZIONI[c.tipo])
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, x=c, w=b: self._menu_link(x, w))
            self.chip.addWidget(b)
        self.chip_w.setVisible(bool(trovati))

    def _menu_link(self, c, w):
        m = QMenu(self)
        m.addAction(ic(ICONE[c.tipo], NAVY, 18), AZIONI[c.tipo]).triggered.connect(lambda: apri_url(c.url))
        m.addAction(ic("copia", NAVY, 18), T("Copia")).triggered.connect(
            lambda: (copia_testo(c.testo), self.ctx.avvisa(T("Copiato"))))
        m.exec(w.mapToGlobal(w.rect().bottomLeft()))

    # ── azioni ──
    def _menu_colore(self):
        from tknote.pagine import _pallino
        m = QMenu(self)
        for i, (nome, _, striscia) in enumerate(COLORI_NOTA):
            a = m.addAction(_pallino(striscia), nome + ("   ✓" if i == self.n.colore else ""))
            a.triggered.connect(lambda _=False, k=i: self._colore(k))
        m.exec(self.b_colore.mapToGlobal(self.b_colore.rect().bottomLeft()))

    def _colore(self, k):
        self.n.colore = k
        self.ctx.impostazioni.setValue("colore_nuove", k) if self.n.id == 0 else None
        self.salva()
        self._aspetto()

    def _promemoria(self):
        v = dialogo_promemoria(self.ctx.finestra, self.n)
        if v is None:
            return
        self.n.promemoria, self.n.ripeti = v
        self.salva()
        self._aspetto()

    def _protezione(self):
        if cambia_protezione(self.ctx, self.n):
            self.salva()
            self._aspetto()

    def _altro(self):
        n = self.n
        voci = [("spunta", T("Segna da fare") if n.fatta else T("Segna come fatta"), self._fatta),
                ("sposta", T("Sposta in una cartella"), self._sposta),
                ("copia", T("Copia il testo"), self._copia)]
        if n.scheda:
            voci[0:0] = [("posta", T("Manda al cliente"), lambda: self.pannello.manda()),
                         ("stampa", T("Stampa"), lambda: self.pannello.stampa()),
                         ("pdf", T("Salva il PDF nella cartella"), lambda: self.pannello.salva_pdf())]
        elif n.conto:
            voci.insert(0, ("posta", T("Manda il riepilogo al cliente"), lambda: self.pannello._manda()))
        elif n.lista:
            voci.append(("nota", T("Trasforma in nota di testo"), self._trasforma))
            voci.append(("spunta", T("Togli le voci fatte"), self._togli_fatte))
        else:
            voci.append(("lista", T("Trasforma in lista"), self._trasforma))
        voci.append(("archivio", T("Togli dall'archivio") if n.archiviata else T("Archivia"), self._archivia))
        voci.append(None)
        voci.append(("cestino", T("Elimina"), self._elimina))
        from tknote.comuni import _menu
        _menu(self, voci, None)

    def _fatta(self):
        self.n.fatta = not self.n.fatta
        self.salva()
        self._aspetto()

    def _sposta(self):
        s = scegli_cartella(self.ctx.finestra, self.ctx.archivio, attuale=self.n.cartella)
        if s is not None:
            self.n.cartella = s[0]
            self.salva()
            self._aspetto()

    def _copia(self):
        self._leggi()
        copia_testo("\n\n".join(t for t in (self.n.titolo, self.n.testo_mostrato) if t.strip()))
        self.ctx.avvisa(T("Testo copiato"))

    def _trasforma(self):
        self._leggi()
        n = self.n
        if n.lista:
            n.testo = "\n".join(r.testo for r in n.righe if r.testo.strip())
            n.righe, n.lista = [], False
        else:
            n.righe = [RigaLista(r.strip()) for r in n.testo.split("\n") if r.strip()] or [RigaLista("")]
            n.testo, n.lista = "", True
        self._costruisci_zona()
        self.salva()
        self._aspetto()

    def _togli_fatte(self):
        for v in [v for v in self.voci if v.casella.isChecked()]:
            self.voci.remove(v)
            v.hide()
            v.deleteLater()
        if not self.voci:
            self.nuova_voce()
        self.salva()

    def _archivia(self):
        self.n.archiviata = not self.n.archiviata
        self.salva()
        self._aspetto()
        self.ctx.avvisa(T("Nota archiviata") if self.n.archiviata else T("Nota tolta dall'archivio"))

    def _elimina(self):
        self._timer.stop()
        if self.n.id == 0:
            self._scarta = True
            self.ctx.indietro()
            return
        self.salva()
        self._scarta = True
        cestina_con_annulla(self.ctx, self.n, T("Nota spostata nel cestino"))
        self.ctx.indietro()


# ───────────────────────── lettore dei documenti ─────────────────────────

LEGGIBILI = {"xlsx", "xlsm", "ods", "csv", "docx", "odt", "rtf", "txt", "md", "log", "json", "xml", "html", "htm",
             "ini", "cfg", "tsv"}
ZOOM = [0.5, 0.67, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0]


class ModelloFoglio(QAbstractTableModel):
    def __init__(self, righe):
        super().__init__()
        self.righe = righe
        self.colonne = max((len(r) for r in righe), default=0)
        self.evid = {}  # (riga, colonna) → True se è il risultato attuale della ricerca

    def rowCount(self, parent=QModelIndex()):
        return len(self.righe)

    def columnCount(self, parent=QModelIndex()):
        return self.colonne

    def data(self, i, ruolo=Qt.ItemDataRole.DisplayRole):
        if ruolo in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            r = self.righe[i.row()]
            return r[i.column()] if i.column() < len(r) else ""
        if ruolo == Qt.ItemDataRole.BackgroundRole:
            e = self.evid.get((i.row(), i.column()))
            if e is not None:
                return QBrush(QColor("#fdba74" if e else "#fef08a"))
        return None

    def headerData(self, s, o, ruolo=Qt.ItemDataRole.DisplayRole):
        if ruolo != Qt.ItemDataRole.DisplayRole:
            return None
        if o == Qt.Orientation.Horizontal:
            t, n = "", s + 1
            while n:
                n, r = divmod(n - 1, 26)
                t = chr(65 + r) + t
            return t
        return str(s + 1)


class Lettore(Pagina):
    def __init__(self, ctx, d):
        super().__init__(ctx, d.nome, indietro=True, scorre=False)
        self.did = d.id
        self.zoom = 1.0
        self._hash = None
        self._pdf = None
        self.b_meno = mini("lente-", T("Rimpicciolisci (Ctrl+-)"), lambda: self._zoom(-1))
        self.l_zoom = etichetta("100%", "piccolo")
        self.l_zoom.setFixedWidth(44)
        self.l_zoom.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.b_piu = mini("lente+", T("Ingrandisci (Ctrl++)"), lambda: self._zoom(1))
        for w in (self.b_meno, self.l_zoom, self.b_piu):
            self.azioni.addWidget(w)
        from tknote.modifica_foglio import modifica_foglio
        from tknote.stampa import stampa_documento
        self.b_cerca = mini("cerca", T("Cerca nel documento (Ctrl+F)"), self.cerca_dentro)
        self.b_stampa = mini("stampa", T("Stampa (Ctrl+P)"), lambda: stampa_documento(ctx, self.d, self._letto))
        self.b_modifica = pulsante(T("Modifica il foglio"), lambda: modifica_foglio(ctx, self.d), "modifica", "accento",
                                   "#ffffff")
        for w in (self.b_cerca, self.b_stampa, self.b_modifica):
            self.azioni.addWidget(w)
        self.azioni.addWidget(pulsante(T("Apri con un altro programma"), lambda: apri_con_altro(ctx, self.d), "esterno"))
        self.azioni.addWidget(mini("altro", T("Altro"), lambda: azioni_documento(ctx, self, self.d, None)))
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence("Ctrl+P"), self, activated=lambda: self.b_stampa.isVisible() and self.b_stampa.click())
        self._barra_cerca()
        self.area = QVBoxLayout()
        self.corpo.addLayout(self.area, 1)
        self._carica()

    @property
    def d(self):
        return next((x for x in self.ctx.archivio.tutti_documenti if x.id == self.did), None)

    def aggiorna(self):
        d = self.d
        if d is None or d.cestinata or self.ctx.archivio.cartella_nascosta(d.cartella):
            QTimer.singleShot(0, self.ctx.indietro)
            return
        if d.hash != self._hash:
            self._carica()
        else:
            self._testa()
        self.sporca = False

    def _testa(self):
        d = self.d
        self.l_titolo.setText(d.nome)
        self.l_sotto.setText(f"{d.estensione.upper() or 'FILE'}  ·  {dati.dimensione(d.dimensione)}  ·  "
                             f"{self.ctx.archivio.nome_percorso(d.cartella)}")

    def _carica(self):
        d = self.d
        self._hash = d.hash
        self._testa()
        svuota(self.area)
        self._pdf = None
        self.vista = None
        self._letto = None
        self._tabelle = []
        self._chiudi_cerca()
        f = self.ctx.archivio.file_di(d)
        con_zoom = True
        try:
            if not os.path.isfile(f):
                raise FileNotFoundError
            if d.tipo == dati.PDF:
                self._apri_pdf(f)
            elif d.tipo == dati.IMMAGINE:
                self._apri_immagine(f)
            elif d.estensione in LEGGIBILI:
                self._apri_testo(d, f)
            else:
                raise ValueError
        except Exception:
            svuota(self.area)
            self._non_disponibile(d)
            con_zoom = False
        self.l_zoom.setText(f"{round(self.zoom * 100)}%")
        for w in (self.b_meno, self.l_zoom, self.b_piu):
            w.setVisible(con_zoom)
        from tknote.modifica_foglio import MODIFICABILI
        self.b_cerca.setVisible(con_zoom and d.tipo != dati.IMMAGINE)
        self.b_stampa.setVisible(con_zoom)
        self.b_modifica.setVisible(con_zoom and d.estensione in MODIFICABILI and isinstance(self._letto, list))

    def _non_disponibile(self, d):
        box = QFrame(objectName="cardfissa")
        v = QVBoxLayout(box)
        icona, _ = ASPETTO_DOC[d.tipo]
        v.addStretch(1)
        v.addWidget(StatoVuoto(icona, T("Anteprima non disponibile"),
                               T("Questo tipo di file si apre con un altro programma del computer. Quello che ci salvi "
                               "sopra torna in tk-note.")))
        b = pulsante(T("Apri con un altro programma"), lambda: apri_con_altro(self.ctx, self.d), "esterno", "accento",
                     "#ffffff")
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        v.addStretch(2)
        self.area.addWidget(box, 1)

    # ── PDF ──
    def _apri_pdf(self, f):
        import pymupdf as fitz
        doc = fitz.open(f)
        if doc.needs_pass:
            raise ValueError("protetto")
        self._pdf = doc
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background:#e2e8f0; border-radius:14px; }")
        w = QWidget()
        self._l_pagine = QVBoxLayout(w)
        self._l_pagine.setContentsMargins(16, 16, 16, 16)
        self._l_pagine.setSpacing(14)
        self._pagine = []
        for _ in range(min(doc.page_count, 500)):
            l = QLabel()
            l.setAlignment(Qt.AlignmentFlag.AlignCenter)
            l.setStyleSheet("background:transparent;")
            self._pagine.append(l)
            self._l_pagine.addWidget(l, 0, Qt.AlignmentFlag.AlignHCenter)
        if doc.page_count > 500:
            self._l_pagine.addWidget(etichetta(T("Mostro le prime 500 pagine di {0}: per le altre usa «Apri con un altro programma».", doc.page_count), "piccolo"))
        self._l_pagine.addStretch(1)
        scroll.setWidget(w)
        self.area.addWidget(scroll, 1)
        self.vista = scroll
        self._disegna_pdf()

    def _disegna_pdf(self):
        if self._pdf is None:
            return
        self._prossima = 0
        self._gen = getattr(self, "_gen", 0) + 1
        gen = self._gen
        # dimensioni subito (scorrimento giusto), immagini una pagina alla volta
        for i, l in enumerate(self._pagine):
            r = self._pdf[i].rect
            l.setFixedSize(int(r.width * 1.4 * self.zoom), int(r.height * 1.4 * self.zoom))
            l.setStyleSheet("background:#ffffff;")
            l.clear()
        QTimer.singleShot(0, lambda: self._pagina_pdf(gen))

    def _pagina_pdf(self, gen):
        if gen != self._gen or self._pdf is None or self._prossima >= len(self._pagine):
            return
        import pymupdf as fitz
        i = self._prossima
        self._prossima += 1
        try:
            rapporto = self.devicePixelRatioF()
            scala = 1.4 * self.zoom * rapporto
            pix = self._pdf[i].get_pixmap(matrix=fitz.Matrix(scala, scala), alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
            self._colora_pagina(img, i, scala)
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(rapporto)
            self._pagine[i].setPixmap(pm)
        except Exception:
            pass
        QTimer.singleShot(0, lambda: self._pagina_pdf(gen))

    # ── immagini ──
    def _apri_immagine(self, f):
        r = QImageReader(f)
        r.setAutoTransform(True)
        img = r.read()
        if img.isNull():
            raise ValueError("immagine")
        self._img = img
        self.zoom = min(1.0, 1100 / max(1, img.width()))
        self.zoom = min(ZOOM, key=lambda z: abs(z - self.zoom)) if self.zoom >= ZOOM[0] else self.zoom
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll.setStyleSheet("QScrollArea { background:#e2e8f0; border-radius:14px; }")
        self._l_img = QLabel()
        self._l_img.setStyleSheet("background:transparent;")
        scroll.setWidget(self._l_img)
        self.area.addWidget(scroll, 1)
        self.vista = scroll
        self._disegna_immagine()

    def _disegna_immagine(self):
        rapporto = self.devicePixelRatioF()
        w = max(1, int(self._img.width() * self.zoom))
        pm = QPixmap.fromImage(self._img.scaledToWidth(int(w * rapporto), Qt.TransformationMode.SmoothTransformation))
        pm.setDevicePixelRatio(rapporto)
        self._l_img.setPixmap(pm)
        self._l_img.resize(pm.size() / rapporto)

    # ── fogli e testi ──
    def _apri_testo(self, d, f):
        with open(f, "rb") as fh:
            b = fh.read(20 * 1024 * 1024)
        r = lettura.leggi_documento(d.estensione, b)
        self._letto = r
        if isinstance(r, list):
            fogli = [x for x in r if x.righe] or r
            if not fogli:
                raise ValueError("vuoto")
            schede = QTabWidget()
            schede.setDocumentMode(True)
            self._tabelle = []
            for fg in fogli:
                t = QTableView()
                t.setModel(ModelloFoglio(fg.righe))
                t.setAlternatingRowColors(True)
                t.setStyleSheet("QTableView { alternate-background-color:#f8fafc; border-radius:0; }")
                t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
                t.horizontalHeader().setDefaultSectionSize(130)
                t.verticalHeader().setDefaultSectionSize(26)
                self._tabelle.append(t)
                schede.addTab(t, fg.nome or T("Foglio"))
            schede.tabBar().setVisible(len(fogli) > 1)
            self.area.addWidget(schede, 1)
            self.vista = schede
        else:
            t = QPlainTextEdit()
            t.setObjectName("lettura")
            t.setReadOnly(True)
            t.setPlainText(r[:3_000_000] if r.strip() else T("(documento senza testo)"))
            self.area.addWidget(t, 1)
            self.vista = t
            self._tabelle = []
        self._disegna_testo()

    def _disegna_testo(self):
        dim = 10.5 * self.zoom
        if isinstance(self.vista, QPlainTextEdit):
            f = self.vista.font()
            f.setPointSizeF(dim * 1.15)
            self.vista.setFont(f)
        for t in getattr(self, "_tabelle", []):
            f = t.font()
            f.setPointSizeF(dim)
            t.setFont(f)
            t.verticalHeader().setDefaultSectionSize(int(26 * self.zoom))
            t.horizontalHeader().setDefaultSectionSize(int(130 * self.zoom))

    # ── zoom ──
    def _zoom(self, verso):
        if verso > 0:
            nuovo = next((z for z in ZOOM if z > self.zoom + 1e-6), self.zoom)
        else:
            nuovo = next((z for z in reversed(ZOOM) if z < self.zoom - 1e-6), self.zoom)
        if nuovo == self.zoom:
            return
        self.zoom = nuovo
        self.l_zoom.setText(f"{round(nuovo * 100)}%")
        if self._pdf is not None:
            self._disegna_pdf()
        elif getattr(self, "_l_img", None) is not None and isinstance(self.vista, QScrollArea) and \
                self.vista.widget() is self._l_img:
            self._disegna_immagine()
        else:
            self._disegna_testo()

    # ── cerca nel documento ──
    def _barra_cerca(self):
        self.f_cerca = QFrame(objectName="cardfissa")
        h = QHBoxLayout(self.f_cerca)
        h.setContentsMargins(12, 6, 8, 6)
        h.setSpacing(8)
        ico = QLabel()
        ico.setPixmap(ic("cerca", GRIGIO_500, 18).pixmap(18, 18))
        h.addWidget(ico)
        self.e_cerca = QLineEdit()
        self.e_cerca.setPlaceholderText(T("Cerca nel documento"))
        self.e_cerca.textEdited.connect(lambda _: self._timer_cerca.start())
        self.e_cerca.returnPressed.connect(lambda: self._vai(1))
        self.e_cerca.installEventFilter(self)
        h.addWidget(self.e_cerca, 1)
        self.l_trovati = etichetta("", "piccolo")
        self.l_trovati.setMinimumWidth(110)
        self.l_trovati.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(self.l_trovati)
        h.addWidget(mini("su", T("Precedente (Maiusc+Invio)"), lambda: self._vai(-1)))
        h.addWidget(mini("giu", T("Successivo (Invio)"), lambda: self._vai(1)))
        h.addWidget(mini("chiudi", T("Chiudi la ricerca (Esc)"), self._chiudi_cerca))
        self.f_cerca.hide()
        self.corpo.addWidget(self.f_cerca)
        self._timer_cerca = QTimer(self, singleShot=True, interval=250, timeout=lambda: self._cerca(self.e_cerca.text()))
        self._trovati, self._attuale = [], -1

    def eventFilter(self, o, e):
        if o is self.e_cerca and e.type() == QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) \
                and e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._vai(-1)
            return True
        return super().eventFilter(o, e)

    def cerca_dentro(self):
        """Ctrl+F nel lettore: la barra di ricerca (vero se il documento si può cercare)."""
        if not self.b_cerca.isVisible():
            return False
        self.f_cerca.show()
        self.e_cerca.setFocus()
        self.e_cerca.selectAll()
        return True

    def esc(self):
        if self.f_cerca.isVisible():
            self._chiudi_cerca()
            return True
        return False

    def _chiudi_cerca(self):
        if not hasattr(self, "f_cerca"):
            return
        self.f_cerca.hide()
        self.e_cerca.clear()
        if self._trovati or self.l_trovati.text():
            self._cerca("")

    def _cerca(self, q):
        q = q.strip()
        self._trovati, self._attuale = [], -1
        if q:
            ql = q.lower()
            try:
                if self._pdf is not None:
                    for i in range(len(self._pagine)):
                        for r in self._pdf[i].search_for(q):
                            self._trovati.append((i, r))
                elif self._tabelle:
                    for k, t in enumerate(self._tabelle):
                        for ri, riga in enumerate(t.model().righe):
                            for ci, v in enumerate(riga):
                                if ql in v.lower():
                                    self._trovati.append((k, ri, ci))
                elif isinstance(self.vista, QPlainTextEdit):
                    doc = self.vista.document()
                    c = doc.find(q)
                    while not c.isNull() and len(self._trovati) < 5000:
                        self._trovati.append(c)
                        c = doc.find(q, c)
            except Exception:
                self._trovati = []
            del self._trovati[5000:]
            if self._trovati:
                self._attuale = 0
        self.l_trovati.setText("" if not q else (T("Nessun risultato") if not self._trovati else
                                                 T("{0} di {1}", 1, len(self._trovati))))
        self._colora(tutto=True)

    def _vai(self, verso):
        if not self._trovati:
            if self.e_cerca.text().strip() and self._timer_cerca.isActive():
                self._timer_cerca.stop()
                self._cerca(self.e_cerca.text())
            return
        prima = self._attuale
        self._attuale = (self._attuale + verso) % len(self._trovati)
        self.l_trovati.setText(T("{0} di {1}", self._attuale + 1, len(self._trovati)))
        self._colora(tutto=False, prima=prima)

    def _colora(self, tutto, prima=-1):
        t, k = self._trovati, self._attuale
        if self._pdf is not None:
            if tutto:
                self._disegna_pdf()
            else:
                for i in {t[prima][0], t[k][0]}:
                    self._ridisegna_pagina(i)
            if k >= 0:
                i, r = t[k]
                l = self._pagine[i]
                y = l.y() + int(r.y0 * 1.4 * self.zoom) - 120
                self.vista.verticalScrollBar().setValue(max(0, y))
        elif self._tabelle:
            for m in (x.model() for x in self._tabelle):
                m.evid = {}
            for n, (tab, r, c) in enumerate(t):
                self._tabelle[tab].model().evid[(r, c)] = n == k
            for x in self._tabelle:
                x.viewport().update()
            if k >= 0:
                tab, r, c = t[k]
                self.vista.setCurrentIndex(tab)
                tv = self._tabelle[tab]
                tv.scrollTo(tv.model().index(r, c), QTableView.ScrollHint.PositionAtCenter)
        elif isinstance(self.vista, QPlainTextEdit):
            sel = []
            for n, c in enumerate(t):
                x = QTextEdit.ExtraSelection()
                f = QTextCharFormat()
                f.setBackground(QColor("#fdba74" if n == k else "#fef08a"))
                x.format, x.cursor = f, c
                sel.append(x)
            self.vista.setExtraSelections(sel)
            if k >= 0:
                c = self.vista.textCursor()
                c.setPosition(t[k].selectionStart())
                self.vista.setTextCursor(c)
                self.vista.centerCursor()

    def _colora_pagina(self, img, i, scala):
        trovati = [(n, r) for n, (p, r) in enumerate(self._trovati) if p == i] if self._pdf is not None else []
        if not trovati:
            return
        p = QPainter(img)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        for n, r in trovati:
            p.fillRect(QRectF(r.x0 * scala, r.y0 * scala, r.width * scala, r.height * scala),
                       QColor("#fdba74" if n == self._attuale else "#fef08a"))
        p.end()

    def _ridisegna_pagina(self, i):
        if self._pdf is None:
            return
        import pymupdf as fitz
        try:
            rapporto = self.devicePixelRatioF()
            scala = 1.4 * self.zoom * rapporto
            pix = self._pdf[i].get_pixmap(matrix=fitz.Matrix(scala, scala), alpha=False)
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
            self._colora_pagina(img, i, scala)
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(rapporto)
            self._pagine[i].setPixmap(pm)
        except Exception:
            pass

    def keyPressEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if e.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                self._zoom(1)
                return
            if e.key() == Qt.Key.Key_Minus:
                self._zoom(-1)
                return
        super().keyPressEvent(e)

    def lascia(self):
        self._gen = getattr(self, "_gen", 0) + 1
        if self._pdf is not None:
            try:
                self._pdf.close()
            except Exception:
                pass
            self._pdf = None
