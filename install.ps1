# Installs the mascot to start with Windows (Startup folder shortcut) and starts it now.
# Run from source; no build step. Re-run after pulling changes: it restarts the mascot.
#   .\install.ps1          install + start
#   .\install.ps1 -Remove  stop + remove the Startup shortcut
param([switch]$Remove)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$pyw = Join-Path $PSScriptRoot ".venv\Scripts\pythonw.exe"
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$startup = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup"
$lnkPath = Join-Path $startup "Claude Mascot.lnk"

if (Test-Path $py) { try { & $py run.pyw --quit } catch {} }
Start-Sleep -Milliseconds 500

if ($Remove) {
    Remove-Item $lnkPath -ErrorAction SilentlyContinue
    Write-Host "Stopped and removed from Startup."
    exit 0
}

if (-not (Test-Path $py)) {
    python -m venv .venv
    & $py -m pip install -q -r requirements.txt
}
& $py tools\make_icon.py

$shell = New-Object -ComObject WScript.Shell
$lnk = $shell.CreateShortcut($lnkPath)
$lnk.TargetPath = $pyw
$lnk.Arguments = "`"$(Join-Path $PSScriptRoot 'run.pyw')`""
$lnk.WorkingDirectory = $PSScriptRoot
$lnk.IconLocation = "$(Join-Path $PSScriptRoot 'assets\mascot.ico'),0"
$lnk.Description = "Claude mascot"
$lnk.Save()

Start-Process $pyw -ArgumentList "`"$(Join-Path $PSScriptRoot 'run.pyw')`"" -WorkingDirectory $PSScriptRoot
Write-Host "Running, and it starts with Windows from now on ($lnkPath)."
Write-Host "Settings: $env:LOCALAPPDATA\ClaudeMascot\config.json"
