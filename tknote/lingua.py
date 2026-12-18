"""Lingua del programma. I testi nel codice sono in italiano: T("Salva") dà la traduzione di lingue.py.

    T(":salva: Salva\\tCtrl+S")      icona, scorciatoia, spazi e puntini finali restano fuori dalla traduzione
    T("Pagina {0} di {1}", 3, 10)    con argomenti il testo è un modello per str.format

Una traduzione che manca resta in italiano (tests/prova_lingue.py le elenca). La lingua si legge all'avvio.
I testi che finiscono nei dati (note, conti, schede, Drive, messaggi a tk-clienti e al telefono) restano in italiano:
si traducono solo quando si mostrano."""
import json
import os
import re

# italiano sempre in fondo all'elenco
LINGUE = (("en", "English"), ("fr", "Français"), ("es", "Español"), ("ru", "Русский"), ("zh", "中文"),
          ("it", "Italiano"))
CODICI = tuple(c for c, _ in LINGUE)
PAYPAL = {"en": "en_US", "fr": "fr_FR", "es": "es_ES", "ru": "ru_RU", "zh": "zh_CN", "it": "it_IT"}
QT = {"en": "en_GB", "fr": "fr_FR", "es": "es_ES", "ru": "ru_RU", "zh": "zh_CN", "it": "it_IT"}
_PEZZI = re.compile(r"^(\s*(?::\w+: ?)?\s*)(.*?)((?: \((?:Ctrl|⌘)\+[^)]*\)|\t.*)?\s*)$", re.S)


def _file_impostazioni():
    from tknote.util import data_dir
    return os.path.join(data_dir(), "impostazioni.json")


