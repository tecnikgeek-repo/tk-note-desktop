"""Scheda lavori: un lavoro fatto per il cliente (un tagliando, un intervento, una consegna…).
Gemello di lib/dati/scheda.dart del telefono: stesso testo, scritto e riletto allo stesso modo.

Testata con i campi del settore (per l'auto Targa, Modello, Km), righe con le colonne del settore più quantità e
prezzo, totale calcolato, note. Sta tutto nel testo della nota (nel database lista = 3):

  Manutenzione auto
  Data: 05/12/2026
  Targa: AB123CD
  Modello: Fiat Panda
  Km: 125.000

  Righe: Codice | Descrizione | Quantità | Prezzo
  • 0451103 | Filtro olio | 1 | 12,50 € → 12,50 €

  Totale: 12,50 €

  Note:
  testo libero

Le ultime due colonne sono sempre quantità e prezzo; importo e totale si ricalcolano sempre.
"""
import json
import re
from datetime import date

from tknote.conto import centesimi_da, euro, euro_mostrato, giorno_mostrato, giorno_scritto
from tknote.lingua import LINGUA, T, decimale, mostra, noti


class Campo:
    def __init__(self, nome, valore=""):
        self.nome, self.valore = nome, valore


def numero_da(s):
    """«2,5» → 2.5; «1.000» → 1000; None se non è un numero."""
    t = (s or "").strip()
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def numero_scritto(n):
    """2.5 → «2,5»; 3.0 → «3» (come il telefono)."""
    if n == round(n):
        return str(int(round(n)))
    return f"{n:.2f}".rstrip("0").replace(".", ",")


def numero_mostrato(n):
    """numero_scritto nella lingua del programma."""
    return decimale(numero_scritto(n).replace(",", "."))


def quantita_nel_campo(q):
    """La quantità salvata («2,5») come si scrive nella lingua del programma («2.5» in inglese e cinese)."""
    return decimale(q.replace(".", "").replace(",", ".")) if "," in q and numero_da(q) is not None else q


def quantita_dal_campo(t):
    """La quantità scritta dall'utente, salvata sempre con la virgola come sul telefono."""
    t = t.strip()
    if decimale(".") == "." and re.fullmatch(r"[\d,]*\.?\d*", t):
        t = re.sub(r",(?=\d{3}(?:\D|$))", "", t).replace(".", ",")
    return t


def _arrotonda(x):
    # come .round() di Dart: le metà si allontanano dallo zero
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


class RigaScheda:
    def __init__(self, testi=None, quantita="1", prezzo=0):
        self.testi = testi if testi is not None else []
        self.quantita, self.prezzo = quantita, prezzo

    @property
    def quante(self):
        return numero_da(self.quantita) or 0

    @property
    def importo(self):
        return _arrotonda(self.prezzo * self.quante)

    @property
    def vuota(self):
        return all(not t.strip() for t in self.testi) and self.prezzo == 0


def _pulito(s):
    return (s or "").replace("\n", " ").replace("|", "/").strip()


_DATA = re.compile(r"^\s*data\s*:\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*$", re.I)
_NUMERO = re.compile(r"^\s*numero\s*:\s*(.*?)\s*$", re.I)
_CAMPO = re.compile(r"^([^:•]{1,40}):\s?(.*)$")


