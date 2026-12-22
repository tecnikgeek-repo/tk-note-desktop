"""tk-note per computer (Windows, Mac, Linux): finestra principale, sincronizzazione automatica con Google Drive,
promemoria, aggiornamenti e avvio."""
# Copyright (C) 2026 Pietro De Filippis (TecnikGeek) — AGPL-3.0-or-later, vedi COPYING
import os
import secrets
import sys
import threading
import time
import traceback
from datetime import date, datetime, timedelta

from PySide6.QtCore import QEventLoop, QEvent, QObject, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu,
                               QProgressBar, QPushButton, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

from tknote import (ACCENTO, ACCENTO_SCURO, APP_TITLE, URL_SORGENTE, VERSION, cartella_drive, coppia, dati, pro, updater,
                    vault)
from tknote.comuni import Sicurezza, chiedi_pin
from tknote.dati import Archivio, Nota, RigaLista, apri_database
from tknote.editor import EditorNota, Lettore
from tknote.grafica import (GRIGIO_500, TkDialog, stile_completo, avviso, conferma, etichetta, ic, mini, ombra, pulsante)
from tknote.icona_app import render_icon
from tknote.pagine import (PaginaArchivio, PaginaCalendario, PaginaCartella, PaginaCartelle, PaginaCerca,
                           PaginaCestino, PaginaImpostazioni, PaginaNote)
from tknote.sincro import AccessoGoogle, Drive, ErroreRete, Frase, Sincronizzatore
from tknote.lingua import LINGUA, QT, T
from tknote.store import da_store
from tknote.util import (IS_LINUX, IS_WIN, Settings, cartella_licenze, create_desktop_shortcut, data_dir,
                         is_installed, log_dir)

BENVENUTO_RIGHE = (
    T("<b>Sul computer</b> restano note, liste, cartelle e documenti, nella cartella dei dati di tk-note."),
    T("<b>Con Google Drive</b> (solo se lo colleghi dalle Impostazioni) gli stessi dati vanno nello spazio riservato a "
    "tk-note del tuo Drive, per averli uguali su computer e telefoni: tk-note non vede gli altri tuoi file."),
    # Microsoft Store: gli aggiornamenti li fa Windows
    T("<b>In rete:</b> Google solo per la sincronizzazione; pietrodefilippis.it per le statistiche (solo col sì qui "
      "sotto).") if da_store() else
    T("<b>In rete:</b> Google solo per la sincronizzazione; pietrodefilippis.it per aggiornamenti e statistiche "
      "(solo col sì qui sotto)."),
)


TUTTO_OK = T("Tutto OK")


def scrivi_log(testo):
    try:
        with open(os.path.join(log_dir(), "tk-note.log"), "a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {testo}\n")
    except OSError:
        pass


# ───────────────────────── lavori in sottofondo ─────────────────────────

class Worker(QThread):
    """Esegue fn() in un thread: done(risultato) oppure failed(eccezione)."""
    done = Signal(object)
    failed = Signal(object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(exc)


class DownloadThread(QThread):
    progress = Signal(float, float)
    ok = Signal(str)
    failed = Signal(str)

    def __init__(self, url, dest, sha256, parent=None):
        super().__init__(parent)
        self.url, self.dest, self.sha256 = url, dest, sha256
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            updater.download(self.url, self.dest, self.sha256,
                             lambda d, t: self.progress.emit(float(d), float(t)), lambda: self._cancel)
            self.ok.emit(self.dest)
        except InterruptedError:
            self.failed.emit("")
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class Attesa(TkDialog):
    """Finestra «sto lavorando» con barra che scorre ed eventuale Annulla."""
    annullato = Signal()

    def __init__(self, parent, titolo, sotto, annullabile=False):
        super().__init__(parent, 420)
        self.testa(render_icon(52), titolo, sotto)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(8)
        self.barra.setRange(0, 0)
        self.barra.setStyleSheet(f"QProgressBar {{ background:#1e293b; border:0; border-radius:4px; }}"
                                 f" QProgressBar::chunk {{ background:{ACCENTO}; border-radius:4px; }}")
        self.corpo.addWidget(self.barra)
        self.stato = QLabel("")
        self.stato.setObjectName("asotto")
        self.corpo.addWidget(self.stato)
        if annullabile:
            self.pulsanti([(T("Annulla"), "ghost", lambda: (self.annullato.emit(), self.reject()))])

    def avanzamento(self, fatto, totale, testo=""):
        if totale > 0:
            self.barra.setRange(0, 1000)
            self.barra.setValue(int(fatto * 1000 / totale))
        self.stato.setText(testo)

    def keyPressEvent(self, e):
        if e.key() != Qt.Key.Key_Escape:
            super().keyPressEvent(e)


class FinestraAggiornamento(TkDialog):
    def __init__(self, parent, manifest):
        super().__init__(parent, 460)
        self.scelta = "dopo"
        self.testa(render_icon(56), T("È disponibile {0} {1}", APP_TITLE, manifest["version"]),
                   T("Stai usando la versione {0}", VERSION) + (f" · {manifest['date']}" if manifest.get("date") else ""))
        note = manifest.get("notes") or []
        if isinstance(note, str):
            note = [note]
        if note:
            card = QFrame(objectName="acard")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 12, 16, 12)
            cl.setSpacing(4)
            cl.addWidget(QLabel(T("NOVITÀ"), objectName="atitolo"))
            for n in note:
                l = QLabel("•  " + str(n))
                l.setWordWrap(True)
                l.setStyleSheet("font-size:13px; font-weight:600;")
                cl.addWidget(l)
            self.corpo.addWidget(card)
        self.pulsanti([(T("Salta questa versione"), "ghost", lambda: self._fatto("salta")),
                       (T("Più tardi"), "ghost", lambda: self._fatto("dopo")),
                       (T("Aggiorna ora"), "accento", lambda: self._fatto("vai"))])

    def _fatto(self, v):
        self.scelta = v
        self.accept()


