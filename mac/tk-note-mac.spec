# -*- mode: python -*-
# PyInstaller: crea "tk-note.app" per macOS. Uso: pyinstaller --noconfirm --clean mac/tk-note-mac.spec
import os
import re

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
with open(os.path.join(ROOT, "tknote", "__init__.py"), encoding="utf-8") as fh:
    VERSION = re.search(r'VERSION = "(.+)"', fh.read()).group(1)

# cartella delle licenze preparata da build_mac.sh (tools_licenze.py); da sola, quella del repo
LICENZE = os.path.join(ROOT, "build", "licenze")
if not os.path.isdir(LICENZE):
    LICENZE = os.path.join(ROOT, "licenze")

a = Analysis(
    [os.path.join(ROOT, "run.py")],
    pathex=[ROOT],
    datas=[(LICENZE, "licenze")],  # finisce in Contents/Resources/licenze
    hiddenimports=["certifi", "pymupdf", "tknote.tk_licenza", "tknote.tk_licenza_qt", "tknote.tk_coppia", "tknote.tk_coppia_nuvola", "tknote.tk_aggiornamento",
                   "tknote.sincro", "tknote._oauth", "tknote.demo"],
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore", "PySide6.QtMultimedia",
              "PySide6.QtPdf", "PySide6.QtNetwork"],
)

# componenti Qt non usati da un'app a widget
DROP = ("QtQuick", "QtQml", "QtVirtualKeyboard", "QtPdf", "libqpdf", "QtWebEngine", "Qt3D", "QtMultimedia",
        "QtNetwork", "QtOpenGL")
a.binaries = [b for b in a.binaries if not any(k in b[0] for k in DROP)]
a.datas = [d for d in a.datas if not any(k in d[0] for k in DROP)]

pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="tk-note", console=False, argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, name="tk-note")
app = BUNDLE(
    coll,
    name="tk-note.app",
    icon=os.path.join(ROOT, "assets", "tk-note.icns"),
    bundle_identifier="com.tecnikgeek.tknote",  # interno: non cambiarlo
    version=VERSION,
    info_plist={
        "CFBundleName": "tk-note",
        "CFBundleDisplayName": "tk-note",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "12.0",  # controllato da mac/controlla_macos_minimo.py
        "NSRequiresAquaSystemAppearance": True,
        "NSHumanReadableCopyright": "© 2026 Pietro De Filippis (TecnikGeek) - software libero AGPL-3.0",
        "LSApplicationCategoryType": "public.app-category.productivity",
    },
)
