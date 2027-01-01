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
from PySide6.QtWidgets import QAbstractSpinBox, QLineEdit  # noqa: E402

from tknote import app as tkapp  # noqa: E402
from tknote.dati import Cartella  # noqa: E402
from tknote.editor import EditorNota  # noqa: E402
from tknote.scheda import MODELLI_PRONTI, Campo, Modello, RigaScheda, Scheda, numero_da, numero_scritto, tutti_i_modelli  # noqa: E402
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
    acc = Scheda("Accettazione · Manutenzione auto", data=date(2026, 12, 12), campi=[Campo("Targa", "AB123CD"),
                 Campo("Numero di serie", "X1")], numero="12")
    ok(acc.testo.split("\n")[:3] == ["Accettazione · Manutenzione auto", "Data: 12/12/2026", "Numero: 12"],
       "numero scritto dopo la data, come il telefono")
    r = Scheda.da_testo(acc.testo)
    ok(r.numero == "12" and [c.nome for c in r.campi] == ["Targa", "Numero di serie"] and r.titolo == "Accettazione n. 12",
       f"numero riletto ({r.numero}, {r.titolo})")
    ok(Scheda("Manutenzione auto", numero="12").titolo == "Manutenzione auto n. 12"
       and Scheda("Manutenzione auto").titolo == "Manutenzione auto", "titolo col numero")
    # sconto e IVA: gli stessi numeri e le stesse righe del telefono
    s = Scheda.da_modello(m)
    s.data = date(2026, 12, 22)
    s.righe[0].testi, s.righe[0].prezzo = ["0451103", "Filtro olio"], 1250
    s.righe.append(RigaScheda(["0986494", "Pastiglie freni"], "1", 4000, 10, 22))
    ok((s.righe[1].importo, s.righe[1].importo_iva, s.imponibile, s.iva, s.totale) == (3600, 792, 4850, 792, 5642),
       f"sconto e IVA calcolati ({s.imponibile}, {s.iva}, {s.totale})")
    t = s.testo
    ok("• 0986494 | Pastiglie freni | 1 | 40,00 € → 36,00 € · sconto 10% · IVA 22%" in t
       and "• 0451103 | Filtro olio | 1 | 12,50 € → 12,50 €\n" in t
       and "Totale: 56,42 € (imponibile 48,50 €, IVA 7,92 €)" in t, "righe con sconto e IVA come il telefono")
    r = Scheda.da_testo(t)
    ok([(x.sconto, x.iva) for x in r.righe] == [(0, 0), (10, 22)] and r.totale == 5642 and r.testo == t
       and r.note == "", "sconto e IVA riletti")
    mr = s.riepilogo("Mario Rossi")
    ok("• 0986494 — Pastiglie freni: 1 × 40,00 € − 10% = 36,00 € + IVA 22%" in mr
       and "Imponibile: 48,50 €\nIVA: 7,92 €\n*Totale: 56,42 €*" in mr, "riepilogo con sconto e IVA")
    from tknote.scheda import riepilogo_storico
    a_ = Scheda.da_modello(m)
    a_.data, a_.campi = date(2026, 12, 22), [Campo("Targa", "AB123CD")]
    a_.righe = [RigaScheda(["0986494", "Pastiglie freni"], "1", 4000, 10, 22)]
    b_ = Scheda.da_modello(m)
    b_.data, b_.righe = date(2026, 11, 20), [RigaScheda(["", "Cambio olio e filtri"], "1", 8500)]
    atteso = ("*Storico lavori*\nMario Rossi\n\n"
              "• 22/12/2026 Manutenzione auto · AB123CD: 43,92 €\n  0986494 Pastiglie freni\n"
              "• 20/11/2026 Manutenzione auto: 85,00 €\n  Cambio olio e filtri\n\n"
              "Imponibile: 121,00 €\nIVA: 7,92 €\n*Totale: 128,92 €*")
    st = riepilogo_storico("Mario Rossi", [a_, b_])
    ok(st == atteso, "storico come messaggio, uguale al telefono" + ("" if st == atteso else f"\n{st}"))
    from tknote.scheda import IVA_RIGHE
    IVA_RIGHE["nuove"] = 22.0
    ok(RigaScheda.nuova(2).iva == 22, "una riga nuova prende l'IVA delle Impostazioni")
    IVA_RIGHE["nuove"] = 0.0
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
    imp.setValue("iva_righe", 22)
    a = tkapp.apri_archivio()
    w = tkapp.MainWindow(imp, a)

    # le prove che non riguardano «Salva»: prima di uscire si preme, come fa l'utente
    esci = w.indietro

    def indietro():
        p = w._pagina_attuale()
        if getattr(p, "da_confermare", False) and (p.n.id or p._toccata):
            p.conferma_salva()
        esci()
    w.indietro = indietro
    w.esci = esci
    w.resize(1200, 860)
    w.show()
    q.processEvents()
    c = Cartella(nome="Mario Rossi", cliente=True, telefono="000 0000000", email="mario@example.com")
    a.salva_cartella(c)
    w.nuova_scheda(c.id)
    ed = w._pagina_attuale()
    ok(isinstance(ed, EditorNota) and ed.scheda is not None, "si apre la scheda")
    p = ed.pannello
    campi = [e for e in p.testata.findChildren(QLineEdit) if not isinstance(e.parent(), QAbstractSpinBox)]
    ok(len(campi) == 3, f"tre campi dell'officina ({len(campi)})")
    QTest.keyClicks(campi[0], "AB123CD")
    QTest.keyClicks(campi[1], "Fiat Panda 1.2")
    QTest.keyClicks(campi[2], "125.000")

    def cella(r, k):
        return p.griglia.itemAtPosition(r, k).widget()
    QTest.keyClicks(cella(1, 0), "0451103")
    QTest.keyClicks(cella(1, 1), "Filtro olio")
    QTest.keyClicks(cella(1, 3), "12,50")
    ok(cella(1, 5).text() == "22", f"IVA delle Impostazioni sulla riga nuova ({cella(1, 5).text()})")
    QTest.keyClicks(cella(1, 4), "10")
    p._aggiungi_riga()
    QTest.keyClicks(cella(2, 1), "Olio motore 5W30")
    cella(2, 2).clear()
    QTest.keyClicks(cella(2, 2), "4,5")
    QTest.keyClicks(cella(2, 3), "9")
    ok(p.l_totale.text() == "63,14 €" and "Imponibile 51,75 €" in p.l_conto.text(),
       f"totale a schermo ({p.l_totale.text()}, {p.l_conto.text()})")
    QTest.qWait(1300)
    n = next((x for x in a.note if x.scheda), None)
    ok(n is not None and "Targa: AB123CD" in n.testo and "Totale: 63,14 € (imponibile 51,75 €, IVA 11,39 €)" in n.testo,
       "salvata da sola")
    from tknote.scheda_ui import html_scheda
    h = html_scheda(p.s)
    ok("Sconto</td>" in h and "IVA</td>" in h and "Imponibile" in h, "stampa con sconto e IVA")
    ok(n is not None and n.mappa["lista"] == 3, "nel database è lista = 3")
    p.crea_conto()
    conti = [x for x in a.note_in(c.id) if x.conto]
    ok(len(conti) == 1 and "Importo: 63,14 €" in conti[0].testo, "conto da incassare creato dal totale")
    p.salva_pdf()
    docs = a.documenti_in(c.id) if hasattr(a, "documenti_in") else [d for d in a.documenti if d.cartella == c.id]
    ok(len(docs) == 1 and docs[0].nome.endswith(".pdf") and docs[0].dimensione > 1000,
       f"PDF salvato nella cartella ({[d.nome for d in docs]})")
    if foto:
        q.processEvents()
        w.grab().save(foto)
        print("foto:", foto)
    w.indietro()
    prove_storico(q, w, a, c, foto)
    prove_preferite(q, w, imp, a, c.id, foto)
    prove_accettazione(q, w, imp, a, foto)
    w.close()