# ───────────────────────── regista della sincronizzazione ─────────────────────────

class Regista(QObject):
    """Quando sincronizzare (come il Regista del telefono): subito all'avvio, fra poco dopo una modifica, ogni 30
    secondi e quando si torna sulla finestra. Il lavoro gira in un thread; esito e novità tornano qui."""
    cambiato = Signal()
    _finito = Signal(str, object)

    def __init__(self, archivio, impostazioni):
        super().__init__()
        self.archivio, self.impostazioni = archivio, impostazioni
        self.lavoro = None
        self.in_corso = False
        self.esito = ""
        self._ancora = False
        self._silenzio = False
        self._attesa = QTimer(self, singleShot=True, interval=3000, timeout=self.subito)
        self._finito.connect(self._fine)

    @property
    def attiva(self):
        return self.lavoro is not None

    @property
    def in_attesa(self):
        return self._attesa.isActive() or self._ancora

    def fra_poco(self):
        """Dopo una modifica. Le novità portate dalla sincronizzazione stessa non la fanno ripartire."""
        if self.lavoro is None or self._silenzio:
            return
        if self.in_corso:
            self._ancora = True
            return
        self._attesa.start()

    def subito(self):
        l = self.lavoro
        if l is None or self.in_corso:
            return
        self._attesa.stop()
        self.in_corso = True
        self._ancora = False
        self.cambiato.emit()
        threading.Thread(target=self._gira, args=(l,), daemon=True).start()

    def _gira(self, l):
        info = None
        try:
            info = l()
            esito = TUTTO_OK
        except Frase as e:
            esito = str(e)
        except ErroreRete as e:
            scrivi_log(f"sincronizzazione, rete: {e}")
            esito = T("Senza Internet: riprovo più tardi.")
        except Exception:  # noqa: BLE001
            scrivi_log("sincronizzazione non riuscita:\n" + traceback.format_exc())
            esito = T("Non riuscita: riprovo più tardi.")
        self._finito.emit(esito, info)

    def _fine(self, esito, info):
        self.in_corso = False
        if self.lavoro is None:  # scollegata nel frattempo
            self.esito = ""
            self.cambiato.emit()
            return
        self.esito = esito
        if info:
            for k, v in info.items():
                self.impostazioni.setValue(k, v)
            self._silenzio = True
            try:
                self.archivio.sincronizzato()
            finally:
                self._silenzio = False
        self.cambiato.emit()
        if self._ancora:
            self.fra_poco()

    def cambia(self, nuovo):
        self.lavoro = nuovo
        self.esito = ""
        self._attesa.stop()
        self.cambiato.emit()


# ───────────────────────── finestra principale ─────────────────────────

