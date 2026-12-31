"""Sincronizzazione con Google Drive, uguale all'app per telefono (lib/dati/sincronizzazione.dart e drive.dart).

Ogni dispositivo scrive il SUO file («dati-<dispositivo>.json») con tutti i dati e legge quelli degli altri, così due
dispositivi non si cancellano a vicenda. Di ogni cosa vale l'ultimo cambiamento. I documenti stanno in file a parte,
uno per contenuto («doc-<impronta>»). Tutto nello spazio riservato all'app (appDataFolder) dello stesso progetto
Google dei telefoni: tk-note non vede gli altri file dell'utente.

Accesso: client OAuth «Applicazione desktop» con PKCE e indirizzo di ritorno su 127.0.0.1 (il browser dell'utente),
il codice di aggiornamento (refresh token) nel portachiavi del sistema.
"""
import base64
import hashlib
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone

from tknote import VERSION
from tknote.dati import (Cartella, Documento, Nota, UID_RECUPERATI, adesso, impronta)

PERMESSO = "https://www.googleapis.com/auth/drive.appdata"
# in più, per la cartella scelta nel Drive: il permesso leggero vede solo i file e le cartelle create da tk-note e
# tk-clienti (stesso progetto Google), mai gli altri file dell'utente
PERMESSO_CARTELLA = "https://www.googleapis.com/auth/drive.file"
TIPO_CARTELLA = "application/vnd.google-apps.folder"
_API = "https://www.googleapis.com/drive/v3/files"
_INVIO = "https://www.googleapis.com/upload/drive/v3/files"
_AGENTE = f"tk-note/{VERSION} (computer)"


def _credenziali_client():
    """ID e segreto del client desktop: entrano nel programma solo alla compilazione (tknote/_oauth.py, fuori dal
    repository) o dalla variabile TKNOTE_OAUTH nelle prove. Il segreto di un'app desktop non protegge niente da solo
    (Google lo sa): l'accesso lo dà l'utente nel suo browser."""
    try:
        from tknote import _oauth
        return _oauth.CLIENT_ID, _oauth.CLIENT_SECRET
    except ImportError:
        pass
    v = os.environ.get("TKNOTE_OAUTH", "")
    if v:
        try:
            j = json.load(open(v, encoding="utf-8")) if os.path.isfile(v) else json.loads(v)
            return j["client_id"], j["client_secret"]
        except Exception:
            pass
    return "", ""


def _contesto_ssl():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


_SSL = _contesto_ssl()


class Frase(Exception):
    """Errore da mostrare così com'è all'utente (già scritto in italiano semplice)."""


class ErroreRete(Exception):
    """Internet assente o lento: si riprova più tardi."""


def _http(metodo, url, dati=None, intestazioni=None, tempo=60):
    req = urllib.request.Request(url, data=dati, method=metodo, headers={"User-Agent": _AGENTE, **(intestazioni or {})})
    try:
        with urllib.request.urlopen(req, timeout=tempo, context=_SSL) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, ssl.SSLError) as e:
        raise ErroreRete(str(e))


# ───────────────────────── accesso a Google ─────────────────────────

