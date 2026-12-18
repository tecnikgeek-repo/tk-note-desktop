"""Per la prova del pacchetto Store: i dati di chi usava tk-note scaricato dal sito e un finto tk-clienti del sito.

    python tests/prepara_store.py <cartella Dati del sito> <cartella della prova>"""
import json
import os
import shutil
import sys

DATI, PROVA = sys.argv[1], sys.argv[2]
os.environ.update(TKNOTE_DATA=DATI, TKNOTE_LINGUA="it", QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.makedirs(DATI, exist_ok=True)
from tknote import demo, tk_coppia, vault  # noqa: E402
from tknote.app import apri_archivio  # noqa: E402
from tknote.util import Settings  # noqa: E402

demo.riempi(apri_archivio())
Settings().setValue("welcome_ok", True)
Settings().setValue("settore", "altro")
vault.set_secret("prova-sito", "chiave del sito àè")  # come il collegamento a Google Drive: cifrata da Windows
shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "campioni", "scheda-dal-telefono.txt"),
            os.path.join(PROVA, "scheda.txt"))
finto = os.path.join(PROVA, "tk-clienti-finto", "run.py")
os.makedirs(os.path.dirname(finto), exist_ok=True)
with open(finto, "w", encoding="utf-8") as fh:
    fh.write(f"open({os.path.join(PROVA, 'tk-clienti-aperto.txt')!r}, 'w').close()\n")
with open(os.path.join(tk_coppia.cartella(), "tk-clienti.json"), "w", encoding="utf-8") as fh:
    json.dump({"slug": "tk-clienti", "versione": "1.6.0", "comando": [sys.executable, finto], "pid": 0, "vivo": 0}, fh)
print("pronto", DATI)
