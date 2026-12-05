"""Prove della coppia attraverso lo spazio Google (tk_coppia_nuvola.py, identico nei due programmi): gli stessi casi
di test/coppia_nuvola_test.dart delle app, più i campioni fra telefono e computer.
FILE IDENTICO in tk-clienti-desktop e tk-note-desktop.
Uso: python tests/test_coppia_nuvola.py [--campione percorso] (senza rete, senza finestre)."""
import json
import os
import shutil
import sys
import tempfile
import traceback
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from tkclienti import tk_coppia_nuvola as N  # noqa: E402
except ImportError:
    from tknote import tk_coppia_nuvola as N  # noqa: E402

CAMPIONI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "campioni")
FATTI, ERRORI = [], []
GIORNO = 24 * 3600 * 1000


def uguale(a, b, cosa=""):
    if a != b:
        raise AssertionError(f"{cosa}: atteso {b!r}, trovato {a!r}")


def prova(f):
    try:
        f()
        FATTI.append(f.__name__)
        print(f"OK   {f.__name__}")
    except Exception:  # noqa: BLE001
        ERRORI.append(f.__name__)
        print(f"ERRORE {f.__name__}\n{traceback.format_exc()}")
    return f


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"


class Spazio:
    def __init__(self):
        self.file = {}  # id → [nome, bytes, ms]
        self.n = 0
        self.caricati = 0
        self.ora = int(datetime(2026, 12, 5, 10).timestamp() * 1000)
        self.fermo = None

    def elenco_coppia(self):
        if self.fermo is not None:
            return self.fermo
        return [{"id": k, "name": v[0], "modifiedTime": _iso(v[2])} for k, v in self.file.items()
                if v[0].startswith(("presenza-", "coppia-"))]

    def leggi_coppia(self, f):
        return self.file[f["id"]][1]

    def carica_coppia(self, nome, dati, esistente=None):
        self.caricati += 1
        k = esistente["id"] if esistente else f"f{self.n}"
        self.n += 1
        self.file[k] = [nome, bytes(dati), self.ora]

    def elimina_coppia(self, f):
        return self.file.pop(f["id"], None) is not None

    @property
    def nomi(self):
        return [v[0] for v in self.file.values()]


class Memoria(dict):
    def value(self, k, d=None):
        return self.get(k, d)

    def setValue(self, k, v):  # noqa: N802
        self[k] = v


def disp(s, m, app, did, nome, versione="1.0.0"):
    return N.CoppiaNuvola(s, m, app, did, nome, "windows" if app == "tk-note" else "android", versione,
                          tempfile.mkdtemp(prefix="coppia-"), ora=lambda: s.ora)


@prova
def presenze_ognuno_vede_l_altra():
    s, mc, mn = Spazio(), Memoria(), Memoria()
    cl = disp(s, mc, "tk-clienti", "aaa", "Samsung SM-A536B")
    no = disp(s, mn, "tk-note", "bbb", "PC ufficio")
    cl.giro(lambda m: None)
    no.giro(lambda m: None)
    cl.giro(lambda m: None)
    uguale([p["nome"] for p in N.presenze(mc, s.ora)], ["PC ufficio"], "tk-clienti vede")
    uguale([p["nome"] for p in N.presenze(mn, s.ora)], ["Samsung SM-A536B"], "tk-note vede")
    uguale(set(s.nomi), {"presenza-tk-clienti-aaa.json", "presenza-tk-note-bbb.json"}, "file")
    uguale(N.descrivi_presenze(N.presenze(mc, s.ora), s.ora), "PC ufficio (oggi)", "descrizione")


@prova
def presenza_riscritta_solo_se_serve():
    s, m = Spazio(), Memoria()
    disp(s, m, "tk-clienti", "aaa", "iPhone").giro(lambda x: None)
    disp(s, m, "tk-clienti", "aaa", "iPhone").giro(lambda x: None)
    uguale(s.caricati, 1, "uguale")
    disp(s, m, "tk-clienti", "aaa", "iPhone", "1.0.1").giro(lambda x: None)
    uguale(s.caricati, 2, "versione nuova")
    s.ora += GIORNO
    disp(s, m, "tk-clienti", "aaa", "iPhone", "1.0.1").giro(lambda x: None)
    uguale(s.caricati, 3, "un giorno dopo")
    uguale(len([n for n in s.nomi if n.startswith("presenza-")]), 1, "un file solo")


