"""«Dove salvare i dati»: la cartella del Google Drive dove il programma sincronizza, da creare o da scegliere fra quelle
create da tk-note e tk-clienti. FILE IDENTICO in tknote/ e tkclienti/ (come cartella_drive.dart delle app): la scelta
sta nello spazio Google (coppia-cartella-<app>.json), così la seguono da soli telefoni e computer.

La finestra principale offre: accesso, impostazioni (value/setValue), regista, _lavoro_sync() e svuota_drive(drive)."""
from . import APP_NAME
from .grafica import avviso, chiedi_testo, conferma, scegli
from .sincro import Drive, Frase, ha_permesso_cartella


def cartella_attuale(imp):
    return imp.value("drive_cartella", "") or "", imp.value("drive_cartella_nome", "") or ""


def nome_cartella(imp):
    cid, nome = cartella_attuale(imp)
    return nome if cid else "nascosta, riservata alle app"


def imposta(imp, cid, nome):
    imp.setValue("drive_cartella", cid or "")
    imp.setValue("drive_cartella_nome", nome if cid else "")
    if hasattr(imp, "salva_drive_letti"):  # tk-clienti: nella cartella nuova si riscrive e si rilegge tutto
        imp.salva_drive_letti({}, "")


def drive_scelto(win):
    """Il Drive della cartella scelta (None = lo spazio nascosto delle app)."""
    return Drive(win.accesso, cartella_attuale(win.impostazioni)[0] or None)


def segui(win):
    """Prima di ogni sincronizzazione (nel thread): se su un altro dispositivo è stata scelta un'altra cartella, la si
    segue."""
    s = Drive(win.accesso).leggi_scelta(APP_NAME)
    if s is not None and s[0] != cartella_attuale(win.impostazioni)[0]:
        imposta(win.impostazioni, *s)


def _in_attesa(win, titolo, sotto, fn, annullabile=False, stop=None):
    """fn in un thread con la finestrella d'attesa; restituisce il risultato o rilancia l'errore."""
    from .app import Attesa, Worker
    esito = {}
    attesa = Attesa(win, titolo, sotto, annullabile=annullabile)
    if stop is not None:
        attesa.annullato.connect(lambda: stop.__setitem__("v", True))
    w = Worker(fn, win)
    w.done.connect(lambda r: (esito.__setitem__("r", r), attesa.accept()))
    w.failed.connect(lambda e: (esito.__setitem__("e", e), attesa.reject()))
    w.start()
    attesa.exec()
    if "e" in esito:
        raise esito["e"]
    return esito.get("r")


def _frase(e, cosa):
    if isinstance(e, Frase):
        return str(e)
    from .app import scrivi_log
    scrivi_log(f"cartella Drive: {e!r}")
    return f"{cosa} Controlla la connessione e riprova."


def scegli_cartella(win):
    imp = win.impostazioni
    if win.regista.in_corso:
        avviso(win, "Sto sincronizzando: riprova fra poco.")
        return
    # il permesso per le cartelle (i collegamenti più vecchi non ce l'hanno)
    try:
        ha = _in_attesa(win, "Google Drive", "Un momento…", lambda: ha_permesso_cartella(win.accesso))
    except Exception as e:  # noqa: BLE001
        avviso(win, _frase(e, "Non riesco a parlare con Google Drive."))
        return
    if not ha:
        if not conferma(win, "Serve un permesso in più",
                        f"Per usare una cartella del tuo Google Drive serve un permesso in più: {APP_NAME} vede solo "
                        "le cartelle create da tk-note e tk-clienti, mai gli altri tuoi file.\n\nSi apre il browser: "
                        "scegli lo stesso account e lascia spuntati i permessi su Google Drive.", si="Continua"):
            return
        stop = {"v": False}
        try:
            email = _in_attesa(win, "Collegamento a Google Drive", "Completa l'accesso nel browser che si è aperto, "
                               "poi torna qui.", lambda: win.accesso.collega(annullato=lambda: stop["v"]),
                               annullabile=True, stop=stop)
        except Exception as e:  # noqa: BLE001
            if not stop["v"]:
                avviso(win, _frase(e, "Non sono riuscito a collegare Google Drive."))
            return
        if stop["v"]:
            return
        if email:
            imp.setValue("drive_account", email)
    # le cartelle
    try:
        cartelle = _in_attesa(win, "Google Drive", "Leggo le cartelle…",
                              lambda: Drive(win.accesso, per_cartelle=True).cartelle())
    except Exception as e:  # noqa: BLE001
        avviso(win, _frase(e, "Non riesco a leggere le cartelle di Google Drive."))
        return
    attuale = cartella_attuale(imp)[0]
    nomi = dict(cartelle)
    voci = [("+", "piu", "Crea una cartella nuova")] + [(cid, "cartella", nome) for cid, nome in cartelle] + \
        [("", "lucchetto", "Nascosta, riservata alle app (non si vede in Google Drive)")]
    v = scegli(win, "Dove salvare i dati", voci, attuale=attuale)
    if v is None:
        return
    if v == "+":
        nome = chiedi_testo(win, "Nome della cartella nuova", APP_NAME, sotto="Si crea in «Il mio Drive».")
        if not nome or not nome.strip():
            return
        try:
            v, nome = _in_attesa(win, "Google Drive", "Creo la cartella…",
                                 lambda: Drive(win.accesso, per_cartelle=True).crea_cartella(nome.strip()))
        except Exception as e:  # noqa: BLE001
            avviso(win, _frase(e, "Non sono riuscito a creare la cartella."))
            return
        nomi[v] = nome
    if v == attuale:
        return
    dove = f"nella cartella «{nomi[v]}»" if v else "nello spazio nascosto delle app"
    if not conferma(win, "Spostare i dati?",
                    f"Questo computer carica tutto {dove} e poi toglie i file dal posto di prima. Gli altri telefoni e "
                    "computer collegati la seguono da soli alla prossima sincronizzazione: tienili aggiornati "
                    "all'ultima versione.", si="Sposta"):
        return
    prima = cartella_attuale(imp)
    vecchio = win.regista.lavoro
    win.regista.cambia(None)

    def lavoro():
        d = Drive(win.accesso)
        d.scrivi_scelta(APP_NAME, v, nomi[v] if v else "")
        imposta(imp, v, nomi[v] if v else "")
        try:
            win._lavoro_sync()
        except Exception:
            d.scrivi_scelta(APP_NAME, *prima)
            imposta(imp, *prima)
            raise
        win.svuota_drive(Drive(win.accesso, prima[0] or None, per_cartelle=True))

    try:
        _in_attesa(win, "Sposto i dati", f"Sposto i dati {dove}…", lavoro)
        errore = None
    except Exception as e:  # noqa: BLE001
        errore = _frase(e, "Non sono riuscito a spostare i dati.")
    win.regista.cambia(vecchio)
    win.regista.subito()
    if errore:
        avviso(win, errore)
    else:
        win.avvisa(f"Fatto: i dati ora sono {dove}.")
