"""Prove delle funzioni arrivate con la 1.1.0, gemelle del telefono: conto da incassare (e riepilogo per il
cliente), fogli Excel scritti e modificati qui, ricerca nel lettore, stampa.
Uso: QT_QPA_PLATFORM=offscreen python tests/test_nuove.py"""
import os
import sys
import tempfile
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TKNOTE_DATA"] = tempfile.mkdtemp(prefix="tknote-nuove-")

from PySide6.QtTest import QTest  # noqa: E402

from tknote import app as tkapp  # noqa: E402
from tknote import conto_ui, lettura, modifica_foglio, stampa  # noqa: E402
from tknote.conto import Conto, Pagamento, centesimi_da, euro  # noqa: E402
from tknote.dati import Cartella, Nota  # noqa: E402
from tknote.editor import EditorNota, Lettore  # noqa: E402
from tknote.lettura import Foglio  # noqa: E402
from tknote.scrittura import nome_colonna, scritto_da_tk_note, scrivi_csv, scrivi_xlsx  # noqa: E402
from tknote.util import Settings  # noqa: E402

ERRORI = []


def ok(cond, testo):
    print(("OK   " if cond else "NO   ") + testo)
    if not cond:
        ERRORI.append(testo)


def prove_dati():
    # importi: stesse prove di test/conto_test.dart
    ok([centesimi_da(x) for x in ("1000", "1.000", "1.000,50", "1000.5", "€ 30,5", "250 €", "abc", "")] ==
       [100000, 100000, 100050, 100050, 3050, 25000, None, None], "importi scritti in tanti modi")
    ok(euro(123456) == "1.234,56 €" and euro(-5000) == "-50,00 €", "euro scritti all'italiana")
    c = Conto("123/A", 100000, [Pagamento(date(2026, 12, 11), 30000), Pagamento(date(2026, 12, 4), 20000)])
    t = c.testo
    ok("04/12/2026 — 200,00 €" in t and t.endswith("Resta da avere: 500,00 €"), "testo del conto")
    r = Conto.da_testo(t)
    ok((r.fattura, r.importo, len(r.pagamenti), r.resta) == ("123/A", 100000, 2, 50000), "il conto si rilegge")
    r.pagamenti.append(Pagamento(date(2026, 12, 20), 60000))
    ok(r.saldato and r.testo.endswith("Pagato in più: 100,00 €"), "pagato in più")
    c = Conto("771 DEL 12/10/2026", 51496, [Pagamento(date(2026, 11, 4), 26000)])
    ok(c.riepilogo("Rettifiche Punzo ") ==
       "*Riepilogo pagamenti*\nRettifiche Punzo\nFattura n. 771 DEL 12/10/2026\nImporto: 514,96 €\n\n"
       "Pagamenti ricevuti:\n04/11/2026 — 260,00 €\n\nTotale ricevuto: 260,00 €\n*Resta da saldare: 254,96 €*",
       "riepilogo per il cliente, uguale al telefono")
    c.pagamenti.append(Pagamento(date(2026, 12, 4), 25496))
    ok(c.riepilogo("").endswith("*Fattura saldata, grazie!*"), "riepilogo di un conto saldato")
    # rate e scadenze: stesse prove di test/conto_test.dart
    from tknote import dati
    from tknote.conto import piu_mesi
    c = Conto("771", 51497, [Pagamento(date(2026, 11, 4), 26000)])
    c.dividi(2, date(2026, 11, 12))
    ok("Scadenze:\nScade il 12/11/2026 — 257,48 €\nScade il 12/12/2026 — 257,49 €\n\nPagamenti:" in c.testo, "testo delle rate")
    r = Conto.da_testo(c.testo)
    ok(r.testo == c.testo and len(r.pagamenti) == 1 and r.mancanti == [0, 25497], "le rate si rileggono, la più vecchia è pagata")
    ok(r.riepilogo("").endswith("*Resta da saldare: 254,97 €*\n\nScadenze:\n12/12/2026 — 254,97 €"), "riepilogo con le scadenze")
    r.pagamenti.append(Pagamento(date(2026, 12, 10), 25497))
    ok(r.aperte == [] and r.riepilogo("").endswith("*Fattura saldata, grazie!*"), "saldato: nessuna scadenza")
    ok(piu_mesi(date(2027, 1, 31), 1) == date(2027, 2, 28) and piu_mesi(date(2026, 12, 5), 1) == date(2027, 1, 5), "mesi corti e cambio d'anno")
    c = Conto(importo=20000)
    c.dividi(2, date(2026, 11, 12))
    n = Nota(conto=True, titolo="Bar", testo=c.testo)
    av = dati.avvisi_rate(n, datetime(2026, 11, 1))
    ok([q for q, _ in av] == [datetime(2026, 11, 9, 9), datetime(2026, 11, 12, 9), datetime(2026, 12, 9, 9), datetime(2026, 12, 12, 9)],
       "avvisi tre giorni prima e il giorno stesso")
    ok([t for _, t in av[:2]] == ["Scade fra 3 giorni, il 12/11/2026: 100,00 € da incassare", "Scade oggi: 100,00 € da incassare"], "testo degli avvisi")
    c.pagamenti.append(Pagamento(date(2026, 11, 2), 10000))
    n.testo = c.testo
    ok(not dati.scade_il(n, date(2026, 11, 12)) and dati.scade_il(n, date(2026, 12, 12)), "una rata pagata non avvisa più")
    n.protetta = True
    ok("€" not in dati.avvisi_rate(n, datetime(2026, 11, 3))[0][1], "conto protetto: niente cifre nell'avviso")

    # nel database un conto è lista = 2 (come sul telefono) e torna conto
    n = Nota(conto=True, testo=Conto(importo=1000).testo)
    m = n.mappa
    x = Nota.da_mappa({**m, "id": 1})
    ok(m["lista"] == 2 and x.conto and not x.lista, "conto = lista 2 nel database")
    ok(Nota.da_mappa({**Nota(lista=True).mappa, "id": 2}).lista, "le liste restano liste")

    # fogli: stesse prove di test/scrittura_test.dart
    b = scrivi_xlsx([Foglio("Spese", [["Data", "Cosa", "Importo"], ["04/12/2026", "Benzina", "1.250,50"],
                                      ["", "Codice", "00123"], ["", "Totale", "42"], [],
                                      ["", '<&> "x"', "0,5", ""]]), Foglio("", [])])
    ok(scritto_da_tk_note(b), "xlsx firmato da tk-note")
    lf = lettura.leggi_documento("xlsx", b)
    ok([f.nome for f in lf] == ["Spese", "Foglio2"], "nomi dei fogli")
    ok(lf[0].righe[1] == ["04/12/2026", "Benzina", "1.250,50"] and lf[0].righe[2] == ["", "Codice", "00123"] and
       lf[0].righe[3] == ["", "Totale", "42"] and lf[0].righe[5] == ["", '<&> "x"', "0,50"],
       f"xlsx riletto uguale ({lf[0].righe})")
    ok(not scritto_da_tk_note(b"\x01\x02\x03"), "un file qualsiasi non è «nostro»")
    cv = scrivi_csv([["a;b", 'c"d'], ["1", ""]])
    ok(cv[:3] == b"\xef\xbb\xbf" and cv[3:].decode() == '"a;b";"c""d"\r\n1\r\n', "csv col punto e virgola")
    ok([nome_colonna(k) for k in (0, 25, 26, 701, 702)] == ["A", "Z", "AA", "ZZ", "AAA"], "nomi delle colonne")
    try:
        import openpyxl
        wb = openpyxl.load_workbook(__import__("io").BytesIO(b))
        ok(wb["Spese"]["C2"].value == 1250.5, "Excel lo apre (openpyxl)")
    except ImportError:
        pass