class Toast(QFrame):
    """Avviso in basso, con «Annulla» se serve (come lo SnackBar del telefono)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 8, 10, 8)
        h.setSpacing(14)
        self.testo = QLabel()
        h.addWidget(self.testo)
        self.annulla = QPushButton(T("Annulla"))
        self.annulla.setCursor(Qt.CursorShape.PointingHandCursor)
        self.annulla.clicked.connect(self._annulla)
        h.addWidget(self.annulla)
        self._f = None
        self._timer = QTimer(self, singleShot=True, interval=5000, timeout=self.hide)
        ombra(self, 30, 6, 90)
        self.hide()

    def mostra(self, testo, annulla=None):
        """annulla = una funzione (pulsante «Annulla») oppure (testo del pulsante, funzione)."""
        etichetta = T("Annulla")
        if isinstance(annulla, tuple):
            etichetta, annulla = annulla
        self.annulla.setText(etichetta)
        self.testo.setText(testo)
        self._f = annulla
        self.annulla.setVisible(annulla is not None)
        self.adjustSize()
        p = self.parentWidget()
        self.move((p.width() - self.width()) // 2, p.height() - self.height() - 26)
        self.show()
        self.raise_()
        self._timer.start()

    def _annulla(self):
        if self._f:
            self._f()
        self.hide()


SEZIONI = [("note", T("Note"), "nota"), ("cartelle", T("Cartelle"), "cartella"), ("calendario", T("Calendario"), "calendario"),
           ("cerca", T("Cerca"), "cerca"), None, ("archivio", T("Archivio"), "archivio"), ("cestino", T("Cestino"), "cestino"),
           ("impostazioni", T("Impostazioni"), "impostazioni")]


class MainWindow(QMainWindow):
    """È anche il «contesto» che le pagine ricevono: archivio, impostazioni, PIN, regista e navigazione."""

    def __init__(self, impostazioni, archivio):
        super().__init__()
        self.impostazioni, self.archivio = impostazioni, archivio
        self.sicurezza = Sicurezza(vault)
        self.accesso = AccessoGoogle(vault)
        self.regista = Regista(archivio, impostazioni)
        self.manifest = None
        self.check_thread = None
        self.chiusura_per_aggiornamento = False
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(QIcon(render_icon(256)))
        self.resize(1280, 820)
        self.setMinimumSize(980, 640)

        tela = QWidget(objectName="tela")
        self.setCentralWidget(tela)
        v = QVBoxLayout(tela)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(0)
        v.addWidget(self._testata())
        self.barra_sync = QProgressBar(objectName="sync")
        self.barra_sync.setTextVisible(False)
        self.barra_sync.setRange(0, 1)
        self.barra_sync.setValue(0)
        bs = QHBoxLayout()
        bs.setContentsMargins(16, 2, 16, 10)
        bs.addWidget(self.barra_sync)
        v.addLayout(bs)
        riga = QHBoxLayout()
        riga.setSpacing(16)
        riga.addWidget(self._barra_laterale())
        self.stack = QStackedWidget()
        riga.addWidget(self.stack, 1)
        v.addLayout(riga, 1)
        self.toast = Toast(tela)

        self.radici = {"note": PaginaNote(self), "cartelle": PaginaCartelle(self),
                       "calendario": PaginaCalendario(self), "cerca": PaginaCerca(self),
                       "archivio": PaginaArchivio(self), "cestino": PaginaCestino(self),
                       "impostazioni": PaginaImpostazioni(self)}
        for p in self.radici.values():
            self.stack.addWidget(p)
            p.sporca = True
        self.sezione_attuale = "note"
        self.pila = []  # pagine aperte sopra la sezione (cartella, nota, documento)

        self._attesa_vista = QTimer(self, singleShot=True, interval=40, timeout=self.aggiorna_tutto)
        archivio.ascolta(self._attesa_vista.start)
        archivio.on_modifica = self.regista.fra_poco
        self.regista.cambiato.connect(self._stato_sync)
        self.regista.cambiato.connect(self._arrivo_coppia)

        for tasto, f in (("Ctrl+N", lambda: self.nuova_nota(False)), ("Ctrl+Shift+N", lambda: self.nuova_nota(True)),
                         ("Ctrl+F", self._ctrl_f), ("Esc", self._esc),
                         ("F5", self.regista.subito)):
            QShortcut(QKeySequence(tasto), self, activated=f)

        self.giro = QTimer(self, interval=30000, timeout=self.regista.subito)
        self.giro.start()
        self._promemoria_da = datetime.now() - timedelta(seconds=1)
        try:
            salvato = float(impostazioni.value("promemoria_da", 0))
            if salvato:
                self._promemoria_da = max(datetime.fromtimestamp(salvato), datetime.now() - timedelta(hours=24))
        except (TypeError, ValueError):
            pass
        self.vassoio = None
        self._nota_avvisata = None
        self.timer_promemoria = QTimer(self, interval=20000, timeout=self._controlla_promemoria)
        self.timer_promemoria.start()
        self._giorno_vista = date.today()
        self.archivio.archivia_scaduti()  # i promemoria «una volta sola» dei giorni passati vanno in Archivio
        # coppia con tk-clienti: battito ogni 10 secondi, casella delle richieste ogni 2
        coppia.battito()
        self.timer_battito = QTimer(self, interval=10000, timeout=coppia.battito)
        self.timer_battito.start()
        self.timer_coppia = QTimer(self, interval=2000, timeout=self._arrivi)
        self.timer_coppia.start()
        self.sezione("note")
        self._stato_sync()
        _ = self._dispositivo  # creato qui, non nel thread della sincronizzazione

    # ── testata e barra laterale ──
    def _testata(self):
        t = QFrame(objectName="testata")
        t.setFixedHeight(76)
        h = QHBoxLayout(t)
        h.setContentsMargins(16, 10, 14, 10)
        h.setSpacing(12)
        logo = QLabel()
        pm = render_icon(88)
        pm.setDevicePixelRatio(2)
        logo.setPixmap(pm)
        h.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(1)
        riga = QHBoxLayout()
        riga.setSpacing(8)
        riga.addWidget(etichetta(APP_TITLE, "marchio"))
        ver = QLabel(f"v{VERSION}")
        ver.setStyleSheet("color:#94a3b8; font-size:11px; font-weight:700; padding-top:4px;")
        riga.addWidget(ver)
        riga.addStretch(1)
        col.addLayout(riga)
        self.l_stato = etichetta("", "sotto")
        col.addWidget(self.l_stato)
        h.addLayout(col, 1)
        self.update_btn = pulsante("", self.mostra_aggiornamento, "aggiorna", "accento", "#ffffff")
        self.update_btn.hide()
        h.addWidget(self.update_btn)
        h.addWidget(pulsante(T("Nuova nota"), lambda: self.nuova_nota(False), "nota", "accento", "#ffffff",
                             T("Nuova nota (Ctrl+N)")))
        h.addWidget(pulsante(T("Nuova lista"), lambda: self.nuova_nota(True), "lista", "ghost", "#ffffff",
                             T("Nuova lista (Ctrl+Maiusc+N)")))
        self.b_vista = mini("griglia", T("Note in griglia"), self._cambia_vista, "#ffffff", "miniscuro")
        h.addWidget(self.b_vista)
        self.b_sync = mini("aggiorna", T("Sincronizza adesso (F5)"), self._sincronizza_ora, "#ffffff", "miniscuro")
        h.addWidget(self.b_sync)
        h.addWidget(mini("info", T("Informazioni"), self.informazioni, "#ffffff", "miniscuro"))
        return t

    def _barra_laterale(self):
        b = QFrame(objectName="barra")
        b.setFixedWidth(214)
        v = QVBoxLayout(b)
        v.setContentsMargins(10, 12, 10, 12)
        v.setSpacing(3)
        self.gruppo = QButtonGroup(self)
        self.gruppo.setExclusive(True)
        self.b_nav = {}
        for s in SEZIONI:
            if s is None:
                linea = QFrame()
                linea.setFixedHeight(1)
                linea.setStyleSheet("background:#e2e8f0; margin:6px 6px;")
                v.addSpacing(6)
                v.addWidget(linea)
                v.addSpacing(6)
                continue
            k, testo, icona = s
            bt = QPushButton("  " + testo)
            bt.setObjectName("nav")
            bt.setCheckable(True)
            bt.setIcon(ic(icona, GRIGIO_500, 18))
            bt.setIconSize(QSize(18, 18))
            bt.setCursor(Qt.CursorShape.PointingHandCursor)
            bt.clicked.connect(lambda _=False, x=k: self.sezione(x))
            self.gruppo.addButton(bt)
            self.b_nav[k] = bt
            v.addWidget(bt)
        v.addStretch(1)
        return b

    # ── navigazione (le pagine chiamano questi) ──
    @property
    def finestra(self):
        return self

    def _pagina_attuale(self):
        return self.pila[-1] if self.pila else self.radici[self.sezione_attuale]

    def _mostra(self, p):
        self.stack.setCurrentWidget(p)
        if p.sporca or isinstance(p, (PaginaCerca, PaginaCalendario)):
            p.aggiorna()

    def _chiudi_pila(self):
        while self.pila:
            p = self.pila.pop()
            p.lascia()
            self.stack.removeWidget(p)
            p.deleteLater()

    def sezione(self, k):
        self._chiudi_pila()
        self.sezione_attuale = k
        if k == "calendario":
            self.radici[k].vai_a_oggi()  # si apre sempre sul mese di oggi
        for chiave, bt in self.b_nav.items():
            bt.setChecked(chiave == k)
        for chiave, icona in ((s[0], s[2]) for s in SEZIONI if s):
            self.b_nav[chiave].setIcon(ic(icona, ACCENTO_SCURO if chiave == k else GRIGIO_500, 18))
        self._mostra(self.radici[k])

    def _apri(self, p):
        self.pila.append(p)
        self.stack.addWidget(p)
        self.stack.setCurrentWidget(p)
        if not isinstance(p, (EditorNota, Lettore)):
            p.aggiorna()

    def indietro(self):
        if not self.pila:
            return
        p = self.pila.pop()
        p.lascia()
        self.stack.removeWidget(p)
        p.deleteLater()
        self._mostra(self._pagina_attuale())

    def _ctrl_f(self):
        """Ctrl+F: dentro un documento cerca lì, altrimenti apre la ricerca di tutte le note."""
        p = self._pagina_attuale()
        if hasattr(p, "cerca_dentro") and p.cerca_dentro():
            return
        self.sezione("cerca")

    def _esc(self):
        p = self._pagina_attuale()
        if hasattr(p, "esc") and p.esc():
            return
        self.indietro()

    def apri_nota(self, n, nuova=False):
        """nuova = una scheda appena creata: resta solo con «Salva»."""
        if n.protetta and not chiedi_pin(self, self.sicurezza):
            return
        self._apri(EditorNota(self, n, nuova))

    def nuova_nota(self, lista, cartella=None, promemoria=0, conto=False):
        if isinstance(self._pagina_attuale(), PaginaCartella) and cartella is None and promemoria == 0:
            cartella = self._pagina_attuale().cid
        n = Nota(lista=lista and not conto, cartella=cartella, colore=int(self.impostazioni.value("colore_nuove", 2)),
                 promemoria=promemoria, righe=[RigaLista("")] if lista and not conto else None, conto=conto)
        if conto:
            from tknote.conto import Conto
            n.testo = Conto().testo
        self._apri(EditorNota(self, n))

    def nuova_scheda(self, cartella=None):
        """Scheda lavori col settore scelto (chiesto la prima volta)."""
        from tknote.scheda import Scheda
        from tknote.scheda_ui import modello_per_nuova
        # dal cliente: si può partire da una sua accettazione (stesso numero, stessa vettura, lavori richiesti)
        if cartella is not None:
            from tknote.accettazione import accettazioni_da_lavorare, cliente_di, scheda_da_accettazione
            from tknote.conto import giorno_mostrato
            from tknote.grafica import scegli
            from tknote.accettazione import scheda_da_mezzo, titolo_dati
            from tknote.campi_cliente import leggi_mezzi, nome_mezzo
            da = accettazioni_da_lavorare(self.archivio, cartella)
            # il cliente anche da una sua sottocartella (es. «Manutenzione veicolo»)
            cl = cliente_di(self.archivio, cartella)
            # o da una vettura del suo archivio (i suoi dati già scritti, i km da scrivere)
            mezzi = leggi_mezzi(cl.campi) if cl is not None else []
            if da or mezzi:
                voci = [(f"a{i}", "preventivo", " · ".join(p for p in (T("Dall'accettazione n. {0}", s.numero), s.oggetto,
                                                                     giorno_mostrato(s.data)) if p.strip()))
                        for i, (_, s) in enumerate(da)]
                voci += [(f"m{i}", "attrezzi", f"{titolo_dati(self.impostazioni)}: {nome_mezzo(m_)}")
                         for i, m_ in enumerate(mezzi)]
                k = scegli(self.finestra, T("Scheda dei lavori"), voci + [("vuota", "nota", T("Scheda vuota"))])
                if k is None:
                    return
                if k.startswith("a"):
                    scheda_da_accettazione(self, da[int(k[1:])][0], cartella)
                    return
                if k.startswith("m"):
                    m = modello_per_nuova(self)
                    if m is not None:
                        scheda_da_mezzo(self, cl, mezzi[int(k[1:])], m, cartella)
                    return
        m = modello_per_nuova(self)
        if m is None:
            return
        n = Nota(cartella=cartella, colore=int(self.impostazioni.value("colore_nuove", 2)), scheda=True)
        n.testo = Scheda.da_modello(m).testo
        self._apri(EditorNota(self, n))

    def apri_cartella(self, c):
        self._apri(PaginaCartella(self, c))

    def apri_documento(self, d):
        self._apri(Lettore(self, d))

    def avvisa(self, testo, annulla=None):
        self.toast.mostra(testo, annulla)

    def aggiorna_tutto(self):
        for p in list(self.radici.values()) + self.pila:
            p.sporca = True
        self._pagina_attuale().aggiorna()
        self._vista_icona()

    def _vista_icona(self):
        griglia = self.impostazioni.value("vista", "righe") == "griglia"
        self.b_vista.setIcon(ic("righe" if griglia else "griglia", "#ffffff", 18))
        self.b_vista.setToolTip(T("Note in righe") if griglia else T("Note in griglia"))

    def _cambia_vista(self):
        griglia = self.impostazioni.value("vista", "righe") == "griglia"
        self.impostazioni.setValue("vista", "righe" if griglia else "griglia")
        self.aggiorna_tutto()

    # ── sincronizzazione ──
    def _stato_sync(self):
        r = self.regista
        if r.in_corso:
            self.barra_sync.setRange(0, 0)
            testo = T("Sto sincronizzando con Google Drive…")
        else:
            self.barra_sync.setRange(0, 1)
            self.barra_sync.setValue(0)
            if not r.attiva:
                testo = T("Note colorate, liste e cartelle dei clienti")
            elif r.esito == TUTTO_OK:
                u = self.impostazioni.value("ultima_sync", 0)
                testo = T("Sincronizzato con Google Drive") + (f" · {dati.data_ora(u)}" if u else "")
            else:
                testo = r.esito or T("Google Drive collegato")
        self.l_stato.setText(testo)
        self.b_sync.setVisible(r.attiva)

    def _arrivo_coppia(self):
        """Arrivato qualcosa da tk-clienti su un altro dispositivo: avviso con «Apri» e riquadro nelle note."""
        v = self.impostazioni.value("coppia_nuovo", False)
        if v is True or str(v).lower() == "true":
            self.impostazioni.setValue("coppia_nuovo", False)
            a = coppia.arrivo(self.impostazioni)
            if a:
                self.avvisa(a["testo"], (T("Apri"), lambda: coppia.apri_arrivo(self)))
            self.aggiorna_tutto()

    def _sincronizza_ora(self):
        if not self.regista.attiva:
            self.sezione("impostazioni")
            return
        self.regista.subito()

    def _lavoro_sync(self):
        """Gira nel thread del regista: niente finestre qui."""
        temp = os.path.join(data_dir(), "tmp")
        os.makedirs(temp, exist_ok=True)
        cartella_drive.segui(self)  # la cartella scelta su un altro dispositivo
        drive = cartella_drive.drive_scelto(self)
        s = Sincronizzatore(self.archivio, drive, self._dispositivo, temp)
        s.esegui()
        coppia.unisci_doppioni(self.archivio)
        self.archivio.archivia_scaduti()
        info = {}
        if coppia.giro_nuvola(self, drive):  # presenza e messaggi da tk-clienti
            info["coppia_nuovo"] = True
        info |= {"ultima_sync": dati.adesso(), "altri": s.altri,
                "ultimo_altri": int(s.ultimo_altri.timestamp() * 1000) if s.ultimo_altri else 0}
        if not self.impostazioni.value("drive_account", ""):
            try:
                info["drive_account"] = drive.account()
            except Exception:  # noqa: BLE001
                pass
        return info

    def svuota_drive(self, drive):
        """Toglie i file di tk-note da [drive] (dopo uno spostamento di cartella)."""
        temp = os.path.join(data_dir(), "tmp")
        os.makedirs(temp, exist_ok=True)
        Sincronizzatore(self.archivio, drive, self._dispositivo, temp).svuota()

    @property
    def _dispositivo(self):
        """Nome casuale di questo computer, per il suo file su Drive (come sul telefono)."""
        d = self.impostazioni.value("dispositivo", "")
        if not d:
            d = secrets.token_hex(8)
            self.impostazioni.setValue("dispositivo", d)
        return d

    def avvia_sincronizzazione(self):
        if self.impostazioni.value("drive", False) and self.accesso.collegato():
            self.regista.cambia(self._lavoro_sync)
            self.regista.subito()

    def collega_drive(self):
        if self.sicurezza.ha_pin and not chiedi_pin(self, self.sicurezza, T("Collega Google Drive")):
            return
        if not conferma(self, T("Collegare Google Drive?"),
                        T("Note, cartelle e documenti vengono salvati in una cartella del tuo Google Drive che crei o "
                        "scegli subito dopo, e restano uguali su tutti i computer e i telefoni collegati allo stesso account. "
                        "tk-note non vede gli altri tuoi file.\n\nAnche il testo delle note protette viene salvato "
                        "lì. Il PIN resta su questo computer: imposta un PIN anche sugli altri dispositivi.\n\n"
                        "Si apre il browser: scegli l'account e lascia spuntato il permesso su Google Drive."),
                        T("Collega")):
            return
        stop = {"v": False}
        attesa = Attesa(self, T("Collegamento a Google Drive"), T("Completa l'accesso nel browser che si è aperto, poi "
                                                             "torna qui."), annullabile=True)
        attesa.annullato.connect(lambda: stop.__setitem__("v", True))
        w = Worker(lambda: self.accesso.collega(annullato=lambda: stop["v"]), self)

        def fatto(email):
            attesa.accept()
            self.impostazioni.setValue("drive", True)
            if email:
                self.impostazioni.setValue("drive_account", email)
            cartella_drive.dopo_collegamento(self)

        def fallito(e):
            attesa.reject()
            if stop["v"]:
                return
            if isinstance(e, Frase):
                avviso(self, str(e))
            else:
                scrivi_log(f"collegamento Drive: {e!r}")
                avviso(self, T("Non sono riuscito a collegare Google Drive. Controlla la connessione e riprova."))
        w.done.connect(fatto)
        w.failed.connect(fallito)
        w.start()
        attesa.exec()

    def scollega_drive(self, cancella=False):
        s = "cancella" if cancella else "tieni"
        if not conferma(self, T("Cancellare i dati su Google Drive?") if cancella else T("Scollegare Google Drive?"),
                        T("Quello che c'è su questo computer resta. Gli altri dispositivi collegati li caricheranno di "
                        "nuovo: scollega prima quelli.") if cancella else
                        T("I dati restano su questo computer e su Google Drive, ma non si sincronizzano più."),
                        T("Cancella") if cancella else T("Scollega"), "cestino" if cancella else "domanda"):
            return
        if self.regista.in_corso:
            avviso(self, T("Sto sincronizzando: riprova fra poco."))
            return
        vecchio = self.regista.lavoro
        self.regista.cambia(None)
        attesa = Attesa(self, T("Scollego Google Drive"), T("Un momento…"))

        def lavoro():
            if s == "cancella":
                temp = os.path.join(data_dir(), "tmp")
                os.makedirs(temp, exist_ok=True)
                Sincronizzatore(self.archivio, cartella_drive.drive_scelto(self), self._dispositivo, temp).svuota()
            c = coppia.coppia_nuvola(self)
            c.svuota() if s == "cancella" else c.togli_presenza()
            self.accesso.scollega()
        w = Worker(lavoro, self)

        def fatto(_):
            attesa.accept()
            for k, val in (("drive", False), ("ultima_sync", 0), ("drive_account", ""), ("drive_cartella", ""),
                           ("drive_cartella_nome", ""), ("altri", -1),
                           ("ultimo_altri", 0)):
                self.impostazioni.setValue(k, val)
            self.regista.cambiato.emit()
            self.avvisa(T("Google Drive scollegato"))

        def fallito(e):
            attesa.reject()
            self.regista.cambia(vecchio)
            scrivi_log(f"scollegamento Drive: {e!r}")
            avviso(self, T("Non sono riuscito a scollegare Google Drive. Controlla la connessione e riprova."))
        w.done.connect(fatto)
        w.failed.connect(fallito)
        w.start()
        attesa.exec()

    # ── promemoria ──
    def _controlla_promemoria(self):
        ora = datetime.now()
        # a mezzanotte: via in Archivio i promemoria di ieri, e «Oggi» si rifà
        if ora.date() != self._giorno_vista:
            self._giorno_vista = ora.date()
            self.archivio.archivia_scaduti()
            self.radici["note"].solo_oggi = True  # un giorno nuovo: di nuovo solo le note di oggi
            self.aggiorna_tutto()
        da = self._promemoria_da
        for n in self.archivio.note:
            for q, testo in dati.avvisi_rate(n, da):
                if q <= ora:
                    self._suona(n, testo)
            if not n.promemoria or n.fatta:
                continue
            p = dati.prossima(datetime.fromtimestamp(n.promemoria / 1000), n.ripeti, da)
            if p is not None and p <= ora:
                self._suona(n)
        self._promemoria_da = ora
        self.impostazioni.data["promemoria_da"] = ora.timestamp()  # salvato alla chiusura

    def _suona(self, n, avviso=None):
        if self.vassoio is None:
            self.vassoio = QSystemTrayIcon(QIcon(render_icon(64)), self)
            self.vassoio.setToolTip(APP_TITLE)
            m = QMenu()
            m.addAction(T("Apri tk-note")).triggered.connect(self._in_primo_piano)
            self.vassoio.setContextMenu(m)
            self.vassoio.messageClicked.connect(self._apri_avvisata)
            self.vassoio.activated.connect(lambda *_: self._in_primo_piano())
            self.vassoio.show()
        testo = n.testo_mostrato.strip()
        self._nota_avvisata = n.id
        self.vassoio.showMessage(n.nome_visibile, avviso if avviso else T("Promemoria") if n.protetta or not testo else testo[:200],
                                 QIcon(render_icon(64)), 15000)
        QApplication.alert(self, 0)

    def _arrivi(self):
        if QApplication.activeModalWidget() is not None:
            return  # una finestra di dialogo aperta: la richiesta aspetta
        p = self._pagina_attuale()
        if isinstance(p, EditorNota):
            p.salva()
        if coppia.controlla_arrivi(self):
            self._in_primo_piano()

    def _in_primo_piano(self):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def _apri_avvisata(self):
        self._in_primo_piano()
        n = self.archivio.nota(self._nota_avvisata) if self._nota_avvisata else None
        if n is not None and self.archivio.visibile(n):
            self.sezione("note")
            self.apri_nota(n)

    # ── finestra ──
    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            QTimer.singleShot(0, self._arrivi)
            # documenti salvati da altri programmi e novità dagli altri dispositivi
            try:
                self.archivio.controlla_documenti()
            except Exception:  # noqa: BLE001
                pass
            self.regista.subito()
        super().changeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            self.toast.mostra(self.toast.testo.text(), self.toast._f)

    def closeEvent(self, e):
        if not self.chiusura_per_aggiornamento:
            for x in reversed(self.pila):  # anche una scheda nuova sotto a un'altra pagina
                if isinstance(x, EditorNota):
                    x.chiedi_se_tenere()
        coppia.battito(chiuso=True)
        p = self._pagina_attuale()
        if isinstance(p, EditorNota):
            p.salva()
        elif getattr(p, "salva_alla_chiusura", False):
            p.lascia()
        try:
            self.impostazioni.setValue("promemoria_da", datetime.now().timestamp())
        except Exception:  # noqa: BLE001
            pass
        r = self.regista
        if not self.chiusura_per_aggiornamento and r.attiva and (r.in_attesa or r.in_corso):
            # quello che aspettava parte prima di chiudere (al massimo 20 secondi)
            loop = QEventLoop()
            QTimer.singleShot(20000, loop.quit)
            r.cambiato.connect(lambda: (not r.in_corso) and loop.quit())
            self.l_stato.setText(T("Sincronizzo prima di chiudere…"))
            if not r.in_corso:
                r.subito()
            if r.in_corso:
                loop.exec()
        if self.vassoio is not None:
            self.vassoio.hide()
        e.accept()

    # ── informazioni e aggiornamenti ──
    def informazioni(self):
        from tknote.tk_licenza_qt import InformazioniDialog
        InformazioniDialog(
            pro.licenza(), APP_TITLE, VERSION, T("Note colorate, liste, promemoria e cartelle dei clienti con i "
                                               "documenti. Le stesse dell'app per telefono."),
            render_icon(136), ACCENTO,
            dati=[(T("I tuoi dati"), data_dir(), T("Note e documenti restano su questo computer e, se colleghi Google "
                                              "Drive, nella cartella che scegli del tuo Drive."))],
            url_sorgente=URL_SORGENTE, cartella_licenze=cartella_licenze(),
            # Microsoft Store: gli aggiornamenti li gestisce Windows; l'icona sul Desktop la rifà tk_icona_store
            su_aggiornamenti=None if da_store() else lambda: self.check_updates(True),
            su_icona_desktop=self._icona_desktop if IS_WIN else None,
            altrove=(T("C'è anche per Android e iPhone"), "https://pietrodefilippis.it/app/"), parent=self).exec()

    def _icona_desktop(self):
        if da_store():
            from tknote import tk_icona_store
            try:
                tk_icona_store.crea("tk-note", "tk-note - Note, liste e cartelle dei clienti")
            except OSError:
                avviso(self, T("Non riesco a creare l'icona sul Desktop: riprova, oppure apri il programma dal menu Start."))
                return
            avviso(self, T("Icona creata sul Desktop."), tipo="ok")
            return
        try:
            path = create_desktop_shortcut()
        except Exception as exc:  # noqa: BLE001
            scrivi_log(f"icona sul Desktop: {exc!r}")
            avviso(self, T("Non sono riuscito a creare l'icona sul Desktop."))
            return
        avviso(self, T("Icona creata sul Desktop:\n{0}", path), tipo="ok")

    def show_update_button(self, versione):
        self.update_btn.setVisible(bool(versione))
        if versione:
            self.update_btn.setText(T("Aggiorna a {0}", versione))

    def check_updates(self, manuale):
        if da_store():  # gli aggiornamenti arrivano dallo Store
            return
        if self.check_thread is not None and self.check_thread.isRunning():
            return
        if not manuale and time.time() - float(self.impostazioni.value("last_check", 0)) < updater.CHECK_INTERVAL:
            c = self.impostazioni.value("available", "")
            if c and updater.is_newer(c):
                self.show_update_button(c)
            return
        self.check_thread = Worker(updater.fetch_manifest, self)
        self.check_thread.done.connect(lambda m: self._controllato(m, manuale))
        self.check_thread.failed.connect(lambda e: self._controllato(None, manuale))
        self.check_thread.start()

    def _controllato(self, manifest, manuale):
        if manifest is None:
            if manuale:
                avviso(self, T("Non riesco a controllare gli aggiornamenti: verifica la connessione a internet."),
                       tipo="avviso")
            return
        self.impostazioni.setValue("last_check", time.time())
        versione = str(manifest["version"])
        if not updater.is_newer(versione):
            self.impostazioni.setValue("available", "")
            self.show_update_button(None)
            if manuale:
                avviso(self, T("Hai già l'ultima versione di {0} ({1}).", APP_TITLE, VERSION), tipo="ok")
            return
        self.manifest = manifest
        self.impostazioni.setValue("available", versione)
        self.show_update_button(versione)
        if manuale or self.impostazioni.value("skip_version", "") != versione:
            self.mostra_aggiornamento()

    def mostra_aggiornamento(self):
        if self.manifest is None:
            self.check_updates(True)
            return
        d = FinestraAggiornamento(self, self.manifest)
        d.exec()
        if d.scelta == "salta":
            self.impostazioni.setValue("skip_version", str(self.manifest["version"]))
        elif d.scelta == "vai":
            self.avvia_aggiornamento()

    def avvia_aggiornamento(self):
        asset = updater.asset_for(self.manifest)
        if asset is None:
            avviso(self, T("Questa versione non è ancora disponibile per il tuo sistema."))
            return
        if not is_installed():
            avviso(self, T("Stai usando la versione di sviluppo: l'aggiornamento automatico funziona solo con la "
                         "versione installata."))
            return
        p = self._pagina_attuale()
        if isinstance(p, EditorNota):
            p.salva()
        dest = os.path.join(updater.download_dir(), os.path.basename(asset["url"].split("?")[0]))
        prog = Attesa(self, T("Aggiornamento in corso"), T("Scarico {0} {1}", APP_TITLE, self.manifest['version']), True)
        prog.show()
        self.dl_thread = t = DownloadThread(asset["url"], dest, asset.get("sha256"), self)

        def ok(path):
            prog.barra.setRange(0, 0)
            prog.stato.setText(T("Installazione dell'aggiornamento…"))
            try:
                updater.apply_update(path, new_version=str(self.manifest["version"]))
            except Exception as exc:  # noqa: BLE001
                prog.close()
                scrivi_log(f"aggiornamento: {exc!r}")
                avviso(self, T("Aggiornamento non riuscito: riprova più tardi."))
                return
            self.chiusura_per_aggiornamento = True
            QTimer.singleShot(300, QApplication.instance().quit)

        def ko(msg):
            prog.close()
            if msg:
                scrivi_log(f"download aggiornamento: {msg}")
                avviso(self, T("Aggiornamento non riuscito: controlla la connessione e riprova."))
        prog.annullato.connect(t.cancel)
        t.progress.connect(lambda d, tot: prog.avanzamento(d, tot, T("{0} di {1}", dati.dimensione(int(d)), dati.dimensione(int(tot)))))
        t.ok.connect(ok)
        t.failed.connect(ko)
        t.start()


# ───────────────────────── avvio ─────────────────────────

def apri_archivio():
    base = data_dir()
    a = Archivio(apri_database(os.path.join(base, dati.NOME_DATABASE)), os.path.join(base, "documenti"))
    a.cartella_aperti = os.path.join(base, "aperti")
    a.ricarica()
    return a


def cli_update_test(argv):
    """Prova dell'aggiornamento automatico dal pacchetto (build Mac e Linux): registro in update-test.log."""
    url = argv[argv.index("--update-test") + 1]
    log = os.path.join(log_dir(), "update-test.log")

    def write(msg):
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}" + chr(10))

    try:
        m = updater.fetch_manifest(url)
        write(f"manifest {m['version']} (installata {VERSION})")
        if not updater.is_newer(m["version"]):
            write("nessun aggiornamento")
            return 0
        asset = updater.asset_for(m)
        if asset is None:
            write("nessun file firmato per questo sistema nel manifest: aggiornamento rifiutato")
            return 2
        dest = os.path.join(updater.download_dir(), os.path.basename(asset["url"].split("?")[0]))
        updater.download(asset["url"], dest, asset.get("sha256"))
        write(f"scaricato e verificato: {dest}")
        if not is_installed():
            write("versione di sviluppo: aggiornamento non applicato")
            return 3
        updater.apply_update(dest, relaunch="--no-relaunch" not in argv, new_version=m["version"])
        write("installazione avviata")
        return 0
    except Exception as exc:  # noqa: BLE001
        write(f"ERRORE: {exc}")
        return 1


