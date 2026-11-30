# Packs the shop's code for the server: no passwords, no local photos or databases.
# Run in PowerShell from the project folder:
#   powershell -ExecutionPolicy Bypass -File deploy\package.ps1
# Creates rooh-and-clay-release.tgz in the project folder, ready to upload.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$out = 'rooh-and-clay-release.tgz'
if (Test-Path -LiteralPath $out) { Remove-Item -LiteralPath $out }

tar -czf $out `
  --exclude=node_modules --exclude=.venv --exclude=__pycache__ --exclude=.pytest_cache `
  --exclude=frontend/dist `
  --exclude=backend/.env --exclude=backend/uploads --exclude=backend/outbox --exclude=backend/tests `
  --exclude=deploy/.env --exclude=deploy/backups `
  backend frontend deploy .dockerignore

if ($LASTEXITCODE -ne 0) { throw 'tar failed' }
$size = [math]::Round((Get-Item -LiteralPath $out).Length / 1MB, 1)
Write-Output "Created $out ($size MB) in $root"