class AccessoGoogle:
    """Collegamento all'account Google: il refresh token sta nel portachiavi, la chiave del momento in memoria."""

    VOCE = "google-drive"

    def __init__(self, vault):
        self.vault = vault
        self._chiave = None
        self._scade = 0
        self._lock = threading.Lock()
        self.permessi = ""

    def collegato(self):
        try:
            return bool(self.vault.get_secret(self.VOCE))
        except Exception:
            return False

    def collega(self, apri_browser=webbrowser.open, annullato=lambda: False, attesa=300):
        """Apre il browser sulla pagina di Google e aspetta la risposta su 127.0.0.1. Ritorna l'email collegata.
        Lancia Frase se l'utente rifiuta o il tempo scade."""
        cid, segreto = _credenziali_client()
        if not cid:
            raise Frase("Questa versione di tk-note non può collegarsi a Google Drive.")
        verificatore = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
        sfida = base64.urlsafe_b64encode(hashlib.sha256(verificatore.encode()).digest()).rstrip(b"=").decode()
        stato = secrets.token_urlsafe(24)
        risposta = {}

        class Gestore(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                if "code" not in q and "error" not in q:
                    self.send_response(404)
                    self.end_headers()
                    return
                risposta.update({k: v[0] for k, v in q.items()})
                ok = "code" in q and q.get("state", [""])[0] == stato
                testo = ("Google Drive collegato a tk-note. Puoi chiudere questa scheda e tornare al programma."
                         if ok else "Collegamento annullato. Puoi chiudere questa scheda e tornare a tk-note.")
                pagina = (f"<!doctype html><meta charset='utf-8'><title>tk-note</title>"
                          f"<body style='font-family:Segoe UI,Arial,sans-serif;background:#0f172a;color:#fff;"
                          f"display:flex;align-items:center;justify-content:center;height:100vh;margin:0'>"
                          f"<div style='background:#1e293b;padding:32px 40px;border-radius:20px;max-width:440px;"
                          f"text-align:center'><div style='color:#ea580c;font-weight:800;letter-spacing:2px;"
                          f"font-size:12px'>TK-NOTE</div><p style='font-size:17px;line-height:1.5'>{testo}</p>"
                          f"</div></body>").encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(pagina)))
                self.end_headers()
                self.wfile.write(pagina)

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Gestore)
        server.timeout = 0.5
        ritorno = f"http://127.0.0.1:{server.server_address[1]}"
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": cid, "redirect_uri": ritorno, "response_type": "code",
            "scope": f"{PERMESSO} {PERMESSO_CARTELLA} openid email", "code_challenge": sfida, "code_challenge_method": "S256",
            "state": stato, "access_type": "offline", "prompt": "consent select_account"})
        try:
            if not apri_browser(url):
                raise Frase("Non riesco ad aprire il browser per collegare Google Drive.")
            fine = time.time() + attesa
            while not risposta and time.time() < fine and not annullato():
                server.handle_request()
        finally:
            server.server_close()
        if not risposta:
            raise Frase("Collegamento non completato: riprova.")
        if risposta.get("state") != stato or "code" not in risposta:
            raise Frase("Collegamento annullato.")
        stato_http, _, corpo = _http("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode({
            "code": risposta["code"], "client_id": cid, "client_secret": segreto, "redirect_uri": ritorno,
            "grant_type": "authorization_code", "code_verifier": verificatore}).encode(),
            {"Content-Type": "application/x-www-form-urlencoded"})
        j = json.loads(corpo or b"{}")
        if stato_http != 200 or not j.get("refresh_token"):
            raise Frase("Google non ha dato l'accesso: riprova.")
        if PERMESSO not in j.get("scope", ""):
            raise Frase("Per sincronizzare serve il permesso su Google Drive: riprova e lascia la casella spuntata.")
        self.vault.set_secret(self.VOCE, j["refresh_token"])
        with self._lock:
            self._chiave, self._scade = j["access_token"], time.time() + int(j.get("expires_in", 3600)) - 60
            self.permessi = j.get("scope", "")
        return _email_da_id_token(j.get("id_token", ""))

    def scollega(self):
        tok = None
        try:
            tok = self.vault.get_secret(self.VOCE)
        except Exception:
            pass
        if tok:
            try:
                _http("POST", "https://oauth2.googleapis.com/revoke", urllib.parse.urlencode({"token": tok}).encode(),
                      {"Content-Type": "application/x-www-form-urlencoded"}, tempo=15)
            except Exception:
                pass
        try:
            self.vault.delete_secret(self.VOCE)
        except Exception:
            pass
        with self._lock:
            self._chiave, self._scade = None, 0

    def chiave(self, scaduta=None):
        """Chiave del momento, senza finestre. Lancia Frase se bisogna ricollegarsi."""
        with self._lock:
            if scaduta is not None and scaduta == self._chiave:
                self._chiave = None
            if self._chiave and time.time() < self._scade:
                return self._chiave
            try:
                tok = self.vault.get_secret(self.VOCE)
            except Exception:
                tok = None
            if not tok:
                raise Frase("Ricollega Google Drive dalle Impostazioni.")
            cid, segreto = _credenziali_client()
            stato, _, corpo = _http("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode({
                "refresh_token": tok, "client_id": cid, "client_secret": segreto,
                "grant_type": "refresh_token"}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})
            j = json.loads(corpo or b"{}")
            if stato in (400, 401) and j.get("error") in ("invalid_grant", "unauthorized_client", "invalid_client"):
                raise Frase("Ricollega Google Drive dalle Impostazioni.")
            if stato != 200:
                raise ErroreRete(f"token {stato}")
            self._chiave, self._scade = j["access_token"], time.time() + int(j.get("expires_in", 3600)) - 60
            self.permessi = j.get("scope", "")
            return self._chiave


