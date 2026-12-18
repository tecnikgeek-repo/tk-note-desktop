# Crea dist\tk-note-<ver>-windows.zip (aggiornamento) e dist\tk-note-<ver>-portatile.zip (cartella da estrarre)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$version = (Select-String -Path 'tknote\__init__.py' -Pattern 'VERSION = "(.+)"').Matches[0].Groups[1].Value
$stageRoot = Join-Path $env:TEMP 'tknote-stage'
$stage = Join-Path $stageRoot 'app'
$dist = Join-Path $root 'dist'
$venv = Join-Path $root '.venv'

# Smart App Control blocca .venv\Scripts\python.exe (lanciatore non firmato): Python di base + librerie del venv,
# PYTHONPATH solo per la durata della chiamata (il collaudo del pacchetto non deve vedere le librerie del venv)
$venvPy = ((Get-Content (Join-Path $venv 'pyvenv.cfg') | Where-Object { $_ -match '^home\s*=' }) -replace '^home\s*=\s*', '').Trim() + '\python.exe'
function VenvPy { $env:PYTHONPATH = Join-Path $venv 'Lib\site-packages'; try { & $venvPy @args } finally { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } }
Write-Host "== tk-note ${version}"
if (Test-Path $stageRoot) { Remove-Item $stageRoot -Recurse -Force }
New-Item -ItemType Directory -Force $stage | Out-Null
New-Item -ItemType Directory -Force $dist | Out-Null

function Robo($src, $dst, [string[]]$extra) {
    # /R /W: senza, un file illeggibile fa riprovare robocopy all'infinito e la build resta appesa
    & robocopy $src $dst /E /R:2 /W:2 /NFL /NDL /NJH /NJS /NP @extra | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy fallito ($LASTEXITCODE): $src" }
}

# accesso a Google Drive: client OAuth «App desktop» scritto in tknote\_oauth.py SOLO per la build (fuori dal repo)
$oauthJson = if ($env:TKNOTE_OAUTH_JSON) { $env:TKNOTE_OAUTH_JSON } else { Join-Path $env:USERPROFILE '.tk-note\oauth-desktop.json' }
if (-not (Test-Path $oauthJson)) { throw "Manca $oauthJson (client OAuth desktop di tk-note)" }
$oj = Get-Content $oauthJson -Raw | ConvertFrom-Json
if (-not $oj.client_id -or -not $oj.client_secret) { throw 'client OAuth incompleto' }
[IO.File]::WriteAllText((Join-Path $root 'tknote\_oauth.py'), "CLIENT_ID = `"$($oj.client_id)`"`nCLIENT_SECRET = `"$($oj.client_secret)`"`n", (New-Object Text.UTF8Encoding($false)))

# icona
VenvPy tools_make_icon.py | Out-Null
if (-not (Test-Path 'assets\tk-note.ico')) { throw 'Icona non generata' }

# Python ridotto (senza tkinter, test, pip...) + solo le parti di PySide6 che servono
$homeLine = Get-Content "$venv\pyvenv.cfg" | Where-Object { $_ -match '^home\s*=' }
$pyHome = ($homeLine -replace '^home\s*=\s*', '').Trim()
# uv mette una giunzione al posto della cartella: via SSH Windows non la attraversa («punto di montaggio non attendibile»)
$pyTarget = (Get-Item $pyHome).Target
if ($pyTarget) { $pyHome = @($pyTarget)[0] }
$py = Join-Path $stage 'python'
Robo $pyHome $py @('/XD', 'test', 'tests', 'idlelib', 'tkinter', 'turtledemo', 'tcl', 'include', 'libs', 'Scripts',
                   'ensurepip', 'lib2to3', 'site-packages', '__phello__', 'pydoc_data',
                   '/XF', '*.pdb', '_tkinter.pyd', 'tcl*.dll', 'tk*.dll', 'EXTERNALLY-MANAGED')
$sp = "$venv\Lib\site-packages"
$dsp = Join-Path $py 'Lib\site-packages'
New-Item -ItemType Directory -Force $dsp | Out-Null
Robo "$sp\shiboken6" "$dsp\shiboken6" @()
Robo "$sp\certifi" "$dsp\certifi" @()
Robo "$sp\pymupdf" "$dsp\pymupdf" @('/XD', '__pycache__', '/XF', '*.lib', '*.h')  # lettore PDF (AGPL)
$ps = "$sp\PySide6"
$dps = "$dsp\PySide6"
New-Item -ItemType Directory -Force $dps | Out-Null
$files = @('pyside6.abi3.dll', 'QtCore.pyd', 'QtGui.pyd', 'QtWidgets.pyd', 'Qt6Core.dll', 'Qt6Gui.dll', 'Qt6Widgets.dll',
           'Qt6Svg.dll', 'QtPrintSupport.pyd', 'Qt6PrintSupport.dll')