def cli_vault_test(out):
    """Prova del portachiavi dal pacchetto (build Linux): servizio di prova, mai quello vero."""
    vault.LINUX_SERVICE = "tk-note-selftest"
    try:
        vault.set_secret("prova", "pàssword di prova")
        ok = vault.get_secret("prova") == "pàssword di prova"
        vault.delete_secret("prova")
        res = "OK portachiavi" if ok and vault.get_secret("prova") is None else "ERRORE lettura diversa"
    except Exception as exc:  # noqa: BLE001
        res = f"ERRORE {exc}"
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(res)
    return 0 if res.startswith("OK") else 1


def _prepara_app():
    app = QApplication(sys.argv)
    app.licenza = pro.crea_licenza(VERSION)
    app.setApplicationName(APP_TITLE)
    app.setQuitOnLastWindowClosed(True)
    if IS_LINUX:
        from tknote.util import LINUX_DESKTOP_ID
        app.setDesktopFileName(LINUX_DESKTOP_ID)
        from tknote.tk_linux_qt import instrada_link
        instrada_link(app)
    app.setStyle("Fusion")
    from tknote.tk_licenza_qt import stile_caselle_globale
    app.setStyleSheet(stile_completo() + stile_caselle_globale())
    import PySide6
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    # finestre standard di Qt (pulsanti, calendario, stampa) nella lingua del programma: l'inglese è già il loro
    QLocale.setDefault(QLocale(QT[LINGUA]))
    tr = QTranslator(app)
    qt = "qtbase_" + {"zh": "zh_CN"}.get(LINGUA, LINGUA)
    for cartella in (os.path.join(os.path.dirname(PySide6.__file__), "translations"),
                     QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath),
                     os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")):
        if LINGUA != "en" and tr.load(qt, cartella):  # assets: programma compilato per lo Store
            app.installTranslator(tr)
            break
    if IS_WIN:
        f = QFont("Segoe UI", 10)
        if LINGUA == "zh":  # cinese semplificato: senza, Windows può scegliere un carattere giapponese
            f.setFamilies(["Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei"])
        app.setFont(f)
    app.setWindowIcon(QIcon(render_icon(256)))
    return app


