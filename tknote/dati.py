"""Dati di tk-note: cartelle (clienti o normali, una dentro l'altra), note, liste e documenti.

Stesso database e stesse regole dell'app per telefono (lib/dati/*.dart): i campi, gli uid, «agg» (momento
dell'ultimo cambiamento) e gli eliminati servono alla sincronizzazione, che deve dare lo stesso risultato su
telefono e computer. Tutto in memoria, salvato nel database a ogni modifica; i documenti sono copie nella
cartella «documenti» dei dati.
"""
import calendar
import hashlib
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import zipfile
from datetime import datetime, timedelta

NOME_DATABASE = "tk_note.db"


def adesso():
    return int(time.time() * 1000)


def nuovo_uid():
    """Nome unico, uguale su tutti i dispositivi."""
    return secrets.token_hex(16)


def impronta(percorso):
    """Impronta MD5 del contenuto (la stessa che calcola il telefono)."""
    h = hashlib.md5()
    with open(percorso, "rb") as fh:
        for pezzo in iter(lambda: fh.read(1 << 20), b""):
            h.update(pezzo)
    return h.hexdigest()


# ───────────────────────── modelli ─────────────────────────

class Cartella:
    TABELLA = "cartelle"

    def __init__(self, nome="", id=0, uid="", agg=0, padre=None, colore=1, cliente=False, telefono="", email="",
                 indirizzo="", creata=0, cestinata=0, rif_clienti="", campi=""):
        self.id, self.uid, self.agg, self.padre = id, uid, agg, padre
        self.rif_clienti = rif_clienti  # uid del cliente legato in tk-clienti (coppia); vuoto = non ancora legata
        self.nome, self.colore, self.cliente = nome, colore, cliente
        self.telefono, self.email, self.indirizzo = telefono, email, indirizzo
        self.creata, self.cestinata = creata, cestinata
        self.campi = campi  # gli altri dati del cliente (Vettura, Targa, Km…), righe «Nome: valore»

    @classmethod
    def da_mappa(cls, m):
        return cls(id=m["id"], uid=m.get("uid") or "", agg=m.get("agg") or 0, padre=m.get("padre"),
                   nome=m["nome"], colore=m["colore"], cliente=m["cliente"] == 1, telefono=m["telefono"],
                   email=m["email"], indirizzo=m["indirizzo"], creata=m["creata"], cestinata=m["cestinata"],
                   rif_clienti=m.get("rif_clienti") or "", campi=m.get("campi") or "")

    @property
    def mappa(self):
        m = {"id": self.id} if self.id > 0 else {}
        m.update(uid=self.uid, agg=self.agg, padre=self.padre, nome=self.nome, colore=self.colore,
                 cliente=1 if self.cliente else 0, telefono=self.telefono, email=self.email,
                 indirizzo=self.indirizzo, creata=self.creata, cestinata=self.cestinata, rif_clienti=self.rif_clienti,
                 campi=self.campi)
        return m


class RigaLista:
    def __init__(self, testo, fatta=False):
        self.testo, self.fatta = testo, fatta


# «ogni 2 anni» in fondo: le versioni vecchie leggono un numero che non conoscono come «ogni anno»
RIPETI = ["Una volta sola", "Ogni giorno", "Ogni settimana", "Ogni mese", "Ogni anno", "Ogni 2 anni"]
MAI, GIORNO, SETTIMANA, MESE, ANNO, DUE_ANNI = range(6)


class Nota:
    TABELLA = "note"

    def __init__(self, id=0, uid="", agg=0, cartella=None, lista=False, titolo="", testo="", righe=None, colore=2,
                 fatta=False, protetta=False, archiviata=False, promemoria=0, ripeti=MAI, creata=0, modificata=0,
                 cestinata=0, conto=False, scheda=False):
        self.id, self.uid, self.agg, self.cartella = id, uid, agg, cartella
        self.lista, self.titolo, self.testo = lista, titolo, testo
        # conto da incassare (lista = 2 nel database): fattura e pagamenti stanno nel testo, vedi conto.py
        self.conto = conto
        # scheda lavori (lista = 3): testata del settore, righe e totale stanno nel testo, vedi scheda.py
        self.scheda = scheda
        self.righe = righe if righe is not None else []
        self.colore, self.fatta, self.protetta, self.archiviata = colore, fatta, protetta, archiviata
        self.promemoria, self.ripeti = promemoria, ripeti
        self.creata, self.modificata, self.cestinata = creata, modificata, cestinata

    @property
    def vuota(self):
        return not self.titolo.strip() and not self.testo.strip() and all(not r.testo.strip() for r in self.righe)

    @property
    def come_testo(self):
        """Testo semplice, per copiare e per la ricerca."""
        if self.lista:
            return "\n".join(f"{'[x]' if r.fatta else '[ ]'} {r.testo}" for r in self.righe)
        return self.testo

    @property
    def nome_visibile(self):
        """Titolo da mostrare: quello scritto, altrimenti la prima riga (mai quella di una nota protetta)."""
        if self.titolo.strip():
            return self.titolo.strip()
        if self.protetta:
            return "Nota protetta"
        t = "\n".join(r.testo for r in self.righe) if self.lista else self.testo
        prima = t.strip().split("\n")[0].strip()
        return prima or "Senza titolo"

    @classmethod
    def da_mappa(cls, m):
        righe = [RigaLista(r.get("t", ""), fatta=r.get("f") is True) for r in json.loads(m["righe"])]
        return cls(id=m["id"], uid=m.get("uid") or "", agg=m.get("agg") or 0, cartella=m.get("cartella"),
                   lista=m["lista"] == 1, titolo=m["titolo"], testo=m["testo"], righe=righe, colore=m["colore"],
                   fatta=m["fatta"] == 1, protetta=m["protetta"] == 1, archiviata=m["archiviata"] == 1,
                   promemoria=m["promemoria"], ripeti=max(0, min(m["ripeti"], len(RIPETI) - 1)),
                   creata=m["creata"], modificata=m["modificata"], cestinata=m["cestinata"], conto=m["lista"] == 2,
                   scheda=m["lista"] == 3)

    @property
    def mappa(self):
        m = {"id": self.id} if self.id > 0 else {}
        m.update(uid=self.uid, agg=self.agg, cartella=self.cartella, lista=3 if self.scheda else (2 if self.conto else (1 if self.lista else 0)),
                 titolo=self.titolo, testo=self.testo,
                 righe=json.dumps([{"t": r.testo, "f": r.fatta} for r in self.righe], ensure_ascii=False,
                                  separators=(",", ":")),
                 colore=self.colore, fatta=1 if self.fatta else 0, protetta=1 if self.protetta else 0,
                 archiviata=1 if self.archiviata else 0, promemoria=self.promemoria, ripeti=self.ripeti,
                 creata=self.creata, modificata=self.modificata, cestinata=self.cestinata)
        return m


