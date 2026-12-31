"""Prove del motore di tk-note (dati + sincronizzazione) senza rete: due dispositivi e una nuvola finta in memoria.
Uso: python tests/test_core.py  (esce con 1 se qualcosa non va)."""
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tknote import dati  # noqa: E402
from tknote.dati import Archivio, Cartella, Nota, RigaLista, apri_database  # noqa: E402
from tknote.sincro import FileNuvola, Frase, Sincronizzatore  # noqa: E402

ERRORI = []


def ok(cond, testo):
    print(("OK   " if cond else "NO   ") + testo)
    if not cond:
        ERRORI.append(testo)


class NuvolaFinta:
    def __init__(self):
        self.f = {}  # nome -> (id, bytes, quando)
        self.n = 0

    def elenco(self):
        return [FileNuvola(i, nome, q) for nome, (i, _, q) in self.f.items()]

    def leggi_testo(self, f):
        return self.f[f.nome][1].decode("utf-8")

    def scarica(self, f, dest):
        open(dest, "wb").write(self.f[f.nome][1])

    def carica(self, nome, percorso, esistente=None):
        self.n += 1
        self.f[nome] = (esistente.id if esistente else f"id{self.n}", open(percorso, "rb").read(),
                        datetime.now(timezone.utc))

    def elimina(self, f):
        self.f.pop(f.nome, None)


def dispositivo(base, nome):
    d = os.path.join(base, nome)
    os.makedirs(os.path.join(d, "tmp"))
    a = Archivio(apri_database(os.path.join(d, "tk_note.db")), os.path.join(d, "documenti"))
    a.ricarica()
    return a, os.path.join(d, "tmp")