def prove_storico(q, w, a, c, foto=None):
    """Nella cartella del cliente: «Storico lavori» con il totale di tutte le schede, un clic apre la scheda."""
    from PySide6.QtWidgets import QFrame
    w.apri_cartella(c)
    q.processEvents()
    pc = w._pagina_attuale()
    ok(pc.b_storico.isVisibleTo(pc) and pc.b_storico.text() == "Storico lavori (1) · 63,14 €",
       f"storico nella cartella del cliente ({pc.b_storico.text()})")
    visto = {}

    def guarda(d):
        q.processEvents()
        righe = d.findChildren(QFrame, "lavorofatto")
        visto["righe"] = len(righe)
        from PySide6.QtWidgets import QPushButton
        visto["pulsanti"] = {b.text() for b in d.findChildren(QPushButton)} & {"Stampa", "Manda al cliente"}
        if foto:
            d.grab().save(foto.replace(".png", "-storico.png"))
        righe[0].clic.emit()
    _nel_dialogo(q, guarda)
    pc.b_storico.click()
    q.processEvents()
    ok(visto.get("righe") == 1, f"una scheda nello storico ({visto.get('righe')})")
    ok(visto.get("pulsanti") == {"Stampa", "Manda al cliente"}, f"stampa e manda nello storico ({visto.get('pulsanti')})")
    from tknote.accettazione import _html_storico, salva_pdf_storico
    h = _html_storico(w, c)
    ok("Storico lavori" in h and "Totale di tutti i lavori &nbsp;63,14 €" in h and "Filtro olio" in h,
       "PDF dello storico con i lavori e il totale")
    ok(salva_pdf_storico(w, c) is False and salva_pdf_storico(w, c) is True, "PDF dello storico salvato, poi aggiornato")
    docs = [d for d in a.documenti_in(c.id) if d.nome == "Storico lavori Mario Rossi.pdf"]
    ok(len(docs) == 1 and docs[0].dimensione > 1000, f"un solo PDF dello storico nella cartella ({len(docs)})")
    if foto:
        from tknote.scheda_ui import pdf_da_html
        pdf_da_html(h, foto.replace(".png", "-storico.pdf"), "Storico lavori")
    ed = w._pagina_attuale()
    ok(getattr(ed, "scheda", None) is not None, "dallo storico si apre la scheda")
    w.indietro()
    w.indietro()


