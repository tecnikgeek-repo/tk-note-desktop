"""Mandare documenti e dati del cliente fuori da tk-note: per email (con gli allegati), negli appunti da incollare
nella mail o in una cartella, su WhatsApp. Uguale nello spirito al «Condividi» del telefono."""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import QCheckBox, QFrame, QScrollArea, QVBoxLayout, QWidget

from tknote import dati
from tknote.link import url_mappa


# ───────────────────────── file con il loro nome vero ─────────────────────────

def copie_con_nome(archivio, documenti):
    """Copia i documenti in una cartella temporanea col loro nome (nell'archivio hanno un nome interno)."""
    base = os.path.join(tempfile.gettempdir(), "tk-note-invio")
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base, exist_ok=True)
    usati, out = set(), []
    for d in documenti:
        nome = dati.nome_file(d.nome)
        radice, est = os.path.splitext(nome)
        i = 2
        while nome.lower() in usati:  # due documenti con lo stesso nome: «foto (2).jpg»
            nome = f"{radice} ({i}){est}"
            i += 1
        usati.add(nome.lower())
        f = os.path.join(base, nome)
        shutil.copyfile(archivio.file_di(d), f)
        out.append(f)
    return out


def copia_file_negli_appunti(percorsi):
    """I file negli appunti: si incollano nella mail (Outlook, Posta, Thunderbird…), in una cartella o in chat.
    Una foto sola va anche come immagine, così si incolla pure dentro il testo della mail."""
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(p) for p in percorsi])
    if len(percorsi) == 1:
        img = QImage(percorsi[0])
        if not img.isNull():
            m.setImageData(img)
    QGuiApplication.clipboard().setMimeData(m)


# ───────────────────────── email con allegati ─────────────────────────

class _MapiFile(ctypes.Structure):
    _fields_ = [("ulReserved", ctypes.c_ulong), ("flFlags", ctypes.c_ulong), ("nPosition", ctypes.c_ulong),
                ("lpszPathName", ctypes.c_char_p), ("lpszFileName", ctypes.c_char_p), ("lpFileType", ctypes.c_void_p)]


class _MapiMessage(ctypes.Structure):
    _fields_ = [("ulReserved", ctypes.c_ulong), ("lpszSubject", ctypes.c_char_p), ("lpszNoteText", ctypes.c_char_p),
                ("lpszMessageType", ctypes.c_char_p), ("lpszDateReceived", ctypes.c_char_p),
                ("lpszConversationID", ctypes.c_char_p), ("flFlags", ctypes.c_ulong),
                ("lpOriginator", ctypes.c_void_p), ("nRecipCount", ctypes.c_ulong), ("lpRecips", ctypes.c_void_p),
                ("nFileCount", ctypes.c_ulong), ("lpFiles", ctypes.POINTER(_MapiFile))]


def _email_windows(percorsi, oggetto):
    """Nuova mail del programma di posta predefinito (Outlook, Thunderbird…) con gli allegati, via MAPI."""
    try:
        mapi = ctypes.WinDLL("mapi32.dll")
    except OSError:
        return False
    cod = "mbcs"
    files = (_MapiFile * len(percorsi))()
    for i, p in enumerate(percorsi):
        files[i].nPosition = 0xFFFFFFFF
        files[i].lpszPathName = p.encode(cod, "replace")
        files[i].lpszFileName = os.path.basename(p).encode(cod, "replace")
    msg = _MapiMessage()
    msg.lpszSubject = oggetto.encode(cod, "replace")
    msg.lpszNoteText = b""
    msg.nFileCount = len(percorsi)
    msg.lpFiles = files
    try:
        invia = mapi.MAPISendMail
        invia.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_MapiMessage), ctypes.c_ulong,
                          ctypes.c_ulong]
        invia.restype = ctypes.c_ulong
        # MAPI_LOGON_UI | MAPI_DIALOG: la mail si apre per scegliere il destinatario
        esito = invia(None, None, ctypes.byref(msg), 0x1 | 0x8, 0)
    except Exception:
        return False
    return esito in (0, 1)  # 0 = fatto, 1 = annullata dall'utente


def email_con_allegati(percorsi, oggetto):
    """Vero se si è aperta una mail nuova con gli allegati."""
    try:
        if sys.platform == "win32":
            return _email_windows(percorsi, oggetto)
        if sys.platform == "darwin":
            return subprocess.run(["open", "-a", "Mail", *percorsi]).returncode == 0
        comando = ["xdg-email", "--subject", oggetto]
        for p in percorsi:
            comando += ["--attach", p]
        return subprocess.run(comando).returncode == 0
    except Exception:
        return False


# ───────────────────────── scelta dei documenti ─────────────────────────

