"""Fogli da compilare dentro tk-note: un foglio Excel nuovo, o uno fatto qui, si modifica casella per casella e
si salva da solo. Gemello di lib/schermate/modifica_foglio.dart del telefono."""
import os
import tempfile
from datetime import datetime

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtWidgets import QAbstractItemDelegate, QApplication, QHeaderView, QTableView, QTabWidget

from tknote import lettura
from tknote.comuni import Pagina, _menu
from tknote.grafica import avviso, chiedi_testo, conferma, mini, pulsante
from tknote.lettura import Foglio
from tknote.scrittura import nome_colonna, scritto_da_tk_note, scrivi_csv, scrivi_xlsx

RIGHE_MINIME, COLONNE_MINIME = 60, 12


class ModelloModificabile(QAbstractTableModel):
    """Le righe del foglio, con caselle vuote in più in fondo e a destra per scrivere."""

    def __init__(self, righe, cambiato):
        super().__init__()
        self.righe = [list(r) for r in righe]
        self.cambiato = cambiato

    def rowCount(self, parent=QModelIndex()):
        return max(RIGHE_MINIME, len(self.righe) + 20)

    def columnCount(self, parent=QModelIndex()):
        return max(COLONNE_MINIME, max((len(r) for r in self.righe), default=0) + 4)

    def valore(self, r, c):
        return self.righe[r][c] if r < len(self.righe) and c < len(self.righe[r]) else ""

    def data(self, i, ruolo=Qt.ItemDataRole.DisplayRole):
        if ruolo in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole, Qt.ItemDataRole.ToolTipRole):
            return self.valore(i.row(), i.column())
        return None

    def flags(self, i):
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEditable

    def setData(self, i, v, ruolo=Qt.ItemDataRole.EditRole):
        if ruolo != Qt.ItemDataRole.EditRole:
            return False
        v = "" if v is None else str(v)
        r, c = i.row(), i.column()
        if v == self.valore(r, c):
            return False
        prima_r, prima_c = self.rowCount(), self.columnCount()
        while len(self.righe) <= r:
            self.righe.append([])
        riga = self.righe[r]
        while len(riga) <= c:
            riga.append("")
        riga[c] = v
        self.dataChanged.emit(i, i)
        if self.rowCount() != prima_r or self.columnCount() != prima_c:
            self.layoutChanged.emit()
        self.cambiato()
        return True

    def headerData(self, s, o, ruolo=Qt.ItemDataRole.DisplayRole):
        if ruolo != Qt.ItemDataRole.DisplayRole:
            return None
        return nome_colonna(s) if o == Qt.Orientation.Horizontal else str(s + 1)

    # ── righe e colonne ──
    def inserisci_riga(self, r):
        self.beginResetModel()
        if r < len(self.righe):
            self.righe.insert(r, [])
        self.endResetModel()
        self.cambiato()

    def togli_riga(self, r):
        self.beginResetModel()
        if r < len(self.righe):
            self.righe.pop(r)
        self.endResetModel()
        self.cambiato()

    def inserisci_colonna(self, c):
        self.beginResetModel()
        for riga in self.righe:
            if c < len(riga):
                riga.insert(c, "")
        self.endResetModel()
        self.cambiato()

    def togli_colonna(self, c):
        self.beginResetModel()
        for riga in self.righe:
            if c < len(riga):
                riga.pop(c)
        self.endResetModel()
        self.cambiato()


class TabellaFoglio(QTableView):
    """Invio scrive e scende di una casella (anche senza scrivere), come in Excel; Canc svuota le caselle scelte."""

    def _giu(self):
        i = self.currentIndex()
        self.setCurrentIndex(self.model().index(min(i.row() + 1, self.model().rowCount() - 1), max(0, i.column())))

    def closeEditor(self, editor, hint):
        if hint == QAbstractItemDelegate.EndEditHint.SubmitModelCache:
            super().closeEditor(editor, QAbstractItemDelegate.EndEditHint.NoHint)
            self._giu()
            return
        super().closeEditor(editor, hint)

    def keyPressEvent(self, e):
        if self.state() != QTableView.State.EditingState:
            if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._giu()
                return
            if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                for i in self.selectedIndexes():
                    self.model().setData(i, "")
                return
        super().keyPressEvent(e)

    def chiudi_scrittura(self):
        """La casella in scrittura passa il testo al foglio (prima di salvare o di uscire)."""
        if self.state() == QTableView.State.EditingState:
            w = QApplication.focusWidget()
            if w is not None:
                self.commitData(w)
                super().closeEditor(w, QAbstractItemDelegate.EndEditHint.NoHint)