Get-ChildItem $ps -File | Where-Object {
    $_.Extension -eq '.py' -or $files -contains $_.Name -or $_.Name -match '^(msvcp140|vcruntime140|concrt140)'
} | ForEach-Object { Copy-Item $_.FullName $dps }
foreach ($plug in @('platforms\qwindows.dll', 'platforms\qoffscreen.dll', 'styles\qmodernwindowsstyle.dll',
                    'iconengines\qsvgicon.dll', 'imageformats\qjpeg.dll', 'imageformats\qico.dll', 'imageformats\qsvg.dll',
                    'imageformats\qgif.dll', 'imageformats\qwebp.dll', 'imageformats\qtiff.dll')) {
    $srcp = Join-Path "$ps\plugins" $plug
    if (Test-Path $srcp) {
        $dstp = Join-Path "$dps\plugins" $plug
        New-Item -ItemType Directory -Force (Split-Path $dstp) | Out-Null
        Copy-Item $srcp $dstp
    }
}
New-Item -ItemType Directory -Force "$dps\translations" | Out-Null
foreach ($q in 'it', 'fr', 'es', 'ru', 'zh_CN') { Copy-Item "$ps\translations\qtbase_$q.qm" "$dps\translations\" }

Robo 'tknote' "$stage\tknote" @('/XD', '__pycache__')
New-Item -ItemType Directory -Force "$stage\assets" | Out-Null
Copy-Item 'assets\tk-note.ico' "$stage\assets\"
Copy-Item 'run.py' $stage
# testi delle licenze (AGPL + componenti inclusi + COMPONENTI.txt) in app\licenze, accanto a run.py
VenvPy tools_licenze.py "$stage\licenze" windows | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Cartella licenze non preparata' }
foreach ($f in @('COPYING-AGPL-3.0.txt', 'COMPONENTI.txt', 'LGPL-3.0.txt', 'GPL-3.0.txt', 'MPL-2.0.txt', 'Python-PSF.txt')) {
    if (-not (Test-Path "$stage\licenze\$f")) { throw "Manca licenze\$f" }
}
& "$py\python.exe" -m compileall -q "$py\Lib" 2>$null | Out-Null
# il codice di tk-note va nel pacchetto SOLO compilato: .pyc accanto ai moduli (-b), sorgenti tolti
& "$py\python.exe" -m compileall -q -b "$stage\tknote" 2>$null | Out-Null
Get-ChildItem "$stage\tknote" -Recurse -File -Filter '*.py' | Remove-Item -Force
Get-ChildItem "$stage\tknote" -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
if (Get-ChildItem "$stage\tknote" -Recurse -File -Filter '*.py') { throw 'Nel pacchetto sono rimasti dei sorgenti .py' }

# verifica 1: test del motore con il Python del pacchetto (due dispositivi e una nuvola finta, senza rete)
Robo 'tests' "$stage\tests" @('/XD', '__pycache__', '/XF', '*.png', '*.txt', '*.csv', 'test_gui.py', 'test_nuove.py')
$env:PYTHONIOENCODING = 'utf-8'
$env:QT_QPA_FONTDIR = "$env:WINDIR\Fonts"  # PySide6 ridotto: senza, Qt scrive un avviso su stderr e PS5 lo prende per errore
$ErrorActionPreference = 'Continue'  # gli avvisi di Qt su stderr non sono errori
$out = & "$py\python.exe" "$stage\tests\test_core.py" 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { throw "Test del motore falliti:`n$out" }
Write-Host "   test del motore OK"
$out = & "$py\python.exe" "$stage\tests\test_coppia_nuvola.py" 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { throw "Test della coppia attraverso Google falliti:`n$out" }
Write-Host "   test della coppia con tk-clienti attraverso Google OK"
$ErrorActionPreference = 'Stop'
Remove-Item "$stage\tests" -Recurse -Force
Remove-Item "$py\python.exe"

# verifica 2: avvio reale dal runtime ridotto: dati d'esempio e una foto per schermata (note, cartella, editor,
# lista, calendario, impostazioni, foglio Excel, PDF, ricerca, cestino); l'esito dice se qualcosa non va
$shot = Join-Path $stageRoot 'selftest.png'
$p = Start-Process "$py\pythonw.exe" -ArgumentList "`"$stage\run.py`"", '--selftest', "`"$shot`"" -PassThru
if (-not $p.WaitForExit(120000)) { Stop-Process -Id $p.Id -Force; throw 'Selftest in timeout' }
$esito = Join-Path $stageRoot 'selftest-esito.txt'
if (-not (Test-Path $esito)) { throw 'Selftest fallito: il pacchetto non avvia tk-note' }
$testoEsito = (Get-Content $esito -Raw -Encoding UTF8).Trim()
if ($testoEsito -ne 'OK') { throw "Selftest fallito:`n$testoEsito" }
foreach ($f in Get-ChildItem $stageRoot -Filter 'selftest-*.png') { Copy-Item $f.FullName (Join-Path $dist ($f.Name -replace '^selftest', "selftest-$version")) -Force }
Get-ChildItem $stageRoot -Filter 'selftest*' | Remove-Item -Force
Write-Host "   selftest del pacchetto OK (tutte le schermate, PDF e Excel compresi)"
Get-ChildItem $stage -Recurse -Directory -Filter 'Dati' | Remove-Item -Recurse -Force

$zipCode = "import os,sys,zipfile`nsrc,dst=sys.argv[1],sys.argv[2]`nwith zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:`n  for d,_,fs in os.walk(src):`n    for f in fs:`n      p=os.path.join(d,f); z.write(p, os.path.relpath(p,src).replace(os.sep,'/'))"
$updateZip = Join-Path $dist "tk-note-$version-windows.zip"
& "$pyHome\python.exe" -c $zipCode $stage $updateZip
if ($LASTEXITCODE -ne 0) { throw 'ZIP aggiornamento fallito' }
# controllo dello ZIP: licenze e librerie comuni (software libero) dentro il pacchetto
$checkCode = "import sys,zipfile`nn=set(zipfile.ZipFile(sys.argv[1]).namelist())`nneed=['licenze/COPYING-AGPL-3.0.txt','licenze/COMPONENTI.txt','tknote/tk_licenza.pyc','tknote/tk_licenza_qt.pyc','tknote/tk_aggiornamento.pyc','tknote/sincro.pyc','tknote/_oauth.pyc','python/Lib/site-packages/pymupdf/__init__.py','run.py']`nmiss=[x for x in need if x not in n]`nprint('mancano: '+', '.join(miss)) if miss else None`nsys.exit(1 if miss else 0)"
& "$pyHome\python.exe" -c $checkCode $updateZip
if ($LASTEXITCODE -ne 0) { throw 'Nello ZIP mancano dei file (licenze o librerie)' }

$pack = Join-Path $stageRoot "pack\tk-note-$version"
New-Item -ItemType Directory -Force "$pack\Dati" | Out-Null
Set-Content -Path "$pack\Dati\.tieni" -Value '' -Encoding ASCII
Robo $stage "$pack\app" @()
$cmd = Get-Content "$PSScriptRoot\Avvia tk-note.cmd" -Raw
[IO.File]::WriteAllText("$pack\Avvia tk-note.cmd", ($cmd -replace "`r?`n", "`r`n"), [Text.Encoding]::ASCII)
$readme = Get-Content "$PSScriptRoot\Leggimi.txt" -Raw -Encoding UTF8
[IO.File]::WriteAllText("$pack\Leggimi.txt", ($readme -replace "`r?`n", "`r`n"), (New-Object Text.UTF8Encoding($true)))
$portZip = Join-Path $dist "tk-note-$version-portatile.zip"
& "$pyHome\python.exe" -c $zipCode (Join-Path $stageRoot 'pack') $portZip
if ($LASTEXITCODE -ne 0) { throw 'ZIP portatile fallito' }
$sizeKb = [int]((Get-ChildItem $stage -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
$map = [ordered]@{
    NAME = 'tk-note'
    SLUG = 'tk-note'
    TAGLINE = 'note colorate, liste e cartelle dei clienti'
    SUBDIR = 'app'
    DATADIR = 'Dati'
    ICON = 'tk-note.ico'
    ACCENT = '#EA580C'
    UNINSTALL = 'cmd'
    UNINSTALLKEY = 'tk-note'
    LNK = 'tk-note'
    LEGACYLNK = ''
    LAUNCHSCHEMA = ''
    ITEMS = ''
    # licenza.json (consenso statistiche, inviti) e la cartella di riserva se «Dati» non era scrivibile
    EXTRADATA = '%APPDATA%\tk-note;%USERPROFILE%\Documents\tk-note'
    VERSION = $version
    SIZEKB = "$sizeKb"
}
# --- ZIP di installazione: niente setup.exe, Controllo intelligente delle app di Windows lo blocca (exe nuovo e non
#     firmato). Installa tk_installa.py col pythonw.exe del pacchetto, firmato. Impostazioni prese da $map.
$cfgInstalla = @{ versione = $version; nome = $map.NAME; slug = $map.SLUG; motto = [string]$map.TAGLINE; accento = $map.ACCENT
    icona = $map.ICON; dati = $map.DATADIR; collegamento = $map.LNK; collegamento_vecchio = $map.LEGACYLNK; chiave = $map.UNINSTALLKEY }
foreach ($k in @{ REGKEYS = 'chiavi_registro'; REGAPPS = 'app_registrate'; EXTRADATA = 'dati_extra' }.GetEnumerator()) {
    if ($map.Contains($k.Key) -and $map[$k.Key]) { $cfgInstalla[$k.Value] = @(([string]$map[$k.Key]).Split(';') | Where-Object { $_ }) }
}
$installZip = & "$env:USERPROFILE\Dropbox\CLAUDE\tk-software\librerie\tk_zip_installa.ps1" -Stage $stage -Dist $dist -PyHome $pyHome -Cfg $cfgInstalla

$sha = (Get-FileHash $updateZip -Algorithm SHA256).Hash.ToLower()
Write-Host "== Creati:`n   $portZip ($([math]::Round((Get-Item $portZip).Length/1MB,1)) MB)`n   $updateZip`n   sha256 aggiornamento: $sha"
Remove-Item $stageRoot -Recurse -Force
