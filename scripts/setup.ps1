$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
py -3.12 -m venv .venv
if ($LASTEXITCODE) { throw 'Python environment setup failed' }
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Package install failed' }
'inbox','assets','secrets','data' | ForEach-Object { New-Item -ItemType Directory -Force $_ | Out-Null }
if (!(Test-Path config.json)) { Copy-Item config.example.json config.json }
& .\.venv\Scripts\python.exe torquelab.py doctor
if ($LASTEXITCODE) { throw 'Doctor failed' }