class ModificaFoglio(Pagina):
    salva_alla_chiusura = True

    def __init__(self, ctx, d, fogli):
        super().__init__(ctx, d.nome, indietro=True, scorre=False)
        self.did = d.id
        self.csv = d.estensione == "csv"
        self.nomi = [f.nome for f in fogli] or ["Foglio1"]
        self.modelli = []
        self._timer = QTimer(self, singleShot=True, interval=1200, timeout=self.salva)
        self._da_salvare = False
        self.l_sotto.setText("Si salva da solo mentre scrivi  ·  Invio scende di una casella, Tab va a destra")
        if not self.csv:
            self.azioni.addWidget(pulsante("Righe, colonne e fogli", self._menu, "righe"))
        else:
            self.azioni.addWidget(pulsante("Righe e colonne", self._menu, "righe"))
        self.azioni.addWidget(mini("salva", "Salva adesso (Ctrl+S)", self.lascia))
        self.schede = QTabWidget()
        self.schede.setDocumentMode(True)
        self.corpo.addWidget(self.schede, 1)
        for f in (fogli or [Foglio("Foglio1", [])]):
            self._aggiungi_scheda(f.nome, f.righe)
        self._barra()
        from PySide6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.lascia)

    def esc(self):
        """Esc mentre si scrive in una casella: annulla quella casella invece di uscire."""
        t = self._tabella()
        if t is not None and t.state() == QTableView.State.EditingState:
            w = QApplication.focusWidget()
            if w is not None:
                QTableView.closeEditor(t, w, QAbstractItemDelegate.EndEditHint.RevertModelCache)
                return True
        return False

    @property
    def d(self):
        return next((x for x in self.ctx.archivio.tutti_documenti if x.id == self.did), None)

    def _aggiungi_scheda(self, nome, righe):
        m = ModelloModificabile(righe, self._cambiato)
        t = TabellaFoglio()
        t.setModel(m)
        t.setAlternatingRowColors(True)
        t.setStyleSheet("QTableView { alternate-background-color:#f8fafc; border-radius:0; gridline-color:#e2e8f0; }")
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        t.horizontalHeader().setDefaultSectionSize(130)
        t.verticalHeader().setDefaultSectionSize(28)
        t.setEditTriggers(QTableView.EditTrigger.AllEditTriggers)
        t.setTabKeyNavigation(True)
        self.modelli.append(m)
        self.schede.addTab(t, nome or f"Foglio{len(self.modelli)}")
        if len(self.modelli) > len(self.nomi):
            self.nomi.append(nome)
        QTimer.singleShot(0, lambda: (t.setCurrentIndex(m.index(0, 0)), t.setFocus()))
        return t

    def _barra(self):
        self.schede.tabBar().setVisible(self.schede.count() > 1)

    def _tabella(self):
        return self.schede.currentWidget()

    # ── salvataggio ──
    def _cambiato(self):
        self._da_salvare = True
        self._timer.start()

    def _fogli(self):
        return [Foglio(self.schede.tabText(k), m.righe) for k, m in enumerate(self.modelli)]

    def salva(self):
        self._timer.stop()
        if not self._da_salvare:
            return
        d = self.d
        if d is None:
            return
        b = scrivi_csv(self.modelli[0].righe) if self.csv else scrivi_xlsx(self._fogli())
        fd, tmp = tempfile.mkstemp(suffix="." + d.estensione)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(b)
            self.ctx.archivio.sostituisci_documento(d, tmp)
            self._da_salvare = False
        except Exception:
            avviso(self.ctx.finestra, "Non sono riuscito a salvare il foglio. Riprova.")
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def lascia(self):
        t = self._tabella()
        if t is not None:
            t.chiudi_scrittura()
        self.salva()

    def aggiorna(self):
        """L'archivio è cambiato (anche per il nostro salvataggio): il foglio aperto non si ricostruisce."""
        d = self.d
        if d is None or d.cestinata:
            self._da_salvare = False
            QTimer.singleShot(0, self.ctx.indietro)
        self.sporca = False

    # ── righe, colonne e fogli ──
    def _menu(self):
        t = self._tabella()
        i = t.currentIndex()
        r, c = max(0, i.row()), max(0, i.column())
        m = t.model()
        voci = [
            ("piu", f"Inserisci una riga sopra la {r + 1}", lambda: m.inserisci_riga(r)),
            ("cestino", f"Togli la riga {r + 1}", lambda: m.togli_riga(r)),
            None,
            ("piu", f"Inserisci una colonna prima della {nome_colonna(c)}", lambda: m.inserisci_colonna(c)),
            ("cestino", f"Togli la colonna {nome_colonna(c)}", lambda: m.togli_colonna(c)),
        ]
        if not self.csv:
            voci += [None,
                     ("tabella", "Aggiungi un foglio", self._nuovo_foglio),
                     ("modifica", "Rinomina questo foglio", self._rinomina_foglio)]
            if self.schede.count() > 1:
                voci.append(("cestino", "Elimina questo foglio", self._elimina_foglio))
        _menu(self, voci, None)

    def _nuovo_foglio(self):
        nomi = {self.schede.tabText(k).lower() for k in range(self.schede.count())}
        k = self.schede.count() + 1
        while f"foglio{k}" in nomi:
            k += 1
        self._aggiungi_scheda(f"Foglio{k}", [])
        self.schede.setCurrentIndex(self.schede.count() - 1)
        self._barra()
        self._cambiato()

    def _rinomina_foglio(self):
        k = self.schede.currentIndex()
        t = chiedi_testo(self.ctx.finestra, "Nome del foglio", self.schede.tabText(k))
        if t:
            self.schede.setTabText(k, t[:31])
            self._cambiato()

    def _elimina_foglio(self):
        k = self.schede.currentIndex()
        if not conferma(self.ctx.finestra, f"Eliminare «{self.schede.tabText(k)}»?",
                        "Il foglio e quello che c'è scritto spariscono dal file.", "Elimina"):
            return
        self.schede.removeTab(k)
        self.modelli.pop(k)
        self._barra()
        self._cambiato()