PDF, EXCEL, WORD, IMMAGINE, ALTRO = "pdf", "excel", "word", "immagine", "altro"


class Documento:
    TABELLA = "documenti"

    def __init__(self, cartella, nome, file, id=0, uid="", agg=0, dimensione=0, hash="", hash_sync="", creata=0,
                 cestinata=0):
        self.id, self.uid, self.agg, self.cartella = id, uid, agg, cartella
        self.nome, self.file, self.dimensione = nome, file, dimensione
        self.hash, self.hash_sync, self.creata, self.cestinata = hash, hash_sync, creata, cestinata

    @property
    def estensione(self):
        return self.nome.rsplit(".", 1)[-1].lower() if "." in self.nome else ""

    @property
    def tipo(self):
        e = self.estensione
        if e == "pdf":
            return PDF
        if e in ("xls", "xlsx", "xlsm", "ods", "csv"):
            return EXCEL
        if e in ("doc", "docx", "odt", "rtf", "txt"):
            return WORD
        if e in ("jpg", "jpeg", "png", "webp", "gif", "heic", "bmp"):
            return IMMAGINE
        return ALTRO

    @classmethod
    def da_mappa(cls, m):
        return cls(id=m["id"], uid=m.get("uid") or "", agg=m.get("agg") or 0, cartella=m["cartella"],
                   nome=m["nome"], file=m["file"], dimensione=m["dimensione"], hash=m.get("hash") or "",
                   hash_sync=m.get("hash_sync") or "", creata=m["creata"], cestinata=m["cestinata"])

    @property
    def mappa(self):
        m = {"id": self.id} if self.id > 0 else {}
        m.update(uid=self.uid, agg=self.agg, cartella=self.cartella, nome=self.nome, file=self.file,
                 dimensione=self.dimensione, hash=self.hash, hash_sync=self.hash_sync, creata=self.creata,
                 cestinata=self.cestinata)
        return m


def quando_cestinato(o):
    return getattr(o, "cestinata", 0)


# ───────────────────────── database ─────────────────────────