def _leggi():
    try:
        with open(_file_impostazioni(), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _scrivi(codice):
    """La scelta nel file delle impostazioni (lo stesso di util.Settings)."""
    from tknote.util import Settings
    Settings().setValue("lingua", codice)


def di_sistema():
    """Prima lingua di Windows (o del Mac, o di Linux) fra quelle disponibili; altrimenti inglese."""
    from PySide6.QtCore import QLocale
    for nome in QLocale.system().uiLanguages():
        codice = nome.replace("_", "-").split("-")[0].lower()
        if codice in CODICI:
            return codice
    return "en"


def scelta():
    """«auto» oppure il codice scelto. Chi usava già tk-note prima delle traduzioni resta in italiano."""
    d = _leggi()
    v = d.get("lingua", "")
    if v != "auto" and v not in CODICI:
        v = "it" if d.get("welcome_ok") else "auto"
        try:
            _scrivi(v)
        except Exception:  # noqa: BLE001
            pass
    return v


def scegli(codice):
    _scrivi(codice)


def effettiva(codice):
    return di_sistema() if codice == "auto" else codice


def _iniziale():
    prova = os.environ.get("TKNOTE_LINGUA", "")  # collaudi
    if prova in CODICI:
        return prova
    try:
        return effettiva(scelta())
    except Exception:  # noqa: BLE001
        return "it"


LINGUA = _iniziale()


def _catalogo(codice):
    if codice == "it":
        return {}
    from tknote.lingue import ORDINE, TESTI
    i = ORDINE.index(codice)
    return {it: voci[i] for it, voci in TESTI.items()}


_TESTI = _catalogo(LINGUA)


def cerca(testo, catalogo):
    """Traduzione di `testo`, None se manca."""
    if testo in catalogo:
        return catalogo[testo]
    prima, nucleo, dopo = _PEZZI.match(testo).groups()
    if nucleo in catalogo:
        return prima + catalogo[nucleo] + dopo
    if nucleo.endswith("…") and nucleo[:-1] in catalogo:
        return prima + catalogo[nucleo[:-1]] + "…" + dopo
    return None


def T(testo, *valori):
    if LINGUA != "it":
        testo = cerca(testo, _TESTI) or testo
    return testo.format(*valori) if valori else testo


def mostra(testo):
    """Un testo che viene dai dati (nome di un campo, intestazione salvata in italiano): tradotto se lo conosciamo,
    altrimenti com'è. Non va in tests/prova_lingue.py: il testo non è scritto nel codice."""
    if LINGUA == "it" or not testo:
        return testo
    return cerca(testo, _TESTI) or testo


def in_lingua(testo, codice):
    """Un testo in una lingua diversa da quella in uso."""
    return cerca(testo, _catalogo(codice)) or testo


def _locale():
    from PySide6.QtCore import QLocale
    return QLocale(QT[LINGUA])


def mese(n, lungo=False):
    """Nome del mese n (1-12) nella lingua del programma, come si scrive dopo il giorno («5 dicembre»)."""
    from PySide6.QtCore import QLocale
    f = QLocale.FormatType.LongFormat if lungo else QLocale.FormatType.ShortFormat
    return _locale().monthName(n, f).rstrip(".") if LINGUA != "zh" else f"{n}月"


def mese_da_solo(n):
    """Nome del mese da solo, per i titoli dei calendari («Dicembre 2026»)."""
    from PySide6.QtCore import QLocale
    t = _locale().standaloneMonthName(n, QLocale.FormatType.LongFormat)
    return t[:1].upper() + t[1:]


def giorno_settimana(i, lungo=True):
    """Nome del giorno: i = 0 lunedì … 6 domenica (come date.weekday())."""
    from PySide6.QtCore import QLocale
    f = QLocale.FormatType.LongFormat if lungo else QLocale.FormatType.ShortFormat
    return _locale().dayName(i + 1, f)


def giorno_mese(d, anno=False, settimana=False):
    """«5 dic», «5 dic 2026», «venerdì 5 dicembre» nella lingua del programma (d = date o datetime)."""
    if LINGUA == "zh":
        t = (f"{d.year}年" if anno else "") + f"{d.month}月{d.day}日"
        return (giorno_settimana(d.weekday()) + " " + t) if settimana else t
    if settimana:
        m = mese(d.month, True)
        t = f"{d.day} {m}"
        if LINGUA == "es":
            t = f"{d.day} de {m}"
        return giorno_settimana(d.weekday()) + (", " if LINGUA in ("en", "ru") else " ") + t + \
            (f" {d.year}" if anno else "")
    t = f"{d.day} {mese(d.month)}"
    return t + (f" {d.year}" if anno else "")


def data(giorno=None):
    """Data breve come si scrive nella lingua del programma (giorno = date, datetime o time.struct_time)."""
    import time
    from datetime import date
    if giorno is None:
        giorno = time.localtime()
    elif isinstance(giorno, date):
        giorno = giorno.timetuple()
    return time.strftime({"en": "%d %b %Y", "zh": "%Y-%m-%d", "ru": "%d.%m.%Y"}.get(LINGUA, "%d/%m/%Y"), giorno)


def decimale(testo):
    """Virgola o punto nei numeri già scritti col punto."""
    return testo if LINGUA in ("en", "zh") else testo.replace(".", ",")


_NOTI = {}


def noti(*testi):
    """Elenco dei testi che arrivano dai dati (nomi dei campi delle schede, intestazioni dei conti…) e che mostra()
    sa tradurre: tests/prova_lingue.py controlla che ognuno abbia la traduzione."""
    _NOTI.update(dict.fromkeys(testi))
    return testi


def originale(testo):
    """Il contrario di mostra(): «Number plate» scritto dall'utente → «Targa», il nome che sta nei dati e che capiscono
    anche tk-clienti e il telefono. Un nome che non conosciamo resta com'è."""
    if LINGUA == "it" or not testo:
        return testo
    t = testo.strip().lower()
    return next((x for x in _NOTI if mostra(x).lower() == t), testo)


def plurale(n, uno, tanti):
    """«1 nota», «3 note». Nel catalogo la voce è «nota|note», con le forme di ogni lingua separate da «|»:
    due in inglese, francese e spagnolo, tre in russo (1, 2-4, 5), una in cinese."""
    forme = [uno, tanti]
    if LINGUA != "it":
        forme = (_TESTI.get(f"{uno}|{tanti}") or f"{uno}|{tanti}").split("|")
    if len(forme) == 1:
        i = 0
    elif len(forme) == 3:
        i = 0 if n % 10 == 1 and n % 100 != 11 else 1 if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else 2
    else:
        i = 0 if n == 1 or (n == 0 and LINGUA == "fr") else 1
    return f"{n} {forme[i]}"


def formato_data(prima="", ora=False):
    """Il formato di QDateEdit: «venerdì 5 dicembre 2026» nella lingua del programma, con una scritta davanti."""
    f = {"zh": "yyyy年M月d日 dddd", "ru": "dddd, d MMMM yyyy", "en": "dddd, d MMMM yyyy",
         "es": "dddd d 'de' MMMM 'de' yyyy"}.get(LINGUA, "dddd d MMMM yyyy")
    if ora:
        f += "   HH:mm"
    return "'" + prima.replace("'", "''") + "' " + f if prima else f


def formato_data_breve():
    """Come data(), per QDateEdit."""
    return {"en": "dd MMM yyyy", "zh": "yyyy-MM-dd", "ru": "dd.MM.yyyy"}.get(LINGUA, "dd/MM/yyyy")
