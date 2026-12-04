"""Dati d'esempio e foto di controllo (--selftest <file.png>): gira in una cartella temporanea, mai sui dati veri."""
import os
import tempfile
from datetime import datetime, timedelta

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from tknote.dati import Cartella, Nota, RigaLista



def _ms(d):
    return int(d.timestamp() * 1000)


_TIPI = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
         'content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships'
         '+xml"/><Default Extension="xml" ContentType="application/xml"/>{}</Types>')
_REL = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
        'relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/{}" Target="{}"/></Relationships>')


def _x(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _scrivi_xlsx(percorso, righe):
    """Un foglio Excel minimo, scritto a mano (niente librerie in più)."""
    import zipfile
    celle = "".join(
        f'<row r="{i + 1}">' + "".join(f'<c r="{chr(65 + j)}{i + 1}" t="inlineStr"><is><t>{_x(v)}</t></is></c>'
                                       for j, v in enumerate(r)) + "</row>" for i, r in enumerate(righe))
    with zipfile.ZipFile(percorso, "w") as z:
        z.writestr("[Content_Types].xml", _TIPI.format(
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'))
        z.writestr("_rels/.rels", _REL.format("officeDocument", "xl/workbook.xml"))
        z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.'
                   'openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/'
                   'officeDocument/2006/relationships"><sheets><sheet name="Preventivo" sheetId="1" r:id="rId1"/>'
                   '</sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", _REL.format("worksheet", "worksheets/sheet1.xml"))
        z.writestr("xl/worksheets/sheet1.xml", '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://'
                   f'schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{celle}</sheetData></worksheet>')


def _scrivi_docx(percorso, paragrafi):
    """Un documento Word minimo."""
    import zipfile
    corpo = "".join(f"<w:p><w:r><w:t>{_x(p)}</w:t></w:r></w:p>" for p in paragrafi)
    with zipfile.ZipFile(percorso, "w") as z:
        z.writestr("[Content_Types].xml", _TIPI.format(
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
            'wordprocessingml.document.main+xml"/>'))
        z.writestr("_rels/.rels", _REL.format("officeDocument", "word/document.xml"))
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.'
                   f'openxmlformats.org/wordprocessingml/2006/main"><w:body>{corpo}</w:body></w:document>')


def riempi(a):
    oggi = datetime.now().replace(second=0, microsecond=0)
    rossi = a.salva_cartella(Cartella(nome="Rossi Mario", cliente=True, colore=5, telefono="333 1234567",
                                      email="mario.rossi@esempio.it", indirizzo="Via Roma 12, 80138 Napoli (NA)"))
    bianchi = a.salva_cartella(Cartella(nome="Bianchi srl", cliente=True, colore=3, telefono="081 5551234"))
    prev = a.salva_cartella(Cartella(nome="Preventivi", padre=rossi.id, colore=1))
    a.salva_cartella(Cartella(nome="Casa", colore=6))
    a.salva_cartella(Cartella(nome="Idee per il sito", colore=2))
    a.salva_nota(Nota(titolo="Sopralluogo cucina", cartella=rossi.id, colore=1,
                      testo="Misure prese: parete 3,20 m.\nRichiamare il signor Rossi al 333 1234567 per il colore "
                            "delle ante.\nMandare il preventivo a mario.rossi@esempio.it\nIndirizzo: Via Roma 12, "
                            "80138 Napoli (NA)\nCatalogo su www.esempio.it",
                      promemoria=_ms(oggi.replace(hour=16, minute=30) + timedelta(days=1))))
    a.salva_nota(Nota(lista=True, titolo="Spesa", colore=3, righe=[
        RigaLista("Latte"), RigaLista("Pane", True), RigaLista("Caffè"), RigaLista("Mele"), RigaLista("Detersivo", True)]))
    a.salva_nota(Nota(titolo="Riunione del lunedì", colore=5, testo="Ordine del giorno:\n- nuovi clienti\n- fatture "
                                                                     "di novembre\n- ferie di Natale",
                      promemoria=_ms(oggi.replace(hour=9, minute=0) + timedelta(days=(7 - oggi.weekday()) % 7 or 7)),
                      ripeti=2))
    a.salva_nota(Nota(titolo="Password del Wi-Fi ufficio", colore=7, testo="non si vede", protetta=True))
    a.salva_nota(Nota(titolo="Idee", colore=6, testo="Un calendario dei lavori condiviso con i clienti.\nFoto prima e "
                                                     "dopo per ogni cantiere."))
    a.salva_nota(Nota(titolo="Consegna Bianchi", cartella=bianchi.id, colore=0, fatta=True,
                      testo="Consegnato il 2 dicembre, tutto firmato."))
    a.salva_nota(Nota(lista=True, titolo="Da portare in cantiere", colore=4, cartella=rossi.id, righe=[
        RigaLista("Metro laser", True), RigaLista("Campioni delle ante"), RigaLista("Catalogo maniglie")]))
    a.salva_nota(Nota(titolo="Auguri", colore=8, testo="Biglietti di auguri per i clienti entro il 15 dicembre."))
    tmp = tempfile.mkdtemp(prefix="tknote-demo-")
    xlsx = os.path.join(tmp, "preventivo.xlsx")
    _scrivi_xlsx(xlsx, [["Articolo", "Quantità", "Prezzo"], ["Ante laccate", "6", "1.234,50 €"],
                        ["Maniglie", "12", "96,00 €"], ["Piano in quarzo", "1", "780,00 €"]])
    a.aggiungi_documento(prev.id, "Preventivo cucina.xlsx", xlsx)
    docx = os.path.join(tmp, "contratto.docx")
    _scrivi_docx(docx, ["Contratto di fornitura", "Tra la ditta e il signor Mario Rossi.",
                        "Consegna prevista entro gennaio."])
    a.aggiungi_documento(rossi.id, "Contratto.docx", docx)
    try:
        import pymupdf as fitz
        pdf = os.path.join(tmp, "Planimetria.pdf")
        doc = fitz.open()
        for i in range(3):
            p = doc.new_page()
            p.insert_text((72, 90), f"Planimetria — pagina {i + 1}", fontsize=22)
            p.draw_rect(fitz.Rect(72, 130, 520, 700), color=(0.92, 0.35, 0.05), width=2)
            p.insert_text((90, 170), "Cucina 3,20 x 2,80 m", fontsize=14)
        doc.save(pdf)
        a.aggiungi_documento(rossi.id, "Planimetria.pdf", pdf)
    except Exception as e:  # noqa: BLE001
        print(f"PDF d'esempio: {e!r}")
    vecchia = a.salva_nota(Nota(titolo="Appunti vecchi", colore=7, testo="da buttare"))
    a.cestina(vecchia)
    arch = a.salva_nota(Nota(titolo="Fatture 2025", colore=2, testo="Tutte inviate al commercialista."))
    arch.archiviata = True
    a.salva_nota(arch, toccata=False)


def foto(app, win, base):
    """Una foto per schermata: base-note.png, base-griglia.png, …"""
    radice, est = os.path.splitext(base)
    win.resize(1360, 860)
    win.show()
    a = win.archivio
    rossi = next(c for c in a.cartelle if c.nome == "Rossi Mario")
    passi = []

    def scatta(nome):
        QApplication.processEvents()
        win.grab().save(f"{radice}-{nome}{est}")

    def passo(f, nome):
        passi.append((f, nome))

    passo(lambda: win.sezione("note"), "note")
    passo(lambda: (win.impostazioni.setValue("vista", "griglia"), win.aggiorna_tutto()), "griglia")
    passo(lambda: (win.impostazioni.setValue("vista", "righe"), win.sezione("cartelle")), "cartelle")
    passo(lambda: win.apri_cartella(rossi), "cartella")
    passo(lambda: win.apri_nota(next(n for n in a.note if n.titolo == "Sopralluogo cucina")), "nota")
    passo(lambda: (win.sezione("note"), win.apri_nota(next(n for n in a.note if n.titolo == "Spesa"))), "lista")
    passo(lambda: win.sezione("calendario"), "calendario")
    passo(lambda: win.sezione("impostazioni"), "impostazioni")
    passo(lambda: (win.sezione("cartelle"), win.apri_documento(next(d for d in a.documenti if d.estensione == "xlsx"))),
          "foglio")
    passo(lambda: (win.sezione("cartelle"), win.apri_documento(next(d for d in a.documenti if d.estensione == "pdf"))),
          "pdf")
    passo(lambda: (win.sezione("cerca"), win.radici["cerca"].campo.setText("rossi")), "cerca")
    passo(lambda: win.sezione("cestino"), "cestino")
    passo(lambda: (win.sezione("note"), win.avvisa("Nota spostata nel cestino", annulla=lambda: None)), "avviso")

    errori = []
    for est_doc in ("xlsx", "docx", "pdf"):
        if not any(d.estensione == est_doc for d in a.documenti):
            errori.append(f"documento d'esempio {est_doc} mancante")

    def controlla(nome):
        p = win._pagina_attuale()
        if nome == "pdf" and not (getattr(p, "_pagine", None) and p._pagine[0].pixmap() is not None
                                  and not p._pagine[0].pixmap().isNull()):
            errori.append("PDF non disegnato")
        if nome == "foglio" and not getattr(p, "_tabelle", None):
            errori.append("foglio Excel non letto")
        if nome == "nota" and getattr(p, "chip", None) is not None and p.chip.count() < 4:
            errori.append(f"collegamenti nella nota: {p.chip.count()} invece di 4")

    def avanti(i=0):
        if i > 0:
            controlla(passi[i - 1][1])
            scatta(passi[i - 1][1])
        if i >= len(passi):
            with open(f"{radice}-esito.txt", "w", encoding="utf-8") as fh:
                fh.write("OK" if not errori else "; ".join(errori))
            app.quit()
            return
        try:
            passi[i][0]()
        except Exception as e:  # noqa: BLE001
            errori.append(f"passo {passi[i][1]}: {e!r}")
        QTimer.singleShot(900, lambda: avanti(i + 1))
    QTimer.singleShot(500, avanti)
    app.exec()