def apri_database(percorso):
    db = sqlite3.connect(percorso, check_same_thread=False)
    db.row_factory = sqlite3.Row
    versione = db.execute("PRAGMA user_version").fetchone()[0]
    if versione == 0:
        db.executescript("""
            CREATE TABLE cartelle (
              id INTEGER PRIMARY KEY AUTOINCREMENT, padre INTEGER, nome TEXT NOT NULL, colore INTEGER NOT NULL,
              cliente INTEGER NOT NULL, telefono TEXT NOT NULL, email TEXT NOT NULL, indirizzo TEXT NOT NULL,
              creata INTEGER NOT NULL, cestinata INTEGER NOT NULL);
            CREATE TABLE note (
              id INTEGER PRIMARY KEY AUTOINCREMENT, cartella INTEGER, lista INTEGER NOT NULL, titolo TEXT NOT NULL,
              testo TEXT NOT NULL, righe TEXT NOT NULL, colore INTEGER NOT NULL, fatta INTEGER NOT NULL,
              protetta INTEGER NOT NULL, archiviata INTEGER NOT NULL, promemoria INTEGER NOT NULL,
              ripeti INTEGER NOT NULL, creata INTEGER NOT NULL, modificata INTEGER NOT NULL,
              cestinata INTEGER NOT NULL);
            CREATE TABLE documenti (
              id INTEGER PRIMARY KEY AUTOINCREMENT, cartella INTEGER NOT NULL, nome TEXT NOT NULL, file TEXT NOT NULL,
              dimensione INTEGER NOT NULL, creata INTEGER NOT NULL, cestinata INTEGER NOT NULL);
        """)
        versione = 1
    if versione < 2:
        for t in ("cartelle", "note", "documenti"):
            db.execute(f"ALTER TABLE {t} ADD COLUMN uid TEXT NOT NULL DEFAULT ''")
            db.execute(f"ALTER TABLE {t} ADD COLUMN agg INTEGER NOT NULL DEFAULT 0")
        for c in ("hash", "hash_sync"):
            db.execute(f"ALTER TABLE documenti ADD COLUMN {c} TEXT NOT NULL DEFAULT ''")
        db.execute("CREATE TABLE eliminati (uid TEXT PRIMARY KEY, quando INTEGER NOT NULL)")
        db.execute("PRAGMA user_version = 2")
        db.commit()
        versione = 2
    if versione < 3:
        # coppia con tk-clienti: l'uid del cliente legato alla cartella
        db.execute("ALTER TABLE cartelle ADD COLUMN rif_clienti TEXT NOT NULL DEFAULT ''")
        db.execute("PRAGMA user_version = 3")
        db.commit()
        versione = 3
    if versione < 4:
        # gli altri dati del cliente nella sua cartella (Vettura, Targa, Km…), per l'accettazione
        db.execute("ALTER TABLE cartelle ADD COLUMN campi TEXT NOT NULL DEFAULT ''")
        db.execute("PRAGMA user_version = 4")
        db.commit()
        versione = 4
    if versione < 5:
        # le schede preferite: i campi di una scheda lavori col nome scelto dall'utente (dati = Modello in JSON)
        db.execute("CREATE TABLE preferite (uid TEXT PRIMARY KEY, agg INTEGER NOT NULL, dati TEXT NOT NULL)")
        db.execute("PRAGMA user_version = 5")
        db.commit()
    return db


# ───────────────────────── archivio ─────────────────────────

_NON_COPIA = "Il file scelto non è una copia di tk-note."
UID_RECUPERATI = "recuperati"


def nome_file(nome):
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", nome)
    return "documento" if re.fullmatch(r"\.*", n) else n


def _riga_preferita(uid, agg, m):
    return {"uid": uid, "agg": agg, "dati": json.dumps(m.mappa, ensure_ascii=False)}


def _modello_da(r):
    """Il modello di una riga delle preferite (id = uid), None se non si legge."""
    from tknote.scheda import Modello
    if not isinstance(r, dict):
        return None
    uid, dati = r.get("uid"), r.get("dati")
    if not uid or not isinstance(uid, str) or not isinstance(dati, str) or not isinstance(r.get("agg"), int):
        return None
    l = Modello.leggi(f"[{dati}]")
    return l[0].copia(uid) if l else None


