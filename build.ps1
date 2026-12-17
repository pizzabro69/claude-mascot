# Builds a standalone Windows app with PyInstaller: dist\ClaudeMascot\ClaudeMascot.exe, zipped as
# dist\ClaudeMascot-win64.zip. Needs the venv from install.ps1 (or any Python 3.11+ with PySide6).
#   .\build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
& $py -m pip install -q -r requirements-dev.txt
& $py tools\make_icon.py
# PyInstaller reports its progress on stderr; with "Stop", PowerShell 5.1 takes that for an error when it is redirected.
$ErrorActionPreference = "Continue"
& $py -m PyInstaller --noconfirm --clean mascot.spec
$built = $LASTEXITCODE
$ErrorActionPreference = "Stop"
if ($built -ne 0) { throw "PyInstaller failed" }
$zip = Join-Path $PSScriptRoot "dist\ClaudeMascot-win64.zip"
Remove-Item $zip -ErrorAction SilentlyContinue
Compress-Archive -Path (Join-Path $PSScriptRoot "dist\ClaudeMascot") -DestinationPath $zip
Write-Host "Built dist\ClaudeMascot\ClaudeMascot.exe and $zip"
