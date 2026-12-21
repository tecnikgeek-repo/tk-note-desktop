#!/bin/bash
# Crea dist/tk-note-<versione>-<arch>.deb (Ubuntu 22.04+, Debian 12+). Da eseguire su Linux (Ubuntu di casa o runner di GitHub).
# Uso: bash linux/build_linux.sh
# Usa al massimo METÀ dei processori (JOBS per cambiarlo): con tutti, sul PC di casa la memoria si riempie.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export JOBS="${JOBS:-$(( $(nproc) / 2 > 0 ? $(nproc) / 2 : 1 ))}"  # esportato: dopo taskset nproc vede già la metà
if [ -z "${TK_BUILD_LIMITATA:-}" ] && command -v taskset >/dev/null; then
    export TK_BUILD_LIMITATA=1
    exec nice -n 10 taskset -c "0-$(( JOBS - 1 ))" bash "$0" "$@"
fi
ARCH="$(uname -m)"
PY="${PYTHON:-python3}"
VERSION="$($PY -c "import re;print(re.search(r'VERSION = \"(.+)\"', open('tknote/__init__.py').read()).group(1))")"
echo "== tk-note $VERSION per Linux ($ARCH), $JOBS processori"

$PY -m venv .venv-linux
# shellcheck disable=SC1091
source .venv-linux/bin/activate
python -m pip install --quiet --upgrade pip
python -m pip install --quiet "pyside6-essentials==6.11.*" certifi "pymupdf==1.28.*" secretstorage pyinstaller

# accesso a Google Drive: tknote/_oauth.py lo scrive il workflow dal segreto TK_NOTE_OAUTH (mai nel repo)
[ -f tknote/_oauth.py ] || { echo "MANCA tknote/_oauth.py (client OAuth desktop)"; exit 1; }

mkdir -p dist build
if [ "${SKIP_CORE_TEST:-0}" != "1" ]; then
    echo "== test del motore e dell'interfaccia (due dispositivi e una nuvola finta)"
    QT_QPA_PLATFORM=offscreen python tests/test_core.py > "dist/test-core-linux-$ARCH.txt" 2>&1 || {
        tail -n 60 "dist/test-core-linux-$ARCH.txt"; echo "TEST DEL MOTORE FALLITI"; exit 1; }
    tail -n 2 "dist/test-core-linux-$ARCH.txt"
    QT_QPA_PLATFORM=offscreen python tests/test_gui.py > "dist/test-ui-linux-$ARCH.txt" 2>&1 || {
        tail -n 60 "dist/test-ui-linux-$ARCH.txt"; echo "TEST DELL'INTERFACCIA FALLITI"; exit 1; }
    tail -n 2 "dist/test-ui-linux-$ARCH.txt"
    python tests/test_coppia_nuvola.py > "dist/test-coppia-linux-$ARCH.txt" 2>&1 || {
        tail -n 60 "dist/test-coppia-linux-$ARCH.txt"; echo "TEST DELLA COPPIA FALLITI"; exit 1; }
    tail -n 2 "dist/test-coppia-linux-$ARCH.txt"
fi

bash linux/librerie_x11.sh

echo "== licenze"
rm -rf build/licenze
python tools_licenze.py "$ROOT/build/licenze" linux
for f in COPYING-AGPL-3.0.txt COMPONENTI.txt LGPL-3.0.txt; do
    [ -f "build/licenze/$f" ] || { echo "MANCA licenze/$f"; exit 1; }
done

echo "== programma"
rm -rf build/tk-note-linux dist/tk-note
pyinstaller --noconfirm --clean --workpath build/tk-note-linux linux/tk-note-linux.spec

echo "== pacchetto .deb"
mkdir -p build/deb
cat > build/deb/tk-note.desktop <<'FINE'
[Desktop Entry]
Type=Application
Name=tk-note
GenericName=Note
Comment=Note colorate e cartelle dei clienti (TecnikGeek)
Exec=tk-note %U
TryExec=/usr/bin/tk-note
Icon=tk-note
Terminal=false
Categories=Office;Utility;
Keywords=note;liste;promemoria;clienti;documenti;pdf;excel;
StartupWMClass=tk-note
FINE
OUT="$(bash linux/crea_deb.sh dist/tk-note tk-note "$VERSION" build/deb/tk-note.desktop assets/tk-note-512.png | tail -n 1)"
[ -f "$OUT" ] || { echo "CREAZIONE DEB FALLITA"; exit 1; }

# le prove partono dal programma installato col .deb (serve sudo senza password: runner di GitHub o Ubuntu di casa)
echo "== installazione del .deb"
sudo -n apt-get install -y -q --allow-downgrades -o DPkg::Lock::Timeout=120 "$OUT" > build/installa-deb.log 2>&1 || {
    tail -n 20 build/installa-deb.log; echo "INSTALLAZIONE DEL DEB FALLITA"; exit 1; }
PROG=/usr/bin/tk-note

