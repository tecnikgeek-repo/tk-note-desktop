"""Collaudo della versione Store dentro il suo pacchetto: tk-note.exe --prova-store <prima|alias|dopo|nuovo> <cartella>.

Scrive <fase>.json nella cartella. I dati «del sito» e il finto tk-clienti li prepara tests/prepara_store.py; da fuori
del pacchetto guarda .github/workflows/store-prova.yml."""
import json
import os
import sys
import traceback
import urllib.parse


def run(fase, cartella):
    from tknote import VERSION, coppia, lingua, sincro, store, tk_coppia, vault
    from tknote.app import _prepara_app, apri_archivio
    from tknote.dati import Cartella, Nota
    from tknote.util import data_dir
    esito = {"fase": fase, "versione": VERSION}

    def prova(nome, f):
        try:
            esito[nome] = f()
        except Exception:  # noqa: BLE001
            esito[nome] = "ERRORE " + traceback.format_exc()[-700:]

    def fine():
        tmp = os.path.join(cartella, fase + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(esito, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, os.path.join(cartella, fase + ".json"))
        os._exit(0)

    prova("da_store", store.da_store)
    prova("id_app", store.id_app)
    prova("eseguibile", store.eseguibile)

    def icona():
        """Icona sul Desktop: identità dell'app dentro il pacchetto e collegamento creato (poi cancellato)."""
        from tknote import tk_icona_store
        if not tk_icona_store.id_app():
            return False
        f = tk_icona_store.crea("tk-note-prova", "prova")
        ok = os.path.isfile(f)
        os.remove(f)
        return ok
    prova("icona_desktop", icona)
    prova("cartella_dati", data_dir)
    if fase == "alias":  # aperto da fuori, come fa tk-clienti
        fine()
    app = _prepara_app()
    archivio = apri_archivio()
    sito = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "tk-note", "Dati")

    def clienti():
        return {c.nome for c in archivio.cartelle}
    prova("dati_del_sito", lambda: os.path.normcase(data_dir()) == os.path.normcase(sito))
    prova("clienti_del_sito", lambda: "Rossi Mario" in clienti())
    prova("lingua_del_sito", lambda: lingua.LINGUA == "it")  # chi usava già tk-note resta in italiano
    if fase in ("prima", "nuovo"):
        def scrivi():
            c = archivio.salva_cartella(Cartella(nome="Store àèìòù", cliente=True))
            return archivio.salva_nota(Nota(titolo="Nota dallo Store", cartella=c.id, colore=1)).id > 0
        prova("scrive_dati", scrivi)
    else:
        prova("dati_conservati", lambda: {"Rossi Mario", "Store àèìòù"} <= clienti())
    prova("certificati", lambda: len(sincro._contesto_ssl().get_ca_certs()) > 50)

    def segreti():
        """Il collegamento a Google Drive fatto con la versione del sito e quello fatto qui si leggono sempre."""
        if fase != "dopo":
            vault.set_secret("prova-store", "chiave àè")
        return vault.get_secret("prova-store") == "chiave àè" and \
            (fase == "nuovo" or vault.get_secret("prova-sito") == "chiave del sito àè")
    prova("segreti", segreti)

    def accesso():
        """Accesso vero fino alla pagina di Google; il ritorno su 127.0.0.1 lo fa un altro processo, come il browser."""
        def browser(url):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            t = os.path.join(cartella, "login.tmp")
            with open(t, "w", encoding="utf-8") as fh:
                fh.write(f"{q['redirect_uri'][0]}/?error=access_denied&state={q['state'][0]}")
            os.replace(t, os.path.join(cartella, f"login-{fase}.txt"))
            return True
        try:
            sincro.AccessoGoogle(vault).collega(apri_browser=browser, attesa=60)
        except sincro.Frase as e:
            esito["accesso_risposta"] = str(e)
            return str(e) == lingua.T("Collegamento annullato.")
        return False
    if fase == "prima":
        prova("accesso_google", accesso)

    def con_tk_clienti():
        coppia.battito()
        esito["comando"] = tk_coppia.info("tk-note")["comando"]
        return tk_coppia.installato("tk-clienti") and tk_coppia.manda("tk-note", "tk-clienti", {"cosa": "preventivo"})
    prova("coppia_con_tk_clienti", con_tk_clienti)

    f_pdf = os.path.join(cartella, fase + ".pdf")

    def pdf():
        from tknote.scheda import Scheda
        from tknote.scheda_ui import pdf_scheda
        with open(os.path.join(cartella, "scheda.txt"), encoding="utf-8") as fh:
            pdf_scheda(Scheda.da_testo(fh.read()), f_pdf, "Rossi Mario")
        return os.path.getsize(f_pdf) > 2000
    prova("pdf", pdf)

    def leggi_pdf():
        import pymupdf
        with pymupdf.open(f_pdf) as d:
            return "Rossi" in d[0].get_text() and d[0].get_pixmap().width > 300
    prova("leggi_pdf", leggi_pdf)

    def excel():
        from tknote.lettura import Foglio, leggi_documento
        from tknote.scrittura import scrivi_xlsx
        f = os.path.join(cartella, fase + ".xlsx")
        with open(f, "wb") as fh:
            fh.write(scrivi_xlsx([Foglio("Prova", [["Articolo", "Prezzo"], ["Perché", "12,50"]])]))
        with open(f, "rb") as fh:
            return "Perché" in str(leggi_documento("xlsx", fh.read())[0].righe)
    prova("excel", excel)

    def stampanti():
        from PySide6.QtPrintSupport import QPrinterInfo
        esito["nomi_stampanti"] = QPrinterInfo.availablePrinterNames()
        return len(esito["nomi_stampanti"]) > 0
    prova("stampanti", stampanti)
    app.processEvents()
    fine()