def _nel_dialogo(q, fai):
    """fai(d) appena si apre la finestra modale (exec blocca: si entra col timer)."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    def prova(n=0):
        d = QApplication.activeModalWidget()
        if d is None and n < 50:
            QTimer.singleShot(50, lambda: prova(n + 1))
        elif d is not None:
            fai(d)
    QTimer.singleShot(50, prova)


def _storia(w):
    """Le righe «Lavori già fatti» della scheda aperta."""
    from PySide6.QtWidgets import QApplication, QFrame, QLabel
    p = w._pagina_attuale().pannello
    QApplication.processEvents()
    QApplication.processEvents()
    return [] if p.storia_f.isHidden() else [r.findChild(QLabel).text() for r in p.storia_f.findChildren(QFrame, "lavorofatto")
                                             if not r.isHidden()]


def _premi(d, testo):
    from PySide6.QtWidgets import QPushButton
    next(b for b in d.findChildren(QPushButton) if b.text() == testo).click()


def prove_preferite(q, w, imp, a, cid, foto=None):
    """Come il cliente: salva i campi di una scheda con un nome suo e li ritrova aggiungendone un'altra."""
    from PySide6.QtWidgets import QCheckBox, QPushButton
    from tknote.scheda_ui import finestra_modello, modello_scelto, schede_preferite
    prima = modello_scelto(imp).campi

    def salva(d):
        e = next(x for x in d.findChildren(QLineEdit) if x.placeholderText().startswith("Nome della scheda"))
        e.setText("Manutenzione attrezzatura")
        next(c for c in d.findChildren(QCheckBox) if "preferite" in c.text()).setChecked(True)
        if foto:
            d.grab().save(foto.replace(".png", "-pref-salva.png"))
        _premi(d, "Salva")
    w.nuova_scheda(None)
    _nel_dialogo(q, salva)
    w._pagina_attuale().pannello.cambia_campi()
    w.indietro()
    ok([m.nome_scheda for m in a.preferite] == ["Manutenzione attrezzatura"] and modello_scelto(imp).campi == prima,
       "salvata fra le preferite, i campi del settore non cambiano")
    m = a.preferite[0]
    m.campi = ["Macchina", "Matricola"]
    a.salva_preferita(m)
    voci = []

    def scegli_pref(d):
        voci.extend(b.text().strip() for b in d.findChildren(QPushButton))
        if foto:
            d.grab().save(foto.replace(".png", "-pref-quale.png"))
        next(b for b in d.findChildren(QPushButton) if b.text().strip() == "Manutenzione attrezzatura").click()
    _nel_dialogo(q, scegli_pref)
    w.nuova_scheda(None)
    s = w._pagina_attuale().scheda
    ok(s.nome == "Manutenzione attrezzatura" and [c.nome for c in s.campi] == ["Macchina", "Matricola"],
       f"la scheda nuova nasce dalla preferita ({s.nome}, {[c.nome for c in s.campi]})")
    ok("Manutenzione auto (campi del settore)" in voci, f"resta anche quella del settore ({voci})")
    w.esci()
    if foto:
        w.sezione("impostazioni")
        q.processEvents()
        w.grab().save(foto.replace(".png", "-pref-impostazioni.png"))

    def elimina(d):
        next(b for b in d.findChildren(QPushButton) if b.text().strip() == "Manutenzione attrezzatura").click()
        _nel_dialogo(q, lambda d2: (next(b for b in d2.findChildren(QPushButton) if b.text().strip() == "Elimina").click(),
                                    _nel_dialogo(q, lambda d3: (_premi(d3, "Elimina"),
                                                                _nel_dialogo(q, lambda d4: _premi(d4, "Annulla"))))))
    _nel_dialogo(q, elimina)
    schede_preferite(w)
    ok(a.preferite == [], "eliminata dalle Impostazioni")


