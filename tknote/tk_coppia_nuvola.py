"""tk-clienti e tk-note in coppia attraverso lo spazio Google comune (stesso progetto, stesso appDataFolder).

FILE IDENTICO nei due programmi (tkclienti/ e tknote/); coppia_nuvola.dart delle app fa le stesse cose con gli
stessi file, così telefoni e computer si parlano.

- presenza-<app>-<dispositivo>.json: chi c'è e dove (app, versione, piattaforma, nome del dispositivo, quando).
- coppia-<app destinataria>-<id>.json, col PDF accanto (.pdf): un messaggio da eseguire una volta sola.
- coppia-rubrica-<app>.json: i clienti di quel programma (uno per app, lo scrivono tutti i suoi dispositivi), così
  compaiono da soli anche nell'altro; «visti» = i clienti dell'altra app già passati di qui.

Ogni programma cancella solo i file suoi: la sua presenza e i messaggi indirizzati a lui. Un messaggio lo prende chi
riesce a cancellarne il file: se lo stanno leggendo due dispositivi insieme, uno solo lo esegue.

La casella (Drive) offre: elenco_coppia() → [{"id","name","modifiedTime"}] dei file «presenza-»/«coppia-»,
leggi_coppia(f) → bytes, carica_coppia(nome, dati, esistente=None), elimina_coppia(f) → False se non c'era più.
La memoria offre value(chiave, predefinito) e setValue(chiave, valore) (QSettings)."""
import datetime
import json
import os
import re
import secrets
import sys
import time

GIORNI_PRESENZA = 60
GIORNI_MESSAGGI = 30
_GIORNO = 24 * 3600 * 1000
_RINNOVA_PRESENZA = 20 * 3600 * 1000


# "agg" = l'ultima modifica del cliente (ms): gli altri dati più recenti sostituiscono quelli vecchi dell'altra app.
# Dal 12/12 le vetture del cliente (più d'una, separate da una riga vuota) viaggiano in "mezzi"; "campi" resta vuoto.
CAMPI_RUBRICA = ("uid", "rif", "nome", "telefono", "email", "indirizzo", "campi", "mezzi", "agg")
# campi = gli altri dati del cliente, righe «Nome: valore» (es. «Targa: AB123CD»)

# Intestazione dell'attività (stampe e PDF), uguale in tk-clienti e tk-note: viaggia nella rubrica con "agg"
# (ultima modifica in ms) e vince la più recente, fra le due app e fra i dispositivi.
CAMPI_INTESTAZIONE = ("ragioneSociale", "indirizzo", "cap", "citta", "provincia", "piva", "codiceFiscale",
                      "telefono", "email", "pec", "sito", "iban", "noteFooter")


def impronta_coppia(testo):
    """Impronta corta di un testo (FNV-1a 32 bit), per sapere se la rubrica è cambiata."""
    h = 0x811c9dc5
    for b in testo.encode("utf-8"):
        h = ((h ^ b) * 0x01000193) & 0xffffffff
    return f"{h:08x}"


def piattaforma():
    return "windows" if sys.platform == "win32" else "mac" if sys.platform == "darwin" else "linux"


def nome_computer():
    """«PC UFFICIO», «Mac MacBook-di-Mario»: come gli altri dispositivi vedono questo computer."""
    import platform
    import socket
    n = (platform.node() or socket.gethostname() or "").split(".")[0].strip()
    tipo = {"windows": "PC", "mac": "Mac", "linux": "Linux"}[piattaforma()]
    return f"{tipo} {n}".strip()


def altra_app(app):
    return "tk-note" if app == "tk-clienti" else "tk-clienti"


def nuovo_id():
    return secrets.token_hex(16)


def adesso():
    return int(time.time() * 1000)


def ms(t):
    """«2026-12-05T10:00:00.000Z» di Drive → millisecondi."""
    if isinstance(t, (int, float)):
        return int(t)
    t = re.sub(r"\.(\d{1,6})\d*", lambda m: "." + m.group(1).ljust(6, "0"), str(t).replace("Z", "+00:00"))
    try:
        return int(datetime.datetime.fromisoformat(t).timestamp() * 1000)
    except ValueError:
        return 0


