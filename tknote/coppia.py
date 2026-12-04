"""tk-note e tk-clienti in coppia sul computer (come sul telefono Android): da tk-clienti arrivano il PDF del
preventivo, il conto da incassare e i dati del cliente; dalla cartella del cliente si chiede un preventivo a
tk-clienti. Se tk-clienti non c'è si consiglia di scaricarla. Il trasporto è in tk_coppia.py (uguale nei due)."""
import json
import os
import re

from tknote import APP_NAME, VERSION
from tknote import tk_coppia

TK_CLIENTI = "tk-clienti"
PAGINA_SOFTWARE = "https://pietrodefilippis.it/software/"


def leggi_cliente_coppia(t):
    try:
        m = json.loads(t or "")
        return {k: str(m.get(k) or "").strip() for k in ("nome", "telefono", "email", "indirizzo")}
    except (ValueError, AttributeError):
        return {"nome": "", "telefono": "", "email": "", "indirizzo": ""}


def cliente_coppia(c):
    return json.dumps({"nome": c.nome.strip(), "telefono": c.telefono, "email": c.email, "indirizzo": c.indirizzo},
                      ensure_ascii=False)


def _normale(s):
    return re.sub(r"\s+", " ", (s or "").lower()).strip()


def _cifre(s):
    """Le ultime 9 cifre: «+39 333 1234567» e «3331234567» sono lo stesso numero."""
    d = re.sub(r"\D", "", s or "")
    return d[-9:] if len(d) > 9 else d


def cartella_del_cliente(archivio, x):
    """La cartella con lo stesso nome (prima quelle dei clienti) o lo stesso telefono, altrimenti una nuova.
    I contatti che mancano si completano con quelli arrivati, quelli scritti qui non si toccano."""
    from tknote.dati import Cartella
    nome, tel = _normale(x["nome"]), _cifre(x["telefono"])
    vive = [c for c in archivio.tutte_cartelle if c.cestinata == 0 and not archivio.cartella_nascosta(c.id)]
    trovata = None
    if nome:
        trovata = next((c for c in vive if c.cliente and _normale(c.nome) == nome), None) or \
            next((c for c in vive if _normale(c.nome) == nome), None)
    if trovata is None and len(tel) >= 6:
        trovata = next((c for c in vive if c.cliente and _cifre(c.telefono) == tel), None)
    if trovata is None:
        return archivio.salva_cartella(Cartella(nome=x["nome"] or "Cliente", cliente=True, telefono=x["telefono"],
                                                email=x["email"], indirizzo=x["indirizzo"]))
    cambiata = False
    if not trovata.cliente:
        trovata.cliente, cambiata = True, True
    for k in ("telefono", "email", "indirizzo"):
        if not getattr(trovata, k) and x[k]:
            setattr(trovata, k, x[k])
            cambiata = True
    return archivio.salva_cartella(trovata) if cambiata else trovata


# ───────────────────────── verso tk-clienti ─────────────────────────

def consiglia_tk_clienti(ctx):
    from tknote.comuni import apri_url
    from tknote.grafica import conferma
    if conferma(ctx.finestra, "Ti serve tk-clienti",
                "tk-clienti è il programma dei preventivi: listino, clienti e PDF pronti da mandare. Con tutti e due "
                "il preventivo finisce da solo nella cartella del cliente e diventa un conto da incassare.\n\n"
                "Se ce l'hai già, aprila una volta: da lì in poi si trovano da sole.",
                si="Scaricala", tipo="info"):
        apri_url(PAGINA_SOFTWARE)


def fai_preventivo(ctx, c):
    """«Preventivo con tk-clienti» nella cartella del cliente: apre tk-clienti con i suoi dati."""
    if c is None:
        return
    if not tk_coppia.installato(TK_CLIENTI):
        consiglia_tk_clienti(ctx)
        return
    try:
        ok = tk_coppia.manda(APP_NAME, TK_CLIENTI, {"cosa": "preventivo", "cliente": cliente_coppia(c)})
    except OSError:
        ok = False
    ctx.avvisa("Apro tk-clienti per il preventivo" if ok else "Non sono riuscito ad aprire tk-clienti. Riprova.")


# ───────────────────────── da tk-clienti ─────────────────────────

def battito(chiuso=False):
    tk_coppia.battito(APP_NAME, VERSION, chiuso=chiuso)


def _arrivo(ctx, m):
    from tknote.conto import Conto
    from tknote.dati import Nota
    a = ctx.archivio
    c = cartella_del_cliente(a, leggi_cliente_coppia(m.get("cliente")))
    cosa = m.get("cosa")
    if cosa == "documento":
        percorso = m.get("percorso") or ""
        if not os.path.isfile(percorso):
            ctx.avvisa("Il PDF del preventivo non è arrivato: riprova da tk-clienti.")
            return
        nome = (m.get("nome") or "").strip() or "Preventivo.pdf"
        # lo stesso preventivo mandato di nuovo: si aggiorna, non si raddoppia
        uguale = next((d for d in a.documenti_in(c.id) if d.nome.lower() == nome.lower()), None)
        if uguale is not None:
            a.sostituisci_documento(uguale, percorso)
        else:
            a.aggiungi_documento(c.id, nome, percorso)
        ctx.sezione("cartelle")
        ctx.apri_cartella(c)
        ctx.avvisa(f"Preventivo aggiornato in «{c.nome}»" if uguale is not None else f"Preventivo messo in «{c.nome}»")
    elif cosa == "conto":
        titolo = (m.get("titolo") or "").strip()
        try:
            importo = int(m.get("importo") or 0)
        except ValueError:
            importo = 0
        # un conto per preventivo: se c'è già si apre quello
        n = next((x for x in a.note_in(c.id) if x.conto and x.titolo.strip() == titolo), None) if titolo else None
        if n is None:
            n = a.salva_nota(Nota(conto=True, cartella=c.id, titolo=titolo,
                                  colore=int(ctx.impostazioni.value("colore_nuove", 2)),
                                  testo=Conto(fattura=(m.get("fattura") or "").strip(), importo=importo).testo))
        ctx.sezione("cartelle")
        ctx.apri_cartella(c)
        ctx.apri_nota(n)
    else:
        ctx.sezione("cartelle")
        ctx.apri_cartella(c)


def controlla_arrivi(ctx):
    """Le richieste arrivate da tk-clienti. Vero se ce n'era almeno una."""
    arrivate = tk_coppia.ricevi(APP_NAME)
    for m in arrivate:
        try:
            _arrivo(ctx, m)
        except Exception as e:  # noqa: BLE001
            from tknote.app import scrivi_log
            scrivi_log(f"coppia: {e!r}")
            ctx.avvisa("Non sono riuscito a mettere in tk-note quello che è arrivato da tk-clienti.")
        finally:
            tk_coppia.finito(m)
    return bool(arrivate)
