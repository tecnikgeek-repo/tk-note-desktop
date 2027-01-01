"""Le scadenze della vettura (revisione e bollo): ognuna è una nota con il promemoria nella cartella del cliente,
«Revisione AB123CD». Così suona sul computer e sul telefono, sta nel calendario e viaggia con la sincronizzazione
senza niente di nuovo. Gemello di lib/dati/scadenze.dart del telefono."""
import re
from datetime import datetime

from tknote.campi_cliente import nome_mezzo
from tknote.dati import ANNO, DUE_ANNI, MAI, Nota

TIPI_SCADENZA = ["Revisione", "Bollo"]

# le notifiche delle scadenze arrivano alle 9 del giorno scritto
ORA_SCADENZA_MEZZO = 9

# le ripetizioni che si possono scegliere per una scadenza
RIPETI_SCADENZA = [(MAI, "Solo questa volta"), (ANNO, "Ogni anno"), (DUE_ANNI, "Ogni 2 anni")]


def con_scadenze(m):
    """Solo i settori dei mezzi con la targa (officina, moto, gommista…)."""
    return m is not None and any("targa" in c.lower() for c in m.campi)


def targa_di(mezzo):
    """La targa: il primo valore scritto della vettura, in maiuscolo."""
    return next((c.valore.strip() for c in mezzo if c.valore.strip()), "").upper()


def titolo_scadenza(tipo, targa):
    return f"{tipo} {targa}".strip()


def _norma(s):
    return re.sub(r"[\s.\-]", "", (s or "").lower())


class Scadenza:
    def __init__(self, tipo, nota=None, giorno=None, ripeti=MAI):
        self.tipo = tipo
        self.nota = nota  # la nota che c'è già (None = ancora da fare)
        self.giorno = giorno  # datetime; None = nessuna scadenza
        self.ripeti = ripeti


def leggi_scadenze(note, cartella, targa):
    """Le scadenze della vettura «targa» nella cartella: una per tipo, vuota se non c'è."""
    out = []
    for t in TIPI_SCADENZA:
        n = None
        if targa and cartella is not None:
            n = next((x for x in note if x.cartella == cartella and not x.cestinata and not x.scheda and not x.conto
                      and x.promemoria > 0 and _norma(x.titolo) == _norma(titolo_scadenza(t, targa))), None)
        out.append(Scadenza(t, n, datetime.fromtimestamp(n.promemoria / 1000), n.ripeti) if n else Scadenza(t))
    return out


def note_per_scadenze(scadenze, cartella, mezzo, colore=2):
    """(da salvare, da cestinare): le note nuove o cambiate e quelle delle scadenze tolte."""
    salva, togli = [], []
    targa = targa_di(mezzo)
    if not targa:
        return salva, togli
    for s in scadenze:
        g = s.giorno
        if g is None:
            if s.nota is not None:
                togli.append(s.nota)
            continue
        quando = int(datetime(g.year, g.month, g.day, ORA_SCADENZA_MEZZO).timestamp() * 1000)
        titolo = titolo_scadenza(s.tipo, targa)
        testo = f"Scadenza {'del bollo' if s.tipo == 'Bollo' else 'della revisione'}: {nome_mezzo(mezzo)}"
        n = s.nota
        if (n is not None and n.promemoria == quando and n.ripeti == s.ripeti and n.titolo == titolo
                and n.testo == testo and not n.fatta and not n.archiviata):
            continue
        if n is None:
            n = Nota(cartella=cartella, colore=colore)
        n.cartella, n.titolo, n.testo, n.promemoria, n.ripeti = cartella, titolo, testo, quando, s.ripeti
        n.fatta = n.archiviata = False
        salva.append(n)
    return salva, togli
