"""Conto da incassare: una fattura (numero e importo) e i pagamenti che arrivano un po' alla volta.
Gemello di lib/dati/conto.dart del telefono: stesso testo, scritto e riletto allo stesso modo.

Sta tutto nel testo della nota (nel database lista = 2), leggibile anche condiviso o da una versione vecchia:

  Fattura n. 123
  Importo: 1.000,00 €

  Scadenze:                          (solo se il conto è a rate)
  Scade il 04/12/2026 — 500,00 €
  Scade il 04/01/2027 — 500,00 €

  Pagamenti:
  04/12/2026 — 200,00 €

  Pagato: 200,00 €
  Resta da avere: 800,00 €

Quali rate sono pagate non si scrive: i soldi arrivati coprono le rate dalla più vecchia.
"""
import calendar
import re
from datetime import date

from tknote.lingua import LINGUA, T, data, giorno_mese, mostra, noti


class Pagamento:
    def __init__(self, giorno, centesimi):
        self.giorno, self.centesimi = giorno, centesimi


class Rata:
    """Quanto e entro che giorno."""

    def __init__(self, giorno, centesimi):
        self.giorno, self.centesimi = giorno, centesimi


def piu_mesi(d, n):
    """Lo stesso giorno n mesi dopo; nei mesi corti l'ultimo giorno (31/01 → 28/02)."""
    anni, mese = divmod(d.month - 1 + n, 12)
    anno = d.year + anni
    return date(anno, mese + 1, min(d.day, calendar.monthrange(anno, mese + 1)[1]))


class Conto:
    def __init__(self, fattura="", importo=0, pagamenti=None, rate=None):
        self.fattura, self.importo = fattura, importo
        self.pagamenti = pagamenti if pagamenti is not None else []
        self.rate = rate if rate is not None else []

    @property
    def totale_rate(self):
        return sum(r.centesimi for r in self.rate)

    @property
    def mancanti(self):
        """Quanto manca a ogni rata, nell'ordine di self.rate: 0 = pagata."""
        self.ordina()
        soldi, out = self.pagato, []
        for r in self.rate:
            coperto = max(0, min(soldi, r.centesimi))
            soldi -= coperto
            out.append(r.centesimi - coperto)
        return out

    @property
    def aperte(self):
        """Le rate ancora da incassare, con quanto manca a ognuna. Conto saldato = nessuna."""
        if self.saldato:
            return []
        m = self.mancanti
        return [Rata(r.giorno, x) for r, x in zip(self.rate, m) if x > 0]

    def dividi(self, quante, prima):
        """Rate uguali, una al mese da «prima»; i centesimi che avanzano vanno sull'ultima."""
        una = self.importo // quante
        self.rate = [Rata(piu_mesi(prima, i), una if i < quante - 1 else self.importo - una * i)
                     for i in range(quante)]

    @property
    def pagato(self):
        return sum(p.centesimi for p in self.pagamenti)

    @property
    def resta(self):
        return self.importo - self.pagato

    @property
    def saldato(self):
        return self.importo > 0 and self.resta <= 0

    def ordina(self):
        self.pagamenti.sort(key=lambda p: p.giorno)
        self.rate.sort(key=lambda r: r.giorno)

    @property
    def testo(self):
        self.ordina()
        r = [f"Fattura n. {self.fattura.strip()}", f"Importo: {euro(self.importo)}", ""]
        if self.rate:
            r += ["Scadenze:"] + [f"Scade il {giorno_scritto(x.giorno)} — {euro(x.centesimi)}" for x in self.rate] + [""]
        r.append("Pagamenti:")
        if not self.pagamenti:
            r.append("nessuno")
        r += [f"{giorno_scritto(p.giorno)} — {euro(p.centesimi)}" for p in self.pagamenti]
        r += ["", f"Pagato: {euro(self.pagato)}",
              f"Pagato in più: {euro(-self.resta)}" if self.resta < 0 else f"Resta da avere: {euro(self.resta)}"]
        return "\n".join(r)

    def riepilogo(self, cliente):
        """Il messaggio da mandare al cliente, visto dalla sua parte («resta da saldare»). *…* = grassetto su WhatsApp."""
        self.ordina()
        r = ["*" + T("Riepilogo pagamenti") + "*"]
        if cliente.strip():
            r.append(cliente.strip())
        if self.fattura.strip():
            r.append(T("Fattura n. {0}", self.fattura.strip()))
        r += [T("Importo: {0}", euro_mostrato(self.importo)), "", T("Pagamenti ricevuti:")]
        if not self.pagamenti:
            r.append(T("nessuno"))
        r += [f"{giorno_mostrato(p.giorno)} — {euro_mostrato(p.centesimi)}" for p in self.pagamenti]
        r += ["", T("Totale ricevuto: {0}", euro_mostrato(self.pagato))]
        if self.resta < 0:
            r.append("*" + T("Pagato in più: {0}", euro_mostrato(-self.resta)) + "*")
        elif self.saldato:
            r.append("*" + T("Fattura saldata, grazie!") + "*")
        else:
            r.append("*" + T("Resta da saldare: {0}", euro_mostrato(self.resta)) + "*")
        if self.aperte:
            r += ["", T("Scadenze:")] + [f"{giorno_mostrato(x.giorno)} — {euro_mostrato(x.centesimi)}" for x in self.aperte]
        return "\n".join(r)

    @classmethod
    def da_testo(cls, t):
        """Rilegge il testo scritto da `testo`; le righe che non riconosce le salta."""
        c = cls()
        for riga in (t or "").split("\n"):
            m = _PAGAMENTO.match(riga) or _RATA.match(riga)
            if m:
                soldi = centesimi_da(m[4])
                g, me, a = int(m[1]), int(m[2]), int(m[3])
                if soldi is not None and 1 <= me <= 12 and 1 <= g <= 31:
                    try:
                        if m.re is _RATA:
                            c.rate.append(Rata(date(a, me, g), soldi))
                        else:
                            c.pagamenti.append(Pagamento(date(a, me, g), soldi))
                    except ValueError:
                        pass
                continue
            m = _IMPORTO.match(riga)
            if m:
                c.importo = centesimi_da(m[1]) or 0
                continue
            m = _FATTURA.match(riga)
            if m and not c.fattura:
                c.fattura = m[1].strip()
        c.ordina()
        return c


