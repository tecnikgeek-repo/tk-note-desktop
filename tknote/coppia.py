"""tk-note e tk-clienti in coppia: da tk-clienti arrivano il PDF del preventivo, il conto da incassare e i dati del
cliente; dalla cartella del cliente si chiede un preventivo a tk-clienti. Strada: tk-clienti su questo computer →
cartella comune (tk_coppia.py, uguale nei due programmi) e si apre subito; su un altro dispositivo con lo stesso
account Google → messaggio nello spazio Google (tk_coppia_nuvola.py, uguale nei due programmi e nelle app);
altrimenti si consiglia di scaricarla."""
import json
import os
import re
import sys

from tknote import APP_NAME, VERSION
from tknote import tk_coppia, tk_coppia_nuvola as nuvola
from tknote.lingua import T

TK_CLIENTI = "tk-clienti"


def _comando_store():
    """Versione del Microsoft Store: l'altro programma la apre col suo alias (AppxManifest.xml, «tk-note.exe»),
    che c'è finché il pacchetto è installato e che si avvia come un programma qualsiasi, anche da tk-clienti
    scaricato dal sito. Il file dentro WindowsApps non si può avviare da fuori del pacchetto."""
    from tknote import store
    base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Microsoft", "WindowsApps")
    famiglia = store.famiglia()
    alias = os.path.join(base, famiglia, "tk-note.exe") if famiglia else ""
    return [alias if alias and os.path.exists(alias) else os.path.join(base, "tk-note.exe")]


if sys.platform == "win32":
    from tknote.store import da_store
    if da_store():
        tk_coppia.comando_avvio = lambda run_py=None: _comando_store()
PAGINA_SOFTWARE = "https://pietrodefilippis.it/software/"


def numero_whatsapp(tel):
    """Solo cifre, col prefisso: «333 1234567» → «393331234567», «+41 79…» resta svizzero."""
    t = (tel or "").strip()
    d = re.sub(r"\D", "", t)
    if not d:
        return ""
    if t.startswith("+"):
        return d
    if d.startswith("00"):
        return d[2:]
    if d.startswith("39") and len(d) >= 11:
        return d
    if d.startswith("3") or d.startswith("0"):
        return "39" + d
    return d


def contatta(ctx, telefono):
    """Il numero di un cliente: si sceglie se chiamare, scrivere su WhatsApp o mandare un SMS (come sul telefono)."""
    from tknote.comuni import apri_url
    from tknote.grafica import scegli
    v = scegli(ctx.finestra, telefono, [("tel", "telefono", T("Chiama")), ("wa", "nota", T("Scrivi su WhatsApp")),
                                         ("sms", "posta", T("Manda un SMS"))])
    n = "".join(ch for ch in telefono if ch.isdigit() or ch == "+")
    if v == "tel":
        apri_url("tel:" + n)
    elif v == "sms":
        apri_url("sms:" + n)
    elif v == "wa":
        apri_url(f"https://api.whatsapp.com/send?phone={numero_whatsapp(telefono)}")


_CAMPI = ("uid", "rif", "nome", "telefono", "email", "indirizzo", "campi", "mezzi", "agg")


def leggi_cliente_coppia(t):
    try:
        m = json.loads(t or "")
        return _con_mezzi({k: str(m.get(k) or "").strip() for k in _CAMPI})
    except (ValueError, AttributeError):
        return {k: "" for k in _CAMPI}


def _con_mezzi(x):
    """Le vetture viaggiano in «mezzi» (dalla 1.6.12); le versioni di prima mandavano una vettura sola in «campi»."""
    if x.get("mezzi"):
        x["campi"] = x["mezzi"]
    return x


def cliente_coppia(c):
    """uid = la cartella qui, rif = il cliente in tk-clienti (se si conosce già)."""
    return json.dumps({"uid": c.uid, "rif": c.rif_clienti, "nome": c.nome.strip(), "telefono": c.telefono,
                       "email": c.email, "indirizzo": c.indirizzo,
                       # «campi» vuoto: le versioni di prima lo leggevano come una vettura sola
                       "campi": "", "mezzi": c.campi, "agg": str(c.agg)},
                      ensure_ascii=False)