class Archivio:
    """Tutti i dati in memoria. Chi la mostra si iscrive con `ascolta(funzione)`: viene chiamata dopo ogni modifica."""

    def __init__(self, db, cartella_documenti):
        self.db = db
        self.cartella_documenti = cartella_documenti
        self._cartelle, self._note, self._documenti = {}, {}, {}
        self._preferite = {}  # schede preferite: uid → (ultimo cambiamento, modello con id = uid)
        self.eliminati = {}
        self.nota_aperta = None  # uid della nota aperta a schermo: la sincronizzazione non la cambia
        self.cartella_aperti = None  # copie date agli altri programmi: quello che ci salvano sopra torna qui
        self._visti = {}
        self._ascoltatori = []
        # la sincronizzazione lavora in sottofondo: database e dizionari si toccano uno alla volta
        self.lock = threading.RLock()
        self.on_modifica = None  # dopo ogni modifica dell'utente (promemoria, sincronizzazione)

    # ── avvisi ──
    def ascolta(self, f):
        self._ascoltatori.append(f)

    def _avvisa(self):
        for f in list(self._ascoltatori):
            try:
                f()
            except RuntimeError:  # finestra già chiusa
                self._ascoltatori.remove(f)

    def _cambiato(self):
        self._avvisa()
        if self.on_modifica:
            self.on_modifica()

    def sincronizzato(self):
        """Finita una sincronizzazione che ha portato novità."""
        self._cambiato()

    def aggiorna_vista(self):
        self._avvisa()

    # ── caricamento ──
    def ricarica(self):
        q = lambda t: [dict(r) for r in self.db.execute(f"SELECT * FROM {t}")]
        self.eliminati = {r["uid"]: r["quando"] for r in q("eliminati")}
        self._cartelle = {c.id: c for c in map(Cartella.da_mappa, q("cartelle"))}
        self._note = {n.id: n for n in map(Nota.da_mappa, q("note"))}
        self._documenti = {d.id: d for d in map(Documento.da_mappa, q("documenti"))}
        self._preferite = {}
        for r in q("preferite"):
            m = _modello_da(r)
            if m is not None:
                self._preferite[m.id] = (r["agg"], m)
        self._completa()
        self._avvisa()

    def _completa(self):
        """Dati nati senza sincronizzazione: mette uid, data del cambiamento e impronta dei documenti."""
        for c in [x for x in list(self._cartelle.values()) if not x.uid]:
            c.uid, c.agg = nuovo_uid(), c.creata
            self.scrivi_riga(c)
        for n in [x for x in list(self._note.values()) if not x.uid]:
            n.uid, n.agg = nuovo_uid(), n.modificata
            self.scrivi_riga(n)
        for d in [x for x in list(self._documenti.values()) if not x.uid or not x.hash]:
            if not d.uid:
                d.uid = nuovo_uid()
            if d.agg == 0:
                d.agg = d.creata
            f = self.file_di(d)
            if not d.hash and os.path.isfile(f):
                d.hash = impronta(f)
            self.scrivi_riga(d)

    def scrivi_riga(self, o, commit=True):
        with self.lock:
            return self._scrivi_riga(o, commit)

    def _scrivi_riga(self, o, commit=True):
        """Scrive nel database senza cambiare la data e senza avvisare (usata anche dalla sincronizzazione)."""
        m = o.mappa
        if o.id:
            colonne = ", ".join(f"{k} = ?" for k in m if k != "id")
            self.db.execute(f"UPDATE {o.TABELLA} SET {colonne} WHERE id = ?",
                            [v for k, v in m.items() if k != "id"] + [o.id])
        else:
            m.pop("id", None)
            cur = self.db.execute(f"INSERT INTO {o.TABELLA} ({', '.join(m)}) VALUES ({', '.join('?' * len(m))})",
                                  list(m.values()))
            o.id = cur.lastrowid
            {Cartella: self._cartelle, Nota: self._note, Documento: self._documenti}[type(o)][o.id] = o
        if commit:
            self.db.commit()

    def rileggi(self, o):
        with self.lock:
            return self._rileggi(o)

    def _rileggi(self, o):
        r = self.db.execute(f"SELECT * FROM {o.TABELLA} WHERE id = ?", (o.id,)).fetchone()
        if r:
            tipo = type(o)
            nuovo = tipo.da_mappa(dict(r))
            {Cartella: self._cartelle, Nota: self._note, Documento: self._documenti}[tipo][o.id] = nuovo
            return nuovo
        return o

    @staticmethod
    def _dopo(prima):
        return max(adesso(), prima + 1)

    @property
    def tutte_cartelle(self):
        return list(self._cartelle.values())

    @property
    def tutte_note(self):
        return list(self._note.values())

    @property
    def tutti_documenti(self):
        return list(self._documenti.values())

    # ── documenti cambiati da altri programmi ──
    def copia_aperta(self, d):
        """La copia da dare all'altro programma; quello che ci viene salvato sopra torna nel documento."""
        self._riprendi_copie()
        cartella = os.path.join(self.cartella_aperti, d.uid)
        if os.path.isdir(cartella):
            shutil.rmtree(cartella, ignore_errors=True)
        os.makedirs(cartella, exist_ok=True)
        f = os.path.join(cartella, nome_file(d.nome))
        shutil.copyfile(self.file_di(d), f)
        with open(os.path.join(cartella, ".impronta"), "w") as fh:
            fh.write(impronta(f))
        return f

    def _riprendi_copie(self):
        base = self.cartella_aperti
        if not base or not os.path.isdir(base):
            return
        for nome in os.listdir(base):
            cartella = os.path.join(base, nome)
            if not os.path.isdir(cartella):
                continue
            d = next((x for x in list(self._documenti.values()) if x.uid == nome), None)
            files = [os.path.join(cartella, x) for x in os.listdir(cartella)
                     if not x.startswith(".") and not x.startswith("~$") and os.path.isfile(os.path.join(cartella, x))]
            if d is None or not files:
                shutil.rmtree(cartella, ignore_errors=True)
                continue
            f = files[0]
            try:
                h = impronta(f)
            except OSError:  # ancora aperto e bloccato dall'altro programma: alla prossima
                continue
            segno = os.path.join(cartella, ".impronta")
            vecchia = open(segno).read() if os.path.isfile(segno) else ""
            if vecchia and vecchia != h:
                shutil.copyfile(f, self.file_di(d))
                with open(segno, "w") as fh:
                    fh.write(h)
            elif time.time() - os.path.getmtime(f) >= 7 * 86400:
                shutil.rmtree(cartella, ignore_errors=True)

    def sostituisci_documento(self, d, sorgente):
        """Mette un altro file al posto di quello attuale."""
        t = self.file_di(d) + ".nuovo"
        try:
            shutil.copyfile(sorgente, t)
            os.replace(t, self.file_di(d))
        finally:
            if os.path.exists(t):
                os.remove(t)
        self.controlla_documenti()

    def controlla_documenti(self):
        """Documenti cambiati da un altro programma (es. un Excel salvato): aggiorna peso e impronta."""
        cambiati = False
        self._riprendi_copie()
        for d in list(self._documenti.values()):
            f = self.file_di(d)
            if not os.path.isfile(f):
                continue
            st = os.stat(f)
            segno = (int(st.st_mtime * 1000), st.st_size)
            if self._visti.get(d.id) == segno:
                continue
            h = impronta(f)
            self._visti[d.id] = segno
            if h == d.hash:
                continue
            d.hash, d.dimensione, d.agg = h, st.st_size, self._dopo(d.agg)
            self.scrivi_riga(d)
            cambiati = True
        if cambiati:
            self._cambiato()
        return cambiati

    # ── letture ──
    def cartella(self, id):
        return None if id is None else self._cartelle.get(id)

    def nota(self, id):
        return self._note.get(id)

    def cartella_nascosta(self, id):
        """Vero se la cartella, o una di quelle che la contengono, è nel cestino (o non c'è più)."""
        visti = set()
        while id is not None and id not in visti:
            visti.add(id)
            c = self._cartelle.get(id)
            if c is None or c.cestinata > 0:
                return True
            id = c.padre
        return False

    def visibile(self, n):
        return n.cestinata == 0 and not self.cartella_nascosta(n.cartella)

    def cartelle_in(self, padre):
        return sorted((c for c in list(self._cartelle.values()) if c.padre == padre and c.cestinata == 0),
                      key=lambda c: c.nome.lower())

    @property
    def note(self):
        return [n for n in list(self._note.values()) if self.visibile(n) and not n.archiviata]

    @property
    def archiviate(self):
        return [n for n in list(self._note.values()) if self.visibile(n) and n.archiviata]

    def note_in(self, cartella):
        return [n for n in self.note if n.cartella == cartella]

    def documenti_in(self, cartella):
        return sorted((d for d in list(self._documenti.values()) if d.cartella == cartella and d.cestinata == 0),
                      key=lambda d: d.nome.lower())

    @property
    def cartelle(self):
        return [c for c in list(self._cartelle.values()) if not self.cartella_nascosta(c.id)]

    @property
    def documenti(self):
        return [d for d in list(self._documenti.values()) if d.cestinata == 0 and not self.cartella_nascosta(d.cartella)]

    def percorso(self, id):
        out = []
        while id is not None and len(out) < 50:
            c = self._cartelle.get(id)
            if c is None:
                break
            out.insert(0, c)
            id = c.padre
        return out

    def nome_percorso(self, id):
        return " › ".join(c.nome for c in self.percorso(id))

    def con_discendenti(self, id):
        out, prima = {id}, 0
        while len(out) != prima:
            prima = len(out)
            out |= {c.id for c in list(self._cartelle.values()) if c.padre in out}
        return out

    def conteggio(self, id):
        """Quante cose contiene una cartella, comprese le sottocartelle: (cartelle, note, documenti)."""
        dentro = {c for c in self.con_discendenti(id) if not self.cartella_nascosta(c)}
        return (len([c for c in dentro if c != id]),
                len([n for n in self.note if n.cartella in dentro]),
                len([d for d in self.documenti if d.cartella in dentro]))

    def file_di(self, d):
        return os.path.join(self.cartella_documenti, d.file)

    # ── cartelle ──
    def salva_cartella(self, c):
        if c.id == 0:
            c.creata = adesso()
        if not c.uid:
            c.uid = nuovo_uid()
        c.agg = self._dopo(c.agg)
        self.scrivi_riga(c)
        self._cartelle[c.id] = c
        self._cambiato()
        return c

    def sposta_cartella(self, c, padre):
        """Sposta una cartella; falso se finirebbe dentro sé stessa."""
        if padre is not None and padre in self.con_discendenti(c.id):
            return False
        c.padre = padre
        self.salva_cartella(c)
        return True

    # ── note ──
    def salva_nota(self, n, toccata=True):
        if toccata:
            n.modificata = adesso()
        if n.id == 0:
            n.creata = n.modificata = adesso()
        if not n.uid:
            n.uid = nuovo_uid()
        n.agg = self._dopo(n.agg)
        self.scrivi_riga(n)
        self._note[n.id] = n
        self._cambiato()
        return n

    def archivia_scaduti(self):
        """Le note con promemoria «una volta sola» vanno da sole in Archivio finito il loro giorno.
        Quelle salvate dopo quel giorno (per esempio riprese dall'Archivio) restano dove sono."""
        ora, quante = adesso(), 0
        for n in list(self._note.values()):
            if not n.promemoria or n.ripeti != MAI or n.cestinata or n.archiviata:
                continue
            g = datetime.fromtimestamp(n.promemoria / 1000).date() + timedelta(days=1)
            fine = int(datetime(g.year, g.month, g.day).timestamp() * 1000)
            if fine > ora or n.agg >= fine:
                continue
            n.archiviata = True
            self.salva_nota(n, toccata=False)
            quante += 1
        return quante

    # ── documenti ──
    def aggiungi_documento(self, cartella, nome, sorgente):
        """Copia il file «sorgente» dentro tk-note e lo mette nella cartella."""
        os.makedirs(self.cartella_documenti, exist_ok=True)
        est = os.path.splitext(nome)[1].lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,8}", est):
            est = ""
        file = f"{time.time_ns() // 1000}{est}"
        dest = os.path.join(self.cartella_documenti, file)
        try:
            shutil.copyfile(sorgente, dest)
            d = Documento(cartella=cartella, nome=nome, file=file, dimensione=os.path.getsize(dest), creata=adesso(),
                          uid=nuovo_uid(), agg=adesso(), hash=impronta(dest))
            self.scrivi_riga(d)
        except Exception:
            if os.path.exists(dest):
                os.remove(dest)
            raise
        self._documenti[d.id] = d
        self._cambiato()
        return d

    def salva_documento(self, d):
        d.agg = self._dopo(d.agg)
        self.scrivi_riga(d)
        self._documenti[d.id] = d
        self._cambiato()

    # ── schede preferite (come lib/dati/archivio.dart) ──
    @property
    def preferite(self):
        """In ordine alfabetico."""
        return sorted((m for _, m in list(self._preferite.values())), key=lambda m: m.nome_scheda.lower())

    @property
    def righe_preferite(self):
        """Le righe per la sincronizzazione e per la copia di sicurezza."""
        return [_riga_preferita(uid, agg, m) for uid, (agg, m) in list(self._preferite.items())]

    def salva_preferita(self, m):
        """Con l'id di una che c'è già la cambia; altrimenti, se ce n'è una con lo stesso nome, aggiorna quella."""
        nome = m.nome_scheda.strip().lower()
        with self.lock:
            uid = m.id if m.id in self._preferite else next(
                (x.id for x in self.preferite if x.nome_scheda.strip().lower() == nome), None) or nuovo_uid()
            nuova = m.copia(uid)
            self._scrivi_preferita(uid, self._dopo(self._preferite[uid][0] if uid in self._preferite else 0), nuova)
        self._cambiato()
        return nuova

    def _scrivi_preferita(self, uid, agg, m):
        r = _riga_preferita(uid, agg, m)
        self.db.execute("INSERT OR REPLACE INTO preferite (uid, agg, dati) VALUES (?, ?, ?)",
                        (uid, agg, r["dati"]))
        self.db.commit()
        self._preferite[uid] = (agg, m)

    def _togli_preferita(self, uid, quando):
        try:
            self._segna_eliminato(uid, quando)
            self.db.execute("DELETE FROM preferite WHERE uid = ?", (uid,))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self._preferite.pop(uid, None)

    def elimina_preferita(self, uid):
        with self.lock:
            self._togli_preferita(uid, max(adesso(), self._preferite[uid][0] if uid in self._preferite else 0))
        self._cambiato()

    def unisci_preferite(self, righe, tolte):
        """Le preferite di un altro dispositivo (None = una versione di tk-note che non le ha): vale l'ultimo
        cambiamento."""
        with self.lock:
            for uid, quando in tolte.items():
                if uid in self._preferite and self._preferite[uid][0] <= quando:
                    self._togli_preferita(uid, quando)
            for r in righe or []:
                m = _modello_da(r)
                if m is None or self.eliminati.get(m.id, -1) >= r["agg"]:
                    continue
                if m.id in self._preferite and self._preferite[m.id][0] >= r["agg"]:
                    continue
                self._scrivi_preferita(m.id, r["agg"], m)

    # ── cestino ──
    @property
    def cestino(self):
        tutto = ([c for c in list(self._cartelle.values()) if c.cestinata > 0] +
                 [n for n in list(self._note.values()) if n.cestinata > 0] +
                 [d for d in list(self._documenti.values()) if d.cestinata > 0])
        return sorted(tutto, key=quando_cestinato, reverse=True)

    def cestina(self, o):
        self._segna(o, adesso())

    def ripristina(self, o):
        """Rimette a posto. Se la cartella che li conteneva non c'è più, cartelle e note tornano nell'elenco principale.
        Falso se è un documento rimasto senza cartella."""
        if isinstance(o, Documento) and self.cartella_nascosta(o.cartella):
            return False
        if isinstance(o, Cartella) and self.cartella_nascosta(o.padre):
            o.padre = None
        if isinstance(o, Nota) and self.cartella_nascosta(o.cartella):
            o.cartella = None
        self._segna(o, 0)
        return True

    def _segna(self, o, quando):
        o.cestinata = quando
        if isinstance(o, Cartella):
            self.salva_cartella(o)
        elif isinstance(o, Nota):
            self.salva_nota(o, toccata=False)
        else:
            self.salva_documento(o)

    def elimina(self, o):
        """Elimina per sempre: una cartella porta con sé tutto quello che contiene."""
        self.elimina_righe(o, adesso())
        self._cambiato()

    def segna_eliminato(self, uid, quando):
        with self.lock:
            return self._segna_eliminato(uid, quando)

    def _segna_eliminato(self, uid, quando):
        if not uid or self.eliminati.get(uid, -1) >= quando:
            return
        self.eliminati[uid] = quando
        self.db.execute("INSERT OR REPLACE INTO eliminati (uid, quando) VALUES (?, ?)", (uid, quando))

    def elimina_righe(self, o, quando, con_contenuto=True):
        with self.lock:
            return self._elimina_righe(o, quando, con_contenuto)

    def _elimina_righe(self, o, quando, con_contenuto=True):
        if isinstance(o, Cartella):
            cart = self.con_discendenti(o.id) if con_contenuto else {o.id}
        else:
            cart = set()
        if isinstance(o, Nota):
            note = [o]
        else:
            note = [n for n in list(self._note.values()) if n.cartella in cart] if con_contenuto else []
        if isinstance(o, Documento):
            doc = [o]
        else:
            doc = [d for d in list(self._documenti.values()) if d.cartella in cart] if con_contenuto else []
        try:
            for c in cart:
                self.segna_eliminato(self._cartelle[c].uid if c in self._cartelle else "", quando)
                self.db.execute("DELETE FROM cartelle WHERE id = ?", (c,))
            for n in note:
                self.segna_eliminato(n.uid, quando)
                self.db.execute("DELETE FROM note WHERE id = ?", (n.id,))
            for d in doc:
                self.segna_eliminato(d.uid, quando)
                self.db.execute("DELETE FROM documenti WHERE id = ?", (d.id,))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        for c in cart:
            self._cartelle.pop(c, None)
        for n in note:
            self._note.pop(n.id, None)
        for d in doc:
            self._documenti.pop(d.id, None)
            try:
                f = self.file_di(d)
                if os.path.exists(f):
                    os.remove(f)
            except OSError:
                pass

    def svuota_cestino(self):
        for o in self.cestino:
            self.elimina(o)

    # ── copia di sicurezza: uno ZIP con i dati e tutti i documenti (stesso formato del telefono) ──
    def crea_copia(self, dest):
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("tk-note.json", json.dumps({
                "app": "tk-note", "formato": 1, "creata": adesso(),
                "cartelle": [c.mappa for c in list(self._cartelle.values())],
                "note": [n.mappa for n in list(self._note.values())],
                "documenti": [d.mappa for d in list(self._documenti.values())],
                "preferite": self.righe_preferite,
            }, ensure_ascii=False))
            for d in list(self._documenti.values()):
                f = self.file_di(d)
                if os.path.isfile(f):
                    z.write(f, f"documenti/{d.file}")

    def ripristina_copia(self, zip_path):
        """Rimette i dati di una copia al posto di quelli attuali. Lancia ValueError (frase) se il file non va bene."""
        nuova = self.cartella_documenti + "-nuova"
        vecchia = self.cartella_documenti + "-vecchia"
        try:
            with zipfile.ZipFile(zip_path) as z:
                try:
                    j = json.loads(z.read("tk-note.json").decode("utf-8"))
                    if j.get("app") != "tk-note":
                        raise ValueError
                    cart = [Cartella.da_mappa(m) for m in j["cartelle"]]
                    note = [Nota.da_mappa(m) for m in j["note"]]
                    doc = [Documento.da_mappa(m) for m in j["documenti"]]
                    # None = copia fatta prima delle schede preferite: restano quelle di adesso
                    pref = None if j.get("preferite") is None else [m for m in map(_modello_da, j["preferite"]) if m]
                except Exception:
                    raise ValueError(_NON_COPIA)
                # solo nomi di file semplici: niente percorsi che escono dalla cartella dei dati
                if any(not re.fullmatch(r"\d+(\.[a-z0-9]{1,8})?", d.file) for d in doc):
                    raise ValueError(_NON_COPIA)
                shutil.rmtree(nuova, ignore_errors=True)
                os.makedirs(nuova)
                nomi = set(z.namelist())
                for d in doc:
                    if f"documenti/{d.file}" in nomi:
                        with z.open(f"documenti/{d.file}") as src, open(os.path.join(nuova, d.file), "wb") as out:
                            shutil.copyfileobj(src, out)
            ora = adesso()
            rimessi = set()
            for x in cart + note:
                x.agg = ora
                if not x.uid:
                    x.uid = nuovo_uid()
                rimessi.add(x.uid)
            for d in doc:
                d.agg, d.hash, d.hash_sync = ora, "", ""
                if not d.uid:
                    d.uid = nuovo_uid()
                rimessi.add(d.uid)
            tolti = [x.uid for x in self.tutte_cartelle + self.tutte_note + self.tutti_documenti
                     if x.uid and x.uid not in rimessi]
            if pref is not None:
                rimessi |= {m.id for m in pref}
                tolti += [u for u in list(self._preferite) if u not in rimessi]
            try:
                for u in tolti:
                    self.db.execute("INSERT OR REPLACE INTO eliminati (uid, quando) VALUES (?, ?)", (u, ora))
                for u in rimessi:
                    self.db.execute("DELETE FROM eliminati WHERE uid = ?", (u,))
                for t in ("cartelle", "note", "documenti"):
                    self.db.execute(f"DELETE FROM {t}")
                for x in cart + note + doc:
                    m = x.mappa
                    self.db.execute(f"INSERT INTO {x.TABELLA} ({', '.join(m)}) VALUES ({', '.join('?' * len(m))})",
                                    list(m.values()))
                if pref is not None:
                    self.db.execute("DELETE FROM preferite")
                    for m in pref:
                        self.db.execute("INSERT OR REPLACE INTO preferite (uid, agg, dati) VALUES (?, ?, ?)",
                                        (m.id, ora, _riga_preferita(m.id, ora, m)["dati"]))
                # i file si scambiano prima del commit: se non riesce, anche i dati tornano quelli di prima
                shutil.rmtree(vecchia, ignore_errors=True)
                if os.path.isdir(self.cartella_documenti):
                    os.rename(self.cartella_documenti, vecchia)
                try:
                    os.rename(nuova, self.cartella_documenti)
                except Exception:
                    if os.path.isdir(vecchia):
                        os.rename(vecchia, self.cartella_documenti)
                    raise
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
            shutil.rmtree(vecchia, ignore_errors=True)
        finally:
            shutil.rmtree(nuova, ignore_errors=True)
        self.ricarica()
        if self.on_modifica:
            self.on_modifica()