@prova
def presenze_vecchie():
    s, mc = Spazio(), Memoria()
    disp(s, Memoria(), "tk-note", "vecchio", "PC vecchio").giro(lambda m: None)
    disp(s, mc, "tk-clienti", "tel", "iPhone").giro(lambda m: None)
    uguale(len(N.presenze(mc, s.ora)), 1, "prima")
    s.ora += 61 * GIORNO
    disp(s, mc, "tk-clienti", "tel", "iPhone").giro(lambda m: None)
    uguale(N.presenze(mc, s.ora), [], "dopo 61 giorni")
    disp(s, Memoria(), "tk-note", "nuovo", "PC nuovo").giro(lambda m: None)
    uguale("presenza-tk-note-vecchio.json" in s.nomi, False, "tolta dalla sua app")


@prova
def messaggio_col_pdf():
    s = Spazio()
    cl = disp(s, Memoria(), "tk-clienti", "tel", "iPhone")
    d = tempfile.mkdtemp()
    pdf = os.path.join(d, "Preventivo-2026-001.pdf")
    contenuto = bytes(i % 251 for i in range(5000))
    with open(pdf, "wb") as fh:
        fh.write(contenuto)
    cl.manda({"cosa": "documento", "cliente": json.dumps({"uid": "u1", "nome": "Mario Rossi"}),
              "nome": "Preventivo-2026-001.pdf", "percorso": pdf}, pdf)
    uguale(len([n for n in s.nomi if n.startswith("coppia-tk-note-")]), 2, "json + pdf")
    arrivati, letto = [], {}
    mn = Memoria()

    def esegui(m):
        arrivati.append(m)
        with open(m["percorso"], "rb") as fh:
            letto["b"] = fh.read()
    uguale(disp(s, mn, "tk-note", "pc", "PC ufficio").giro(esegui), 1, "eseguiti")
    m = arrivati[0]
    uguale((m["cosa"], m["da"], m["a"], m["dispositivo"], m["pdf"]),
           ("documento", "tk-clienti", "tk-note", "iPhone", "1"), "campi")
    uguale(json.loads(m["cliente"])["uid"], "u1", "cliente")
    uguale(letto["b"], contenuto, "PDF intero")
    uguale(os.path.exists(m["percorso"]), False, "temporaneo tolto")
    uguale([n for n in s.nomi if n.startswith("coppia-")], [], "file spariti")
    uguale(disp(s, mn, "tk-note", "pc", "PC ufficio").giro(arrivati.append), 0, "non due volte")
    shutil.rmtree(d, ignore_errors=True)


@prova
def due_dispositivi_uno_solo_esegue():
    s = Spazio()
    disp(s, Memoria(), "tk-note", "pc", "PC").manda({"cosa": "preventivo", "cliente": "{}"})
    visto = s.elenco_coppia()
    volte = []
    disp(s, Memoria(), "tk-clienti", "a", "A").giro(volte.append)
    s.fermo = visto
    disp(s, Memoria(), "tk-clienti", "b", "B").giro(volte.append)
    uguale(len(volte), 1, "eseguito")


@prova
def altre_app_vecchi_e_futuri():
    s = Spazio()
    disp(s, Memoria(), "tk-clienti", "tel", "iPhone").manda({"cosa": "cliente", "cliente": "{}"})
    volte = []
    disp(s, Memoria(), "tk-clienti", "tel2", "iPad").giro(volte.append)
    uguale(volte, [], "non è per me")
    uguale(len([n for n in s.nomi if n.startswith("coppia-tk-note-")]), 1, "intatto")
    s.file["futuro"] = ["coppia-tk-note-ffff.json", json.dumps({"formato": "2"}).encode(), s.ora]
    s.ora += 31 * GIORNO
    s.file["futuro2"] = ["coppia-tk-note-eeee.json", json.dumps({"formato": "2"}).encode(), s.ora]
    s.file["orfano"] = ["coppia-tk-note-dddd.pdf", b"123", s.ora - 2 * GIORNO]
    disp(s, Memoria(), "tk-note", "pc", "PC").giro(volte.append)
    uguale(volte, [], "niente eseguito")
    uguale([n for n in s.nomi if n.startswith("coppia-")], ["coppia-tk-note-eeee.json"], "resta solo il futuro")


