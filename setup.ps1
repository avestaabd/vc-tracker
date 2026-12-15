# VC Tracker - one-time setup for a new PC.
# Run in PowerShell inside this folder:   powershell -ExecutionPolicy Bypass -File setup.ps1
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Output 'Python is not installed. Install Python 3.11+ from https://www.python.org/downloads/ (tick "Add to PATH"), then run this again.'
    exit 1
}
if (-not (Test-Path "$env:ProgramFiles\Google\Chrome\Application\chrome.exe") -and -not (Test-Path "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe")) {
    Write-Output 'Google Chrome is needed for class auto-join and Telegram/Bale reading. Install it from https://www.google.com/chrome/'
}
Write-Output 'Installing Python packages...'
python -m pip install --upgrade pip | Out-Null
python -m pip install -r requirements.txt

if (-not (Test-Path config.json)) { Copy-Item config.example.json config.json }
if (-not (Test-Path groups.json)) { '[]' | Set-Content groups.json -Encoding UTF8 }

Write-Output 'Registering background sync and the desktop shortcut...'
powershell -NoProfile -ExecutionPolicy Bypass -File install_tasks.ps1

Write-Output ''
Write-Output 'Done. Open "VC Tracker" from the desktop and fill in Settings (site address, username, password).'
