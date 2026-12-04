"""Collegamenti .lnk creati da Python, senza PowerShell e senza programmi esterni.

Perché: con il «Controllo intelligente delle app» di Windows 11 acceso, PowerShell gira in modalità
ridotta e non può più creare collegamenti (`New-Object -ComObject WScript.Shell` non è permesso), e un
piccolo eseguibile nostro verrebbe bloccato perché nuovo e non firmato. Qui si usa direttamente
l'interfaccia di sistema IShellLink dal processo Python, che Windows considera fidato.
"""
import ctypes
import os
import sys
from ctypes import POINTER, byref, c_int, c_uint, c_void_p, c_wchar_p

IS_WIN = sys.platform == "win32"


class GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_byte * 8)]

    def __init__(self, testo):
        super().__init__()
        if IS_WIN:
            ctypes.windll.ole32.CLSIDFromString(c_wchar_p(testo), byref(self))


CLSID_SHELLLINK = "{00021401-0000-0000-C000-000000000046}"
IID_ISHELLLINKW = "{000214F9-0000-0000-C000-000000000046}"
IID_IPERSISTFILE = "{0000010B-0000-0000-C000-000000000046}"

# posizione dei metodi nelle tabelle delle due interfacce (dopo QueryInterface, AddRef, Release)
SET_PATH, SET_ARGS, SET_DESC, SET_DIR, SET_ICON = 20, 11, 7, 9, 17
PERSIST_SAVE = 6


def _metodo(oggetto, indice, *tipi):
    tabella = ctypes.cast(oggetto, POINTER(POINTER(c_void_p)))[0]
    prototipo = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *tipi)
    return prototipo(tabella[indice])


def scrivi(percorso_lnk, bersaglio, argomenti="", cartella="", descrizione="", icona="", indice_icona=0):
    """Crea (o rifà) un collegamento. Restituisce il percorso scritto."""
    if not IS_WIN:
        raise RuntimeError("i collegamenti .lnk esistono solo su Windows")
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    try:
        collegamento = c_void_p()
        esito = ole32.CoCreateInstance(byref(GUID(CLSID_SHELLLINK)), None, 1,
                                       byref(GUID(IID_ISHELLLINKW)), byref(collegamento))
        if esito != 0:
            raise OSError(f"CoCreateInstance: {esito:#x}")
        try:
            _metodo(collegamento, SET_PATH, c_wchar_p)(collegamento, bersaglio)
            if argomenti:
                _metodo(collegamento, SET_ARGS, c_wchar_p)(collegamento, argomenti)
            if cartella:
                _metodo(collegamento, SET_DIR, c_wchar_p)(collegamento, cartella)
            if descrizione:
                _metodo(collegamento, SET_DESC, c_wchar_p)(collegamento, descrizione)
            if icona:
                _metodo(collegamento, SET_ICON, c_wchar_p, c_int)(collegamento, icona, indice_icona)

            archivio = c_void_p()
            _metodo(collegamento, 0, POINTER(GUID), POINTER(c_void_p))(
                collegamento, byref(GUID(IID_IPERSISTFILE)), byref(archivio))
            try:
                os.makedirs(os.path.dirname(percorso_lnk), exist_ok=True)
                salva = _metodo(archivio, PERSIST_SAVE, c_wchar_p, c_int)
                esito = salva(archivio, percorso_lnk, 1)
                if esito != 0:
                    raise OSError(f"salvataggio del collegamento: {esito:#x}")
            finally:
                _metodo(archivio, 2)(archivio)        # Release
        finally:
            _metodo(collegamento, 2)(collegamento)
    finally:
        ole32.CoUninitialize()
    return percorso_lnk


def leggi(percorso_lnk):
    """Bersaglio e argomenti di un collegamento (serve per capire se è già quello giusto)."""
    if not IS_WIN or not os.path.isfile(percorso_lnk):
        return None
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    try:
        collegamento = c_void_p()
        if ole32.CoCreateInstance(byref(GUID(CLSID_SHELLLINK)), None, 1,
                                  byref(GUID(IID_ISHELLLINKW)), byref(collegamento)) != 0:
            return None
        try:
            archivio = c_void_p()
            _metodo(collegamento, 0, POINTER(GUID), POINTER(c_void_p))(
                collegamento, byref(GUID(IID_IPERSISTFILE)), byref(archivio))
            try:
                carica = _metodo(archivio, 5, c_wchar_p, c_uint)      # IPersistFile::Load
                if carica(archivio, percorso_lnk, 0) != 0:
                    return None
            finally:
                _metodo(archivio, 2)(archivio)
            riquadro = ctypes.create_unicode_buffer(1024)
            _metodo(collegamento, 3, c_wchar_p, c_int, c_void_p, c_int)(   # GetPath
                collegamento, riquadro, 1024, None, 0)
            bersaglio = riquadro.value
            _metodo(collegamento, 10, c_wchar_p, c_int)(collegamento, riquadro, 1024)  # GetArguments
            return (bersaglio, riquadro.value)
        finally:
            _metodo(collegamento, 2)(collegamento)
    finally:
        ole32.CoUninitialize()