echo "== selftest (dal programma installato: dati d'esempio e una foto per schermata, PDF ed Excel compresi)"
SHOT="$ROOT/dist/selftest-linux-$ARCH.png"
ESITO="$ROOT/dist/selftest-linux-$ARCH-esito.txt"
rm -f "$ESITO"
QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}" timeout 150 "$PROG" --selftest "$SHOT" || true
[ -f "$ESITO" ] || { echo "SELFTEST FALLITO: il programma non si avvia"; exit 1; }
[ "$(cat "$ESITO")" = "OK" ] || { echo "SELFTEST FALLITO: $(cat "$ESITO")"; exit 1; }
echo "   selftest OK"

echo "== portachiavi dal pacchetto (voci di prova)"
VAULT_TXT="$ROOT/dist/vault-linux-$ARCH.txt"
rm -f "$VAULT_TXT"
timeout 60 "$PROG" --vault-test "$VAULT_TXT" || true
cat "$VAULT_TXT" 2>/dev/null || true; echo
if [ "${CI:-}" = "true" ] && ! grep -q "^OK" "$VAULT_TXT" 2>/dev/null; then
    echo "PROVA DEL PORTACHIAVI FALLITA (sul runner il portachiavi di prova c'è: deve funzionare)"; exit 1
fi

bash linux/prova_x11.sh "$OUT" --selftest FOTO

if [ "${SKIP_UPDATE_TEST:-0}" != "1" ]; then
    echo "== test aggiornamento automatico (.deb firmato, installato dal programma)"
    WORK="$(mktemp -d)"
    chmod 755 "$WORK"
    NUOVO="$(DEB_USCITA="$WORK" bash linux/crea_deb.sh dist/tk-note tk-note 99.0.0 build/deb/tk-note.desktop assets/tk-note-512.png | tail -n 1)"
    SHA="$(sha256sum "$NUOVO" | cut -d' ' -f1)"
    SIZE="$(stat -c %s "$NUOVO")"
    MANIFEST="$WORK/tk-note.json"
    printf '{"version":"99.0.0","notes":["test"],"linux-deb-%s":{"url":"file://%s","sha256":"%s","size":%s}}' \
        "$ARCH" "$NUOVO" "$SHA" "$SIZE" > "$MANIFEST"
    # aggiornamenti firmati: chiave usa e getta solo per questo test (la vera resta sul PC di Pietro)
    read -r SEME PUB <<< "$(python mac/firma_aggiornamenti.py prova)"
    TK_FIRMA_SEME_PROVA="$SEME" python mac/firma_aggiornamenti.py firma --slug tk-note "$MANIFEST"
    export TKNOTE_DATA="$WORK/dati"
    mkdir -p "$TKNOTE_DATA"
    # prima la prova contraria: manifest firmato con un'altra chiave = rifiutato
    read -r _ ALTRA <<< "$(python mac/firma_aggiornamenti.py prova)"
    TK_AGGIORNAMENTI_PROVA="$ALTRA" "$PROG" --update-test "file://$MANIFEST" --no-relaunch || true
    grep -q "rifiutato" "$TKNOTE_DATA/update-test.log" || {
        cat "$TKNOTE_DATA/update-test.log"; echo "TEST FIRMA FALLITO: accettato con la chiave sbagliata"; exit 1; }
    TK_AGGIORNAMENTI_PROVA="$PUB" TK_DEB_PROVA_SUDO=1 "$PROG" --update-test "file://$MANIFEST" --no-relaunch
    INSTALLATA=""
    for _ in $(seq 1 180); do
        INSTALLATA="$(dpkg-query -W -f='${Version}' tk-note 2>/dev/null || true)"
        [ "$INSTALLATA" = "99.0.0" ] && grep -q "^fine" "$TKNOTE_DATA/aggiornamento.log" 2>/dev/null && break
        sleep 1
    done
    cat "$TKNOTE_DATA/update-test.log" "$TKNOTE_DATA/aggiornamento.log" 2>/dev/null || true
    unset TKNOTE_DATA
    [ "$INSTALLATA" = "99.0.0" ] || { echo "TEST AGGIORNAMENTO FALLITO (installata: $INSTALLATA)"; exit 1; }
    sudo -n apt-get install -y -q --allow-downgrades -o DPkg::Lock::Timeout=120 "$OUT" > /dev/null 2>&1
    rm -rf "$WORK"
    echo "   aggiornamento OK (.deb 99.0.0 installato dal programma, firma sbagliata rifiutata)"
fi
# fuori da GitHub (Ubuntu di casa) il pacchetto della prova non resta installato: TK_TIENI_DEB=1 per tenerlo
if [ -z "${GITHUB_ACTIONS:-}" ] && [ "${TK_TIENI_DEB:-0}" != "1" ]; then sudo -n apt-get remove -y -q tk-note >/dev/null 2>&1 || true; fi
echo "== Pronto $OUT"