class Scheda:
    def __init__(self, nome, data=None, campi=None, colonne=None, nome_quantita="Quantità", righe=None, note="",
                 numero=""):
        self.nome = nome
        # il numero dell'accettazione («12»): la scheda dei lavori che nasce da lei ha lo stesso; vuoto = senza
        self.numero = numero
        self.data = data or date.today()
        self.campi = campi if campi is not None else []
        self.colonne = colonne if colonne is not None else ["Descrizione"]
        self.nome_quantita = nome_quantita
        self.righe = righe if righe is not None else []
        self.note = note

    @classmethod
    def da_modello(cls, m):
        return cls(m.nome_scheda, campi=[Campo(c) for c in m.campi], colonne=list(m.colonne), nome_quantita=m.quantita,
                   righe=[RigaScheda([""] * len(m.colonne))])

    @property
    def totale(self):
        return sum(r.importo for r in self.righe)

    @property
    def accettazione(self):
        """Scheda nata da «Nuova accettazione»: nella stampa c'è lo spazio per la firma del cliente."""
        return self.nome.strip().lower().startswith("accettazione")

    @property
    def titolo(self):
        """«Accettazione n. 12» / «Manutenzione auto n. 12»: il titolo con il numero (nella stampa e nel PDF)."""
        if not self.numero.strip():
            return self.nome.strip()
        return f"{'Accettazione' if self.accettazione else self.nome.strip()} n. {self.numero.strip()}"

    @property
    def nome_mostrato(self):
        return nome_mostrato(self.nome)

    @property
    def titolo_mostrato(self):
        """titolo nella lingua del programma."""
        if not self.numero.strip():
            return nome_mostrato(self.nome.strip())
        return T("{0} n. {1}", mostra("Accettazione" if self.accettazione else self.nome.strip()), self.numero.strip())

    @property
    def oggetto(self):
        """Il primo campo compilato (la targa, il dispositivo…): dice di cosa è la scheda."""
        return next((c.valore.strip() for c in self.campi if c.valore.strip()), "")

    def _riga(self, r):
        pezzi = [_pulito(r.testi[i] if i < len(r.testi) else "") for i in range(len(self.colonne))]
        pezzi += [_pulito(r.quantita), euro(r.prezzo)]
        return f"• {' | '.join(pezzi)} → {euro(r.importo)}"

    @property
    def testo(self):
        righe = [_pulito(self.nome) or "Scheda lavori", f"Data: {giorno_scritto(self.data)}"]
        if _pulito(self.numero):
            righe.append(f"Numero: {_pulito(self.numero)}")
        righe += [f"{_pulito(c.nome)}: {_pulito(c.valore)}" for c in self.campi]
        righe += ["", "Righe: " + " | ".join([_pulito(c) for c in self.colonne] + [_pulito(self.nome_quantita), "Prezzo"])]
        righe += [self._riga(r) for r in self.righe if not r.vuota]
        righe += ["", f"Totale: {euro(self.totale)}"]
        t = "\n".join(righe)
        if self.note.strip():
            t += "\n\nNote:\n" + self.note.strip()
        return t

    def riepilogo(self, cliente):
        """Il messaggio per il cliente (WhatsApp, email…). *…* = grassetto su WhatsApp."""
        r = [f"*{nome_mostrato(_pulito(self.nome))}*"]
        if cliente.strip():
            r.append(cliente.strip())
        r.append(f"{mostra('Data')}: {giorno_mostrato(self.data)}")
        if self.numero.strip():
            r.append(f"{mostra('Numero')}: {self.numero.strip()}")
        r += [f"{mostra(c.nome)}: {c.valore.strip()}" for c in self.campi if c.valore.strip()]
        r.append("")
        for x in self.righe:
            if x.vuota:
                continue
            testi = " — ".join(t for t in x.testi if t.strip())
            q = "" if x.quante == 1 else f"{numero_mostrato(x.quante)} × {euro_mostrato(x.prezzo)} = "
            r.append(f"• {testi}: {q}{euro_mostrato(x.importo)}")
        r += ["", f"*{mostra('Totale')}: {euro_mostrato(self.totale)}*"]
        t = "\n".join(r)
        if self.note.strip():
            t += "\n\n" + self.note.strip()
        return t

    @classmethod
    def da_testo(cls, t):
        """Rilegge il testo scritto da testo; quello che non riconosce lo mette nelle note."""
        righe = (t or "").replace("\r", "").split("\n")
        s = cls("", colonne=[], righe=[])
        i = 0
        while i < len(righe) and not righe[i].strip():
            i += 1
        if i < len(righe) and not _CAMPO.match(righe[i]):
            s.nome = righe[i].strip()
            i += 1
        while i < len(righe) and righe[i].strip():
            r = righe[i]
            m = _DATA.match(r)
            if m:
                g, me, a = int(m[1]), int(m[2]), int(m[3])
                if 1 <= me <= 12 and 1 <= g <= 31:
                    try:
                        s.data = date(a, me, g)
                    except ValueError:
                        pass
            elif _NUMERO.match(r):
                s.numero = _NUMERO.match(r)[1]
            else:
                m = _CAMPO.match(r)
                if m:
                    if m[1].strip().lower() == "righe":
                        break
                    s.campi.append(Campo(m[1].strip(), m[2].strip()))
            i += 1
        note, in_note = [], False
        while i < len(righe):
            r = righe[i]
            basso = r.strip().lower()
            if in_note:
                note.append(r)
            elif basso.startswith("righe:"):
                nomi = [x.strip() for x in r[r.index(":") + 1:].split("|")]
                if len(nomi) >= 2:
                    s.nome_quantita = nomi[-2]
                    s.colonne = nomi[:-2]
            elif r.lstrip().startswith("•"):
                corpo = r.lstrip()[1:]
                if "→" in corpo:
                    corpo = corpo[:corpo.rindex("→")]
                pezzi = [x.strip() for x in corpo.split("|")]
                if len(pezzi) >= 2:
                    prezzo = centesimi_da(pezzi[-1]) or 0
                    q = pezzi[-2]
                    testi = pezzi[:-2]
                    testi += [""] * (len(s.colonne) - len(testi))
                    s.righe.append(RigaScheda(testi[:len(s.colonne)], q or "1", prezzo))
            elif basso.startswith("totale:"):
                pass
            elif basso == "note:":
                in_note = True
            elif r.strip():
                note.append(r)
            i += 1
        s.note = "\n".join(note).strip()
        if not s.colonne:
            s.colonne = ["Descrizione"]
        if not s.nome:
            s.nome = "Scheda lavori"
        if not s.righe:
            s.righe.append(RigaScheda([""] * len(s.colonne)))
        return s