def ha_permesso_cartella(accesso):
    """Se il collegamento ha già il permesso per le cartelle (i collegamenti fatti prima della 1.6.2/1.4.2 no)."""
    accesso.chiave()
    if not accesso.permessi:  # chiave presa prima di sapere i permessi: se ne prende una nuova
        accesso.chiave(scaduta=accesso._chiave)
    return PERMESSO_CARTELLA in accesso.permessi


def _email_da_id_token(t):
    try:
        corpo = t.split(".")[1]
        corpo += "=" * (-len(corpo) % 4)
        return json.loads(base64.urlsafe_b64decode(corpo)).get("email", "")
    except Exception:
        return ""


# ───────────────────────── Google Drive ─────────────────────────

class FileNuvola:
    def __init__(self, id, nome, cambiato):
        self.id, self.nome, self.cambiato = id, nome, cambiato


class Drive:
    """Lo spazio di tk-note su Google Drive (appDataFolder)."""

    def __init__(self, accesso, cartella=None, per_cartelle=False):
        """cartella = id della cartella scelta per i dati (None = lo spazio nascosto delle app); per_cartelle =
        serve il permesso delle cartelle anche senza una cartella scelta (per sceglierla)."""
        self.accesso = accesso
        self.cartella = cartella or None
        self.per_cartelle = per_cartelle
        self._chiave = None

    def _manda(self, metodo, url, dati=None, intestazioni=None, tempo=300):
        """Una richiesta; se la chiave è scaduta ne prende un'altra e riprova una volta."""
        for volta in range(2):
            if self._chiave is None:
                self._chiave = self.accesso.chiave()
                if (self.cartella or self.per_cartelle) and not ha_permesso_cartella(self.accesso):
                    raise Frase("Ricollega Google Drive dalle Impostazioni: serve il permesso per la cartella scelta.")
                self._chiave = self.accesso.chiave()
            stato, testa, corpo = _http(metodo, url, dati, {"Authorization": f"Bearer {self._chiave}",
                                                             **(intestazioni or {})}, tempo)
            if stato < 300:
                return testa, corpo
            if stato == 401 and volta == 0:
                self._chiave = self.accesso.chiave(scaduta=self._chiave)
                continue
            if b"storageQuotaExceeded" in (corpo or b""):
                raise Frase("Lo spazio su Google Drive è finito.")
            raise ErroreRete(f"Drive {stato}")

    def account(self):
        _, corpo = self._manda("GET", "https://www.googleapis.com/drive/v3/about?fields=user(emailAddress)")
        return (json.loads(corpo).get("user") or {}).get("emailAddress", "")

    def elenco(self):
        out, pagina = [], None
        while True:
            q = {"spaces": "drive" if self.cartella else "appDataFolder", "pageSize": "1000",
                 "orderBy": "modifiedTime desc", "fields": "nextPageToken,files(id,name,modifiedTime)"}
            if self.cartella:
                q["q"] = f"'{self.cartella}' in parents and trashed = false"
            if pagina:
                q["pageToken"] = pagina
            _, corpo = self._manda("GET", _API + "?" + urllib.parse.urlencode(q))
            j = json.loads(corpo)
            for f in j.get("files", []):
                out.append(FileNuvola(f["id"], f["name"], _data_drive(f["modifiedTime"])))
            pagina = j.get("nextPageToken")
            if not pagina:
                return out

    def leggi_testo(self, f):
        _, corpo = self._manda("GET", f"{_API}/{f.id}?alt=media")
        return corpo.decode("utf-8")

    def scarica(self, f, dest):
        _, corpo = self._manda("GET", f"{_API}/{f.id}?alt=media")
        with open(dest, "wb") as fh:
            fh.write(corpo)

    def carica(self, nome, percorso, esistente=None, genitore=None):
        """I dati nella cartella scelta (o nello spazio delle app); la coppia passa genitore="appDataFolder"."""
        peso = os.path.getsize(percorso)
        url = f"{_INVIO}/{esistente.id}?uploadType=resumable" if esistente else f"{_INVIO}?uploadType=resumable"
        meta = {"name": nome}
        if esistente is None:
            meta["parents"] = [genitore or self.cartella or "appDataFolder"]
        testa, _ = self._manda("PATCH" if esistente else "POST", url, json.dumps(meta).encode(),
                               {"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Length": str(peso)})
        dove = testa.get("Location") or testa.get("location")
        if not dove:
            raise ErroreRete("Drive: invio non iniziato")
        with open(percorso, "rb") as fh:
            self._manda("PUT", dove, fh.read(), {"Content-Length": str(peso)})

    def elimina(self, f):
        self._manda("DELETE", f"{_API}/{f.id}")

    # ── coppia con tk-clienti: presenze e messaggi (tk_coppia_nuvola.py) ──
    def elenco_coppia(self):
        out, pagina = [], None
        while True:
            q = {"spaces": "appDataFolder", "pageSize": "1000",
                 "q": "name contains 'presenza-' or name contains 'coppia-'",
                 "fields": "nextPageToken,files(id,name,modifiedTime)"}
            if pagina:
                q["pageToken"] = pagina
            _, corpo = self._manda("GET", _API + "?" + urllib.parse.urlencode(q))
            j = json.loads(corpo)
            out += [f for f in j.get("files", []) if f["name"].startswith(("presenza-", "coppia-"))]
            pagina = j.get("nextPageToken")
            if not pagina:
                return out

    def leggi_coppia(self, f):
        return self._manda("GET", f"{_API}/{f['id']}?alt=media")[1]

    def carica_coppia(self, nome, dati, esistente=None):
        import tempfile
        fd, t = tempfile.mkstemp(prefix="tkn-invio-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(dati)
            self.carica(nome, t, FileNuvola(esistente["id"], nome, None) if esistente else None, "appDataFolder")
        finally:
            try:
                os.remove(t)
            except OSError:
                pass

    def elimina_coppia(self, f):
        try:
            self._manda("DELETE", f"{_API}/{f['id']}")
            return True
        except ErroreRete as e:
            if str(e).endswith("404"):
                return False
            raise

    # ── la cartella dei dati nel Drive dell'utente (come drive.dart delle app) ──
    def cartelle(self):
        """Le cartelle create da tk-note e tk-clienti (col permesso leggero si vedono solo quelle): [(id, nome)]."""
        out, pagina = [], None
        while True:
            q = {"spaces": "drive", "pageSize": "1000", "orderBy": "name",
                 "q": f"mimeType = '{TIPO_CARTELLA}' and trashed = false", "fields": "nextPageToken,files(id,name)"}
            if pagina:
                q["pageToken"] = pagina
            _, corpo = self._manda("GET", _API + "?" + urllib.parse.urlencode(q))
            j = json.loads(corpo)
            out += [(f["id"], f["name"]) for f in j.get("files", [])]
            pagina = j.get("nextPageToken")
            if not pagina:
                return out

    def crea_cartella(self, nome):
        """Una cartella nuova in «Il mio Drive»: (id, nome)."""
        _, corpo = self._manda("POST", _API + "?fields=id,name",
                               json.dumps({"name": nome, "mimeType": TIPO_CARTELLA}).encode(),
                               {"Content-Type": "application/json; charset=UTF-8"})
        j = json.loads(corpo)
        return j["id"], j["name"]

    def leggi_scelta(self, app):
        """La cartella scelta per app (coppia-cartella-<app>.json nello spazio delle app, la leggono tutti i suoi
        dispositivi, telefoni e computer): (id, nome) oppure None."""
        f = next((f for f in self.elenco_coppia() if f["name"] == f"coppia-cartella-{app}.json"), None)
        if f is None:
            return None
        try:
            j = json.loads(self.leggi_coppia(f).decode("utf-8"))
            return str(j.get("id") or ""), str(j.get("nome") or "")
        except (ValueError, AttributeError):
            return None

    def scrivi_scelta(self, app, cid, nome):
        f = next((f for f in self.elenco_coppia() if f["name"] == f"coppia-cartella-{app}.json"), None)
        self.carica_coppia(f"coppia-cartella-{app}.json", json.dumps(
            {"formato": 1, "id": cid, "nome": nome, "quando": int(time.time() * 1000)}, ensure_ascii=False).encode("utf-8"), f)


def _data_drive(t):
    t = t.replace("Z", "+00:00")
    t = re.sub(r"\.(\d{1,6})\d*", lambda m: "." + m.group(1).ljust(6, "0"), t)
    return datetime.fromisoformat(t)


# ───────────────────────── sincronizzatore ─────────────────────────

class Sincronizzatore:
    """Port fedele di Sincronizzatore (Dart): stesse regole, stesso risultato su telefono e computer."""

    def __init__(self, archivio, nuvola, dispositivo, temp):
        self.a = archivio
        self.nuvola = nuvola
        self.dispositivo = dispositivo
        self.temp = temp
        self.altri = 0
        self.ultimo_altri = None

    @property
    def _mio_file(self):
        return f"dati-{self.dispositivo}.json"

    def stato(self):
        cart = lambda id: (self.a.cartella(id).uid if self.a.cartella(id) else None)

        def pulita(m):
            for k in ("id", "file", "hash_sync"):
                m.pop(k, None)
            return m

        return {
            "app": "tk-note",
            "formato": 1,
            "cartelle": [{**pulita(c.mappa), "padre": cart(c.padre)} for c in self.a.tutte_cartelle],
            "note": [{**pulita(n.mappa), "cartella": cart(n.cartella)} for n in self.a.tutte_note],
            "documenti": [{**pulita(d.mappa), "cartella": cart(d.cartella)} for d in self.a.tutti_documenti],
            "preferite": self.a.righe_preferite,
            "eliminati": self.a.eliminati,
        }

    def esegui(self):
        a = self.a
        a.controlla_documenti()
        files = self.nuvola.elenco()
        doc = {f.nome: f for f in files if f.nome.startswith("doc-")}
        stati = []
        degli_altri = [f for f in files if f.nome.startswith("dati-") and f.nome != self._mio_file]
        self.altri = len(degli_altri)
        self.ultimo_altri = max((f.cambiato for f in degli_altri), default=None)
        for f in degli_altri:
            m = json.loads(self.nuvola.leggi_testo(f))
            # una versione futura dell'app: non la capisco, quindi non tocco niente
            if m.get("app") != "tk-note" or m.get("formato") != 1:
                raise Frase("Aggiorna tk-note: un altro dispositivo ha una versione più nuova.")
            stati.append(m)
        for m in stati:
            self._unisci(m, doc)
        self._sistema()

        # prima i documenti, poi i dati che ne parlano
        for d in a.tutti_documenti:
            nome = f"doc-{d.hash}"
            f = a.file_di(d)
            if not d.hash or not os.path.isfile(f):
                continue
            if nome not in doc:
                # copia ferma: se intanto un altro programma lo cambia, non carico un contenuto a metà
                copia = os.path.join(self.temp, "carica")
                shutil.copyfile(f, copia)
                if impronta(copia) != d.hash:
                    continue
                self.nuvola.carica(nome, copia)
                doc[nome] = FileNuvola("", nome, datetime.now(timezone.utc))
            if (_versioni(d) or [None])[0] != d.hash:
                d.hash_sync = _con_versione(d.hash, d)
                a.scrivi_riga(d)
        mio = os.path.join(self.temp, self._mio_file)
        with open(mio, "w", encoding="utf-8") as fh:
            json.dump(self.stato(), fh, ensure_ascii=False, separators=(",", ":"))
        esistente = next((f for f in files if f.nome == self._mio_file), None)
        self.nuvola.carica(self._mio_file, mio, esistente=esistente)
        os.remove(mio)

        # documenti che nessuno usa più, fermi da una settimana (prima potrebbero essere di un telefono a metà invio)
        usati = {f"doc-{d.hash}" for d in a.tutti_documenti}
        for m in stati:
            usati |= {f"doc-{d['hash']}" for d in m["documenti"]}
        limite = datetime.now(timezone.utc) - timedelta(days=7)
        for f in doc.values():
            if f.id and f.nome not in usati and f.cambiato < limite:
                self.nuvola.elimina(f)

    def svuota(self):
        """Elimina tutto quello che tk-note tiene online: solo i suoi file. Lo spazio è comune con tk-clienti
        (stesso progetto Google), quindi i file degli altri non si toccano."""
        for f in self.nuvola.elenco():
            if f.nome.startswith(("dati-", "doc-")):
                self.nuvola.elimina(f)

    def _unisci(self, m, online):
        a = self.a
        tolti = {k: int(v) for k, v in (m.get("eliminati") or {}).items()}

        def mia(uid):
            for x in a.tutte_cartelle + a.tutte_note + a.tutti_documenti:
                if x.uid == uid:
                    return x
            return None

        for uid, quando in tolti.items():
            o = mia(uid)
            if o is None:
                a.segna_eliminato(uid, quando)
                a.db.commit()
            elif o.agg <= quando and uid != a.nota_aperta:
                # solo lei: quello che contiene ha la sua riga fra gli eliminati, il resto si salva
                a.elimina_righe(o, quando, con_contenuto=False)

        # dopo gli eliminati: una scheda tolta di là non torna
        a.unisci_preferite(m.get("preferite"), tolti)

        def morto(r):
            return a.eliminati.get(r["uid"], -1) >= r["agg"]

        def righe(k):
            return [r for r in m[k] if not morto(r)]

        # cartelle in due giri: prima esistono tutte, poi si mettono una dentro l'altra
        cart = {c.uid: c for c in a.tutte_cartelle}
        nuove = []
        for r in righe("cartelle"):
            c = cart.get(r["uid"])
            if c is not None and c.agg >= r["agg"]:
                continue
            x = Cartella.da_mappa({**r, "id": 0, "padre": None})
            if c is not None:
                for campo in ("nome", "colore", "cliente", "telefono", "email", "indirizzo", "creata", "cestinata",
                              "rif_clienti", "campi", "agg"):
                    setattr(c, campo, getattr(x, campo))
            else:
                a.scrivi_riga(x)
                cart[x.uid] = x
            nuove.append((c or x, r.get("padre")))
        for c, padre in nuove:
            c.padre = cart[padre].id if padre in cart else None
            a.scrivi_riga(c)

        note = {n.uid: n for n in a.tutte_note}
        for r in righe("note"):
            n = note.get(r["uid"])
            if (n is not None and n.agg >= r["agg"]) or r["uid"] == a.nota_aperta:
                continue
            c = cart.get(r.get("cartella"))
            a.scrivi_riga(Nota.da_mappa({**r, "id": n.id if n else 0, "cartella": c.id if c else None}))
            if n is not None:
                a.rileggi(n)

        doc = {d.uid: d for d in a.tutti_documenti}
        for r in righe("documenti"):
            d = doc.get(r["uid"])
            remoto = r["hash"]
            diverso = d is not None and remoto != d.hash
            # cambiato qui E di là dopo l'ultima volta: si tengono tutti e due. Una versione già vista non è una
            # modifica di là: è un dispositivo rimasto indietro (prima ogni salvataggio faceva un'«altra versione»)
            visti = _versioni(d) if d is not None else []
            conflitto = diverso and bool(visti) and d.hash != visti[0] and remoto not in visti
            vince_di_la = d is None or r["agg"] > d.agg
            if not vince_di_la and not conflitto:
                continue
            nuovo = None
            if d is None or diverso:
                f = online.get(f"doc-{remoto}")
                if f is None:
                    continue  # non ancora arrivato: alla prossima
                nuovo = os.path.join(self.temp, "scarica")
                self.nuvola.scarica(f, nuovo)
                if impronta(nuovo) != remoto:
                    raise Frase("Un documento è arrivato incompleto: riprova.")
            nome_remoto = r["nome"]
            if conflitto:
                perdente = a.file_di(d) if vince_di_la else nuovo
                a.aggiungi_documento(d.cartella, _nome_copia(d.nome if vince_di_la else nome_remoto), perdente)
            if not vince_di_la:
                d.hash_sync = _con_versione(remoto, d)  # l'altra versione è al sicuro nella copia
                a.scrivi_riga(d)
                continue
            c = cart.get(r.get("cartella"))
            cartella = c.id if c else None
            if cartella is None:
                rec = cart.get(UID_RECUPERATI)
                if rec is None:
                    rec = Cartella(nome="Documenti recuperati", uid=UID_RECUPERATI, creata=adesso(), agg=adesso())
                    a.scrivi_riga(rec)
                cart[UID_RECUPERATI] = rec
                cartella = rec.id
            est = os.path.splitext(nome_remoto)[1].lower()
            if not re.fullmatch(r"\.[a-z0-9]{1,8}", est):
                est = ""
            x = Documento.da_mappa({**r, "id": d.id if d else 0, "cartella": cartella,
                                    "file": d.file if d else f"{time.time_ns() // 1000}{est}",
                                    "hash_sync": _con_versione(remoto, d) if d else remoto})
            if nuovo is not None:
                os.makedirs(a.cartella_documenti, exist_ok=True)
                shutil.copyfile(nuovo, a.file_di(x))
            a.scrivi_riga(x)
            if d is not None:
                a.rileggi(d)
            doc[x.uid] = x

    def _sistema(self):
        """Dopo l'unione: niente cartelle che si contengono a vicenda, niente cose rimaste senza cartella."""
        a = self.a
        esiste = {c.id: c for c in a.tutte_cartelle}
        for c in sorted(a.tutte_cartelle, key=lambda c: c.uid):
            if c.padre is not None and c.padre not in esiste:
                c.padre = None
                a.scrivi_riga(c)
            visti = {c.id}
            q = c.padre
            while q is not None:
                if q == c.id:
                    c.padre = None
                    a.scrivi_riga(c)
                    break
                if q in visti:
                    break
                visti.add(q)
                q = esiste[q].padre if q in esiste else None
        for n in [n for n in a.tutte_note if n.cartella is not None and n.cartella not in esiste]:
            n.cartella = None
            a.scrivi_riga(n)
        for d in [d for d in a.tutti_documenti if d.cartella not in esiste]:
            c = next((c for c in a.tutte_cartelle if c.uid == UID_RECUPERATI), None)
            if c is None:
                c = Cartella(nome="Documenti recuperati", uid=UID_RECUPERATI, creata=adesso(), agg=adesso())
                a.scrivi_riga(c)
                esiste[c.id] = c
            c.cestinata = 0
            a.scrivi_riga(c)
            d.cartella = c.id
            a.scrivi_riga(d)


def _versioni(d):
    """Le versioni di un documento già passate dalla nuvola, la più recente prima (in hash_sync, separate da virgole:
    resta un dato di questo computer, non si manda agli altri)."""
    return [x for x in (d.hash_sync or "").split(",") if x]


def _con_versione(h, d):
    return ",".join(([h] + [x for x in _versioni(d) if x != h])[:30])


def _nome_copia(nome):
    base, est = os.path.splitext(nome)
    return f"{base} (altra versione){est}"