def prove_accettazione(q, w, imp, a, foto=None):
    from PySide6.QtWidgets import QPlainTextEdit
    from tknote.accettazione import accettazione, la_tua_attivita
    from tknote.campi_cliente import leggi_campi, leggi_intestazione
    from tknote.scheda import Scheda as S
    from tknote.scheda_ui import html_scheda

    def attivita(d):
        e = {x.placeholderText(): x for x in d.findChildren(QLineEdit)}
        e["Nome dell'attività (es. Officina Rossi)"].setText("Officina Bianchi")
        e["Partita IVA"].setText("01234567890")
        e["Città"].setText("Napoli")
        _premi(d, "Salva")
    _nel_dialogo(q, attivita)
    la_tua_attivita(w)
    i = leggi_intestazione(imp)
    ok(i["ragioneSociale"] == "Officina Bianchi" and i["piva"] == "01234567890" and i["agg"], "attività salvata")

    def compila(d):
        e = {x.placeholderText(): x for x in d.findChildren(QLineEdit)}
        e["Nome e cognome (o ragione sociale)"].setText("Luca Verdi")
        e["Telefono"].setText("000 1111111")
        e["Targa"].setText("CD456EF")
        e["Km"].setText("80.000")
        d.findChildren(QPlainTextEdit)[0].setPlainText("Vibra in autostrada")
        d.findChildren(QPlainTextEdit)[1].setPlainText("Tagliando\nControllo freni")
        if foto:
            from PySide6.QtWidgets import QScrollArea
            ar = d.findChild(QScrollArea)
            d.grab().save(foto.replace(".png", "-accettazione.png"))
            ar.verticalScrollBar().setValue(ar.verticalScrollBar().maximum())
            q.processEvents()
            d.grab().save(foto.replace(".png", "-accettazione2.png"))
        _premi(d, "Salva l'accettazione")
    _nel_dialogo(q, compila)
    n = accettazione(w)
    c = next((x for x in a.tutte_cartelle if x.nome == "Luca Verdi"), None)
    ok(c is not None and c.cliente and c.telefono == "000 1111111", "l'accettazione crea il cliente")
    dati = {x.nome: x.valore for x in leggi_campi(c.campi)} if c else {}
    ok(dati.get("Targa") == "CD456EF" and dati.get("Km") == "", f"vettura nell'archivio, senza i km della visita ({dati})")
    s = S.da_testo(n.testo) if n else None
    ok(n is not None and n.cartella == c.id and s.accettazione and len(s.righe) == 2
       and s.campi[0].valore == "CD456EF" and s.note == "Vibra in autostrada", "scheda dell'accettazione nella cartella")
    h = html_scheda(s, c.nome, (), leggi_intestazione(imp)) if s else ""
    ok("Officina Bianchi" in h and "P. IVA 01234567890" in h and "Firma del cliente" in h, "stampa con intestazione e firma")
    ok("PROBLEMA RIFERITO DAL CLIENTE" in h and "Vibra in autostrada" in h and h.count("height='18'") >= 10 * 5
       and "0,00" not in h, "foglio da riempire: problema, righe vuote, prezzi in bianco")
    if foto and s:
        from tknote.scheda_ui import pdf_scheda
        pdf_scheda(s, foto.replace(".png", "-accettazione.pdf"), c.nome, ["000 1111111"], leggi_intestazione(imp))
    # seconda accettazione dello stesso cliente: i km nuovi sostituiscono i vecchi, niente cartella doppia
    w.indietro()

    def ancora(d):
        from PySide6.QtWidgets import QComboBox, QLabel
        cb = d.findChild(QComboBox)
        stato["vetture"] = [cb.itemText(i) for i in range(cb.count())] if cb else []
        stato["storia"] = " ".join(l.text() for l in d.findChildren(QLabel) if l.text().startswith("Lavori già fatti"))
        e = {x.placeholderText(): x for x in d.findChildren(QLineEdit)}
        stato["km_prima"] = e["Km"].text()
        stato["numero"] = e["Numero"].text()
        e["Km"].setText("95.000")
        _premi(d, "Salva l'accettazione")
    stato = {}
    _nel_dialogo(q, ancora)
    accettazione(w, c)
    w.indietro()
    stessi = [x for x in a.tutte_cartelle if x.nome == "Luca Verdi" and x.cestinata == 0]
    dati = {x.nome: x.valore for x in leggi_campi(stessi[0].campi)}
    ok(len(stessi) == 1 and dati.get("Km") == "" and dati.get("Targa") == "CD456EF",
       f"la vettura scelta non cambia l'archivio, una cartella ({dati})")
    ok(stato.get("vetture") == ["CD456EF", "+ Aggiungi"] and "Tagliando" in stato.get("storia", ""),
       f"la vettura si sceglie e si vedono i lavori già fatti ({stato})")
    ok(stato.get("km_prima") == "" and stato.get("numero") == "2", f"km vuoti e numero nuovo ({stato})")
    # terza accettazione: una vettura nuova si aggiunge all'archivio del cliente, nascosta nella sua cartella
    from tknote.campi_cliente import leggi_mezzi

    def nuova(d):
        from PySide6.QtWidgets import QComboBox
        cb = d.findChild(QComboBox)
        cb.setCurrentIndex(cb.count() - 1)
        q.processEvents()
        e = {x.placeholderText(): x for x in d.findChildren(QLineEdit)}
        e["Targa"].setText("ZZ999ZZ")
        e["Modello"].setText("Fiat Panda")
        if foto:
            d.grab().save(foto.replace(".png", "-vettura-nuova.png"))
        _premi(d, "Salva l'accettazione")
    _nel_dialogo(q, nuova)
    accettazione(w, stessi[0])
    w.indietro()
    mezzi = leggi_mezzi(a.cartella(stessi[0].id).campi)
    ok([m[0].valore for m in mezzi] == ["CD456EF", "ZZ999ZZ"], f"due vetture ({[m[0].valore for m in mezzi]})")

    def guarda(d):
        from PySide6.QtWidgets import QLabel
        stato["storia"] = " ".join(l.text() for l in d.findChildren(QLabel) if l.text().startswith("Lavori già fatti"))
        if foto:
            d.grab().save(foto.replace(".png", "-vetture.png"))
        _premi(d, "Annulla")
    _nel_dialogo(q, guarda)
    accettazione(w, a.cartella(stessi[0].id))
    ok(stato["storia"].count(date.today().strftime("%d/%m/%Y")) == 2, f"due lavori già fatti sulla prima vettura ({stato['storia']!r})")

    # numerazione: tre accettazioni = 1, 2, 3, ognuna col suo PDF
    from tknote.accettazione import accettazioni, accettazioni_da_lavorare, scheda_da_accettazione
    cid = stessi[0].id
    acc = [x for x in accettazioni(a) if x[0].cartella == cid]
    ok(sorted(s_.numero for _, s_ in acc) == ["1", "2", "3"], f"numeri 1, 2, 3 ({[s_.numero for _, s_ in acc]})")
    pdf = sorted(x.nome for x in a.documenti_in(cid) if x.nome.startswith("Accettazione n."))
    ok(len(pdf) == 3 and pdf[0] == "Accettazione n. 1 CD456EF.pdf", f"un PDF per accettazione ({pdf})")

    # stesso numero = correzione: si sovrascrive, accettazione e PDF
    def correggi(d):
        e = {x.placeholderText(): x for x in d.findChildren(QLineEdit)}
        e["Numero"].setText("1")
        q.processEvents()
        stato["ricaricata"] = d.findChildren(QPlainTextEdit)[1].toPlainText()
        e = {x.placeholderText(): x for x in d.findChildren(QLineEdit)}
        stato["spiega"] = " ".join(l.text() for l in d.findChildren(QLabel) if "salvando la correggi" in l.text())
        e["Km"].setText("80.000")
        d.findChildren(QPlainTextEdit)[0].setPlainText("Vibra a 120 all'ora")
        _premi(d, "Salva l'accettazione")
    from PySide6.QtWidgets import QLabel
    _nel_dialogo(q, correggi)
    accettazione(w, a.cartella(cid))
    w.indietro()
    acc = [x for x in accettazioni(a) if x[0].cartella == cid]
    uno = [x for x in acc if x[1].numero == "1"]
    ok(len(acc) == 3 and len(uno) == 1 and uno[0][1].note == "Vibra a 120 all'ora" and stato["spiega"],
       f"stesso numero: corretta, non doppia ({len(acc)}, {stato['spiega']!r})")
    ok(stato["ricaricata"] == "Tagliando\nControllo freni" and len(uno[0][1].righe) == 2,
       f"scrivendo il numero si ricaricano i suoi dati ({stato['ricaricata']!r})")
    pdf = sorted(x.nome for x in a.documenti_in(cid) if x.nome.startswith("Accettazione n."))
    ok(len(pdf) == 3, f"PDF sovrascritto, non aggiunto ({pdf})")

    # dall'accettazione la scheda dei lavori: stesso numero, stessa vettura, i lavori come righe
    ok(len(accettazioni_da_lavorare(a, cid)) == 3, "tre accettazioni da lavorare")
    n = scheda_da_accettazione(w, uno[0][0])
    w.indietro()
    s = S.da_testo(n.testo)
    ok(not s.accettazione and s.numero == "1" and s.campi[0].valore == "CD456EF"
       and [r.testi for r in s.righe if not r.vuota] and s.titolo.endswith("n. 1"),
       f"scheda dei lavori n. 1 ({s.titolo}, {[r.testi for r in s.righe]})")
    ok(len(accettazioni_da_lavorare(a, cid)) == 2, "la n. 1 non è più da lavorare")
    ok(scheda_da_accettazione(w, uno[0][0]).id == n.id, "la seconda volta si apre la stessa scheda")
    w.indietro()

    # l'archivio delle vetture: a parte, lo decide l'utente
    from tknote.accettazione import modifica_mezzo, scheda_da_mezzo

    def aggiungi_mezzo(d):
        e = {x.placeholderText(): x for x in d.findChildren(QLineEdit)}
        e["Targa"].setText("AA111AA")
        e["Modello"].setText("Opel Meriva")
        e["Km"].setText("236000")
        _premi(d, "Salva")
    _nel_dialogo(q, aggiungi_mezzo)
    ok(modifica_mezzo(w, a.cartella(cid)), "vettura aggiunta dall'archivio")
    mezzi = leggi_mezzi(a.cartella(cid).campi)
    ok([m_[0].valore for m_ in mezzi] == ["CD456EF", "ZZ999ZZ", "AA111AA"], f"tre vetture ({[m_[0].valore for m_ in mezzi]})")
    # revisione e bollo della vettura: note con il promemoria nella cartella del cliente
    from datetime import datetime as _dt
    from tknote import dati as _dati
    from tknote.accettazione import EditorScadenze, togli_scadenze

    def scadenze(d):
        e = d.findChild(EditorScadenze)
        stato["editor"] = e is not None
        if e:
            e.scadenze[0].giorno, e.scadenze[0].ripeti = _dt(2030, 3, 15), _dati.DUE_ANNI
            e.scadenze[1].giorno, e.scadenze[1].ripeti = _dt(2030, 1, 31), _dati.ANNO
        _premi(d, "Salva")
    _nel_dialogo(q, scadenze)
    modifica_mezzo(w, a.cartella(cid), 2)
    sc = sorted((n for n in a.tutte_note if n.cartella == cid and n.promemoria and not n.cestinata), key=lambda n: n.titolo)
    ok(stato["editor"] and [(n.titolo, n.ripeti) for n in sc] == [("Bollo AA111AA", _dati.ANNO),
                                                                  ("Revisione AA111AA", _dati.DUE_ANNI)]
       and sc[1].promemoria == int(_dt(2030, 3, 15, 9).timestamp() * 1000), f"scadenze della vettura ({[n.titolo for n in sc]})")

    def rilette(d):
        e = d.findChild(EditorScadenze)
        stato["date"] = [s.giorno for s in e.scadenze] if e else []
        if foto:
            from PySide6.QtWidgets import QScrollArea
            ar = d.findChild(QScrollArea)
            ar.verticalScrollBar().setValue(ar.verticalScrollBar().maximum())
            q.processEvents()
            d.grab().save(foto.replace(".png", "-scadenze.png"))
        _premi(d, "Salva")
    _nel_dialogo(q, rilette)
    modifica_mezzo(w, a.cartella(cid), 2)
    ok(stato["date"] == [_dt(2030, 3, 15, 9), _dt(2030, 1, 31, 9)]
       and len([n for n in a.tutte_note if n.cartella == cid and n.promemoria and not n.cestinata]) == 2,
       "le scadenze si rileggono, niente doppioni")
    togli_scadenze(a, cid, mezzi[2])
    ok(not [n for n in a.tutte_note if n.cartella == cid and n.promemoria and not n.cestinata],
       "vettura tolta: le sue scadenze vanno nel cestino")
    if foto:
        from tknote.accettazione import archivio_mezzi

        def guarda_archivio(d):
            q.processEvents()
            d.grab().save(foto.replace(".png", "-archivio-vetture.png"))
            _premi(d, "Chiudi")
        _nel_dialogo(q, guarda_archivio)
        archivio_mezzi(w, a.cartella(cid))
    m_auto = next(x for x in MODELLI_PRONTI if x.id == "auto")
    n2 = scheda_da_mezzo(w, a.cartella(cid), mezzi[2], m_auto)
    w.indietro()
    s2 = S.da_testo(n2.testo)
    dati2 = {x.nome: x.valore for x in s2.campi}
    ok(dati2.get("Targa") == "AA111AA" and dati2.get("Modello") == "Opel Meriva" and dati2.get("Km") == "",
       f"scheda da una vettura: i suoi dati, km vuoti ({dati2})")

    # da una sottocartella del cliente («Manutenzione veicolo») si fa tutto come dalla sua cartella
    from tknote.accettazione import cliente_di, scheda_lavori_numero
    sotto = a.salva_cartella(Cartella(nome="Manutenzione veicolo", padre=cid))
    ok(cliente_di(a, sotto.id).id == cid, "la sottocartella è del cliente")

    def da_sotto(d):
        e = {x.placeholderText(): x for x in d.findChildren(QLineEdit)}
        stato["nome"], stato["targa"], stato["numero"] = e["Nome e cognome (o ragione sociale)"].text(), \
            e["Targa"].text(), e["Numero"].text()
        e["Km"].setText("97.000")
        _premi(d, "Salva l'accettazione")
    _nel_dialogo(q, da_sotto)
    n3 = accettazione(w, cliente_di(a, sotto.id), sotto.id)
    w.indietro()
    ok(stato["nome"] == "Luca Verdi" and stato["targa"] == "CD456EF", f"cliente e vettura presi da soli ({stato})")
    ok(n3 is not None and n3.cartella == sotto.id, "l'accettazione resta nella sottocartella")
    num = stato["numero"]
    pdf = [x.nome for x in a.documenti_in(sotto.id) if x.nome.startswith(f"Accettazione n. {num} ")]
    ok(len(pdf) == 1, f"PDF nella sottocartella ({pdf})")
    ok(num in [s_.numero for _, s_ in accettazioni_da_lavorare(a, sotto.id)]
       and len(accettazioni_da_lavorare(a, sotto.id)) == len(accettazioni_da_lavorare(a, cid)),
       "le accettazioni del cliente si vedono anche dalla sottocartella")
    n4 = scheda_da_accettazione(w, n3, sotto.id)
    w.indietro()
    ok(n4.cartella == sotto.id and scheda_lavori_numero(a, sotto.id, num).id == n4.id, "scheda dei lavori nella sottocartella")
    n5 = scheda_da_mezzo(w, cliente_di(a, sotto.id), mezzi[0], m_auto, sotto.id)
    w.indietro()
    ok(n5.cartella == sotto.id, "scheda da una vettura nella sottocartella")

    # il menu delle vetture si legge: scritte chiare su fondo scuro (era bianco su bianco)
    from PySide6.QtWidgets import QComboBox

    def tendina(d):
        cb = d.findChild(QComboBox)
        cb.showPopup()
        q.processEvents()
        im = cb.view().grab().toImage()
        p_ = im.pixelColor(im.width() - 12, im.height() - 6)
        stato["fondo"] = p_.lightness() if p_.alpha() == 255 else 255  # trasparente = bianco, su Windows
        stato["scritta"] = max(im.pixelColor(x, y).lightness() for x in range(0, im.width(), 1)
                               for y in range(im.height() // 2, im.height()))
        if foto:
            cb.view().grab().save(foto.replace(".png", "-tendina.png"))
        cb.hidePopup()
        _premi(d, "Annulla")
    _nel_dialogo(q, tendina)
    accettazione(w, a.cartella(cid))
    ok(stato["fondo"] < 90 and stato["scritta"] > 180, f"tendina leggibile ({stato['fondo']}, {stato['scritta']})")

    # dalla prima pagina dritti alla manutenzione: il cliente (cercato per targa), poi la vettura
    from PySide6.QtWidgets import QFrame, QListWidget, QPushButton
    from tknote.accettazione import cerca_clienti
    ok([c.id for c in cerca_clienti(a, "zz 999")] == [cid], "cliente trovato dalla targa")
    ok(cerca_clienti(a, "nessuno così") == [], "ricerca senza risultati")

    def cliente(d):
        e = d.findChild(QLineEdit)
        e.setText("zz999")
        q.processEvents()
        stato["trovati"] = d.findChild(QListWidget).count()
        if foto:
            d.grab().save(foto.replace(".png", "-scegli-cliente.png"))
        _nel_dialogo(q, vettura)
        _premi(d, "Continua")

    def vettura(d):
        if foto:
            d.grab().save(foto.replace(".png", "-scegli-vettura.png"))
        next(b for b in d.findChildren(QPushButton) if "ZZ999ZZ" in b.text()).click()
    prima = {x.id for x in a.tutte_note}
    while w.pila:
        w.indietro()
    w.sezione("cartelle")
    q.processEvents()
    if foto:
        w.resize(w.minimumSize())
        q.processEvents()
        w.grab().save(foto.replace(".png", "-cartelle.png"))
    _nel_dialogo(q, cliente)
    b = w._pagina_attuale().b_scheda
    ok(b.text().strip() == "Manutenzione auto", f"tasto nella prima pagina ({b.text()})")
    b.click()
    nuove = [x for x in a.tutte_note if x.id not in prima]
    s6 = S.da_testo(nuove[0].testo) if nuove else None
    ok(stato["trovati"] == 1 and len(nuove) == 1 and nuove[0].cartella == cid and not s6.accettazione
       and s6.campi[0].valore == "ZZ999ZZ", "scheda della vettura scelta nella cartella del cliente")
    # nella manutenzione si vedono i lavori già fatti su quella vettura, non quelli delle altre
    q.processEvents()
    l = _storia(w)
    ok(l == [], f"nata dalla n. 3, la sola visita di quella vettura: niente da ripetere ({l})")
    p = w._pagina_attuale().pannello
    p._campo(p.s.campi[0], "nessuna")
    ok(_storia(w) == [], "targa senza lavori: niente elenco")
    p._campo(p.s.campi[0], "cd 456 ef")
    q.processEvents()
    l = _storia(w)
    ok(len(l) == 3 and any("Tagliando" in x for x in l), f"targa cambiata: i suoi lavori, i tre più recenti ({l})")
    p._storia_apri()
    tutti = _storia(w)
    ok(len(tutti) > 3, f"«Mostra tutti» ({len(tutti)})")
    p._storia_apri()
    q.processEvents()
    if foto:
        w.resize(1180, 900)
        q.processEvents()
        w.grab().save(foto.replace(".png", "-manutenzione-storia.png"))
    prima_p = len(w.pila)
    next(r for r in p.storia_f.findChildren(QFrame, "lavorofatto") if not r.isHidden()).clic.emit()
    ok(len(w.pila) == prima_p + 1 and w._pagina_attuale().scheda.accettazione, "un clic apre il lavoro di prima")
    w.indietro()
    ok(w._pagina_attuale().pannello is p, "e indietro si torna alla manutenzione")
    w.indietro()
    # una manutenzione nuova partita dalla vettura (senza accettazione): i lavori di prima ci sono subito
    m_zz = next(x for x in leggi_mezzi(a.cartella(cid).campi) if x[0].valore == "ZZ999ZZ")
    scheda_da_mezzo(w, a.cartella(cid), m_zz, m_auto)
    l = _storia(w)
    ok(len(l) == 1 and "Accettazione n. 3" in l[0], f"manutenzione da una vettura: i suoi lavori ({l})")
    w.indietro()
    # la scheda nata dall'accettazione non ripete la sua stessa accettazione
    w.apri_nota(n)
    s7 = w._pagina_attuale().scheda
    ok(not any(f"n. {s7.numero} " in x or x.endswith(f"n. {s7.numero}") for x in _storia(w)), f"senza la sua accettazione ({_storia(w)})")
    w.indietro()
    # nell'accettazione lo storico è subito sotto la vettura, senza scorrere

    def in_vista(d):
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QScrollArea
        q.processEvents()
        st = next(x for x in d.findChildren(QLabel) if x.text().startswith("Lavori già fatti"))
        vp = d.findChild(QScrollArea).viewport()
        y = st.mapTo(vp, QPoint(0, 0)).y()
        stato["y"], stato["alto"] = y, vp.height()
        if foto:
            d.grab().save(foto.replace(".png", "-accettazione-storia.png"))
        _premi(d, "Annulla")
    _nel_dialogo(q, in_vista)
    accettazione(w, a.cartella(cid))
    # «Salva» nelle schede e nei conti nuovi: senza, all'uscita si chiede
    def risposta(tasto):
        def fai(d):
            stato["chiesto"] = stato.get("chiesto", 0) + 1
            if foto and tasto == "Salva":
                d.grab().save(foto.replace(".png", "-salvare.png"))
            _premi(d, tasto)
        return fai
    m_ = leggi_mezzi(a.cartella(cid).campi)[0]
    conta = lambda: len([x for x in a.tutte_note if x.scheda])  # noqa: E731
    quante = conta()
    scheda_da_mezzo(w, a.cartella(cid), m_, m_auto)
    ed = w._pagina_attuale()
    ok(ed.b_salva.isVisible() and "premi «Salva»" in ed.info.text(), "scheda nuova: c'è il tasto «Salva»")
    _nel_dialogo(q, risposta("Non salvare"))
    w.esci()
    q.processEvents()
    ok(stato.get("chiesto") == 1 and conta() == quante, f"«Non salvare»: nella cartella non resta niente ({conta()}, {quante})")
    ok(not a.cestino or all(x.id != ed.n.id for x in a.cestino if hasattr(x, "scheda")), "nemmeno nel cestino")
    scheda_da_mezzo(w, a.cartella(cid), m_, m_auto)
    _nel_dialogo(q, risposta("Salva"))
    w.esci()
    ok(stato["chiesto"] == 2 and conta() == quante + 1, "uscendo, «Salva» la tiene")
    n8 = scheda_da_mezzo(w, a.cartella(cid), m_, m_auto)
    ed = w._pagina_attuale()
    ed.b_salva.click()
    ok(not ed.b_salva.isVisible(), "premuto «Salva» il tasto sparisce")
    ed.pannello._campo(ed.scheda.campi[2], "99000")
    ed.modificato()
    w.esci()
    ok(stato["chiesto"] == 2 and conta() == quante + 2 and "99000" in a.nota(n8.id).testo,
       "dopo «Salva» si esce senza domande e le modifiche restano")
    w.apri_nota(a.nota(n8.id))
    ok(not w._pagina_attuale().b_salva.isVisible(), "una scheda già salvata si riapre senza tasto")
    w.esci()
    m_scheda = len(w.pila)
    from tknote.dati import Nota
    from tknote.editor import EditorNota
    w._apri(EditorNota(w, Nota(scheda=True, cartella=cid, testo=S.da_modello(m_auto).testo)))
    w.esci()
    ok(stato["chiesto"] == 2 and conta() == quante + 2 and len(w.pila) == m_scheda,
       "aperta e richiusa senza scrivere: non resta e non chiede")
    ok(0 <= stato["y"] and stato["y"] + 40 < stato["alto"], f"storico in vista nell'accettazione ({stato['y']} su {stato['alto']})")


if __name__ == "__main__":
    prove_dati()
    prove_gui(sys.argv[1] if len(sys.argv) > 1 else None)
    print("\n" + ("TUTTO OK" if not ERRORI else f"{len(ERRORI)} PROVE FALLITE"))
    sys.exit(1 if ERRORI else 0)
