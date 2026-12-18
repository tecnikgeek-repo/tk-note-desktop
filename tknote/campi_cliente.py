"""Gli altri dati del cliente, oltre ai contatti: per un'officina Vettura, Targa, Km; per altri settori quello che
serve. Stanno nella cartella del cliente come righe «Nome: valore», viaggiano con la sincronizzazione e con la
rubrica della coppia (campo "campi", uguale in tk-clienti). Porting di lib/dati/campi_cliente.dart: stesse regole.

E l'intestazione dell'attività (nome, indirizzo, P. IVA…) stampata sulle schede: la stessa di tk-clienti, passa da
sola fra le due app e fra i dispositivi con la rubrica della coppia (vince la più recente)."""
import json
import time

from tknote.scheda import Campo
from tknote.tk_coppia_nuvola import CAMPI_INTESTAZIONE
from tknote.lingua import T


def leggi_campi(testo):
    """«Targa: AB123CD\\nKm: 125.000» → [Campo('Targa','AB123CD'), Campo('Km','125.000')]."""
    l = []
    for r in (testo or "").split("\n"):
        if not r.strip():
            continue
        if ":" in r:
            k = r.index(":")
            l.append(Campo(r[:k].strip(), r[k + 1:].strip()))
        else:
            l.append(Campo(r.strip()))
    return l


def _pulito(s):
    return (s or "").replace("\n", " ").strip()


def scrivi_campi(campi):
    """I campi in testo; i nomi vuoti si tolgono, i valori vuoti restano (il nome dice cosa chiedere)."""
    return "\n".join(f"{_pulito(c.nome).replace(':', ' ')}: {_pulito(c.valore)}" for c in campi if _pulito(c.nome))


def _chiave(s):
    return " ".join((s or "").lower().split())


def completa_campi(miei, arrivati):
    """I dati arrivati dall'altra app riempiono solo quello che qui manca o è vuoto."""
    l = leggi_campi(miei)
    for a in leggi_campi(arrivati):
        c = next((x for x in l if _chiave(x.nome) == _chiave(a.nome)), None)
        if c is None:
            l.append(Campo(a.nome, a.valore))
        elif not c.valore.strip():
            c.valore = a.valore
    return scrivi_campi(l)


def aggiorna_campi(miei, nuovi):
    """I valori nuovi (es. dall'accettazione: i km cambiano) sostituiscono quelli di prima; i vuoti non cancellano."""
    l = leggi_campi(miei)
    for n in nuovi:
        if not n.valore.strip():
            continue
        c = next((x for x in l if _chiave(x.nome) == _chiave(n.nome)), None)
        if c is None:
            l.append(Campo(n.nome, n.valore.strip()))
        else:
            c.valore = n.valore.strip()
    return scrivi_campi(l)


# ── le vetture del cliente (in generale gli oggetti su cui si lavora: vettura, caldaia, telefono…) ──
# Un cliente può averne più d'una: nel campo "campi" della cartella ogni vettura è un gruppo di righe «Nome: valore»,
# separato dagli altri da una riga vuota. Restano nascoste: si scelgono (o si aggiungono) nell'accettazione.
# Una vettura si riconosce dal primo valore scritto (la targa): stessa targa = stessa vettura, anche fra le due app.

def leggi_mezzi(testo):
    """«Targa: AB123CD\\nKm: 1\\n\\nTarga: CD456EF» → due vetture. Quelle senza nessun valore si tolgono."""
    import re
    l = []
    for blocco in re.split(r"\n\s*\n", (testo or "").replace("\r", "")):
        m = leggi_campi(blocco)
        if any(c.valore.strip() for c in m):
            l.append(m)
    return l


def scrivi_mezzi(mezzi):
    return "\n\n".join(scrivi_campi(m) for m in mezzi if any(c.valore.strip() for c in m))


