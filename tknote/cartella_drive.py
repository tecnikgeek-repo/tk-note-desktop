"""«Dove salvare i dati»: la cartella del Google Drive dove il programma sincronizza, da creare o da scegliere fra quelle
create da tk-note e tk-clienti. FILE IDENTICO in tknote/ e tkclienti/ (come cartella_drive.dart delle app): la scelta
sta nello spazio Google (coppia-cartella-<app>.json), così la seguono da soli telefoni e computer.

La finestra principale offre: accesso, impostazioni (value/setValue), regista, _lavoro_sync() e svuota_drive(drive)."""
from . import APP_NAME
from .grafica import avviso, chiedi_testo, conferma, scegli
from .sincro import Drive, Frase, ha_permesso_cartella
from tknote.lingua import T


def cartella_attuale(imp):
    return imp.value("drive_cartella", "") or "", imp.value("drive_cartella_nome", "") or ""


def nome_cartella(imp):
    cid, nome = cartella_attuale(imp)
    return nome if cid else T("nascosta, riservata alle app")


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
    return T("{0} Controlla la connessione e riprova.", cosa)


def _scegli(win, cartelle, attuale):
    """La lista «Dove salvare i dati» (crea / cartelle / nascosta): (id, nome) oppure None se si chiude."""
    nomi = dict(cartelle)
    voci = [("+", "piu", T("Crea una cartella nuova"))] + [(cid, "cartella", nome) for cid, nome in cartelle] + \
        [("", "lucchetto", T("Nascosta, riservata alle app (non si vede in Google Drive)"))]
    v = scegli(win, T("Dove salvare i dati"), voci, attuale=attuale)
    if v is None:
        return None
    if v == "+":
        nome = chiedi_testo(win, T("Nome della cartella nuova"), APP_NAME, sotto=T("Si crea in «Il mio Drive»."))
        if not nome or not nome.strip():
            return None
        try:
            return _in_attesa(win, "Google Drive", T("Creo la cartella…"),
                              lambda: Drive(win.accesso, per_cartelle=True).crea_cartella(nome.strip()))
        except Exception as e:  # noqa: BLE001
            avviso(win, _frase(e, T("Non sono riuscito a creare la cartella.")))
            return None
    return v, nomi.get(v, "")


def dopo_collegamento(win, frase=T("Google Drive collegato")):
    """Subito dopo «Collega Google Drive» (il permesso per le cartelle c'è già, come nelle app): la scelta si apre
    SEMPRE, con già spuntata la cartella scelta prima (anche da un altro dispositivo), così si conferma o si cambia;
    chiudendo resta quella di prima. Poi la prima sincronizzazione; se si è cambiato posto e in quello di prima c'erano
    già dati, prima si prendono da lì e poi si spostano nella cartella nuova."""
    imp = win.impostazioni
    scelta = None
    try:
        gia = _in_attesa(win, "Google Drive", T("Un momento…"),
                         lambda: Drive(win.accesso).leggi_scelta(APP_NAME)) or ("", "")
        imposta(imp, *gia)
        cartelle = _in_attesa(win, "Google Drive", T("Leggo le cartelle…"),
                              lambda: Drive(win.accesso, per_cartelle=True).cartelle())
        scelta = _scegli(win, cartelle, gia[0]) or gia
    except Exception as e:  # noqa: BLE001
        avviso(win, _frase(e, T("Non riesco a leggere le cartelle di Google Drive.")) +
               T(" Puoi scegliere la cartella dalle Impostazioni."))
    vecchio = win.regista.lavoro
    win.regista.cambia(None)

    def lavoro():
        if scelta is None:
            return win._lavoro_sync()
        prima = cartella_attuale(imp)
        cid, nome = scelta
        d = Drive(win.accesso)
        if cid == prima[0]:
            d.scrivi_scelta(APP_NAME, cid, nome)
            return win._lavoro_sync()
        posto = Drive(win.accesso, prima[0] or None, per_cartelle=True)
        vecchi = bool(posto.elenco())
        if vecchi:
            win._lavoro_sync()
        d.scrivi_scelta(APP_NAME, cid, nome)
        imposta(imp, cid, nome)
        try:
            win._lavoro_sync()
        except Exception:
            if vecchi:
                d.scrivi_scelta(APP_NAME, *prima)
                imposta(imp, *prima)
            raise
        if vecchi:
            win.svuota_drive(posto)

    try:
        _in_attesa(win, "Google Drive", T("Prima sincronizzazione…"), lavoro)
        errore = None
    except Exception as e:  # noqa: BLE001
        errore = _frase(e, T("La prima sincronizzazione non è riuscita: riprovo da solo fra poco."))
    win.regista.cambia(vecchio or win._lavoro_sync)
    win.regista.subito()
    if errore:
        avviso(win, errore)
    else:
        win.avvisa(T("{0}: i dati sono nella cartella «{1}»", frase, nome_cartella(imp)))