def _normale(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def _cifre(s):
    """Le ultime 9 cifre: «+39 333 1234567» e «3331234567» sono lo stesso numero."""
    d = re.sub(r"\D", "", s or "")
    return d[-9:] if len(d) > 9 else d


def _uid_da(archivio, uid):
    """Il codice della cartella nuova = quello del cliente di tk-clienti: se due dispositivi ricevono lo stesso cliente
    insieme creano la stessa cartella e la sincronizzazione la fonde (prima nascevano due cartelle uguali)."""
    if not uid or any(c.uid == uid for c in archivio.tutte_cartelle) or uid in archivio.eliminati:
        return ""
    return uid


def unisci_doppioni(archivio):
    """I doppioni nati prima della 1.6.5, quando due dispositivi ricevevano lo stesso cliente da tk-clienti insieme:
    delle cartelle legate allo stesso cliente resta quella col codice del cliente, poi quella con dentro qualcosa, poi
    il codice più piccolo (la stessa scelta su tutti i dispositivi); le altre si tolgono, solo se vuote."""
    def vuota(c):
        return (all(n.cartella != c.id for n in archivio.tutte_note) and not archivio.documenti_in(c.id)
                and all(x.padre != c.id for x in archivio.tutte_cartelle))
    gruppi = {}
    for c in archivio.tutte_cartelle:
        if c.cliente and not c.cestinata and c.rif_clienti:
            gruppi.setdefault(c.rif_clienti, []).append(c)
    for rif, l in gruppi.items():
        if len(l) < 2:
            continue
        l.sort(key=lambda c: f"{0 if c.uid == rif else 1}{1 if vuota(c) else 0}{c.uid}")
        for c in l[1:]:
            if vuota(c):
                archivio.elimina(c)


def cartella_del_cliente(archivio, x):
    """La cartella del cliente: prima il legame (uid), poi lo stesso nome (prima quelle dei clienti), poi lo stesso
    telefono, altrimenti una nuova. Il legame col cliente si ricorda. I contatti che mancano si completano con quelli
    arrivati, quelli scritti qui non si toccano; gli altri dati più recenti di quelli di qui sostituiscono i vecchi."""
    from tknote.campi_cliente import leggi_mezzi, scrivi_mezzi, unisci_mezzi
    from tknote.dati import Cartella
    x = _con_mezzi({k: x.get(k, "") for k in _CAMPI})
    trovata = trova_cartella_del_cliente(archivio, x)
    if trovata is None:
        return archivio.salva_cartella(Cartella(uid=_uid_da(archivio, x["uid"]), nome=x["nome"] or T("Cliente"),
                                                cliente=True, telefono=x["telefono"],
                                                email=x["email"], indirizzo=x["indirizzo"], rif_clienti=x["uid"],
                                                campi=scrivi_mezzi(leggi_mezzi(x["campi"]))))
    cambiata = False
    if x["uid"] and trovata.rif_clienti != x["uid"]:
        trovata.rif_clienti, cambiata = x["uid"], True
    if not trovata.cliente:
        trovata.cliente, cambiata = True, True
    for k in ("telefono", "email", "indirizzo"):
        if not getattr(trovata, k) and x[k]:
            setattr(trovata, k, x[k])
            cambiata = True
    try:
        piu_nuovo = int(x["agg"] or 0) > int(trovata.agg or 0)
    except ValueError:
        piu_nuovo = False
    # le vetture: quelle nuove si aggiungono; per le altre i dati più recenti sostituiscono, i vecchi riempiono i vuoti
    campi = unisci_mezzi(trovata.campi, x["campi"], piu_nuovo)
    if campi != scrivi_mezzi(leggi_mezzi(trovata.campi)):
        trovata.campi, cambiata = campi, True
    return archivio.salva_cartella(trovata) if cambiata else trovata


def trova_cartella_del_cliente(archivio, x):
    """La cartella del cliente se c'è già (stesse regole di cartella_del_cliente), senza crearla."""
    x = {k: x.get(k, "") for k in _CAMPI}
    nome, tel = _normale(x["nome"]), _cifre(x["telefono"])
    vive = [c for c in archivio.tutte_cartelle if c.cestinata == 0 and not archivio.cartella_nascosta(c.id)]
    trovata = None
    if x["uid"]:
        trovata = next((c for c in vive if c.rif_clienti == x["uid"]), None)
    if trovata is None and x["rif"]:
        trovata = next((c for c in vive if c.uid == x["rif"]), None)
    if trovata is None and nome:
        trovata = next((c for c in vive if c.cliente and _normale(c.nome) == nome), None) or \
            next((c for c in vive if _normale(c.nome) == nome), None)
    if trovata is None and len(tel) >= 6:
        trovata = next((c for c in vive if c.cliente and _cifre(c.telefono) == tel), None)
    return trovata


def rubrica(archivio, imp=None):
    """La rubrica di tk-note per il giro nello spazio Google: le cartelle dei clienti (non cestinate né nascoste)
    vanno in tk-clienti, i clienti di tk-clienti diventano cartelle qui (quelli cancellati qui non tornano)."""
    def mia():
        return [json.loads(cliente_coppia(c)) for c in archivio.tutte_cartelle
                if c.cliente and c.cestinata == 0 and c.uid and not archivio.cartella_nascosta(c.id)]

    def arriva(x, nuovo):
        if nuovo or trova_cartella_del_cliente(archivio, x) is not None:
            cartella_del_cliente(archivio, x)
    if imp is None:
        return mia, arriva
    from tknote.campi_cliente import leggi_intestazione, salva_intestazione
    return mia, arriva, lambda: leggi_intestazione(imp), lambda i: salva_intestazione(imp, i)


# ───────────────────────── verso tk-clienti ─────────────────────────

def consiglia_tk_clienti(ctx):
    from tknote.comuni import apri_url
    from tknote.grafica import conferma
    if conferma(ctx.finestra, T("Ti serve tk-clienti"),
                T("tk-clienti è il programma dei preventivi: listino, clienti e PDF pronti da mandare. Con tutti e due "
                "il preventivo finisce da solo nella cartella del cliente e diventa un conto da incassare.\n\n"
                "Se ce l'hai già, aprila una volta: da lì in poi si trovano da sole."),
                si=T("Scaricala"), tipo="info"):
        apri_url(PAGINA_SOFTWARE)


def coppia_nuvola(ctx, drive=None):
    """La coppia con tk-clienti attraverso lo stesso spazio Google."""
    from tknote.sincro import Drive
    from tknote.util import data_dir
    return nuvola.CoppiaNuvola(drive or Drive(ctx.accesso), ctx.impostazioni, APP_NAME, ctx._dispositivo,
                               nuvola.nome_computer(), nuvola.piattaforma(), VERSION, os.path.join(data_dir(), "tmp"))


def _drive(ctx):
    v = ctx.impostazioni.value("drive", False)
    return v is True or str(v).lower() == "true"


def fai_preventivo(ctx, c):
    """«Preventivo con tk-clienti» nella cartella del cliente: tk-clienti qui → si apre coi suoi dati; su un altro
    dispositivo → messaggio via Google; altrimenti si consiglia di scaricarla."""
    if c is None:
        return
    dati = {"cosa": "preventivo", "cliente": cliente_coppia(c)}
    cosa = T("Preventivo per {0}", c.nome.strip())
    if tk_coppia.installato(TK_CLIENTI):
        try:
            ok = tk_coppia.manda(APP_NAME, TK_CLIENTI, dati)
        except OSError:
            ok = False
        if ok:
            nuvola.ricorda(ctx.impostazioni, "coppia_mandato", cosa)
        ctx.avvisa(T("Apro tk-clienti per il preventivo") if ok else T("Non sono riuscito ad aprire tk-clienti. Riprova."))
        return
    altrove = nuvola.presenze(ctx.impostazioni) if _drive(ctx) else []
    if not altrove:
        consiglia_tk_clienti(ctx)
        return
    dove = altrove[0]["nome"] or T("un altro dispositivo")

    def lavoro():
        try:
            coppia_nuvola(ctx).manda(dati)
            return ""
        except Exception as e:  # noqa: BLE001
            from tknote.app import scrivi_log
            scrivi_log(f"coppia via Google: {e!r}")
            return T("Non sono riuscito a mandarlo a tk-clienti. Controlla la connessione e riprova.")
    from tknote.app import Worker
    from tknote.grafica import avviso
    w = Worker(lavoro, ctx)

    def fatto(errore):
        if errore:
            avviso(ctx, errore)
            return
        nuvola.ricorda(ctx.impostazioni, "coppia_mandato", f"{cosa} → {dove}")
        ctx.avvisa(T("Mandato a tk-clienti: lo trovi su {0}", dove))
    w.done.connect(fatto)
    w.failed.connect(lambda e: avviso(ctx, T("Non sono riuscito a mandarlo a tk-clienti. Riprova.")))
    ctx.avvisa(T("Mando a tk-clienti su {0}…", dove))
    ctx._lavori_coppia = getattr(ctx, "_lavori_coppia", []) + [w]
    w.start()


# ───────────────────────── da tk-clienti ─────────────────────────

def battito(chiuso=False):
    tk_coppia.battito(APP_NAME, VERSION, chiuso=chiuso)


def sottocartelle_di(a, id, prima=""):
    """Le sottocartelle di una cartella, a ogni livello, col percorso scritto («Pick up › Tagliandi»)."""
    l = []
    for x in a.cartelle_in(id):
        p = f"{prima} › {x.nome}" if prima else x.nome
        l.append((x, p))
        l += sottocartelle_di(a, x.id, p)
    return l


def _metti(a, cartella, percorso, nome):
    """Il PDF arrivato nella cartella: se ce n'è già uno con lo stesso nome si aggiorna. True = aggiornato."""
    uguale = next((d for d in a.documenti_in(cartella) if d.nome.lower() == nome.lower()), None)
    if uguale is not None:
        a.sostituisci_documento(uguale, percorso)
    else:
        a.aggiungi_documento(cartella, nome, percorso)
    return uguale is not None


def esegui_arrivo(a, m, colore, dove=None):
    """Un arrivo da tk-clienti (stesso computer o un altro dispositivo): PDF nella cartella del cliente (lo stesso
    nome si aggiorna, non si raddoppia), un conto per preventivo, o solo la cartella. (cartella, nota, frase).
    Lancia Arrivo con una frase se il PDF non è arrivato."""
    from tknote.conto import Conto
    from tknote.dati import Nota
    cli = cartella_del_cliente(a, leggi_cliente_coppia(m.get("cliente")))
    # dove = la cartella scelta: il cliente o una sua sottocartella (es. «Pick up»)
    c = cli
    if dove and (dove == cli.id or any(x.id == dove for x, _ in sottocartelle_di(a, cli.id))):
        c = a.cartella(dove) or cli
    cosa = m.get("cosa")
    percorso = m.get("percorso") or ""
    nome = (m.get("nome") or "").strip() or "Preventivo.pdf"
    if cosa == "documento":
        if not os.path.isfile(percorso):
            raise Arrivo(T("Il PDF del preventivo non è arrivato: rimandalo da tk-clienti."))
        aggiornato = _metti(a, c.id, percorso, nome)
        if nome.lower().startswith("accettazione"):
            return c, None, T("Accettazione messa in «{0}»", c.nome)
        return c, None, (T("Preventivo aggiornato in «{0}»", c.nome) if aggiornato
                         else T("Preventivo messo in «{0}»", c.nome))
    if cosa == "conto":
        # il conto arriva col PDF del preventivo: tutti e due nella stessa cartella
        col_pdf = os.path.isfile(percorso)
        if col_pdf:
            _metti(a, c.id, percorso, nome)
        titolo = (m.get("titolo") or "").strip()
        try:
            importo = int(m.get("importo") or 0)
        except ValueError:
            importo = 0
        n = next((x for x in a.note_in(c.id) if x.conto and x.titolo.strip() == titolo), None) if titolo else None
        if n is not None:
            return c, n, T("{0}: c'era già in «{1}»", titolo or T("Conto"), c.nome)
        n = a.salva_nota(Nota(conto=True, cartella=c.id, titolo=titolo, colore=colore,
                              testo=Conto(fattura=(m.get("fattura") or "").strip(), importo=importo).testo))
        return c, n, (T("Conto e PDF in «{0}»", c.nome) if col_pdf else T("Conto in «{0}»", c.nome)) + \
            (f" ({titolo})" if titolo else "")
    return c, None, T("Cartella «{0}»", c.nome)


class Arrivo(Exception):
    """Un arrivo che non si può eseguire, con la frase da mostrare."""


def _arrivo(ctx, m):
    # PDF e conto: se il cliente ha delle sottocartelle (es. «Pick up») si sceglie dove metterli
    dove = None
    if m.get("cosa") in ("documento", "conto"):
        cli = cartella_del_cliente(ctx.archivio, leggi_cliente_coppia(m.get("cliente")))
        sotto = sottocartelle_di(ctx.archivio, cli.id)
        if sotto:
            from tknote.grafica import scegli
            dove = scegli(ctx.finestra, T("Dove metto il conto?") if m.get("cosa") == "conto" else T("Dove metto il PDF?"),
                          [(cli.id, "persona", T("Cartella di {0}", cli.nome))] + [(x.id, "cartella", p) for x, p in sotto])
    try:
        c, n, testo = esegui_arrivo(ctx.archivio, m, int(ctx.impostazioni.value("colore_nuove", 2)), dove)
    except Arrivo as e:
        ctx.avvisa(str(e))
        return
    nuvola.ricorda(ctx.impostazioni, "coppia_ricevuto", testo)
    ctx.sezione("cartelle")
    ctx.apri_cartella(c)
    if n is not None:
        ctx.apri_nota(n)
    elif m.get("cosa") == "documento":
        ctx.avvisa(testo)


def controlla_arrivi(ctx):
    """Le richieste arrivate da tk-clienti. Vero se ce n'era almeno una."""
    arrivate = tk_coppia.ricevi(APP_NAME)
    for m in arrivate:
        try:
            _arrivo(ctx, m)
        except Exception as e:  # noqa: BLE001
            from tknote.app import scrivi_log
            scrivi_log(f"coppia: {e!r}")
            ctx.avvisa(T("Non sono riuscito a mettere in tk-note quello che è arrivato da tk-clienti."))
        finally:
            tk_coppia.finito(m)
    return bool(arrivate)


# ───────────────────────── da tk-clienti su un altro dispositivo ─────────────────────────

def arrivo_da_nuvola(archivio, memoria, m, colore=2):
    """Gira nel thread della sincronizzazione: si esegue subito, il riquadro sopra le note (e un avviso) dicono cosa
    è arrivato e lo aprono. Mai in silenzio, anche se qualcosa non va."""
    da = f"tk-clienti ({m['dispositivo']})" if m.get("dispositivo") else "tk-clienti"
    apri = {}
    try:
        c, n, testo = esegui_arrivo(archivio, m, colore)
        testo = T("Da {0}: {1}", da, testo)
        apri = {"cartella": c.uid, "nota": n.uid if n is not None else ""}
    except Arrivo as e:
        testo = T("Da {0}: {1}", da, e)
    except Exception as e:  # noqa: BLE001
        from tknote.app import scrivi_log
        scrivi_log(f"coppia via Google: {e!r}")
        testo = T("Da {0} è arrivato qualcosa che non sono riuscito a mettere in tk-note: rimandalo da "
                  "tk-clienti.", da)
    nuvola.ricorda(memoria, "coppia_ricevuto", testo)
    memoria.setValue("coppia_arrivo", json.dumps({**apri, "testo": testo}, ensure_ascii=False))


def giro_nuvola(ctx, drive):
    """Dopo la sincronizzazione dei dati: presenza e messaggi da tk-clienti. Quanti messaggi sono arrivati."""
    colore = int(ctx.impostazioni.value("colore_nuove", 2))
    return coppia_nuvola(ctx, drive).giro(lambda m: arrivo_da_nuvola(ctx.archivio, ctx.impostazioni, m, colore),
                                          rubrica(ctx.archivio, ctx.impostazioni))


def arrivo(memoria):
    try:
        j = json.loads(memoria.value("coppia_arrivo", "") or "")
        return j if isinstance(j, dict) and j.get("testo") else None
    except (ValueError, TypeError):
        return None


def chiudi_arrivo(ctx):
    ctx.impostazioni.setValue("coppia_arrivo", "")
    ctx.aggiorna_tutto()


def apri_arrivo(ctx):
    a = arrivo(ctx.impostazioni) or {}
    c = next((x for x in ctx.archivio.tutte_cartelle if x.uid == a.get("cartella") and x.cestinata == 0), None)
    n = next((x for x in ctx.archivio.tutte_note if x.uid == a.get("nota") and x.cestinata == 0), None) \
        if a.get("nota") else None
    chiudi_arrivo(ctx)
    if c is None:
        return
    ctx.sezione("cartelle")
    ctx.apri_cartella(c)
    if n is not None:
        ctx.apri_nota(n)


def riquadro_arrivo(ctx):
    """Sopra le note: quello che è arrivato da tk-clienti su un altro dispositivo (None se niente)."""
    a = arrivo(ctx.impostazioni)
    if not a:
        return None
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget
    from tknote import ACCENTO_SCURO
    from tknote.grafica import NAVY, ic, pulsante
    w = QWidget(objectName="arrivo")
    w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    w.setStyleSheet("QWidget#arrivo { background:rgba(234,88,12,.10); border-radius:14px; }")
    h = QHBoxLayout(w)
    h.setContentsMargins(16, 10, 10, 10)
    h.setSpacing(10)
    i = QLabel()
    i.setPixmap(ic("allegato", ACCENTO_SCURO, 22).pixmap(22, 22))
    i.setStyleSheet("background:transparent;")
    h.addWidget(i)
    t = QLabel(a["testo"], wordWrap=True)
    t.setStyleSheet(f"color:{NAVY}; font-size:13.5px; font-weight:700; background:transparent;")
    h.addWidget(t, 1)
    h.addWidget(pulsante(T("Apri"), lambda: apri_arrivo(ctx), "", "accento", "#ffffff"))
    h.addWidget(pulsante("", lambda: chiudi_arrivo(ctx), "chiudi", "", tip=T("Chiudi")))
    return w


def card_in_coppia(ctx):
    """Impostazioni: stato della coppia con tk-clienti, account, dove si trova, ultimi messaggi
    (la stessa card del telefono e dell'altro programma, con i nomi scambiati)."""
    from tknote.grafica import apri_url, card, descrizione, info_riga, pulsante, stato_coppia, titolo_card
    imp = ctx.impostazioni
    drive = _drive(ctx)
    k, v = card()
    v.addLayout(titolo_card(T("In coppia con tk-clienti"), "scambia"))
    v.addWidget(descrizione(T("Il PDF del preventivo arriva da tk-clienti nella cartella del cliente e diventa un conto da incassare. I clienti creati in una compaiono da soli anche nell'altra, con Google Drive collegato alla stessa email.")))
    qui = tk_coppia.installato(TK_CLIENTI)
    altrove = nuvola.presenze(imp) if drive else []
    accoppiate = bool(qui or altrove)
    v.addWidget(stato_coppia(accoppiate))
    v.addWidget(info_riga(T("Account"), (imp.value("drive_account") or "") if drive else T("Google Drive non collegato")))
    v.addWidget(info_riga(T("Su questo computer"), T("installato") if qui else T("non installato")))
    v.addWidget(info_riga(T("Altri dispositivi"), "—" if not drive else
                          (nuvola.descrivi_presenze(altrove) if altrove else T("nessuno con questo account"))))
    for chiave, etichetta in (("coppia_mandato", T("Ultimo mandato")), ("coppia_ricevuto", T("Ultimo ricevuto"))):
        r = nuvola.ricordo(imp, chiave)
        if r:
            v.addWidget(info_riga(etichetta, f"{r[0]}, {nuvola.data_ora_coppia(r[1])}"))
    v.addWidget(descrizione(T("Come si accoppiano: sullo stesso computer basta averli tutti e due; su dispositivi diversi "
                            "collega Google Drive con la stessa email in tk-note e in tk-clienti.")))
    if not accoppiate:
        v.addWidget(pulsante(T("Scaricala"), lambda: apri_url(PAGINA_SOFTWARE), "scarica", "accento", "#ffffff"))
    return k


# ───────────────────────── «Lo sapevi che…» ─────────────────────────

def sapevi_da_mostrare(ctx):
    """Se tk-clienti non c'è da nessuna parte, dopo 3 giorni d'uso (regola in tk_coppia_nuvola.py, uguale nelle app)."""
    imp = ctx.impostazioni
    altra_ce = tk_coppia.installato(TK_CLIENTI) or bool(_drive(ctx) and nuvola.presenze(imp))
    return nuvola.sapevi_da_mostrare(imp, altra_ce)


def chiudi_sapevi(ctx, mai=False):
    nuvola.sapevi_chiuso(ctx.impostazioni, mai)
    ctx.aggiorna_tutto()


def scarica_dal_sapevi(ctx):
    from tknote.comuni import apri_url
    apri_url(PAGINA_SOFTWARE)
    chiudi_sapevi(ctx)


def riquadro_sapevi(ctx):
    """Sopra le note: «Lo sapevi che…» con «Scaricala» e «Non mostrarlo più» (None se non va mostrato)."""
    if not sapevi_da_mostrare(ctx):
        return None
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget
    from tknote import ACCENTO_SCURO
    from tknote.grafica import NAVY, ic, pulsante
    w = QWidget(objectName="sapevi")
    w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    w.setStyleSheet("QWidget#sapevi { background:rgba(234,88,12,.10); border-radius:14px; }")
    v = QVBoxLayout(w)
    v.setContentsMargins(16, 10, 10, 12)
    v.setSpacing(8)
    h = QHBoxLayout()
    h.setSpacing(10)
    i = QLabel()
    i.setPixmap(ic("info", ACCENTO_SCURO, 22).pixmap(22, 22))
    i.setStyleSheet("background:transparent;")
    h.addWidget(i, 0, Qt.AlignmentFlag.AlignTop)
    t = QLabel(T("Lo sapevi che tk-note lavora in coppia con tk-clienti? Dalla cartella di un cliente fai il preventivo, e il PDF torna qui da solo."), wordWrap=True)
    t.setStyleSheet(f"color:{NAVY}; font-size:13.5px; font-weight:700; background:transparent;")
    h.addWidget(t, 1)
    h.addWidget(pulsante("", lambda: chiudi_sapevi(ctx), "chiudi", "", tip=T("Chiudi")), 0, Qt.AlignmentFlag.AlignTop)
    v.addLayout(h)
    b = QHBoxLayout()
    b.setContentsMargins(32, 0, 0, 0)
    b.addWidget(pulsante(T("Scaricala"), lambda: scarica_dal_sapevi(ctx), "", "accento", "#ffffff"))
    b.addWidget(pulsante(T("Non mostrarlo più"), lambda: chiudi_sapevi(ctx, True)))
    b.addStretch(1)
    v.addLayout(b)
    return w
