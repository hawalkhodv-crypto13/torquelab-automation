param([switch]$UploadPrivate, [switch]$SyncQueue)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
New-Item -ItemType Directory -Force data\logs | Out-Null
$log = Join-Path $root ("data\logs\run-" + (Get-Date -Format 'yyyy-MM-dd-HHmmss') + ".log")
$commandArgs = @("torquelab.py","run")
if ($SyncQueue) { $commandArgs += "--sync-queue" }
if ($UploadPrivate) { $commandArgs += "--upload-private" }
# Redirect native process output without displaying secrets.
& .\.venv\Scripts\python.exe @commandArgs *> $log
exit $LASTEXITCODE