# ───────────────────────── date e numeri in italiano ─────────────────────────

_MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
MESI_LUNGHI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
               "ottobre", "novembre", "dicembre"]


def ora(d):
    return f"{d.hour:02d}:{d.minute:02d}"


def data_breve(ms, oggi=None):
    """«17:23» se è oggi, «3 dic» se è di quest'anno, altrimenti «3 dic 2025»."""
    d, o = datetime.fromtimestamp(ms / 1000), oggi or datetime.now()
    if d.date() == o.date():
        return ora(d)
    g = f"{d.day} {_MESI[d.month - 1]}"
    return g if d.year == o.year else f"{g} {d.year}"


def data_ora(ms):
    d = datetime.fromtimestamp(ms / 1000)
    return f"{d.day} {_MESI[d.month - 1]} {d.year}, {ora(d)}"


def dimensione(b):
    if b < 1024:
        return f"{b} byte"
    if b < 1024 * 1024:
        return f"{round(b / 1024)} KB"
    return f"{b / 1024 / 1024:.1f} MB".replace(".", ",")


def quanti(n, uno, tanti):
    return f"1 {uno}" if n == 1 else f"{n} {tanti}"


# ───────────────────────── promemoria ─────────────────────────

def _somma_mesi(inizio, n):
    anno, mese = divmod(inizio.month - 1 + n, 12)
    anno += inizio.year
    ultimo = calendar.monthrange(anno, mese + 1)[1]
    return inizio.replace(year=anno, month=mese + 1, day=min(inizio.day, ultimo))