def prove_interfaccia():
    q = tkapp._prepara_app()
    a = tkapp.apri_archivio()
    w = tkapp.MainWindow(Settings(), a)

    # le prove che non riguardano «Salva»: prima di uscire si preme, come fa l'utente
    esci = w.indietro

    def indietro():
        p = w._pagina_attuale()
        if getattr(p, "da_confermare", False) and (p.n.id or p._toccata):
            p.conferma_salva()
        esci()
    w.indietro = indietro
    w.show()
    q.processEvents()
    c = a.salva_cartella(Cartella(nome="Rettifiche", cliente=True))
    w.apri_cartella(c)
    q.processEvents()

    # conto nuovo: vuoto non si salva
    w.nuova_nota(False, c.id, conto=True)
    w.indietro()
    ok(not a.tutte_note, "conto vuoto non salvato")

    # conto con un pagamento: il resto si ricalcola e il testo resta nella nota
    w.nuova_nota(False, c.id, conto=True)
    ed = w._pagina_attuale()
    ok(isinstance(ed, EditorNota) and ed.conto is not None, "si apre il conto")
    ok(ed.l_titolo.text() == "Conto da incassare", "titolo della pagina")
    QTest.keyClicks(ed.titolo, "Rettifiche Punzo")
    p = ed.pannello
    QTest.keyClicks(p.e_fattura, "771")
    QTest.keyClicks(p.e_importo, "514,96")
    ok(p.l_resta.text() == "514,96 €", f"resta da avere = importo ({p.l_resta.text()})")
    domande = []
    conto_ui.finestra_pagamento = lambda parent, x=None: (date(2026, 11, 4), 26000)
    conto_ui.conferma = lambda parent, titolo, testo, si="": domande.append(titolo) or False
    p._pagamento()
    ok(p.l_resta.text() == "254,96 €" and p.l_pagato.text() == "260,00 €", f"pagamento aggiunto ({p.l_resta.text()})")
    ok(domande == ["Pagamento salvato"], "dopo il pagamento propone di mandare il riepilogo")
    ok(p.b_manda.isEnabled(), "pulsante «Manda il riepilogo al cliente»")
    w.indietro()
    n = next(x for x in a.note if x.conto)
    cn = Conto.da_testo(n.testo)
    ok((n.titolo, cn.fattura, cn.importo, cn.resta) == ("Rettifiche Punzo", "771", 51496, 25496),
       "conto salvato nella nota")
    ok(n.mappa["lista"] == 2, "salvato come conto (lista 2)")
    from tknote.comuni import CardNota
    ok("Resta da avere 254,96 €" in CardNota(w, n)._anteprima(False), "la card mostra quanto resta")
    w.apri_nota(n)
    ed = w._pagina_attuale()
    ok(ed.pannello.l_resta.text() == "254,96 €", "il conto si riapre uguale")
    # due rate, la prima pagata e la seconda che scade oggi: avviso, calendario e riquadro «Oggi»
    p = ed.pannello
    conto_ui.finestra_rate = lambda parent, importo, sost: (2, conto_ui.piu_mesi(date.today(), -1))
    p._dividi()
    p.c.rate[-1].giorno = date.today()
    p._rate_cambiate(False)
    ok(p.l_quante_rate.text() == "2" and not p.l_differenza.isVisible(), "conto diviso in due rate")
    if len(sys.argv) > 1:
        w.resize(1100, 900)
        q.processEvents()
        w.grab().save(sys.argv[1])
        w.resize(w.minimumSize())
        q.processEvents()
        w.grab().save(sys.argv[1].replace(".png", "-stretta.png"))
    w.indietro()
    n = a.nota(n.id)
    ok("scade oggi" in CardNota(w, n)._anteprima(False), "la card dice quando scade")
    from tknote.pagine import riquadro_oggi
    ok(riquadro_oggi(w, a.note) is not None, "la rata di oggi sta nel riquadro «Oggi»")
    suonati, vero = [], w._suona
    w._suona = lambda nota, testo=None: suonati.append(testo)
    adesso = datetime.now()
    if adesso.hour >= 9:
        w._promemoria_da = adesso.replace(hour=8, minute=59)
        w._controlla_promemoria()
        w._controlla_promemoria()
        ok(suonati == ["Scade oggi: 254,96 € da incassare"], f"la rata avvisa una volta sola ({suonati})")
    w._suona = vero
    w.sezione("calendario")
    q.processEvents()
    if len(sys.argv) > 1:
        w.resize(1100, 700)
        q.processEvents()
        w.grab().save(sys.argv[1].replace(".png", "-cal.png"))
        w.resize(w.minimumSize())
        q.processEvents()
        import time
        for _ in range(10):
            q.processEvents()
            time.sleep(.05)
        w.grab().save(sys.argv[1].replace(".png", "-cal-stretta.png"))
    w.apri_cartella(c)
    w.indietro()

    # foglio nuovo da compilare: si scrive, si salva da solo, si rilegge
    modifica_foglio.chiedi_testo = lambda *x, **k: "Spese furgone"
    modifica_foglio.nuovo_foglio(w, c.id)
    pg = w._pagina_attuale()
    ok(isinstance(pg, modifica_foglio.ModificaFoglio), "si apre il foglio da compilare")
    m = pg.modelli[0]
    m.setData(m.index(0, 0), "Benzina")
    m.setData(m.index(0, 1), "1.250,50")
    m.setData(m.index(2, 0), "Totale")
    QTest.qWait(1500)
    d = next(x for x in a.tutti_documenti if x.nome == "Spese furgone.xlsx")
    with open(a.file_di(d), "rb") as fh:
        b = fh.read()
    ok(scritto_da_tk_note(b) and lettura.leggi_documento("xlsx", b)[0].righe == [["Benzina", "1.250,50"], [],
                                                                               ["Totale"]],
       "foglio salvato da solo")
    pg.modelli[0].inserisci_riga(0)
    pg._nuovo_foglio()
    w.indietro()
    with open(a.file_di(d), "rb") as fh:
        lf = lettura.leggi_documento("xlsx", fh.read())
    ok(len(lf) == 2 and lf[0].righe[1] == ["Benzina", "1.250,50"], "riga inserita e foglio aggiunto")

    # lettore: Modifica, Cerca nel foglio
    w.apri_documento(d)
    q.processEvents()
    le = w._pagina_attuale()
    ok(isinstance(le, Lettore) and le.b_modifica.isVisibleTo(le), "«Modifica il foglio» nel lettore")
    ok(le.cerca_dentro() and le.f_cerca.isVisibleTo(le), "Ctrl+F apre la ricerca nel documento")
    le.e_cerca.setText("benz")
    le._cerca("benz")
    ok(le.l_trovati.text() == "1 di 1" and le._tabelle[0].model().evid == {(1, 0): True},
       f"trovato nel foglio ({le.l_trovati.text()})")
    ok(le.esc() and not le.f_cerca.isVisibleTo(le), "Esc chiude la ricerca")
    w.indietro()

    # Excel di un altro programma: si modifica una copia
    fd, tmp = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    with open(os.path.join(os.path.dirname(__file__), "campioni", "prova.xlsx"), "rb") as fh:
        altro = fh.read()
    with open(tmp, "wb") as fh:
        fh.write(altro)
    d2 = a.aggiungi_documento(c.id, "Listino.xlsx", tmp)
    os.remove(tmp)
    if not scritto_da_tk_note(altro):
        modifica_foglio.conferma = lambda *x, **k: True
        w.apri_documento(d2)
        modifica_foglio.modifica_foglio(w, d2)
        ok(isinstance(w._pagina_attuale(), modifica_foglio.ModificaFoglio) and
           any(x.nome == "Listino (da modificare).xlsx" for x in a.tutti_documenti), "Excel altrui: copia da modificare")
        w.indietro()

    # testo e PDF: ricerca evidenziata
    import pymupdf as fitz
    pdf = fitz.open()
    for testo in ("Fattura numero 1", "Seconda pagina: fattura saldata"):
        pdf.new_page().insert_text((72, 72), testo)
    fd, tmp = tempfile.mkstemp(suffix=".pdf")
    os.close(fd)
    pdf.save(tmp)
    pdf.close()
    d3 = a.aggiungi_documento(c.id, "prova.pdf", tmp)
    os.remove(tmp)
    w.apri_documento(d3)
    q.processEvents()
    le = w._pagina_attuale()
    le.cerca_dentro()
    le._cerca("fattura")
    ok(le.l_trovati.text() == "1 di 2", f"trovato nel PDF ({le.l_trovati.text()})")
    le._vai(1)
    ok(le.l_trovati.text() == "2 di 2", "freccia giù: risultato dopo")

    # stampa: la finestra del computer viene saltata, la stampa va in un PDF
    uscita = os.path.join(tempfile.mkdtemp(), "stampa.pdf")

    class FinestraFinta:
        DialogCode = stampa.QPrintDialog.DialogCode

        def __init__(self, printer, parent=None):
            printer.setOutputFormat(stampa.QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(uscita)

        def setWindowTitle(self, t):
            pass

        def exec(self):
            return stampa.QPrintDialog.DialogCode.Accepted
    stampa.QPrintDialog = FinestraFinta
    stampa.stampa_documento(w, d3)
    ok(os.path.isfile(uscita) and fitz.open(uscita).page_count == 2, "PDF stampato (2 pagine)")
    w.indietro()
    os.remove(uscita)
    stampa.stampa_documento(w, d)
    ok(os.path.isfile(uscita) and os.path.getsize(uscita) > 500, "foglio stampato")
    w.close()


def prove_scadenze():
    # stesse prove di test/scadenze_test.dart
    from tknote import dati
    from tknote.accettazione import EditorScadenze
    from tknote.scadenze import con_scadenze, leggi_scadenze, note_per_scadenze, targa_di
    from tknote.scheda import Campo, MODELLI_PRONTI
    i = datetime(2027, 3, 15, 9)
    ok(dati.prossima(i, dati.DUE_ANNI, datetime(2027, 1, 1)) == i
       and dati.prossima(i, dati.DUE_ANNI, datetime(2027, 3, 16)) == datetime(2029, 3, 15, 9)
       and dati.prossima(i, dati.DUE_ANNI, datetime(2029, 5, 1)) == datetime(2031, 3, 15, 9)
       and dati.prossima(i, dati.DUE_ANNI, datetime(2030, 1, 1)) == datetime(2031, 3, 15, 9)
       and dati.prossima(datetime(2028, 2, 29, 9), dati.DUE_ANNI, datetime(2029, 1, 1)) == datetime(2030, 2, 28, 9),
       "«ogni 2 anni» salta un anno")
    ok(dati.DUE_ANNI == 5 and dati.ANNO == 4 and dati.RIPETI[5] == "Ogni 2 anni", "«ogni 2 anni» in fondo, come sul telefono")
    auto = next(m for m in MODELLI_PRONTI if m.id == "auto")
    senza = next(m for m in MODELLI_PRONTI if not any("targa" in c.lower() for c in m.campi))
    ok(con_scadenze(auto) and not con_scadenze(senza) and not con_scadenze(None), "scadenze solo con la targa")
    mezzo = [Campo("Targa", "ab 123 cd"), Campo("Modello", "Fiat Panda"), Campo("Km", "")]
    vuote = leggi_scadenze([], 7, targa_di(mezzo))
    ok([s.tipo for s in vuote] == ["Revisione", "Bollo"] and all(s.giorno is None and s.nota is None for s in vuote),
       "scadenze vuote")
    vuote[0].giorno, vuote[0].ripeti = datetime(2027, 3, 15), dati.DUE_ANNI
    vuote[1].giorno, vuote[1].ripeti = datetime(2027, 1, 31), dati.ANNO
    salva, togli = note_per_scadenze(vuote, 7, mezzo)
    ok(not togli and [n.titolo for n in salva] == ["Revisione AB 123 CD", "Bollo AB 123 CD"]
       and salva[0].testo == "Scadenza della revisione: ab 123 cd · Fiat Panda"
       and salva[1].testo == "Scadenza del bollo: ab 123 cd · Fiat Panda"
       and salva[0].promemoria == int(datetime(2027, 3, 15, 9).timestamp() * 1000)
       and salva[0].ripeti == dati.DUE_ANNI and all(n.cartella == 7 for n in salva), "revisione e bollo diventano note")
    for k, n in enumerate(salva):
        n.id = k + 1
    di = leggi_scadenze(salva, 7, "AB123CD")
    ok([s.nota.id for s in di] == [1, 2] and di[0].giorno == datetime(2027, 3, 15, 9) and di[0].ripeti == dati.DUE_ANNI
       and all(s.nota is None for s in leggi_scadenze(salva, 8, "AB123CD")), "le scadenze si ritrovano")
    ok(note_per_scadenze(di, 7, mezzo)[0] == [], "niente di cambiato, niente da salvare")
    di[1].giorno, di[0].giorno = datetime(2028, 1, 31), None
    s2, t2 = note_per_scadenze(di, 7, mezzo)
    ok([n.id for n in s2] == [2] and s2[0].promemoria == int(datetime(2028, 1, 31, 9).timestamp() * 1000)
       and [n.id for n in t2] == [1], "cambia il bollo, la revisione si toglie")
    s3 = leggi_scadenze([], 7, "")
    s3[0].giorno = datetime(2027, 3, 15)
    ok(note_per_scadenze(s3, 7, [Campo("Targa", ""), Campo("Modello", "")])[0] == [], "senza targa non nasce niente")
    e = EditorScadenze(di)
    ok(e.v.count() == 3 and EditorScadenze.quando(di[1]).startswith("31/01/")
       and EditorScadenze.quando(di[1]).endswith(" · ogni anno")
       and EditorScadenze.quando(di[0]) == "nessuna data", "riquadro delle scadenze")
    e.deleteLater()


if __name__ == "__main__":
    prove_dati()
    prove_interfaccia()
    prove_scadenze()
    print("\n" + ("TUTTO OK" if not ERRORI else f"{len(ERRORI)} PROVE FALLITE"))
    sys.exit(1 if ERRORI else 0)
