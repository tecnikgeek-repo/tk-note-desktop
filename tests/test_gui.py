"""Prova dell'interfaccia senza schermo: scrive una nota e una lista come farebbe una persona, le salva, sposta,
elimina e ripristina. Uso: QT_QPA_PLATFORM=offscreen python tests/test_gui.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TKNOTE_DATA"] = tempfile.mkdtemp(prefix="tknote-gui-")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from tknote import app as tkapp  # noqa: E402
from tknote.dati import Cartella  # noqa: E402
from tknote.editor import EditorNota  # noqa: E402
from tknote.util import Settings  # noqa: E402

ERRORI = []


def ok(cond, testo):
    print(("OK   " if cond else "NO   ") + testo)
    if not cond:
        ERRORI.append(testo)


def main():
    q = tkapp._prepara_app()
    imp = Settings()
    a = tkapp.apri_archivio()
    w = tkapp.MainWindow(imp, a)
    w.show()
    q.processEvents()

    # nota nuova: titolo + testo, si salva da sola, Esc torna indietro
    w.nuova_nota(False)
    ed = w._pagina_attuale()
    ok(isinstance(ed, EditorNota), "si apre l'editor")
    QTest.keyClicks(ed.titolo, "Chiamare Rossi")
    QTest.keyClick(ed.titolo, Qt.Key.Key_Return)
    QTest.keyClicks(ed.testo, "Numero 333 1234567, via Roma 12")
    QTest.qWait(1200)
    ok(len(a.note) == 1 and a.note[0].titolo == "Chiamare Rossi", "salvata da sola dopo la pausa")
    ok(ed.chip_w.isVisibleTo(ed) and ed.chip.count() == 2, f"collegamenti trovati ({ed.chip.count()})")
    w.indietro()
    ok(not w.pila and a.nota_aperta is None, "indietro: editor chiuso")
    ok(a.note[0].testo == "Numero 333 1234567, via Roma 12", "testo salvato")

    # nota vuota: non si salva
    w.nuova_nota(False)
    w.indietro()
    ok(len(a.tutte_note) == 1, "nota vuota non salvata")

    # lista: Invio crea la voce successiva, spunta, togli fatte
    w.nuova_nota(True)
    ed = w._pagina_attuale()
    QTest.keyClicks(ed.titolo, "Spesa")
    campo = ed.voci[0].campo
    QTest.keyClicks(campo, "Latte")
    QTest.keyClick(campo, Qt.Key.Key_Return)
    QTest.keyClicks(ed.voci[1].campo, "Pane")
    QTest.keyClick(ed.voci[1].campo, Qt.Key.Key_Return)
    QTest.keyClicks(ed.voci[2].campo, "Uova")
    ed.voci[1].casella.setChecked(True)
    ed.sposta_voce(ed.voci[2], -1)
    w.indietro()
    lista = next(n for n in a.note if n.lista)
    ok([(r.testo, r.fatta) for r in lista.righe] == [("Latte", False), ("Uova", False), ("Pane", True)],
       f"righe della lista ({[(r.testo, r.fatta) for r in lista.righe]})")

    # cartella cliente, sposta la nota dentro, contatori
    c = a.salva_cartella(Cartella(nome="Rossi", cliente=True, telefono="333 1234567"))
    n = next(x for x in a.note if not x.lista)
    n.cartella = c.id
    a.salva_nota(n, toccata=False)
    w.sezione("cartelle")
    q.processEvents()
    w.apri_cartella(c)
    q.processEvents()
    ok(w._pagina_attuale().cid == c.id, "cartella aperta")
    ok(a.conteggio(c.id) == (0, 1, 0), "la nota è nella cartella")

    # cestino con annulla, poi elimina per sempre
    a.cestina(c)
    q.processEvents()
    QTest.qWait(100)
    ok(not w.pila, "cartella cestinata: la pagina si chiude da sola")
    ok(len(a.note) == 1, "la nota dentro sparisce con la cartella")
    a.ripristina(c)
    ok(len(a.note) == 2, "ripristinata con la nota")

    # ricerca
    w.sezione("cerca")
    w.radici["cerca"].campo.setText("uova")
    QTest.qWait(400)
    ok("1 risultato" in w.radici["cerca"].l_sotto.text(), f"ricerca ({w.radici['cerca'].l_sotto.text()})")

    # PIN e nota protetta
    w.sicurezza.imposta("1234")
    ok(w.sicurezza.verifica("1234") and not w.sicurezza.verifica("0000"), "PIN verificato")
    w.sicurezza.rimuovi()
    ok(not w.sicurezza.ha_pin, "PIN tolto")

    # promemoria già passato: avviso dal vassoio
    from datetime import datetime, timedelta
    n.promemoria = int((datetime.now() - timedelta(seconds=5)).timestamp() * 1000)
    a.salva_nota(n, toccata=False)
    w._promemoria_da = datetime.now() - timedelta(seconds=30)
    w._controlla_promemoria()
    ok(w._nota_avvisata == n.id, "promemoria suonato")
    w.close()
    print("\n" + ("TUTTO OK" if not ERRORI else f"{len(ERRORI)} PROVE FALLITE"))
    return 1 if ERRORI else 0


if __name__ == "__main__":
    sys.exit(main())