def nuovo_foglio(ctx, cartella):
    """Un foglio Excel vuoto nella cartella, aperto da compilare."""
    o = datetime.now()
    nome = chiedi_testo(ctx.finestra, "Nome del foglio", f"Foglio {o.day:02d}-{o.month:02d}-{o.year}")
    if not nome:
        return
    nome = nome if nome.lower().endswith(".xlsx") else nome + ".xlsx"
    vuoto = [Foglio("Foglio1", [])]
    d = _aggiungi(ctx, cartella, nome, scrivi_xlsx(vuoto), "Non sono riuscito a creare il foglio.")
    if d is not None:
        ctx._apri(ModificaFoglio(ctx, d, vuoto))


def modifica_foglio(ctx, d):
    """Dal lettore: i fogli fatti qui (e i CSV) si modificano così come sono; gli altri Excel come copia,
    perché formule, colori e bordi dell'originale qui non si possono tenere."""
    try:
        with open(ctx.archivio.file_di(d), "rb") as fh:
            b = fh.read()
        fogli = lettura.leggi_documento(d.estensione, b)
    except Exception:
        avviso(ctx.finestra, "Non sono riuscito a leggere il foglio.")
        return
    if d.estensione == "csv" or (d.estensione == "xlsx" and scritto_da_tk_note(b)):
        ctx._apri(ModificaFoglio(ctx, d, fogli))
        return
    base = os.path.splitext(d.nome)[0]
    nome = f"{base} (da modificare).xlsx"
    # la copia c'è già: si continua lì, non se ne fa un'altra a ogni modifica
    gia = next((x for x in ctx.archivio.documenti_in(d.cartella) if x.id != d.id and x.nome.lower() == nome.lower()), None)
    if gia is not None:
        try:
            with open(ctx.archivio.file_di(gia), "rb") as fh:
                letti = lettura.leggi_documento("xlsx", fh.read())
        except Exception:  # noqa: BLE001
            letti = None  # copia illeggibile: se ne fa una nuova qui sotto
        if isinstance(letti, list):
            ctx.avvisa(f"Continui in «{nome}», la copia che stai già modificando")
            ctx.indietro()
            ctx._apri(ModificaFoglio(ctx, gia, letti))
            return
    if not conferma(ctx.finestra, "Modificare una copia?",
                    f"Il foglio si modifica in «{nome}», nella stessa cartella: l'originale resta com'è. Nella copia "
                    "restano testi e numeri, non le formule, i colori e i bordi.", "Crea la copia"):
        return
    copia = _aggiungi(ctx, d.cartella, nome, scrivi_xlsx(fogli), "Non sono riuscito a creare la copia.")
    if copia is not None:
        ctx.indietro()
        ctx._apri(ModificaFoglio(ctx, copia, fogli))


def _aggiungi(ctx, cartella, nome, b, errore):
    fd, tmp = tempfile.mkstemp(suffix=".xlsx")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(b)
        return ctx.archivio.aggiungi_documento(cartella, nome, tmp)
    except Exception:
        avviso(ctx.finestra, errore)
        return None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


MODIFICABILI = {"xlsx", "xlsm", "ods", "csv"}