class Modello:
    """Un settore: come nasce una scheda nuova. Tutto modificabile dall'utente."""

    def __init__(self, id, settore, nome_scheda, campi, colonne, quantita="Quantità", icona="lavoro"):
        self.id, self.settore, self.nome_scheda = id, settore, nome_scheda
        self.campi, self.colonne, self.quantita, self.icona = list(campi), list(colonne), quantita, icona

    def copia(self, id=None):
        return Modello(id or self.id, self.settore, self.nome_scheda, self.campi, self.colonne, self.quantita,
                       self.icona)

    @property
    def mappa(self):
        return {"id": self.id, "settore": self.settore, "scheda": self.nome_scheda, "campi": self.campi,
                "colonne": self.colonne, "quantita": self.quantita, "icona": self.icona}

    @staticmethod
    def da_mappa(o):
        try:
            return Modello(o["id"], o["settore"], o["scheda"], [str(c) for c in o["campi"]],
                           [str(c) for c in o["colonne"]], o.get("quantita") or "Quantità", o.get("icona") or "lavoro")
        except (KeyError, TypeError):
            return None

    @staticmethod
    def leggi(testo):
        try:
            return [m for m in (Modello.da_mappa(o) for o in json.loads(testo or "[]")) if m]
        except (ValueError, TypeError):
            return []

    @staticmethod
    def scrivi(l):
        return json.dumps([m.mappa for m in l], ensure_ascii=False)


_CQP = ["Codice", "Descrizione"]