def scegli_cartella(win):
    imp = win.impostazioni
    if win.regista.in_corso:
        avviso(win, T("Sto sincronizzando: riprova fra poco."))
        return
    # il permesso per le cartelle (i collegamenti più vecchi non ce l'hanno)
    try:
        ha = _in_attesa(win, "Google Drive", T("Un momento…"), lambda: ha_permesso_cartella(win.accesso))
    except Exception as e:  # noqa: BLE001
        avviso(win, _frase(e, T("Non riesco a parlare con Google Drive.")))
        return
    if not ha:
        if not conferma(win, T("Serve un permesso in più"),
                        T("Per usare una cartella del tuo Google Drive serve un permesso in più: {0} vede "
                          "solo le cartelle create da tk-note e tk-clienti, mai gli altri tuoi file.\n\nSi "
                          "apre il browser: scegli lo stesso account e lascia spuntati i permessi su Google "
                          "Drive.", APP_NAME), si=T("Continua")):
            return
        stop = {"v": False}
        try:
            email = _in_attesa(win, T("Collegamento a Google Drive"), T("Completa l'accesso nel browser che si è aperto, "
                               "poi torna qui."), lambda: win.accesso.collega(annullato=lambda: stop["v"]),
                               annullabile=True, stop=stop)
        except Exception as e:  # noqa: BLE001
            if not stop["v"]:
                avviso(win, _frase(e, T("Non sono riuscito a collegare Google Drive.")))
            return
        if stop["v"]:
            return
        if email:
            imp.setValue("drive_account", email)
    # le cartelle
    try:
        cartelle = _in_attesa(win, "Google Drive", T("Leggo le cartelle…"),
                              lambda: Drive(win.accesso, per_cartelle=True).cartelle())
    except Exception as e:  # noqa: BLE001
        avviso(win, _frase(e, T("Non riesco a leggere le cartelle di Google Drive.")))
        return
    attuale = cartella_attuale(imp)[0]
    s = _scegli(win, cartelle, attuale)
    if s is None or s[0] == attuale:
        return
    v, nomi = s[0], {s[0]: s[1]}
    dove = T("nella cartella «{0}»", nomi[v]) if v else T("nello spazio nascosto delle app")
    if not conferma(win, T("Spostare i dati?"),
                    T("Questo computer carica tutto {0} e poi toglie i file dal posto di prima. Gli altri "
                      "telefoni e computer collegati la seguono da soli alla prossima sincronizzazione: "
                      "tienili aggiornati all'ultima versione.", dove), si=T("Sposta")):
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
        _in_attesa(win, T("Sposto i dati"), T("Sposto i dati {0}…", dove), lavoro)
        errore = None
    except Exception as e:  # noqa: BLE001
        errore = _frase(e, T("Non sono riuscito a spostare i dati."))
    win.regista.cambia(vecchio)
    win.regista.subito()
    if errore:
        avviso(win, errore)
    else:
        win.avvisa(T("Fatto: i dati ora sono {0}.", dove))
