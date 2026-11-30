# Starts Rooh & Clay on this computer. One command, nothing to remember.
#
#   Double-click start.cmd in File Explorer, or from the "Rooh & Clay" folder in a terminal:
#
#     .\start.ps1                normal run    -> http://localhost:8000  (site + API on one port)
#     .\start.ps1 -Dev           hot reload    -> http://localhost:5173  (backend opens in a second window)
#     .\start.ps1 -NoBrowser     don't open the browser
#     .\start.ps1 -Port 8001     use another port if 8000 is busy
#
#   Stop: press Ctrl+C in this window (in -Dev mode, also close the backend window).
#
# Every run it also: checks PostgreSQL is up, checks the port is free, applies any new
# database migrations, and rebuilds the storefront if frontend code changed since the last build.
#
# Other commands:
#   Public link for a demo:  powershell -ExecutionPolicy Bypass -File .\share.ps1   (see README)
#   Tests:                   cd backend; .venv\Scripts\python -m pytest -q
#   Admin login:             ADMIN_EMAIL / ADMIN_PASSWORD in backend\.env, then Studio in the menu

param(
    [switch]$Dev,
    [switch]$NoBrowser,
    [ValidateRange(1024, 65535)][int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

function Step($text) { Write-Host "  - $text" -ForegroundColor DarkGray }

Write-Host ''
Write-Host '  Rooh & Clay' -ForegroundColor Yellow

# 1. Python environment
if (-not (Test-Path $python)) {
    throw "No Python environment at backend\.venv. Follow 'First-time setup' in README.md once."
}

# 2. PostgreSQL
$pg = Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($pg -and $pg.Status -ne 'Running') {
    Step "Starting PostgreSQL ($($pg.Name))"
    try { Start-Service $pg.Name } catch {
        throw "PostgreSQL is stopped and needs admin rights to start. Open services.msc, right-click $($pg.Name), Start. Then run this again."
    }
}
Step 'PostgreSQL is running'

# 3. Port
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($busy) {
    $owner = (Get-Process -Id $busy.OwningProcess -ErrorAction SilentlyContinue).ProcessName
    throw "Port $Port is already in use by '$owner' (PID $($busy.OwningProcess)). The site may already be running at http://localhost:$Port. Otherwise press Ctrl+C in that window, or run: .\start.ps1 -Port 8001"
}

# 4. Database migrations (no-op when already up to date)
Step 'Applying database migrations'
Push-Location $backend
try {
    $ErrorActionPreference = 'Continue'  # Alembic logs to stderr, which Windows PowerShell would treat as an error
    $migrateLog = & $python -m alembic upgrade head 2>&1 | ForEach-Object { "$_" }
    $migrateExit = $LASTEXITCODE
} finally { $ErrorActionPreference = 'Stop'; Pop-Location }
if ($migrateExit -ne 0) { $migrateLog | Write-Host; throw 'Database migration failed (details above).' }
$migrateLog | Where-Object { $_ -match 'Running upgrade' } | ForEach-Object { Step $_ }

# 5. Storefront build (skipped in -Dev, where Vite serves the source directly)
if (-not $Dev) {
    $built = Get-Item (Join-Path $frontend 'dist\index.html') -ErrorAction SilentlyContinue
    $sources = @(Get-ChildItem (Join-Path $frontend 'src'), (Join-Path $frontend 'public') -Recurse -File) +
        @(Get-Item (Join-Path $frontend 'index.html'), (Join-Path $frontend 'package-lock.json'), (Join-Path $frontend 'vite.config.ts'))
    $newest = ($sources | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime
    if (-not $built -or $newest -gt $built.LastWriteTime) {
        Step 'Frontend changed since the last build. Rebuilding the storefront (about 10 s)'
        Push-Location $frontend
        try { npm run build } finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) { throw 'Storefront build failed. See the errors above.' }
    } else {
        Step 'Storefront build is up to date'
    }
}

# backend\.env trusts only ports 8000 and 5173 for sign-in and orders; trust the chosen port too (this run only).
if ($Port -ne 8000) {
    $env:ALLOWED_ORIGINS = ConvertTo-Json -Compress @("http://localhost:$Port", "http://127.0.0.1:$Port", 'http://localhost:5173', 'http://127.0.0.1:5173')
}

# 6. Open the browser once the server answers
$url = if ($Dev) { 'http://localhost:5173' } else { "http://localhost:$Port" }
if (-not $NoBrowser) {
    Start-Job -ArgumentList $url, $Port -ScriptBlock {
        param($url, $port)
        for ($i = 0; $i -lt 60; $i++) {
            try {
                Invoke-WebRequest "http://127.0.0.1:$port/api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null
                Start-Sleep -Seconds 1
                Start-Process $url
                return
            } catch { Start-Sleep -Milliseconds 500 }
        }
    } | Out-Null
}

Write-Host ''
Write-Host "  Site:   $url" -ForegroundColor Green
Write-Host "  Studio: $url/admin  (admin login is in backend\.env)" -ForegroundColor Green
if ([Console]::IsInputRedirected) {
    # Started without a keyboard, e.g. VS Code's Code Runner showing output in the read-only Output panel.
    Write-Host '  Stop:   Ctrl+Alt+M (Code Runner: Stop Code Run). Ctrl+C cannot reach the server here;' -ForegroundColor Yellow
    Write-Host '          run .\start.ps1 in a terminal, or double-click start.cmd, to stop it with Ctrl+C.' -ForegroundColor Yellow
} else {
    Write-Host '  Stop:   Ctrl+C' -ForegroundColor Green
}
Write-Host ''

# 7. Run
if ($Dev) {
    # Single worker: Uvicorn's --workers drops connections on Windows (see README).
    Start-Process powershell -WorkingDirectory $backend -ArgumentList '-NoExit', '-Command',
        "`$Host.UI.RawUI.WindowTitle = 'Rooh & Clay backend :$Port'; & '$python' -m uvicorn app.main:app --reload --port $Port"
    if ($Port -ne 8000) { Write-Host "  Note: the Vite proxy in frontend\vite.config.ts points at port 8000." -ForegroundColor Yellow }
    Push-Location $frontend
    try { npm run dev } finally { Pop-Location }
} else {
    Push-Location $backend
    try { & $python -m app.serve --port $Port } finally { Pop-Location }
}