# I settori già pronti, uguali a quelli del telefono. L'id non cambia mai.
MODELLI_PRONTI = (
    Modello("generico", "Generico", "Scheda lavori", ["Oggetto"], ["Descrizione"]),
    Modello("auto", "Officina e autoricambi", "Manutenzione auto", ["Targa", "Modello", "Km"], _CQP, icona="auto"),
    Modello("moto", "Moto e scooter", "Manutenzione moto", ["Targa", "Modello", "Km"], _CQP, icona="moto"),
    Modello("gomme", "Gommista", "Scheda pneumatici", ["Targa", "Modello", "Km", "Misura gomme"], _CQP, icona="auto"),
    Modello("carrozzeria", "Carrozzeria", "Scheda carrozzeria", ["Targa", "Modello", "Colore"], ["Descrizione"],
            "Ore", "auto"),
    Modello("mezzi", "Mezzi pesanti e agricoli", "Manutenzione mezzo", ["Targa o matricola", "Modello", "Ore motore"],
            _CQP, icona="camion"),
    Modello("nautica", "Nautica", "Manutenzione barca", ["Nome barca", "Motore", "Ore motore"], _CQP, icona="barca"),
    Modello("bici", "Biciclette", "Scheda bici", ["Modello", "Telaio"], ["Descrizione"], icona="bici"),
    Modello("edilizia", "Edilizia", "Scheda cantiere", ["Cantiere", "Indirizzo"], ["Lavorazione", "Unità"],
            icona="edilizia"),
    Modello("idraulica", "Idraulica", "Scheda intervento", ["Indirizzo", "Impianto"], _CQP, icona="idraulica"),
    Modello("elettrico", "Impianti elettrici", "Scheda intervento", ["Indirizzo", "Impianto"], _CQP, icona="elettrico"),
    Modello("caldaie", "Caldaie e climatizzatori", "Manutenzione impianto", ["Marca e modello", "Matricola", "Indirizzo"],
            _CQP, icona="clima"),
    Modello("imbianchino", "Imbianchino e cartongesso", "Scheda lavori", ["Indirizzo", "Locali"], ["Lavorazione"], "Mq",
            "pittura"),
    Modello("falegname", "Falegnameria e serramenti", "Scheda lavori", ["Indirizzo", "Misure"], ["Descrizione"],
            icona="falegname"),
    Modello("giardino", "Giardinaggio", "Scheda verde", ["Indirizzo", "Superficie"], ["Lavorazione"], "Ore", "verde"),
    Modello("pulizie", "Pulizie", "Scheda servizio", ["Indirizzo", "Locali"], ["Servizio"], "Ore", "pulizie"),
    Modello("traslochi", "Traslochi e trasporti", "Scheda trasporto", ["Da", "A", "Mezzo"], ["Descrizione"],
            icona="camion"),
    Modello("informatica", "Informatica", "Scheda assistenza", ["Dispositivo", "Numero di serie"], ["Descrizione"],
            icona="pc"),
    Modello("telefoni", "Telefoni ed elettronica", "Scheda riparazione", ["Dispositivo", "IMEI o seriale", "Difetto"],
            _CQP, icona="telefono"),
    Modello("elettrodomestici", "Elettrodomestici", "Scheda riparazione", ["Apparecchio", "Marca e modello", "Matricola"],
            _CQP, icona="elettrodomestico"),
    Modello("alimentari", "Alimentari e forniture", "Ordine / consegna", ["Consegna il"], ["Codice", "Prodotto"],
            icona="spesa"),
    Modello("ristorazione", "Ristorazione e catering", "Scheda evento", ["Evento", "Persone"], ["Portata"], icona="cibo"),
    Modello("estetica", "Parrucchiere ed estetica", "Scheda trattamento", ["Trattamento"], ["Servizio o prodotto"],
            icona="estetica"),
    Modello("animali", "Animali (toelettatura, veterinario)", "Scheda animale", ["Nome", "Razza", "Peso"],
            ["Servizio o prodotto"], icona="animali"),
    Modello("noleggio", "Noleggio", "Scheda noleggio", ["Oggetto", "Dal", "Al"], ["Descrizione"], "Giorni", "noleggio"),
)


