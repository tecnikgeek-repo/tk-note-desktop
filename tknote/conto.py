"""Conto da incassare: una fattura (numero e importo) e i pagamenti che arrivano un po' alla volta.
Gemello di lib/dati/conto.dart del telefono: stesso testo, scritto e riletto allo stesso modo.

Sta tutto nel testo della nota (nel database lista = 2), leggibile anche condiviso o da una versione vecchia:

  Fattura n. 123
  Importo: 1.000,00 €

  Pagamenti:
  04/12/2026 — 200,00 €

  Pagato: 200,00 €
  Resta da avere: 800,00 €
"""
import re
from datetime import date


class Pagamento:
    def __init__(self, giorno, centesimi):
        self.giorno, self.centesimi = giorno, centesimi


class Conto:
    def __init__(self, fattura="", importo=0, pagamenti=None):
        self.fattura, self.importo = fattura, importo
        self.pagamenti = pagamenti if pagamenti is not None else []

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

    @property
    def testo(self):
        self.ordina()
        r = [f"Fattura n. {self.fattura.strip()}", f"Importo: {euro(self.importo)}", "", "Pagamenti:"]
        if not self.pagamenti:
            r.append("nessuno")
        r += [f"{giorno_scritto(p.giorno)} — {euro(p.centesimi)}" for p in self.pagamenti]
        r += ["", f"Pagato: {euro(self.pagato)}",
              f"Pagato in più: {euro(-self.resta)}" if self.resta < 0 else f"Resta da avere: {euro(self.resta)}"]
        return "\n".join(r)

    def riepilogo(self, cliente):
        """Il messaggio da mandare al cliente, visto dalla sua parte («resta da saldare»). *…* = grassetto su WhatsApp."""
        self.ordina()
        r = ["*Riepilogo pagamenti*"]
        if cliente.strip():
            r.append(cliente.strip())
        if self.fattura.strip():
            r.append(f"Fattura n. {self.fattura.strip()}")
        r += [f"Importo: {euro(self.importo)}", "", "Pagamenti ricevuti:"]
        if not self.pagamenti:
            r.append("nessuno")
        r += [f"{giorno_scritto(p.giorno)} — {euro(p.centesimi)}" for p in self.pagamenti]
        r += ["", f"Totale ricevuto: {euro(self.pagato)}"]
        if self.resta < 0:
            r.append(f"*Pagato in più: {euro(-self.resta)}*")
        elif self.saldato:
            r.append("*Fattura saldata, grazie!*")
        else:
            r.append(f"*Resta da saldare: {euro(self.resta)}*")
        return "\n".join(r)

    @classmethod
    def da_testo(cls, t):
        """Rilegge il testo scritto da `testo`; le righe che non riconosce le salta."""
        c = cls()
        for riga in (t or "").split("\n"):
            m = _PAGAMENTO.match(riga)
            if m:
                soldi = centesimi_da(m[4])
                g, me, a = int(m[1]), int(m[2]), int(m[3])
                if soldi is not None and 1 <= me <= 12 and 1 <= g <= 31:
                    try:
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


def giorno_scritto(d):
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def euro(centesimi):
    """123456 → «1.234,56 €»."""
    meno = centesimi < 0
    c = abs(centesimi)
    intero = f"{c // 100:,}".replace(",", ".")
    return f"{'-' if meno else ''}{intero},{c % 100:02d} €"


def importo_nel_campo(centesimi):
    """«1.000,00» (senza il simbolo): come si riscrive un importo in un campo."""
    return "" if centesimi == 0 else euro(centesimi).replace(" €", "")


def centesimi_da(s):
    """Importo scritto a mano: «1000», «1.000», «1.000,50», «1000.50», «250 €», «€ 30,5». None se non è un importo."""
    t = re.sub(r"[€\s]|eur(o)?", "", s or "", flags=re.I)
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")  # 1.000 = mille
    if not re.fullmatch(r"-?\d+(\.\d{0,2})?", t):
        return None
    return round(float(t) * 100)
