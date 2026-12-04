"""Libreria comune dei software TK in coppia (tk-note e tk-clienti): IDENTICA nei due programmi.

Ogni programma, quando è aperto, scrive nella cartella comune «<slug>.json» con il comando per avviarlo e un battito
ogni 10 secondi. Per mandare qualcosa all'altro si scrive una richiesta nella sua casella «per-<slug>» (con il PDF
copiato accanto); se l'altro non è aperto lo si avvia col suo comando. Chi riceve controlla la casella ogni 2
secondi e quando torna in primo piano. Se l'altro non si è mai aperto su questo computer, non c'è: si consiglia.

Campi delle richieste (gli stessi dell'app per telefono): cosa (documento, conto, cliente, preventivo), cliente
(JSON con nome, telefono, email, indirizzo), percorso, nome, titolo, importo (centesimi), fattura."""
import json
import os
import subprocess
import sys
import time
import uuid

BATTITO = 10  # secondi tra un battito e l'altro
VIVO = 30  # oltre questo il programma si considera chiuso
VECCHIE = 24 * 3600  # richieste mai lette: si buttano dopo un giorno


def cartella():
    if os.environ.get("TK_COPPIA"):  # prove
        base = os.environ["TK_COPPIA"]
    elif sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    d = base if os.environ.get("TK_COPPIA") else os.path.join(base, "TecnikGeek", "coppia")
    os.makedirs(d, exist_ok=True)
    return d


def _scrivi_json(percorso, dati):
    tmp = f"{percorso}.{uuid.uuid4().hex[:6]}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(dati, fh, ensure_ascii=False)
    os.replace(tmp, percorso)


def _leggi_json(percorso):
    try:
        with open(percorso, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def comando_avvio(run_py=None):
    """Come si riavvia questo programma: AppImage su Linux, bundle sul Mac, pythonw + run.py su Windows."""
    if os.environ.get("APPIMAGE"):
        return [os.environ["APPIMAGE"]]
    exe = os.path.abspath(sys.executable)
    i = exe.find(".app/Contents/MacOS/")
    if sys.platform == "darwin" and i >= 0:
        return ["open", "-a", exe[:i + 4]]
    if getattr(sys, "frozen", False):
        return [exe]
    if sys.platform == "win32":
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        exe = w if os.path.isfile(w) else exe
    run_py = run_py or os.path.abspath(sys.argv[0])
    return [exe, run_py]


def battito(slug, versione="", run_py=None, chiuso=False):
    """Da chiamare all'avvio e ogni BATTITO secondi (chiuso=True alla chiusura)."""
    try:
        _scrivi_json(os.path.join(cartella(), f"{slug}.json"),
                     {"slug": slug, "versione": versione, "comando": comando_avvio(run_py), "pid": os.getpid(),
                      "vivo": 0 if chiuso else time.time()})
    except OSError:
        pass


def info(slug):
    j = _leggi_json(os.path.join(cartella(), f"{slug}.json"))
    return j if isinstance(j, dict) and j.get("comando") else None


def installato(slug):
    """L'altro programma si è aperto almeno una volta su questo computer e il suo comando esiste ancora."""
    j = info(slug)
    if not j:
        return False
    c = j["comando"]
    eseguibile = c[2] if c[:2] == ["open", "-a"] and len(c) > 2 else c[0]
    return os.path.exists(eseguibile) and all(os.path.exists(x) for x in c[1:] if x.endswith(".py"))


def aperto(slug):
    j = info(slug)
    return bool(j) and time.time() - float(j.get("vivo") or 0) < VIVO


def _avvia(comando):
    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if sys.platform == "win32":
        kw["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(comando, **kw)


def _lascia_primo_piano():
    """Windows: il programma che riceve può venire davanti (altrimenti lampeggia solo nella barra)."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
        except Exception:  # noqa: BLE001
            pass


def manda(da, a, dati, allegato=None):
    """Richiesta da «da» ad «a»; allegato = file da copiare accanto (il PDF). False se «a» non c'è."""
    if not installato(a):
        return False
    import shutil
    casella = os.path.join(cartella(), f"per-{a}")
    os.makedirs(casella, exist_ok=True)
    nome = f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}"
    dati = {k: str(v) for k, v in dati.items()}
    dati["da"] = da
    if allegato:
        dest = os.path.join(casella, f"{nome}-{os.path.basename(allegato)}")
        shutil.copyfile(allegato, dest)
        dati["percorso"] = dest
        dati.setdefault("nome", os.path.basename(allegato))
    _scrivi_json(os.path.join(casella, f"{nome}.json"), dati)
    _lascia_primo_piano()
    if not aperto(a):
        try:
            _avvia(info(a)["comando"])
        except OSError:
            return False
    return True


def ricevi(slug):
    """Le richieste arrivate (dalla più vecchia). Dopo averne usato l'allegato chiamare finito(richiesta)."""
    casella = os.path.join(cartella(), f"per-{slug}")
    if not os.path.isdir(casella):
        return []
    arrivate = []
    ora = time.time()
    for nome in sorted(os.listdir(casella)):
        p = os.path.join(casella, nome)
        try:
            if ora - os.path.getmtime(p) > VECCHIE:
                os.remove(p)
                continue
        except OSError:
            continue
        if not nome.endswith(".json"):
            continue
        j = _leggi_json(p)
        try:
            os.remove(p)
        except OSError:
            continue  # la sta leggendo un'altra finestra
        if isinstance(j, dict):
            arrivate.append(j)
    return arrivate


def finito(richiesta):
    p = richiesta.get("percorso") or ""
    if p and os.path.dirname(os.path.abspath(p)).startswith(cartella()):
        try:
            os.remove(p)
        except OSError:
            pass