_FATTURA = re.compile(r"^\s*fattura\s*(?:n\.|n°|nr\.?|numero)?\s*(.*)$", re.I)
_IMPORTO = re.compile(r"^\s*importo\s*:?\s*(.+)$", re.I)
_PAGAMENTO = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*[—–-]?\s*(.+)$")

_RATA = re.compile(r"^\s*scade\s+il\s+(\d{1,2})/(\d{1,2})/(\d{4})\s*[—–-]?\s*(.+)$", re.I)


def giorno_scritto(d):
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def scadenza_breve(d):
    """«scade oggi», «scade il 12/12», «scaduta il 12/12» (con l'anno solo se non è questo)."""
    oggi = date.today()
    if d == oggi:
        return T("scade oggi")
    g = giorno_mostrato(d)
    if d.year == oggi.year:
        g = g[:5] if LINGUA in ("it", "fr", "es", "ru") else giorno_mese(d)
    return T("scaduta il {0}", g) if d < oggi else T("scade il {0}", g)


def giorno_mostrato(d):
    """Il giorno come si scrive nella lingua del programma. Nei dati si scrive sempre giorno_scritto()."""
    return data(d)


def euro(centesimi):
    """123456 → «1.234,56 €»."""
    meno = centesimi < 0
    c = abs(centesimi)
    intero = f"{c // 100:,}".replace(",", ".")
    return f"{'-' if meno else ''}{intero},{c % 100:02d} €"


def euro_mostrato(centesimi):
    """L'importo come si scrive nella lingua del programma. Nei dati si scrive sempre euro()."""
    t = euro(centesimi)
    if LINGUA in ("en", "zh"):
        meno, cifre = ("-", t[1:-2]) if t.startswith("-") else ("", t[:-2])
        return f"{meno}€{cifre.translate(str.maketrans('.,', ',.'))}"
    return t.replace(".", "\u00a0") if LINGUA in ("fr", "ru") else t


def importo_nel_campo(centesimi):
    """«1.000,00» (senza il simbolo): come si riscrive un importo in un campo."""
    return "" if centesimi == 0 else euro_mostrato(centesimi).replace("€", "").strip()


_RIGHE = noti("Scadenze:", "Pagamenti:", "nessuno")
_VOCI = ((re.compile(r"^Fattura n\. (.+)$"), "Fattura n. {0}"), (re.compile(r"^Importo: (.+)$"), "Importo: {0}"),
         (re.compile(r"^Pagato: (.+)$"), "Pagato: {0}"), (re.compile(r"^Pagato in più: (.+)$"), "Pagato in più: {0}"),
         (re.compile(r"^Resta da avere: (.+)$"), "Resta da avere: {0}"))
noti("Fattura n. {0}", "Importo: {0}", "Pagato: {0}", "Pagato in più: {0}", "Resta da avere: {0}")


def testo_tradotto(t):
    """Il testo di un conto nella lingua del programma, da mostrare o copiare (nei dati resta in italiano)."""
    if LINGUA == "it":
        return t
    out = []
    for r in (t or "").split("\n"):
        for m, voce in ((x.match(r), voce) for x, voce in _VOCI):
            if m:
                soldi = None if "Fattura" in voce else centesimi_da(m[1])
                r = mostra(voce).format(m[1] if soldi is None else euro_mostrato(soldi))
                break
        else:
            m = _RATA.match(r) or _PAGAMENTO.match(r)
            soldi = centesimi_da(m[4]) if m else None
            if soldi is not None:
                g = giorno_mostrato(date(int(m[3]), int(m[2]), int(m[1])))
                r = (T("Scade il {0}", g) if m.re is _RATA else g) + " — " + euro_mostrato(soldi)
            else:
                r = mostra(r)
        out.append(r)
    return "\n".join(out)


def centesimi_da(s):
    """Importo scritto a mano: «1000», «1.000», «1.000,50», «1000.50», «250 €», «€ 30,5». None se non è un importo."""
    t = re.sub(r"[€\s]|eur(o)?", "", s or "", flags=re.I)
    if not t:
        return None
    if "," in t and (t.rfind(".") > t.rfind(",") or re.fullmatch(r"-?\d{1,3}(,\d{3})+", t)):
        t = t.replace(",", "")  # all'inglese: 1,250.50 e 1,000
    elif "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")  # 1.000 = mille
    if not re.fullmatch(r"-?\d+(\.\d{0,2})?", t):
        return None
    return round(float(t) * 100)
