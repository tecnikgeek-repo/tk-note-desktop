"""Telefoni, email, indirizzi e siti scritti dentro una nota. Gemello di lib/dati/collegamenti.dart del telefono:
stesse espressioni, così la stessa nota mostra gli stessi collegamenti ovunque."""
import re
import urllib.parse
from tknote.lingua import T

TELEFONO, EMAIL, INDIRIZZO, SITO = "telefono", "email", "indirizzo", "sito"
AZIONI = {TELEFONO: T("Chiama"), EMAIL: T("Scrivi"), INDIRIZZO: T("Apri la mappa"), SITO: T("Apri il sito")}
ICONE = {TELEFONO: "telefono", EMAIL: "posta", INDIRIZZO: "mappa", SITO: "sito"}

_A = re.ASCII  # in Dart \w è solo ASCII: le lettere accentate sono scritte a parte (À-ÿ)


class Collegamento:
    def __init__(self, tipo, inizio, fine, testo):
        self.tipo, self.inizio, self.fine, self.testo = tipo, inizio, fine, testo

    @property
    def url(self):
        if self.tipo == TELEFONO:
            return "tel:" + re.sub(r"[^\d+]", "", self.testo)
        if self.tipo == EMAIL:
            return "mailto:" + self.testo
        if self.tipo == INDIRIZZO:
            return url_mappa(self.testo)
        return self.testo if re.match(r"^https?://", self.testo, re.I) else "https://" + self.testo


def url_mappa(indirizzo):
    q = urllib.parse.urlencode({"api": "1", "query": re.sub(r"\s+", " ", indirizzo)})
    return "https://www.google.com/maps/search/?" + q


_email = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+'-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}", _A)
_sito = re.compile(
    r"(?:https?://[^\s<>]+|www\.[^\s<>]+\.[^\s<>]+|(?<![\w.@-])[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\."
    r"(?:it|com|net|org|eu|info|biz|shop|store|app|dev|io)(?![\w.-]*\w)(?:/[^\s<>]*)?)", _A | re.I)
_telefono = re.compile(r"(?<![\w.,/+-])(?:\+|00)?\(?\d(?:[ \t./()-]{0,2}\d){5,14}(?![\w/-]|[.,]\d)", _A)
_data = re.compile(r"^\d{1,4}[ ./-]\d{1,2}[ ./-]\d{2,4}$", _A)
_codice = re.compile(
    r"(?:p\.?\s*iva|partita\s+iva|c\.?\s?f\.?|codice\s+fiscale|iban|conto|fattura|ordine|codice|cod\.?|matricola|"
    r"protocollo|sdi)(?:\s*(?:n\.?|n°|numero))?\s*[:#-]?\s*$", _A | re.I)

_particelle = "di|del|dello|della|dell'|dell’|dei|degli|delle|da|dal|dalla|san|santa|santo|e|la|lo|le|il|d'|d’|al|alla|ai"
_parola = r"[A-ZÀ-Ý][\wÀ-ÿ'’]*\.?"
_nome = f"(?:\\d{{1,2}}[ ]+)?(?:(?:{_particelle})[ ]*)*{_parola}(?:[ ]+(?:(?:{_particelle})[ ]*)*{_parola}){{0,4}}"
_civico = r"(?:[ ]*,?[ ]*(?:n\.?[ ]*|n°[ ]*|civico[ ]+)?\d{1,4}(?!\d)(?:[ ]?/[ ]?[A-Za-z0-9]{1,3}|[A-Za-z](?![\wÀ-ÿ]))?)"
_citta = (f"(?:[ ]*[,–-]?[ ]*\\d{{5}}(?:[ ]+{_parola}(?:[ ]+(?:(?:{_particelle})[ ]*)*{_parola}){{0,3}})?"
          f"(?:[ ]*\\([A-Z]{{2}}\\))?"
          f"|[ ]*[,–-][ ]*{_parola}(?:[ ]+(?:(?:{_particelle})[ ]*)*{_parola}){{0,3}}(?:[ ]*\\([A-Z]{{2}}\\))?)")
_strade = (r"[Vv]ia|VIA|[Vv]iale|VIALE|[Vv]\.le|[Pp]iazza|PIAZZA|[Pp]\.zza|[Pp]iazzale|[Pp]iazzetta|[Cc]orso|CORSO|"
           r"[Cc]\.so|[Vv]ico|VICO|[Vv]icolo|[Tt]raversa|[Cc]ontrada|[Cc]\.da|[Ll]ungomare|[Ss]alita|[Cc]alata|"
           r"[Cc]ircumvallazione|[Ss]trada|[Ll]argo|[Rr]ione|[Bb]orgo|[Vv]ia(?:le)? privata")
_indirizzo = re.compile(f"(?<![\\wÀ-ÿ])(?:{_strade})[ ]+{_nome}(?:{_civico}{_citta}?)?", _A)
_minuscolo = re.compile(
    "(?<![\\wÀ-ÿ])(?:via|viale|piazza|piazzale|piazzetta|vico|vicolo|traversa|corso)[ ]+[a-zà-ÿ'’.]+"
    f"(?:[ ]+[a-zà-ÿ'’.]+){{0,3}}{_civico}{_citta}?", _A)
_non_strada = re.compile(
    r"^via[ ]+(?:e-?mail|mail|pec|sms|fax|telefono|whatsapp|web|internet|radio|posta|skype|da|di|il|lo|la|le|con|"
    r"per|alle|ore|entro)(?![\wÀ-ÿ])", _A | re.I)
_corso_di_studi = re.compile(r"^(?:corso|strada|largo|borgo|salita)[ ]+(?:di|da|per|del|della|e|al|alla)[ ]",
                             _A | re.I)


def _numero_valido(t, prima):
    if _data.search(t) or _codice.search(prima):
        return False
    attaccato = re.fullmatch(r"\d+", t) is not None
    c = re.sub(r"[^\d+]", "", t)
    if c.startswith("+") or c.startswith("00"):
        q = len(re.sub(r"^(\+|00)", "", c, count=1))
        return 8 <= q <= 15
    if c.startswith("3"):
        return len(c) in (9, 10)
    if c.startswith("0"):
        return 6 <= len(c) <= (10 if attaccato else 11)
    if re.match("^(800|803|840|848|892|895|899|199)", c):
        return 6 <= len(c) <= 10
    return False


def _strada(t, _):
    return not _non_strada.search(t) and not _corso_di_studi.search(t)


def trova_collegamenti(testo):
    """I collegamenti del testo, in ordine e senza sovrapposizioni."""
    out = []

    def prendi(rx, tipo, vale=None):
        for m in rx.finditer(testo):
            t = m.group(0)
            # la punteggiatura in fondo non fa parte del collegamento
            t = re.sub(r"""[.,;:!?)\]}'"»]+$""" if tipo == SITO else r"[ .,;:/(-]+$", "", t)
            i, f = m.start(), m.start() + len(t)
            if not t or any(i < c.fine and f > c.inizio for c in out):
                continue
            if vale and not vale(t, testo[max(0, i - 30):i]):
                continue
            out.append(Collegamento(tipo, i, f, t))

    prendi(_email, EMAIL)
    prendi(_sito, SITO)
    prendi(_indirizzo, INDIRIZZO, _strada)
    prendi(_minuscolo, INDIRIZZO, _strada)
    prendi(_telefono, TELEFONO, _numero_valido)
    out.sort(key=lambda c: c.inizio)
    return out