def presenza_da(m):
    if not isinstance(m, dict) or not isinstance(m.get("app"), str) or not isinstance(m.get("dispositivo"), str):
        return None
    q = m.get("quando")
    return {"app": m["app"], "formato": 1, "dispositivo": m["dispositivo"], "nome": str(m.get("nome") or ""),
            "piattaforma": str(m.get("piattaforma") or ""), "versione": str(m.get("versione") or ""),
            "quando": int(q) if isinstance(q, (int, float)) and not isinstance(q, bool) else 0}


def quando_fa(t, ora=None):
    """«oggi», «ieri», «3 giorni fa»."""
    ora = adesso() if ora is None else ora
    oggi = datetime.datetime.fromtimestamp(ora / 1000).date()
    allora = datetime.datetime.fromtimestamp(t / 1000).date()
    g = (oggi - allora).days
    return "oggi" if g <= 0 else "ieri" if g == 1 else f"{g} giorni fa"


def descrivi_presenze(p, ora=None):
    """«PC ufficio (oggi), iPhone (3 giorni fa)»."""
    return ", ".join(f"{x['nome'] or x['piattaforma']} ({quando_fa(x['quando'], ora)})" for x in p)


def _leggi(memoria, chiave):
    v = memoria.value(chiave, "")
    return v if isinstance(v, str) else ""


def _mappa(t):
    try:
        j = json.loads(t)
        return j if isinstance(j, dict) else {}
    except ValueError:
        return {}


def _elenco(t):
    try:
        j = json.loads(t)
        return [str(x) for x in j] if isinstance(j, list) else []
    except ValueError:
        return []


_MESI_COPPIA = ("gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic")


def data_ora_coppia(ms):
    """«5 dic 2026, 20:49»: la stessa data nelle card «Google Drive» e «In coppia» di tutte le app."""
    import datetime
    d = datetime.datetime.fromtimestamp(ms / 1000)
    return f"{d.day} {_MESI_COPPIA[d.month - 1]} {d.year}, {d.hour:02d}:{d.minute:02d}"


def presenze(memoria, ora=None):
    """Le presenze dell'altra app negli ultimi 60 giorni, dalla più recente (senza chiedere a Internet)."""
    ora = adesso() if ora is None else ora
    # l'altra app su questo stesso dispositivo non è «altrove» (stesso nome e stessa piattaforma)
    try:
        io = json.loads(_leggi(memoria, "coppia_presenza").split("\n")[0])[:2]
    except (ValueError, TypeError):
        io = None
    out = []
    for v in _mappa(_leggi(memoria, "coppia_altre")).values():
        p = presenza_da(v.get("p")) if isinstance(v, dict) else None
        if p and io and [p["nome"], p["piattaforma"]] == io:
            continue
        if p and ora - p["quando"] <= GIORNI_PRESENZA * _GIORNO:
            out.append(p)
    return sorted(out, key=lambda x: -x["quando"])


def ricorda(memoria, chiave, testo, ora=None):
    """Ultimo messaggio mandato o ricevuto, per il riquadro «In coppia»."""
    memoria.setValue(chiave, f"{testo.replace(chr(10), ' ')}\n{adesso() if ora is None else ora}")


def ricordo(memoria, chiave):
    v = _leggi(memoria, chiave).split("\n")
    if len(v) != 2 or not v[0]:
        return None
    try:
        return v[0], int(v[1])
    except ValueError:
        return v[0], 0


GIORNI_PRIMA_DEL_SAPEVI = 3
GIORNI_PROMEMORIA_SAPEVI = 30


def sapevi_da_mostrare(memoria, altra_ce, ora=None):
    """«Lo sapevi che…»: si mostra se l'altra app non c'è da nessuna parte, dopo almeno 3 giorni d'uso, e se è già
    stato chiuso una volta solo dopo 30 giorni. In `coppia_sapevi`: inizio (ms), poi «inizio\\nchiuso», poi «mai».
    La prima volta segna l'inizio e non lo mostra."""
    ora = adesso() if ora is None else ora
    v = _leggi(memoria, "coppia_sapevi")
    if v == "mai":
        return False
    p = v.split("\n")
    try:
        inizio = int(p[0])
    except ValueError:
        memoria.setValue("coppia_sapevi", str(ora))
        return False
    if altra_ce or ora - inizio < GIORNI_PRIMA_DEL_SAPEVI * _GIORNO:
        return False
    if len(p) < 2:
        return True
    try:
        chiuso = int(p[1])
    except ValueError:
        chiuso = ora
    return ora - chiuso >= GIORNI_PROMEMORIA_SAPEVI * _GIORNO