def chiave_mezzo(m):
    """Il primo valore scritto, senza spazi, punti e trattini («AB 123 CD» = «ab123cd»)."""
    import re
    v = next((c.valore for c in m if c.valore.strip()), "")
    return re.sub(r"[\s.\-]", "", v.lower())


def nome_mezzo(m):
    """«AB123CD · Fiat Panda»: i primi due valori scritti."""
    return " · ".join([c.valore.strip() for c in m if c.valore.strip()][:2])


def unisci_mezzi(miei, arrivati, vince_arrivato):
    """Le vetture arrivate dall'altra app: quelle nuove si aggiungono; per quelle che ci sono già (stessa targa)
    vince_arrivato = i valori arrivati sostituiscono (più recenti), altrimenti riempiono solo i vuoti."""
    l = leggi_mezzi(miei)
    for a in leggi_mezzi(arrivati):
        i = next((k for k, m in enumerate(l) if chiave_mezzo(m) == chiave_mezzo(a)), -1)
        if i < 0:
            l.append(a)
        else:
            t = aggiorna_campi(scrivi_campi(l[i]), a) if vince_arrivato else completa_campi(scrivi_campi(l[i]), scrivi_campi(a))
            l[i] = leggi_campi(t)
    return scrivi_mezzi(l)


def salva_mezzo(testo, indice, nuovo):
    """L'accettazione salva la vettura: indice = quella scelta (i valori nuovi sostituiscono), None = nuova (se la
    targa c'è già, si aggiorna quella)."""
    l = leggi_mezzi(testo)
    i = indice if indice is not None and 0 <= indice < len(l) else -1
    if i < 0 and chiave_mezzo(nuovo):
        i = next((k for k, m in enumerate(l) if chiave_mezzo(m) == chiave_mezzo(nuovo)), -1)
    if i < 0:
        l.append([Campo(c.nome, c.valore.strip()) for c in nuovo])
    else:
        l[i] = leggi_campi(aggiorna_campi(scrivi_campi(l[i]), nuovo))
    return scrivi_mezzi(l)


# ── intestazione dell'attività ──

def leggi_intestazione(imp):
    try:
        j = json.loads(str(imp.value("intestazione", "") or "{}"))
    except ValueError:
        j = {}
    if not isinstance(j, dict):
        j = {}
    return {k: str(j.get(k) or "").strip() for k in (*CAMPI_INTESTAZIONE, "agg")}


def salva_intestazione(imp, i):
    """Senza "agg" è una modifica fatta qui adesso."""
    agg = str(i.get("agg") or "") or str(int(time.time() * 1000))
    imp.setValue("intestazione", json.dumps({**{k: str(i.get(k) or "").strip() for k in CAMPI_INTESTAZIONE},
                                             "agg": agg}, ensure_ascii=False))


def righe_intestazione(i):
    """(nome, righe) da stampare: indirizzo, P. IVA, contatti. Tutto vuoto = niente intestazione."""
    v = lambda k: str(i.get(k) or "").strip()  # noqa: E731
    luogo = " ".join(x for x in (v("cap"), v("citta"), f"({v('provincia')})" if v("provincia") else "") if x)
    fiscali = " · ".join(x for x in (T("P. IVA {0}", v('piva')) if v("piva") else "",
                                     f"C.F. {v('codiceFiscale')}" if v("codiceFiscale") and v("codiceFiscale") != v("piva")
                                     else "") if x)
    contatti = " · ".join(x for x in (T("Tel. {0}", v('telefono')) if v("telefono") else "", v("email"), v("sito")) if x)
    righe = [", ".join(x for x in (v("indirizzo"), luogo) if x), fiscali, contatti, T("PEC {0}", v('pec')) if v("pec") else ""]
    return v("ragioneSociale"), [r for r in righe if r]


def dato_della_visita(nome):
    """I dati che cambiano a ogni visita (i km): scegliendo la vettura non si ripropongono, si riscrivono."""
    import re
    return bool(re.fullmatch(r"km|chilometri|chilometraggio|ore|ore motore|contaore", (nome or "").strip(), re.I))