def main():
    argv = sys.argv[1:]
    if "--update-test" in argv:
        sys.exit(cli_update_test(argv))
    if "--vault-test" in argv:
        sys.exit(cli_vault_test(argv[argv.index("--vault-test") + 1]))
    if "--prova-store" in argv:
        from tknote.prova_store import run as prova_store
        i = argv.index("--prova-store")
        sys.exit(prova_store(argv[i + 1], argv[i + 2]))
    selftest = argv[argv.index("--selftest") + 1] if "--selftest" in argv else ""
    if selftest:
        import tempfile
        os.environ["TKNOTE_DATA"] = tempfile.mkdtemp(prefix="tknote-selftest-")
        vault.LINUX_SERVICE = "tk-note-selftest"
    app = _prepara_app()
    impostazioni = Settings()
    archivio = apri_archivio()
    if selftest:
        from tknote import demo
        demo.riempi(archivio)
        win = MainWindow(impostazioni, archivio)
        demo.foto(app, win, selftest)
        return
    sicurezza = Sicurezza(vault)
    if impostazioni.value("pin_apertura", False) and sicurezza.ha_pin:
        if not chiedi_pin(None, sicurezza, APP_TITLE):
            return
    if IS_LINUX:
        try:
            from tknote.util import install_linux_menu
            install_linux_menu()
        except Exception:  # noqa: BLE001
            pass
    win = MainWindow(impostazioni, archivio)
    win.show()

    def primo_avvio():
        if not impostazioni.value("welcome_ok", False):
            pro.benvenuto(win, BENVENUTO_RIGHE)
            impostazioni.setValue("welcome_ok", True)
            # al primo avvio: il settore, così le schede lavori nascono con i campi giusti (si può saltare)
            if not impostazioni.value("settore", ""):
                from tknote.scheda_ui import scegli_settore
                scegli_settore(win, primo_avvio=True)
        win.avvia_sincronizzazione()
        win.check_updates(False)
        pro.invito(win)
        if da_store():  # icona sul Desktop al primo avvio (una volta sola, segno nella cartella privata del pacchetto)
            def icona():
                try:
                    from tknote import tk_icona_store
                    tk_icona_store.primo_avvio("tk-note", "tk-note - Note, liste e cartelle dei clienti")
                except Exception:  # noqa: BLE001
                    pass
            QTimer.singleShot(3000, icona)
    QTimer.singleShot(300, primo_avvio)
    sys.exit(app.exec())
