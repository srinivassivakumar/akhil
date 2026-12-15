# Nightly AKHIL QA. Not registered anywhere by default.
# To schedule it (run once, in an elevated or normal PowerShell as the user who is signed in to the agents):
#   schtasks /Create /TN "AKHIL QA nightly" /SC DAILY /ST 02:30 /TR "powershell -NoProfile -File C:\Users\srini\akhil\tools\qa-nightly.ps1"
# The run skips itself when quota is unknown or high, or when it already ran today.
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $env:USERPROFILE '.akhil\qa'
New-Item -ItemType Directory -Force $logDir | Out-Null
Set-Location $repo
python tools\akhil.py qa genbi --nightly *>> (Join-Path $logDir 'nightly.log')