@prova
def errore_non_blocca():
    s = Spazio()
    cl = disp(s, Memoria(), "tk-clienti", "tel", "iPhone")
    cl.manda({"cosa": "conto", "titolo": "uno"})
    s.ora += 1000
    cl.manda({"cosa": "conto", "titolo": "due"})
    titoli = []

    def esegui(m):
        if m["titolo"] == "uno":
            raise RuntimeError("guasto")
        titoli.append(m["titolo"])
    uguale(disp(s, Memoria(), "tk-note", "pc", "PC").giro(esegui), 1, "eseguiti")
    uguale(titoli, ["due"], "il secondo arriva")
    uguale([n for n in s.nomi if n.startswith("coppia-")], [], "file spariti")


@prova
def svuota_solo_i_miei():
    s, mc = Spazio(), Memoria()
    cl = disp(s, mc, "tk-clienti", "tel", "iPhone")
    no = disp(s, Memoria(), "tk-note", "pc", "PC")
    cl.giro(lambda m: None)
    no.giro(lambda m: None)
    no.manda({"cosa": "cliente"})
    cl.manda({"cosa": "cliente"})
    s.file["dati"] = ["dati-pc.json", b"1", s.ora]
    s.file["clienti"] = ["clienti-dati-tel.json", b"1", s.ora]
    cl.togli_presenza()
    uguale("presenza-tk-clienti-tel.json" in s.nomi, False, "presenza tolta")
    cl.svuota()
    uguale([n for n in s.nomi if n.startswith("coppia-tk-clienti-")], [], "messaggi per me tolti")
    uguale(len([n for n in s.nomi if n.startswith("coppia-tk-note-")]), 1, "quelli per tk-note restano")
    uguale({"presenza-tk-note-pc.json", "dati-pc.json", "clienti-dati-tel.json"} <= set(s.nomi), True, "altri intatti")


@prova
def ultimo_mandato_e_ricevuto():
    m = Memoria()
    uguale(N.ricordo(m, "coppia_mandato"), None, "vuoto")
    N.ricorda(m, "coppia_mandato", "PDF di Mario\nRossi", 123)
    uguale(N.ricordo(m, "coppia_mandato"), ("PDF di Mario Rossi", 123), "ricordo")
    uguale(N.quando_fa(int(datetime(2026, 12, 3, 23).timestamp() * 1000),
                       int(datetime(2026, 12, 5, 1).timestamp() * 1000)), "2 giorni fa", "quando")
    uguale(N.ms("2026-12-05T10:00:00.123Z"), int(datetime(2026, 12, 5, 10, tzinfo=timezone.utc).timestamp() * 1000)
           + 123, "data di Drive")


@prova
def lo_sapevi():
    m, g = Memoria(), GIORNO
    uguale(N.sapevi_da_mostrare(m, False, 1000), False, "primo avvio: no, segna l'inizio")
    uguale(N.sapevi_da_mostrare(m, False, 1000 + 2 * g), False, "dopo 2 giorni: no")
    uguale(N.sapevi_da_mostrare(m, True, 1000 + 3 * g), False, "l'altra c'è: no")
    uguale(N.sapevi_da_mostrare(m, False, 1000 + 3 * g), True, "dopo 3 giorni: sì")
    N.sapevi_chiuso(m, ora=1000 + 4 * g)
    uguale(N.sapevi_da_mostrare(m, False, 1000 + 20 * g), False, "chiuso: non prima di 30 giorni")
    uguale(N.sapevi_da_mostrare(m, False, 1000 + 34 * g), True, "promemoria dopo 30 giorni")
    N.sapevi_chiuso(m, ora=1000 + 35 * g)
    uguale(N.sapevi_da_mostrare(m, False, 1000 + 400 * g), False, "chiuso due volte: mai più")
    m2 = Memoria()
    N.sapevi_da_mostrare(m2, False, 1000)
    N.sapevi_chiuso(m2, mai=True, ora=2000)
    uguale(N.sapevi_da_mostrare(m2, False, 1000 + 400 * g), False, "Non mostrarlo più")