def invia_documenti(ctx, documenti, oggetto=""):
    """Finestra con le caselle: scegli i documenti (tutti spuntati) e «Invia per email» o «Copia»."""
    from tknote.grafica import TkDialog, avviso, ic
    if not documenti:
        return
    d = TkDialog(ctx.finestra, 480)
    d.testa(ic("posta", "#ffffff", 30).pixmap(30, 30), "Invia i documenti",
            "Spunta quelli da mandare: vanno tutti insieme come allegati della mail, oppure copiali e incollali "
            "dove vuoi.")
    tutti = QCheckBox("Tutti")
    tutti.setChecked(True)
    tutti.setStyleSheet("font-weight:800;")
    d.corpo.addWidget(tutti)
    w = QWidget()
    w.setStyleSheet("background:transparent;")
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(6)
    caselle = []
    for doc in documenti:
        nome = doc.nome if len(doc.nome) <= 42 else doc.nome[:30] + "…" + doc.nome[-10:]
        c = QCheckBox(f"{nome}   ·   {dati.dimensione(doc.dimensione)}")
        c.setToolTip(doc.nome)
        c.setChecked(True)
        v.addWidget(c)
        caselle.append((c, doc))
    v.addStretch(1)
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.Shape.NoFrame)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    s.setStyleSheet("QScrollArea { background:transparent; }")
    s.viewport().setStyleSheet("background:transparent;")
    s.setWidget(w)
    s.setFixedHeight(min(320, 30 * len(documenti) + 10))
    d.corpo.addWidget(s)

    def segna_tutti(st):
        for c, _ in caselle:
            c.setChecked(st == Qt.CheckState.Checked.value)
    tutti.stateChanged.connect(segna_tutti)

    def scelti():
        x = [doc for c, doc in caselle if c.isChecked()]
        if not x:
            avviso(d, "Spunta almeno un documento.")
        return x

    def copia():
        x = scelti()
        if not x:
            return
        try:
            copia_file_negli_appunti(copie_con_nome(ctx.archivio, x))
        except OSError:
            avviso(d, "Non sono riuscito a copiare i documenti.")
            return
        d.accept()
        ctx.avvisa(f"{dati.quanti(len(x), 'documento copiato', 'documenti copiati')}: incollali nella mail con Ctrl+V")

    def email():
        x = scelti()
        if not x:
            return
        try:
            percorsi = copie_con_nome(ctx.archivio, x)
        except OSError:
            avviso(d, "Non sono riuscito a preparare i documenti.")
            return
        d.accept()
        if not email_con_allegati(percorsi, oggetto or ", ".join(doc.nome for doc in x)[:120]):
            # nessun programma di posta: i file restano negli appunti, da incollare nella mail del browser
            copia_file_negli_appunti(percorsi)
            avviso(ctx.finestra, "Sul computer non c'è un programma di posta da aprire. Ho copiato i documenti: "
                                 "apri la tua mail e incollali con Ctrl+V, oppure trascinali dalla cartella che "
                                 "si apre.")
            from tknote.grafica import apri_url
            apri_url(QUrl.fromLocalFile(os.path.dirname(percorsi[0])).toString())

    d.pulsanti([("Annulla", "ghost", d.reject), ("Copia", "ghost", copia), ("Invia per email", "accento", email)])
    d.exec()


# ───────────────────────── dati del cliente ─────────────────────────

def testo_cliente(c):
    """L'intestazione completa del cliente, pronta da mandare (con il link alla posizione sulla mappa)."""
    righe = [c.nome]
    if c.indirizzo:
        righe.append(f"Indirizzo: {c.indirizzo}")
    if c.telefono:
        righe.append(f"Telefono: {c.telefono}")
    if c.email:
        righe.append(f"Email: {c.email}")
    from tknote.campi_cliente import leggi_campi
    righe += [f"{x.nome}: {x.valore.strip()}" for x in leggi_campi(getattr(c, "campi", "")) if x.valore.strip()]
    if c.indirizzo:
        righe.append(f"Posizione: {url_mappa(c.indirizzo)}")
    return "\n".join(righe)


def condividi_cliente(ctx, c):
    """Copia, WhatsApp o email con tutti i dati del cliente (per mandare una squadra sul posto)."""
    from tknote.comuni import copia_testo
    from tknote.grafica import apri_url, scegli
    testo = testo_cliente(c)
    v = scegli(ctx.finestra, "Condividi i dati del cliente", [
        ("copia", "copia", "Copia (da incollare dove vuoi)"),
        ("wa", "nota", "Manda su WhatsApp"),
        ("mail", "posta", "Manda per email"),
    ])
    if v == "copia":
        copia_testo(testo)
        ctx.avvisa("Dati del cliente copiati")
    elif v == "wa":
        apri_url("https://api.whatsapp.com/send?text=" + urllib.parse.quote(testo))
    elif v == "mail":
        apri_url("mailto:?" + urllib.parse.urlencode({"subject": c.nome, "body": testo},
                                                     quote_via=urllib.parse.quote))
