"""Controlla le traduzioni: ogni T("…") e noti("…") del codice è in lingue.py, con gli stessi segnaposto in tutte le lingue.

    python tests/prova_lingue.py"""
import ast
import glob
import os
import string
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["TKNOTE_LINGUA"] = "it"
from tknote.lingua import LINGUE, cerca  # noqa: E402
from tknote.lingue import ORDINE, TESTI  # noqa: E402


class Visti(dict):
    usati = set()

    def __getitem__(self, k):
        self.usati.add(k)
        return super().__getitem__(k)


def segnaposto(s):
    return sorted({x[1] for x in string.Formatter().parse(s) if x[1] is not None})


errori = []
assert [c for c, _ in LINGUE] == list(ORDINE) + ["it"], "lingue diverse fra lingua.py e lingue.py"
for it, voci in TESTI.items():
    if len(voci) != len(ORDINE) or not all(v.strip() for v in voci):
        errori.append(f"traduzione vuota: {it!r}")
    for codice, v in zip(ORDINE, voci):
        if segnaposto(v) != segnaposto(it):
            errori.append(f"segnaposto diversi ({codice}): {it!r}")
        if v.count("*.") != it.count("*.") or v.count(";;") != it.count(";;"):
            errori.append(f"filtro dei file diverso ({codice}): {it!r}")
catalogo = Visti((k, k) for k in TESTI)
n = 0
for f in sorted(glob.glob(os.path.join(ROOT, "tknote", "*.py"))):
    with open(f, encoding="utf-8") as fh:
        albero = ast.parse(fh.read())
    for x in ast.walk(albero):
        nome = getattr(getattr(x, "func", None), "id", getattr(getattr(x, "func", None), "attr", ""))
        if not isinstance(x, ast.Call) or nome not in ("T", "in_lingua", "noti") or not x.args:
            continue
        dove = f"{os.path.basename(f)}:{x.lineno}"
        if nome == "noti":  # testi che arrivano dai dati e si traducono quando si mostrano
            for a in x.args:
                n += 1
                if not isinstance(a, ast.Constant) or cerca(a.value, catalogo) is None:
                    errori.append(f"{dove} noti() senza traduzione: {ast.unparse(a)[:80]}")
            continue
        testo = x.args[0]
        if isinstance(testo, ast.JoinedStr):
            errori.append(f"{dove} f-string dentro T(): usare {{0}} e gli argomenti")
        elif isinstance(testo, ast.Constant):
            n += 1
            if cerca(testo.value, catalogo) is None:
                errori.append(f"{dove} senza traduzione: {testo.value!r}")
            if len(segnaposto(testo.value)) != len(x.args) - 1 and nome == "T" and len(x.args) > 1:
                errori.append(f"{dove} argomenti sbagliati: {testo.value!r}")
for it in TESTI:
    if it not in catalogo.usati:
        errori.append(f"traduzione non usata: {it!r}")
print("\n".join(errori) or f"OK: {n} testi nel codice, {len(TESTI)} voci in {len(ORDINE)} lingue")
sys.exit(1 if errori else 0)