@prova
def rubrica_clienti_da_soli():
    """Come la prova Dart: i clienti passano, si legano, quelli cancellati non tornano (anche su un altro dispositivo)."""
    s, mc, mn = Spazio(), Memoria(), Memoria()
    clienti = [{"uid": "c1", "rif": "", "nome": "Mario Rossi", "telefono": "333", "email": "", "indirizzo": ""}]
    cartelle = [{"uid": "n1", "rif": "", "nome": "Anna Bianchi", "telefono": "", "email": "", "indirizzo": "Via Roma 1"}]

    def rubrica(mie):
        def arriva(x, nuovo):
            c = next((m for m in mie if m["uid"] == x["rif"] or m["rif"] == x["uid"]), None)
            if c is not None:
                c["rif"] = x["uid"]
            elif nuovo:
                mie.append({**x, "uid": "nuovo-" + x["uid"], "rif": x["uid"]})
        return (lambda: mie), arriva

    def giro(app, mem=None, did=None):
        s.ora += 60000
        mie = clienti if app == "tk-clienti" else cartelle
        disp(s, mem or (mc if app == "tk-clienti" else mn), app, did or app, app).giro(lambda m: None, rubrica(mie))

    for app in ("tk-clienti", "tk-note", "tk-clienti", "tk-note"):
        giro(app)
    uguale([c["nome"] for c in cartelle], ["Anna Bianchi", "Mario Rossi"], "cartelle")
    uguale([c["nome"] for c in clienti], ["Mario Rossi", "Anna Bianchi"], "clienti")
    uguale(clienti[-1]["indirizzo"], "Via Roma 1", "indirizzo")
    uguale((cartelle[-1]["rif"], clienti[0]["rif"]), ("c1", "nuovo-c1"), "legami")
    giro("tk-clienti")
    giro("tk-note")
    uguale((len(cartelle), len(clienti)), (2, 2), "niente doppioni")
    clienti.pop()
    giro("tk-clienti")
    cartelle[0]["telefono"] = "081"
    giro("tk-note")
    giro("tk-clienti")
    uguale([c["nome"] for c in clienti], ["Mario Rossi"], "cancellato non torna")
    giro("tk-clienti", Memoria(), "altro")
    uguale([c["nome"] for c in clienti], ["Mario Rossi"], "nemmeno su un altro dispositivo")
    uguale({n for n in s.nomi if n.startswith("coppia-rubrica-")},
           {"coppia-rubrica-tk-clienti.json", "coppia-rubrica-tk-note.json"}, "file")


@prova
def campione_dal_telefono():
    """Il campione scritto dall'app (coppia_nuvola_test.dart): presenza e messaggio si leggono e si eseguono."""
    f = os.path.join(CAMPIONI, "coppia-dal-telefono.json")
    if not os.path.exists(f):
        print("     (manca il campione del telefono: si salta)")
        return
    with open(f, encoding="utf-8") as fh:
        j = json.load(fh)
    p = N.presenza_da(j["presenza"])
    uguale(p["app"], "tk-clienti", "app")
    m = j["messaggio"]
    uguale((m["formato"], m["da"], m["a"]), ("1", "tk-clienti", "tk-note"), "messaggio")
    s, mem = Spazio(), Memoria()
    s.file["p"] = ["presenza-tk-clienti-tel.json", json.dumps(j["presenza"]).encode(), s.ora]
    s.file["m"] = [f"coppia-tk-note-{m['id']}.json", json.dumps(m).encode(), s.ora]
    arrivati = []
    disp(s, mem, "tk-note", "pc", "PC").giro(arrivati.append)
    uguale(arrivati[0]["cosa"], m["cosa"], "eseguito")
    uguale(json.loads(arrivati[0]["cliente"])["nome"], json.loads(m["cliente"])["nome"], "cliente")
    uguale(N.presenze(mem, p["quando"])[0]["nome"], p["nome"], "presenza")


def campione(dove):
    """Il campione per l'app: presenza di tk-note e un messaggio «preventivo» per tk-clienti."""
    s = Spazio()
    no = disp(s, Memoria(), "tk-note", "pc", "PC UFFICIO", "1.4.0")
    no.giro(lambda m: None)
    no.manda({"cosa": "preventivo", "cliente": json.dumps({"uid": "cart1", "rif": "c0ffee", "nome": "Mario Rossi",
                                                          "telefono": "333 1234567", "email": "", "indirizzo": ""},
                                                         ensure_ascii=False)})

    def leggi(inizio):
        return json.loads(next(v[1] for v in s.file.values() if v[0].startswith(inizio)).decode("utf-8"))
    with open(dove, "w", encoding="utf-8") as fh:
        json.dump({"presenza": leggi("presenza-tk-note-"), "messaggio": leggi("coppia-tk-clienti-")}, fh,
                  ensure_ascii=False, indent=2)
    print("campione scritto:", dove)


if __name__ == "__main__":
    if "--campione" in sys.argv:
        campione(sys.argv[sys.argv.index("--campione") + 1])
    print(f"\n{len(FATTI)} prove riuscite, {len(ERRORI)} fallite")
    sys.exit(1 if ERRORI else 0)
