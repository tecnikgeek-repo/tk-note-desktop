"""Percorsi, impostazioni e piccole utilità di sistema (Windows, Mac e Linux)."""
import json
import os
import sys

from tknote import APP_TITLE
from tknote import tk_linux  # libreria comune dei software TK (su Windows e Mac non fa niente)

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
LINUX_DESKTOP_ID = "tk-note"  # nome del file .desktop = app_id della finestra su Wayland (icona nella barra)


def mac_bundle_path():
    """Percorso di «tk-note.app» se il programma gira dal bundle macOS."""
    exe = os.path.abspath(sys.executable)
    marker = ".app/Contents/MacOS/"
    i = exe.find(marker)
    return exe[:i + 4] if i >= 0 else None


def _da_store():
    from tknote.store import da_store
    return da_store()


def is_installed():
    """True se gira dal pacchetto (Windows: cartella «app» con il Python incluso; Mac: bundle .app;
    Linux: file AppImage)."""
    if IS_MAC:
        return bool(getattr(sys, "frozen", False) and mac_bundle_path())
    if IS_LINUX:
        return bool(tk_linux.appimage_path())
    bundled = os.path.join(APP_ROOT, "python")
    return os.path.isfile(os.path.join(bundled, "pythonw.exe")) and \
        os.path.normcase(os.path.abspath(sys.base_prefix)) == os.path.normcase(bundled)


def _writable_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".prova")
        open(probe, "w").close()
        os.remove(probe)
        return True
    except OSError:
        return False


def _dati_store():
    """Versione del Microsoft Store: la cartella dei dati.
    1. %LOCALAPPDATA%\\tk-note, se ci sono già i dati della versione Store;
    2. altrimenti la cartella «Dati» della versione scaricata dal sito, se c'è (chi passa allo Store ritrova note,
       documenti, impostazioni e collegamento a Google Drive: è lo stesso computer, non un dispositivo nuovo);
    3. altrimenti %LOCALAPPDATA%\\tk-note, nuova.
    Il pacchetto non virtualizza le scritture (AppxManifest.xml, unvirtualizedResources): sono cartelle vere,
    le stesse che vedono la versione del sito ed Esplora file, e la disinstallazione non le cancella."""
    propria = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local"),
                           APP_TITLE)
    db = "tk_note.db"  # dati.NOME_DATABASE
    if os.path.isfile(os.path.join(propria, db)):
        return propria
    sito = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Uninstall\tk-note") as k:
            sito.append(os.path.join(winreg.QueryValueEx(k, "InstallLocation")[0], "Dati"))
    except OSError:
        pass
    sito.append(os.path.join(os.path.dirname(propria), "Programs", APP_TITLE, "Dati"))
    sito.append(os.path.join(os.path.expanduser("~"), "Documents", APP_TITLE))  # riserva della versione del sito
    for c in sito:
        if os.path.isfile(os.path.join(c, db)) and _writable_dir(c):
            return c
    return propria


_DATI = []


def data_dir():
    """Note, documenti e impostazioni. Windows: «Dati» accanto ad «app» (Microsoft Store: vedi _dati_store).
    Mac: Application Support. Linux: ~/.local/share/tk-note. Gli aggiornamenti non la toccano.
    TKNOTE_DATA la sostituisce (test)."""
    if os.environ.get("TKNOTE_DATA"):
        path = os.environ["TKNOTE_DATA"]
    elif IS_WIN and _da_store():
        if not _DATI:
            _DATI.append(_dati_store())
        path = _DATI[0]
    elif IS_MAC:
        path = os.path.join(os.path.expanduser("~"), "Library", "Application Support", APP_TITLE)
    elif IS_LINUX:
        path = tk_linux.cartella_dati(APP_TITLE)
    else:
        base = os.path.dirname(APP_ROOT) if is_installed() else APP_ROOT
        path = os.path.join(base, "Dati")
    if not _writable_dir(path):
        path = os.path.join(os.path.expanduser("~"), "Documents", APP_TITLE)
        os.makedirs(path, exist_ok=True)
    return path


def log_dir():
    return data_dir()


def cartella_licenze():
    """Cartella «licenze» del pacchetto: Windows accanto a run.py (cartella «app»), Mac in
    Contents/Resources/licenze, Linux dentro l'AppImage (_internal/licenze); da sorgente quella del repo."""
    candidati = [os.path.join(APP_ROOT, "licenze")]
    if getattr(sys, "_MEIPASS", None):
        candidati.append(os.path.join(sys._MEIPASS, "licenze"))
    bundle = mac_bundle_path()
    if bundle:
        candidati.append(os.path.join(bundle, "Contents", "Resources", "licenze"))
    for c in candidati:
        if os.path.isdir(c):
            return c
    return candidati[0]


def cartella_documenti_utente():
    """Dove proporre il salvataggio delle copie di sicurezza."""
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    if IS_LINUX:
        docs = tk_linux.cartella_utente("DOCUMENTS") or docs  # «Documenti» nella lingua dell'utente
    return docs if os.path.isdir(docs) else os.path.expanduser("~")


def apri_percorso(path):
    """Apre un file o una cartella con il programma del sistema. Falso se non riesce."""
    import subprocess
    try:
        if IS_WIN:
            os.startfile(path)
        elif IS_MAC:
            subprocess.Popen(["open", path])
        else:
            tk_linux.apri(path)  # xdg-open con l'ambiente pulito (senza le librerie del pacchetto)
        return True
    except Exception:
        return False


def install_linux_menu():
    """Linux: voce «tk-note» nel menu delle applicazioni con l'icona (si corregge da sola se l'AppImage
    viene spostato, sparisce se viene cancellato)."""
    icon = os.path.join(getattr(sys, "_MEIPASS", APP_ROOT), "assets", "tk-note-512.png")
    return tk_linux.installa_menu(LINUX_DESKTOP_ID, APP_TITLE,
                                  "Note colorate e cartelle dei clienti (TecnikGeek)", "Office;Utility;", icon,
                                  nome_generico="Note",
                                  parole="note;liste;promemoria;clienti;documenti;pdf;excel;")


class Settings:
    """Impostazioni in un file JSON nella cartella dei dati."""

    def __init__(self, path=None):
        self.path = path or os.path.join(data_dir(), "impostazioni.json")
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                self.data = json.load(fh)
        except Exception:
            self.data = {}

    def value(self, key, default=None):
        return self.data.get(key, default)

    _lucchetto = __import__("threading").Lock()  # la sincronizzazione scrive anche dal suo thread

    def setValue(self, key, value):
        with self._lucchetto:
            self.data[key] = value
            tmp = self.path + ".nuovo"
            try:
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(self.data, fh, ensure_ascii=False, indent=1)
                os.replace(tmp, self.path)
            except OSError:
                pass


def create_desktop_shortcut():
    """Icona «tk-note» sul Desktop. Niente PowerShell: con il Controllo intelligente delle app non potrebbe
    creare collegamenti (IShellLink dal processo Python, vedi collegamenti.py)."""
    if not IS_WIN:
        raise RuntimeError("disponibile solo su Windows")
    import ctypes
    from tknote import collegamenti
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)  # Desktop dell'utente
    exe = os.path.join(APP_ROOT, "python", "pythonw.exe")
    if not os.path.isfile(exe):
        exe = sys.executable
    lnk = os.path.join(buf.value, APP_TITLE + ".lnk")
    collegamenti.scrivi(lnk, exe, f'"{os.path.join(APP_ROOT, "run.py")}"', APP_ROOT,
                        "Note colorate e cartelle dei clienti", os.path.join(APP_ROOT, "assets", "tk-note.ico"))
    return lnk