def prossima(inizio, ripeti, da):
    """Prossima volta dopo «da» (None = una volta sola e già passata). I mesi corti usano l'ultimo giorno."""
    if inizio > da:
        return inizio
    giorni = (da - inizio).days
    mesi = (da.year - inizio.year) * 12 + da.month - inizio.month
    anni = da.year - inizio.year
    giorno = lambda n: inizio + timedelta(days=n)
    if ripeti == GIORNO:
        prove = [giorno(i) for i in range(giorni, giorni + 3)]
    elif ripeti == SETTIMANA:
        prove = [giorno(i * 7) for i in range(giorni // 7, giorni // 7 + 3)]
    elif ripeti == MESE:
        prove = [_somma_mesi(inizio, i) for i in range(mesi, mesi + 2)]
    elif ripeti == ANNO:
        prove = [_somma_mesi(inizio, i * 12) for i in range(anni, anni + 2)]
    elif ripeti == DUE_ANNI:
        prove = [_somma_mesi(inizio, i * 24) for i in range(anni // 2, anni // 2 + 2)]
    else:
        prove = []
    return next((d for d in prove if d > da), None)


def cade_il(n, g):
    """Vero se il promemoria della nota cade nel giorno «g» (date)."""
    if not n.promemoria:
        return False
    inizio = datetime.fromtimestamp(n.promemoria / 1000)
    mezzanotte = datetime(g.year, g.month, g.day)
    x = prossima(inizio, n.ripeti, mezzanotte - timedelta(milliseconds=1))
    return x is not None and x.date() == g


# rate dei conti: avvisano alle 9, qualche giorno prima e il giorno stesso (come sul telefono)
ORA_SCADENZA, GIORNI_PRIMA_SCADENZA = 9, 3


def rate_aperte(n):
    """Le rate ancora da incassare di un conto (nessuna per le altre note e per i conti segnati come fatti)."""
    if not n.conto or n.fatta:
        return []
    from tknote.conto import Conto
    return Conto.da_testo(n.testo).aperte


def scade_il(n, g):
    """Vero se nel giorno «g» scade una rata ancora da incassare."""
    return any(r.giorno == g for r in rate_aperte(n))


def avvisi_rate(n, da):
    """Gli avvisi delle rate dopo «da»: [(quando, testo)]."""
    from tknote.conto import euro, giorno_scritto
    out = []
    for r in rate_aperte(n):
        for prima in (GIORNI_PRIMA_SCADENZA, 0):
            q = datetime(r.giorno.year, r.giorno.month, r.giorno.day, ORA_SCADENZA) - timedelta(days=prima)
            if q > da:
                quando = f"Scade fra {prima} giorni, il {giorno_scritto(r.giorno)}" if prima else "Scade oggi"
                out.append((q, "Scadenza di un pagamento" if n.protetta else
                            f"{quando}: {euro(r.centesimi)} da incassare"))
    return out


ORDINI = [("modifica", "Ultima modifica"), ("creazione", "Data di creazione"), ("titolo", "Ordine alfabetico"),
          ("colore", "Ordina per colore"), ("promemoria", "Promemoria")]


def ordina(note, ordine):
    def chiave(n):
        if ordine == "creazione":
            prima = -n.creata
        elif ordine == "titolo":
            prima = n.nome_visibile.lower()
        elif ordine == "colore":
            prima = n.colore
        elif ordine == "promemoria":
            prima = n.promemoria or (1 << 60)
        else:
            prima = 0
        return (prima, -n.modificata)
    return sorted(note, key=chiave)