def sapevi_chiuso(memoria, mai=False, ora=None):
    """Chiuso con la X o con «Scaricala»: la prima volta torna dopo 30 giorni, la seconda mai più.
    mai = «Non mostrarlo più»."""
    ora = adesso() if ora is None else ora
    p = _leggi(memoria, "coppia_sapevi").split("\n")
    try:
        inizio = int(p[0])
    except ValueError:
        inizio = ora
    memoria.setValue("coppia_sapevi", "mai" if mai or len(p) > 1 else f"{inizio}\n{ora}")


class CoppiaNuvola:
    def __init__(self, casella, memoria, app, dispositivo, nome, piattaforma, versione, temp, ora=None):
        self.casella, self.memoria = casella, memoria
        self.app, self.dispositivo, self.nome = app, dispositivo, nome
        self.piattaforma, self.versione, self.temp = piattaforma, versione, temp
        self.ora = ora or adesso

    @property
    def altra(self):
        return altra_app(self.app)

    @property
    def _mia_presenza(self):
        return f"presenza-{self.app}-{self.dispositivo}.json"

    @property
    def _mia_rubrica(self):
        return f"coppia-rubrica-{self.app}.json"

    def giro(self, esegui, rubrica=None):
        """A ogni sincronizzazione: la mia presenza, quelle dell'altra app e i messaggi arrivati. esegui(m) riceve il
        messaggio (col «percorso» del PDF scaricato, se c'è) e gestisce da sé i suoi errori. Quanti eseguiti."""
        files = self.casella.elenco_coppia()
        ora = self.ora()

        def t(f):
            return ms(f["modifiedTime"])

        # 1. dove c'è l'altra app (un file si rilegge solo se è cambiato)
        vecchie = _mappa(_leggi(self.memoria, "coppia_altre"))
        nuove = {}
        for f in files:
            n = f["name"]
            if not (n.startswith(f"presenza-{self.altra}-") and n.endswith(".json")):
                continue
            gia = vecchie.get(n)
            if isinstance(gia, dict) and gia.get("t") == t(f):
                nuove[n] = gia
                continue
            if ora - t(f) > GIORNI_PRESENZA * _GIORNO:
                continue
            try:
                p = presenza_da(json.loads(self.casella.leggi_coppia(f).decode("utf-8")))
            except Exception:  # noqa: BLE001
                continue
            if p and p["app"] == self.altra:
                nuove[n] = {"t": t(f), "p": p}
        self.memoria.setValue("coppia_altre", json.dumps(nuove, ensure_ascii=False))

        # 2. la mia presenza: si riscrive se è cambiata, se manca o una volta al giorno
        mia = next((f for f in files if f["name"] == self._mia_presenza), None)
        firma = json.dumps([self.nome, self.piattaforma, self.versione], ensure_ascii=False, separators=(",", ":"))
        scritta = _leggi(self.memoria, "coppia_presenza").split("\n")
        try:
            quando = int(scritta[1]) if len(scritta) == 2 else 0
        except ValueError:
            quando = 0
        if mia is None or scritta[0] != firma or ora - quando > _RINNOVA_PRESENZA:
            p = {"app": self.app, "formato": 1, "dispositivo": self.dispositivo, "nome": self.nome,
                 "piattaforma": self.piattaforma, "versione": self.versione, "quando": ora}
            self.casella.carica_coppia(self._mia_presenza, json.dumps(p, ensure_ascii=False).encode("utf-8"), mia)
            self.memoria.setValue("coppia_presenza", f"{firma}\n{ora}")
        # dispositivi del mio programma spariti da più di 60 giorni
        for f in files:
            if f["name"].startswith(f"presenza-{self.app}-") and f["name"] != self._mia_presenza \
                    and ora - t(f) > GIORNI_PRESENZA * _GIORNO:
                self.casella.elimina_coppia(f)

        # 3. i messaggi per me, dal più vecchio
        prefisso = f"coppia-{self.app}-"
        pdf = {f["name"]: f for f in files if f["name"].startswith(prefisso) and f["name"].endswith(".pdf")}
        fatti = _elenco(_leggi(self.memoria, "coppia_fatti"))
        messaggi = sorted((f for f in files if f["name"].startswith(prefisso) and f["name"].endswith(".json")), key=t)
        eseguiti = 0
        for f in messaggi:
            mid = f["name"][len(prefisso):-5]
            allegato = pdf.pop(f"{prefisso}{mid}.pdf", None)
            if ora - t(f) > GIORNI_MESSAGGI * _GIORNO or mid in fatti:
                self.casella.elimina_coppia(f)
                if allegato:
                    self.casella.elimina_coppia(allegato)
                continue
            try:
                j = json.loads(self.casella.leggi_coppia(f).decode("utf-8"))
                m = {str(k): "" if v is None else str(v) for k, v in j.items()}
            except Exception:  # noqa: BLE001
                self.casella.elimina_coppia(f)  # illeggibile: non si potrà mai eseguire
                if allegato:
                    self.casella.elimina_coppia(allegato)
                continue
            if m.get("formato") != "1":
                continue  # di una versione più nuova: lo prenderà un dispositivo aggiornato
            scaricato = None
            if allegato:
                os.makedirs(self.temp, exist_ok=True)
                scaricato = os.path.join(self.temp, f"coppia-{mid}.pdf")
                with open(scaricato, "wb") as fh:
                    fh.write(self.casella.leggi_coppia(allegato))
            # lo prende chi riesce a cancellarlo
            if not self.casella.elimina_coppia(f):
                if scaricato and os.path.exists(scaricato):
                    os.remove(scaricato)
                continue
            fatti.append(mid)
            self.memoria.setValue("coppia_fatti", json.dumps(fatti[-300:]))
            try:
                if scaricato:
                    m["percorso"] = scaricato
                esegui(m)
                eseguiti += 1
            except Exception:  # noqa: BLE001 - chi esegue avvisa da sé
                pass
            finally:
                if allegato:
                    self.casella.elimina_coppia(allegato)
                if scaricato and os.path.exists(scaricato):
                    try:
                        os.remove(scaricato)
                    except OSError:
                        pass
        # PDF rimasti senza messaggio da più di un giorno
        for f in pdf.values():
            if ora - t(f) > _GIORNO:
                self.casella.elimina_coppia(f)

        # 4. la rubrica: i clienti dell'altro programma compaiono qui, i miei là
        if rubrica is not None:
            self._rubrica(files, *rubrica)
        return eseguiti

    def _rubrica(self, files, mia, arriva, intestazione=None, nuova_intestazione=None):
        """mia() → i miei clienti (CAMPI_RUBRICA); arriva(cliente, nuovo): nuovo = mai visto qui, si crea se manca;
        già visto: si collega e si completa solo se c'è ancora (se l'utente l'ha cancellato qui non torna).
        intestazione() → la mia intestazione (CAMPI_INTESTAZIONE + "agg"); nuova_intestazione(i): ne è arrivata
        una più recente, si salva così com'è."""
        def t(f):
            return ms(f["modifiedTime"])
        visti = set(_elenco(_leggi(self.memoria, "coppia_rubrica_visti")))
        arrivate = []

        def prendi_intestazione(j):
            x = j.get("intestazione") if isinstance(j, dict) else None
            if isinstance(x, dict):
                arrivate.append({k: str(x.get(k) or "").strip() for k in (*CAMPI_INTESTAZIONE, "agg")})
        # i «visti» degli altri miei dispositivi
        mio = next((f for f in files if f["name"] == self._mia_rubrica), None)
        if mio and str(t(mio)) != _leggi(self.memoria, "coppia_rubrica_mia_t"):
            try:
                j = json.loads(self.casella.leggi_coppia(mio).decode("utf-8"))
                prendi_intestazione(j)
                if isinstance(j, dict) and isinstance(j.get("visti"), list):
                    visti.update(str(x) for x in j["visti"])
                self.memoria.setValue("coppia_rubrica_mia_t", str(t(mio)))
            except Exception:  # noqa: BLE001
                pass
        # i clienti dell'altro programma (solo se il file è cambiato)
        sua = next((f for f in files if f["name"] == f"coppia-rubrica-{self.altra}.json"), None)
        if sua and str(t(sua)) != _leggi(self.memoria, "coppia_rubrica_sua_t"):
            tutto = True
            try:
                j = json.loads(self.casella.leggi_coppia(sua).decode("utf-8"))
                prendi_intestazione(j)
                clienti = j["clienti"] if isinstance(j, dict) and str(j.get("formato")) == "1"                     and isinstance(j.get("clienti"), list) else []
                for c in clienti:
                    if not isinstance(c, dict):
                        continue
                    m = {k: str(c.get(k) or "").strip() for k in CAMPI_RUBRICA}
                    if not m["uid"]:
                        continue
                    try:
                        arriva(m, m["uid"] not in visti)
                        visti.add(m["uid"])
                    except Exception:  # noqa: BLE001
                        tutto = False
            except Exception:  # noqa: BLE001
                tutto = False
            if tutto:
                self.memoria.setValue("coppia_rubrica_sua_t", str(t(sua)))
        elenco = sorted(visti)
        self.memoria.setValue("coppia_rubrica_visti", json.dumps(elenco))
        if intestazione is not None and nuova_intestazione is not None:
            def agg(x):
                try:
                    return int(str((x or {}).get("agg") or "0"))
                except ValueError:
                    return 0
            migliore, valore = None, agg(intestazione())
            for x in arrivate:
                if agg(x) > valore:
                    migliore, valore = x, agg(x)
            if migliore is not None:
                try:
                    nuova_intestazione(migliore)
                except Exception:  # noqa: BLE001
                    pass
        # la mia rubrica: si riscrive solo se è cambiata
        dati = {"formato": 1, "app": self.app,
                "clienti": [{k: str(c.get(k) or "") for k in CAMPI_RUBRICA} for c in mia()],
                "visti": elenco}
        mia_int = intestazione() if intestazione is not None else None
        if mia_int and str(mia_int.get("agg") or "0") not in ("", "0"):
            dati["intestazione"] = {k: str(mia_int.get(k) or "") for k in (*CAMPI_INTESTAZIONE, "agg")}
        contenuto = json.dumps(dati, ensure_ascii=False)
        firma = impronta_coppia(contenuto)
        if mio is None or _leggi(self.memoria, "coppia_rubrica_firma") != firma:
            self.casella.carica_coppia(self._mia_rubrica, contenuto.encode("utf-8"), mio)
            self.memoria.setValue("coppia_rubrica_firma", firma)

    def manda(self, dati, pdf=None):
        """Manda un messaggio all'altro programma su un altro dispositivo; pdf (percorso) viaggia accanto. L'id."""
        mid = nuovo_id()
        m = {str(k): str(v) for k, v in dati.items() if k != "percorso"}
        m.update({"formato": "1", "id": mid, "da": self.app, "a": self.altra, "creato": str(self.ora()),
                  "dispositivo": self.nome})
        if pdf:
            m["pdf"] = "1"
            with open(pdf, "rb") as fh:
                # prima il PDF, poi il messaggio che ne parla
                self.casella.carica_coppia(f"coppia-{self.altra}-{mid}.pdf", fh.read())
        self.casella.carica_coppia(f"coppia-{self.altra}-{mid}.json", json.dumps(m, ensure_ascii=False).encode("utf-8"))
        return mid

    def togli_presenza(self):
        """Scollegando Google: la mia presenza sparisce, così l'altro programma non mi manda più niente qui."""
        for f in self.casella.elenco_coppia():
            if f["name"] == self._mia_presenza:
                self.casella.elimina_coppia(f)
        self.memoria.setValue("coppia_presenza", "")

    def svuota(self):
        """«Scollega e cancella»: tutti i file della coppia che sono di questo programma."""
        for f in self.casella.elenco_coppia():
            if f["name"].startswith(f"presenza-{self.app}-") or f["name"].startswith(f"coppia-{self.app}-")                     or f["name"] == self._mia_rubrica:
                self.casella.elimina_coppia(f)
        self.memoria.setValue("coppia_presenza", "")
        self.memoria.setValue("coppia_rubrica_firma", "")
