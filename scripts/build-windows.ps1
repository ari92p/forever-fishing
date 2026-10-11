$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
py -3.12 -m venv .build-venv
if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 fehlt' }
& .\.build-venv\Scripts\python.exe -m pip install -r requirements-windows.txt 'pyinstaller==6.22.3'
if ($LASTEXITCODE -ne 0) { throw 'Abhaengigkeiten fehlgeschlagen' }
& .\.build-venv\Scripts\python.exe -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Tests fehlgeschlagen' }
& .\.build-venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --collect-submodules winrt --name ForeverFishing run.py
if ($LASTEXITCODE -ne 0) { throw 'Build fehlgeschlagen' }
$checkPath = Join-Path (Get-Location) 'dist\windows-package-check.json'
$process = Start-Process -FilePath '.\dist\ForeverFishing\ForeverFishing.exe' -ArgumentList '--self-test', $checkPath -PassThru
if (-not $process.WaitForExit(90000)) { $process.Kill(); throw 'Paketpruefung Timeout' }
Get-Content $checkPath
if ($process.ExitCode -ne 0 -or (Get-Content $checkPath | ConvertFrom-Json).package -ne 'PASS') { throw 'Paketpruefung fehlgeschlagen' }
Copy-Item README.md .\dist\ForeverFishing\README.md
Compress-Archive -Path .\dist\ForeverFishing -DestinationPath .\dist\ForeverFishing-Windows.zip -Force
