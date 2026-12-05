"""Prove della scheda lavori, gemelle del telefono: testo uguale a quello scritto da tk-note sul telefono
(tests/campioni/scheda-dal-telefono.txt), settori, e la scheda compilata nel programma come farebbe una persona.
Uso: QT_QPA_PLATFORM=offscreen python tests/test_scheda.py [foto.png]"""
import os
import sys
import tempfile
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TKNOTE_DATA"] = tempfile.mkdtemp(prefix="tknote-scheda-")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QDateEdit, QLineEdit  # noqa: E402

from tknote import app as tkapp  # noqa: E402
from tknote.dati import Cartella  # noqa: E402
from tknote.editor import EditorNota  # noqa: E402
from tknote.scheda import MODELLI_PRONTI, Modello, RigaScheda, Scheda, numero_da, numero_scritto, tutti_i_modelli  # noqa: E402
from tknote.util import Settings  # noqa: E402

ERRORI = []


def ok(cond, testo):
    print(("OK   " if cond else "NO   ") + testo)
    if not cond:
        ERRORI.append(testo)


def prove_dati():
    campione = open(os.path.join(os.path.dirname(__file__), "campioni", "scheda-dal-telefono.txt"),
                    encoding="utf-8").read().replace("\r", "")
    testo_tel, riepilogo_tel = campione.rstrip("\n").split("\n=====\n")
    m = next(m for m in MODELLI_PRONTI if m.id == "auto")
    s = Scheda.da_modello(m)
    s.data, s.note = date(2026, 12, 5), "Prossimo tagliando a 140.000 km"
    s.campi[0].valore, s.campi[2].valore = "AB123CD", "125.000"
    s.righe[0].testi, s.righe[0].quantita, s.righe[0].prezzo = ["0451103", "Filtro olio"], "1", 1250
    s.righe.append(RigaScheda(["", "Olio 5W30 | sintetico"], "4,5", 900))
    ok(s.totale == 5300, f"totale ({s.totale})")
    ok(s.testo == testo_tel, "testo identico a quello del telefono")
    ok(s.riepilogo("Mario Rossi") == riepilogo_tel, "riepilogo identico a quello del telefono")
    r = Scheda.da_testo(testo_tel)
    ok(r.nome == "Manutenzione auto" and r.data == date(2026, 12, 5), "nome e data riletti")
    ok([(c.nome, c.valore) for c in r.campi] == [("Targa", "AB123CD"), ("Modello", ""), ("Km", "125.000")],
       "campi riletti")
    ok(r.colonne == ["Codice", "Descrizione"] and r.nome_quantita == "Quantità", "colonne rilette")
    ok(len(r.righe) == 2 and r.righe[1].quante == 4.5 and r.totale == 5300, "righe rilette")
    ok(r.testo == testo_tel, "riletto e riscritto uguale")
    v = Scheda.da_modello(MODELLI_PRONTI[0])
    ok(Scheda.da_testo(v.testo).testo == v.testo and len(Scheda.da_testo(v.testo).righe) == 1, "scheda vuota")
    ok(numero_da("1.000") == 1000 and numero_da("1.5") == 1.5 and numero_da("2,25") == 2.25, "numeri scritti a mano")
    ok(numero_scritto(3) == "3" and numero_scritto(2.5) == "2,5", "numeri scritti")
    ok(len(MODELLI_PRONTI) >= 25 and all(m.colonne and m.nome_scheda for m in MODELLI_PRONTI), "25 settori pronti")
    miei = [MODELLI_PRONTI[1].copia(), Modello("mio-1", "Sartoria", "Scheda sartoria", ["Capo"], ["Lavorazione"])]
    miei[0].campi.append("Telaio")
    tutti = tutti_i_modelli(Modello.leggi(Modello.scrivi(miei)))
    ok(len(tutti) == len(MODELLI_PRONTI) + 1 and tutti[1].campi[-1] == "Telaio" and tutti[-1].settore == "Sartoria",
       "settori cambiati e creati")


def prove_gui(foto=None):
    q = tkapp._prepara_app()
    imp = Settings()
    imp.setValue("settore", "auto")
    a = tkapp.apri_archivio()
    w = tkapp.MainWindow(imp, a)
    w.resize(1200, 860)
    w.show()
    q.processEvents()
    c = Cartella(nome="Mario Rossi", cliente=True, telefono="000 0000000", email="mario@example.com")
    a.salva_cartella(c)
    w.nuova_scheda(c.id)
    ed = w._pagina_attuale()
    ok(isinstance(ed, EditorNota) and ed.scheda is not None, "si apre la scheda")
    p = ed.pannello
    campi = [e for e in p.testata.findChildren(QLineEdit) if not isinstance(e.parent(), QDateEdit)]
    ok(len(campi) == 3, f"tre campi dell'officina ({len(campi)})")
    QTest.keyClicks(campi[0], "AB123CD")
    QTest.keyClicks(campi[1], "Fiat Panda 1.2")
    QTest.keyClicks(campi[2], "125.000")

    def cella(r, k):
        return p.griglia.itemAtPosition(r, k).widget()
    QTest.keyClicks(cella(1, 0), "0451103")
    QTest.keyClicks(cella(1, 1), "Filtro olio")
    QTest.keyClicks(cella(1, 3), "12,50")
    p._aggiungi_riga()
    QTest.keyClicks(cella(2, 1), "Olio motore 5W30")
    cella(2, 2).clear()
    QTest.keyClicks(cella(2, 2), "4,5")
    QTest.keyClicks(cella(2, 3), "9")
    ok(p.l_totale.text() == "53,00 €", f"totale a schermo ({p.l_totale.text()})")
    QTest.qWait(1300)
    n = next((x for x in a.note if x.scheda), None)
    ok(n is not None and "Targa: AB123CD" in n.testo and "Totale: 53,00 €" in n.testo, "salvata da sola")
    ok(n is not None and n.mappa["lista"] == 3, "nel database è lista = 3")
    p.crea_conto()
    conti = [x for x in a.note_in(c.id) if x.conto]
    ok(len(conti) == 1 and "Importo: 53,00 €" in conti[0].testo, "conto da incassare creato dal totale")
    p.salva_pdf()
    docs = a.documenti_in(c.id) if hasattr(a, "documenti_in") else [d for d in a.documenti if d.cartella == c.id]
    ok(len(docs) == 1 and docs[0].nome.endswith(".pdf") and docs[0].dimensione > 1000,
       f"PDF salvato nella cartella ({[d.nome for d in docs]})")
    if foto:
        q.processEvents()
        w.grab().save(foto)
        print("foto:", foto)
    w.indietro()
    w.close()


if __name__ == "__main__":
    prove_dati()
    prove_gui(sys.argv[1] if len(sys.argv) > 1 else None)
    print("\n" + ("TUTTO OK" if not ERRORI else f"{len(ERRORI)} PROVE FALLITE"))
    sys.exit(1 if ERRORI else 0)
