# Nightly AKHIL QA. Registered in Task Scheduler as "AKHIL QA nightly" (daily 02:30, runs on battery, catches up when the PC wakes).
# To re-create it:
#   schtasks /Create /TN "AKHIL QA nightly" /SC DAILY /ST 02:30 /TR "powershell -NoProfile -File C:\Users\srini\akhil\tools\qa-nightly.ps1"
# To remove it:   schtasks /Delete /TN "AKHIL QA nightly" /F
# Every product: recall, the mutation test and a read-only look at the VM logs. A product that already ran today is skipped. It starts no VM and makes no AI call (quota only gates heavy work, which is not part of this run).
# The log is plain UTF-8 text: ~/.akhil/qa/nightly.txt (the older nightly.log was written in UTF-16 by PowerShell 5.1).
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $env:USERPROFILE '.akhil\qa'
New-Item -ItemType Directory -Force $logDir | Out-Null
Set-Location $repo
$env:PYTHONIOENCODING = 'utf-8'
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
Add-Content -Path (Join-Path $logDir 'nightly.txt') -Value "[$stamp] start" -Encoding utf8
python tools\akhil.py qa --nightly 2>&1 | ForEach-Object { Add-Content -Path (Join-Path $logDir 'nightly.txt') -Value "$_" -Encoding utf8 }