def prova_archivia_scaduti():
    """Promemoria «una volta sola»: in Archivio finito il loro giorno; i ripetuti e quelli ripresi restano."""
    from datetime import timedelta
    base = tempfile.mkdtemp(prefix="tknote-arch-")
    try:
        a, _ = dispositivo(base, "x")
        ieri = int((datetime.now() - timedelta(days=1)).timestamp() * 1000)
        oggi = dati.adesso() + 60000
        passata = a.salva_nota(Nota(titolo="Dentista ieri", promemoria=ieri))
        passata.agg = ieri - 1000  # salvata prima del suo giorno
        a.scrivi_riga(passata)
        ripetuta = a.salva_nota(Nota(titolo="Ogni giorno", promemoria=ieri, ripeti=dati.GIORNO))
        ripetuta.agg = ieri - 1000
        a.scrivi_riga(ripetuta)
        di_oggi = a.salva_nota(Nota(titolo="Oggi", promemoria=oggi))
        ripresa = a.salva_nota(Nota(titolo="Ripresa dall'archivio", promemoria=ieri))  # agg = adesso
        ok(a.archivia_scaduti() == 1, "una sola nota va in Archivio")
        ok(passata.archiviata and not ripetuta.archiviata and not di_oggi.archiviata and not ripresa.archiviata,
           "solo quella di ieri «una volta sola»")
        ok(a.archivia_scaduti() == 0, "la seconda volta non fa nulla")
        g = datetime.now().date()
        ok(dati.cade_il(ripetuta, g) and dati.cade_il(di_oggi, g) and not dati.cade_il(passata, g),
           "«Oggi»: ripetuti compresi, non quelli di ieri")
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    base = tempfile.mkdtemp(prefix="tknote-test-")
    try:
        nuvola = NuvolaFinta()
        pc, tpc = dispositivo(base, "pc")
        tel, ttel = dispositivo(base, "tel")
        s_pc = lambda: Sincronizzatore(pc, nuvola, "aa11", tpc)
        s_tel = lambda: Sincronizzatore(tel, nuvola, "bb22", ttel)

        # 1. cartella cliente + nota + lista + documento sul PC → arrivano al telefono
        c = pc.salva_cartella(Cartella(nome="Rossi Mario", cliente=True, telefono="333 1234567"))
        sub = pc.salva_cartella(Cartella(nome="Preventivi", padre=c.id))
        pc.salva_nota(Nota(titolo="Chiamare", testo="Via Roma 12, Napoli", cartella=c.id))
        pc.salva_nota(Nota(lista=True, righe=[RigaLista("latte"), RigaLista("pane", True)]))
        f = os.path.join(base, "prev.pdf")
        open(f, "wb").write(b"%PDF-1.4 finto " * 100)
        doc = pc.aggiungi_documento(sub.id, "Preventivo.pdf", f)
        s = s_pc()
        s.esegui()
        ok(s.altri == 0, "primo invio: nessun altro dispositivo")
        ok("dati-aa11.json" in nuvola.f and f"doc-{doc.hash}" in nuvola.f, "file dati e documento online")
        s = s_tel()
        s.esegui()
        ok(s.altri == 1, "il telefono vede il PC")
        ok(len(tel.cartelle) == 2 and len(tel.note) == 2 and len(tel.documenti) == 1, "tutto arrivato al telefono")
        d2 = tel.documenti[0]
        ok(open(tel.file_di(d2), "rb").read() == open(f, "rb").read(), "documento identico")
        ok(tel.cartella(d2.cartella).nome == "Preventivi" and
           tel.cartella(tel.cartella(d2.cartella).padre).nome == "Rossi Mario", "sottocartelle rimesse a posto")
        lista = next(n for n in tel.note if n.lista)
        ok([(r.testo, r.fatta) for r in lista.righe] == [("latte", False), ("pane", True)], "righe della lista")

        # 2. modifica sul telefono → torna al PC; vale l'ultima
        n_tel = next(n for n in tel.note if n.titolo == "Chiamare")
        n_tel.testo = "Spostato a domani"
        tel.salva_nota(n_tel)
        s_tel().esegui()
        s_pc().esegui()
        ok(next(n for n in pc.note if n.titolo == "Chiamare").testo == "Spostato a domani", "modifica tornata al PC")

        # 3. eliminazione per sempre sul PC → sparisce dal telefono
        lp = next(n for n in pc.note if n.lista)
        pc.elimina(lp)
        s_pc().esegui()
        s_tel().esegui()
        ok(not any(n.lista for n in tel.tutte_note), "eliminata anche sul telefono")
        s_pc().esegui()
        ok(not any(n.lista for n in pc.tutte_note), "non ritorna sul PC")

        # 3b. schede preferite: passano, stesso nome = si aggiorna, eliminate spariscono, stanno nella copia
        from tknote.scheda import Modello
        mod = lambda nome, campi: Modello("-", nome, nome, campi, ["Codice", "Descrizione"])
        pc.salva_preferita(mod("Manutenzione auto", ["Targa", "Km", "Gomme"]))
        att = pc.salva_preferita(mod("Manutenzione attrezzatura", ["Macchina", "Matricola"]))
        s_pc().esegui()
        s_tel().esegui()
        ok([m.nome_scheda for m in tel.preferite] == ["Manutenzione attrezzatura", "Manutenzione auto"]
           and tel.preferite[1].campi == ["Targa", "Km", "Gomme"], "schede preferite arrivate al telefono")
        tel.salva_preferita(mod("manutenzione AUTO", ["Targa"]))
        s_tel().esegui()
        s_pc().esegui()
        ok(len(pc.preferite) == 2 and pc.preferite[1].campi == ["Targa"], "stesso nome = si aggiorna")
        pc.ricarica()
        ok(len(pc.preferite) == 2, "restano riaprendo il programma")
        pc.elimina_preferita(att.id)
        for giro in (s_pc, s_tel, s_pc):
            giro().esegui()
        ok(len(pc.preferite) == len(tel.preferite) == 1, "eliminata dappertutto, non ritorna")
        nuvola.f["dati-vecchio.json"] = ("vecchio", json.dumps({"app": "tk-note", "formato": 1, "cartelle": [], "note": [],
                                                    "documenti": [], "eliminati": {}}).encode(), nuvola.f["dati-aa11.json"][2])
        s_pc().esegui()
        ok(len(pc.preferite) == 1, "una versione che non le conosce non le tocca")
        del nuvola.f["dati-vecchio.json"]
        copia = os.path.join(base, "pref.zip")
        tel.crea_copia(copia)
        altro, _ = dispositivo(base, "altro")
        altro.ripristina_copia(copia)
        ok([m.campi for m in altro.preferite] == [["Targa"]], "preferite nella copia di sicurezza")

        # 4. documento cambiato su tutti e due: si tengono entrambe le versioni
        open(pc.file_di(pc.documenti[0]), "wb").write(b"versione PC")
        pc.controlla_documenti()
        dt = tel.documenti[0]
        open(tel.file_di(dt), "wb").write(b"versione telefono")
        tel.controlla_documenti()
        s_pc().esegui()
        s_tel().esegui()
        s_pc().esegui()
        nomi = sorted(d.nome for d in tel.documenti)
        ok(nomi == ["Preventivo (altra versione).pdf", "Preventivo.pdf"], f"conflitto: due versioni ({nomi})")
        ok(sorted(d.nome for d in pc.documenti) == nomi, "stesse due versioni sul PC")

        # 4b. modificato più volte sul PC col telefono fermo: niente «altra versione» in più (segnalato da un cliente:
        # 4-5 Excel a ogni modifica). Il telefono resta indietro: non è una modifica sua, è solo vecchio
        prima = len(pc.documenti)
        dp = next(d for d in pc.documenti if d.nome == "Preventivo.pdf")
        for v in (b"v2", b"v3", b"v4", b"v5"):
            open(pc.file_di(dp), "wb").write(v)
            pc.controlla_documenti()
            s_pc().esegui()
        ok(len(pc.documenti) == prima, f"niente doppioni col telefono fermo ({len(pc.documenti)} invece di {prima})")
        s_tel().esegui()
        s_pc().esegui()
        dt = next(d for d in tel.documenti if d.nome == "Preventivo.pdf")
        ok(open(tel.file_di(dt), "rb").read() == b"v5" and len(tel.documenti) == prima and len(pc.documenti) == prima,
           "l'ultima versione arriva al telefono, senza doppioni")

        # 5. formato compatibile col telefono: chiavi e tipi del file dati
        j = json.loads(nuvola.f["dati-aa11.json"][1])
        ok(j["app"] == "tk-note" and j["formato"] == 1, "intestazione del file dati")
        n0 = j["note"][0]
        ok(isinstance(n0["righe"], str) and "id" not in n0 and isinstance(n0["lista"], int), "nota come sul telefono")
        ok(all("file" not in d and "hash_sync" not in d for d in j["documenti"]), "documenti senza campi locali")

        # 6. versione futura: non tocca niente
        nuvola.f["dati-zz99.json"] = ("idz", json.dumps({"app": "tk-note", "formato": 2}).encode(),
                                      datetime.now(timezone.utc))
        try:
            s_pc().esegui()
            ok(False, "versione futura rifiutata")
        except Frase:
            ok(True, "versione futura rifiutata")
        del nuvola.f["dati-zz99.json"]

        # 7. copia di sicurezza: crea e rimetti
        z = os.path.join(base, "copia.zip")
        pc.crea_copia(z)
        prima = (len(pc.cartelle), len(pc.note), len(pc.documenti))
        pc.salva_nota(Nota(titolo="dopo la copia"))
        pc.ripristina_copia(z)
        ok((len(pc.cartelle), len(pc.note), len(pc.documenti)) == prima, "copia rimessa")

        # 8. promemoria
        da = datetime(2026, 1, 31, 10, 0)
        ok(dati.prossima(datetime(2026, 1, 31, 9, 0), dati.MESE, da) == datetime(2026, 2, 28, 9, 0),
           "mese corto: ultimo giorno")
        ok(dati.prossima(datetime(2026, 1, 1, 9, 0), dati.MAI, da) is None, "una volta sola, già passata")

        # 9. coppia con tk-clienti: legame cartella ↔ cliente, arrivi da un altro dispositivo
        from tknote import coppia
        a, _ = dispositivo(base, "coppia")
        x = coppia.cartella_del_cliente(a, coppia.leggi_cliente_coppia(
            json.dumps({"uid": "cli1", "nome": "Gino Verdi", "telefono": "333 999"})))
        ok(x.rif_clienti == "cli1", "legame ricordato")
        ok(json.loads(coppia.cliente_coppia(x))["rif"] == "cli1", "il legame viaggia")
        y = coppia.cartella_del_cliente(a, coppia.leggi_cliente_coppia(json.dumps({"uid": "cli1", "nome": "Altro"})))
        ok(y.id == x.id and y.nome == "Gino Verdi", "ritrovata dal legame, il nome scritto qui resta")
        ok(Cartella.da_mappa({**x.mappa, "id": 0}).rif_clienti == "cli1", "il legame si sincronizza")
        # PDF e conto nella sottocartella scelta (es. «Pick up»); il conto porta anche il PDF
        pick = a.salva_cartella(Cartella(nome="Pick up", padre=x.id))
        ok([p for _, p in coppia.sottocartelle_di(a, x.id)] == ["Pick up"], "sottocartelle del cliente")

        def pdf_di_prova(n):
            p = os.path.join(base, n)
            with open(p, "wb") as fh:
                fh.write(b"%PDF-1.4 prova")
            return p
        cli = json.dumps({"uid": "cli1", "nome": "Gino Verdi"})
        c1, _, _ = coppia.esegui_arrivo(a, {"cosa": "documento", "cliente": cli, "percorso": pdf_di_prova("p1.pdf"),
                                            "nome": "Preventivo 7.pdf"}, 2, pick.id)
        c2, n2, t2 = coppia.esegui_arrivo(a, {"cosa": "conto", "cliente": cli, "titolo": "Preventivo 8", "importo": "12000",
                                              "percorso": pdf_di_prova("p2.pdf"), "nome": "Preventivo 8.pdf"}, 2, pick.id)
        ok(c1.id == pick.id and c2.id == pick.id and n2.cartella == pick.id and "e PDF" in t2, "arrivi nella sottocartella")
        ok(sorted(d.nome for d in a.documenti_in(pick.id)) == ["Preventivo 7.pdf", "Preventivo 8.pdf"]
           and not a.documenti_in(x.id), "i PDF nella sottocartella, col conto")
        c3, _, _ = coppia.esegui_arrivo(a, {"cosa": "documento", "cliente": cli, "percorso": pdf_di_prova("p3.pdf"),
                                            "nome": "Preventivo 9.pdf"}, 2)
        ok(c3.id == x.id, "senza scelta: nella cartella del cliente")
        # altri dati: i più recenti sostituiscono, i vecchi riempiono solo i vuoti, uguali = niente rimbalzi
        def arriva(campi, agg):
            return coppia.cartella_del_cliente(a, coppia.leggi_cliente_coppia(
                json.dumps({"uid": "cli1", "campi": campi, "agg": str(agg)})))
        z = arriva("Targa: CD456EF\nKm: 80.000", 1)
        ok(z.campi == "Targa: CD456EF\nKm: 80.000", "altri dati arrivati")
        z = arriva("Targa: CD 456 EF\nKm: 50.000\nColore: rosso", 1)
        ok(z.campi == "Targa: CD456EF\nKm: 80.000\nColore: rosso", "dati vecchi: riempiono solo i vuoti")
        z = arriva("Targa: CD456EF\nKm: 95.000", z.agg + 1000)
        ok(z.campi == "Targa: CD456EF\nKm: 95.000\nColore: rosso", "dati più recenti: i km nuovi arrivano")
        # le vetture viaggiano in «mezzi» (campi vuoto per le versioni di prima); una seconda si aggiunge
        m = json.loads(coppia.cliente_coppia(z))
        ok(m["campi"] == "" and m["mezzi"] == z.campi, "vetture in «mezzi»")
        z = coppia.cartella_del_cliente(a, coppia.leggi_cliente_coppia(json.dumps(
            {"uid": "cli1", "mezzi": "Targa: ZZ999ZZ\nModello: Fiat Panda", "agg": "1"})))
        ok(z.campi.endswith("\n\nTarga: ZZ999ZZ\nModello: Fiat Panda"), "seconda vettura aggiunta")
        prima = z.agg
        ok(arriva("Targa: CD456EF\nKm: 95.000", prima + 5000).agg == prima, "dati uguali: niente da salvare")
        ok(json.loads(coppia.cliente_coppia(z))["agg"] == str(z.agg), "l'ultima modifica viaggia")
        mem = {}

        class M:
            value = staticmethod(lambda k, d=None: mem.get(k, d))
            setValue = staticmethod(lambda k, v: mem.__setitem__(k, v))  # noqa: N815
        f2 = os.path.join(base, "coppia-x.pdf")
        open(f2, "wb").write(b"%PDF-1.4 x")
        cl = json.dumps({"uid": "cli1", "nome": "Gino Verdi"})
        coppia.arrivo_da_nuvola(a, M, {"cosa": "documento", "cliente": cl, "nome": "P-1.pdf", "percorso": f2,
                                       "dispositivo": "iPhone"})
        ok("P-1.pdf" in [d.nome for d in a.documenti_in(x.id)], "PDF arrivato nella cartella legata")
        ok(json.loads(mem["coppia_arrivo"])["testo"] == "Da tk-clienti (iPhone): Preventivo messo in «Gino Verdi»",
           "il riquadro lo dice")
        for _ in range(2):
            coppia.arrivo_da_nuvola(a, M, {"cosa": "conto", "cliente": cl, "titolo": "Preventivo 2026-001",
                                           "importo": "1000"})
        ok(len([n for n in a.note_in(x.id) if n.conto]) == 1, "un conto per preventivo")
        coppia.arrivo_da_nuvola(a, M, {"cosa": "documento", "cliente": cl, "nome": "X.pdf"})
        ok("non è arrivato" in mem["coppia_ricevuto"], "PDF che non arriva: lo dice")
        ok(coppia.numero_whatsapp("333 1234567") == "393331234567", "numero per WhatsApp")
    finally:
        for a in ("pc", "tel"):
            pass
        shutil.rmtree(base, ignore_errors=True)
    prova_archivia_scaduti()
    print("\n" + ("TUTTO OK" if not ERRORI else f"{len(ERRORI)} PROVE FALLITE"))
    return 1 if ERRORI else 0


if __name__ == "__main__":
    sys.exit(main())