def tutti_i_modelli(personali):
    """Pronti (con le modifiche dell'utente al loro posto) + quelli creati dall'utente, in fondo."""
    per_id = {m.id: m for m in personali}
    pronti = {p.id for p in MODELLI_PRONTI}
    return [per_id.get(p.id) or p.copia() for p in MODELLI_PRONTI] + [m for m in personali if m.id not in pronti]


# ── nella lingua del programma ──
# Nei dati i nomi dei settori, dei campi e delle colonne restano in italiano (li leggono il telefono e tk-clienti, e
# così «Targa» è lo stesso campo ovunque): si traducono quando si mostrano, si stampano o si mandano al cliente.

noti("Scheda lavori", "Accettazione", "Codice", "Descrizione", "Quantità", "Prezzo", "Data", "Numero", "Righe",
     "Totale", "Note", "Generico", "Oggetto", "Officina e autoricambi", "Manutenzione auto", "Targa", "Modello",
     "Km", "Moto e scooter", "Manutenzione moto", "Gommista", "Scheda pneumatici", "Misura gomme", "Carrozzeria",
     "Scheda carrozzeria", "Colore", "Ore", "Mezzi pesanti e agricoli", "Manutenzione mezzo", "Targa o matricola",
     "Ore motore", "Nautica", "Manutenzione barca", "Nome barca", "Motore", "Biciclette", "Scheda bici", "Telaio",
     "Edilizia", "Scheda cantiere", "Cantiere", "Indirizzo", "Lavorazione", "Unità", "Idraulica",
     "Scheda intervento", "Impianto", "Impianti elettrici", "Caldaie e climatizzatori", "Manutenzione impianto",
     "Marca e modello", "Matricola", "Imbianchino e cartongesso", "Locali", "Mq", "Falegnameria e serramenti",
     "Misure", "Giardinaggio", "Scheda verde", "Superficie", "Pulizie", "Scheda servizio", "Servizio",
     "Traslochi e trasporti", "Scheda trasporto", "Da", "A", "Mezzo", "Informatica", "Scheda assistenza",
     "Dispositivo", "Numero di serie", "Telefoni ed elettronica", "Scheda riparazione", "IMEI o seriale", "Difetto",
     "Elettrodomestici", "Apparecchio", "Alimentari e forniture", "Ordine / consegna", "Consegna il", "Prodotto",
     "Ristorazione e catering", "Scheda evento", "Evento", "Persone", "Portata", "Parrucchiere ed estetica",
     "Scheda trattamento", "Trattamento", "Servizio o prodotto", "Animali (toelettatura, veterinario)",
     "Scheda animale", "Nome", "Razza", "Peso", "Noleggio", "Scheda noleggio", "Dal", "Al", "Giorni")


def nome_mostrato(nome):
    """«Accettazione · Manutenzione auto» e gli altri nomi delle schede."""
    prima, _, dopo = nome.partition(" · ")
    return f"{mostra(prima)} · {mostra(dopo)}" if dopo else mostra(nome)


def testo_tradotto(t):
    """Il testo di una scheda nella lingua del programma, da mostrare o copiare."""
    if LINGUA == "it" or not (t or "").strip():
        return t
    s = Scheda.da_testo(t)
    righe = [s.nome_mostrato, f"{mostra('Data')}: {giorno_mostrato(s.data)}"]
    if s.numero.strip():
        righe.append(f"{mostra('Numero')}: {s.numero.strip()}")
    righe += [f"{mostra(c.nome)}: {c.valore}" for c in s.campi]
    righe.append("")
    for r in s.righe:
        if not r.vuota:
            righe.append("• " + " | ".join([x for x in r.testi if x.strip()] + [f"{r.quantita} × {euro_mostrato(r.prezzo)}"])
                         + f" → {euro_mostrato(r.importo)}")
    righe += ["", f"{mostra('Totale')}: {euro_mostrato(s.totale)}"]
    if s.note.strip():
        righe += ["", s.note.strip()]
    return "\n".join(righe)
