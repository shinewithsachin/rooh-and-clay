# Shares the local Rooh & Clay site on a temporary public HTTPS link.
#
#   Run:   powershell -ExecutionPolicy Bypass -File .\share.ps1
#          powershell -ExecutionPolicy Bypass -File .\share.ps1 -Provider cloudflare
#          powershell -ExecutionPolicy Bypass -File .\share.ps1 -PublicUrl https://abc123-8000.inc1.devtunnels.ms
#   Stop:  press Ctrl+C. The link stops working immediately.
#
# Providers:
#   devtunnel  (default) Microsoft Dev Tunnels. One-time sign-in first:
#              & "$env:LOCALAPPDATA\devtunnel\devtunnel.exe" user login -g -d
#   cloudflare Cloudflare quick tunnel (no account). Blocked on some Indian networks.
#   -PublicUrl You already opened a tunnel elsewhere (e.g. VS Code Ports panel -> Forward a Port ->
#              8000 -> Port Visibility: Public). Pass its address; only the server is started here.
#
# Safe defaults while sharing: the server listens only on this computer (127.0.0.1), the
# tunnel is the only way in, API docs are hidden, only the public link is allowed to sign
# in or place orders, and rate limits see each visitor's real IP. backend/.env is not changed.

param(
    [ValidateSet('devtunnel', 'cloudflare')][string]$Provider = 'devtunnel',
    [ValidatePattern('^https://[A-Za-z0-9.-]+(:\d+)?/?$')][string]$PublicUrl
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$port = 8000

if (-not (Test-Path (Join-Path $root 'frontend\dist\index.html'))) {
    Write-Host 'Building the storefront first...'
    Push-Location (Join-Path $root 'frontend'); try { npm run build } finally { Pop-Location }
}
if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $port is already in use. Stop the other server first (Ctrl+C in its terminal)."
}

$log = Join-Path $env:TEMP "rooh-and-clay-$Provider.log"
Remove-Item $log, "$log.err" -ErrorAction SilentlyContinue

$tunnel = $null
if ($PublicUrl) {
    $url = $PublicUrl.TrimEnd('/').ToLower()
} elseif ($Provider -eq 'devtunnel') {
    $exe = Join-Path $env:LOCALAPPDATA 'devtunnel\devtunnel.exe'
    if (-not (Test-Path $exe)) { throw "devtunnel not found at $exe" }
    $tunnel = Start-Process $exe -PassThru -WindowStyle Hidden -RedirectStandardOutput $log -RedirectStandardError "$log.err" `
        -ArgumentList 'host', '-p', "$port", '--allow-anonymous'
    $pattern = "https://[a-z0-9-]+-$port\.[a-z0-9]+\.devtunnels\.ms"
} else {
    $exe = Join-Path $env:LOCALAPPDATA 'cloudflared\cloudflared.exe'
    if (-not (Test-Path $exe)) { throw "cloudflared not found at $exe" }
    $tunnel = Start-Process $exe -PassThru -WindowStyle Hidden -RedirectStandardOutput "$log.err" -RedirectStandardError $log `
        -ArgumentList 'tunnel', '--no-autoupdate', '--url', "http://127.0.0.1:$port"
    $pattern = 'https://[a-z0-9-]+\.trycloudflare\.com'
}

try {
    for ($i = 0; $i -lt 60 -and -not $url -and $tunnel; $i++) {
        Start-Sleep -Seconds 1
        $hit = Select-String -Path $log -Pattern $pattern -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($hit) { $url = $hit.Matches[0].Value }
        if (-not $url -and $tunnel.HasExited) {
            $why = (Get-Content $log, "$log.err" -ErrorAction SilentlyContinue) -join "`n"
            if ($Provider -eq 'devtunnel' -and $why -match 'login|sign in|Unauthorized') {
                throw "Sign in first:  & `"$exe`" user login -g -d"
            }
            throw "The tunnel stopped unexpectedly:`n$why"
        }
    }
    if (-not $url) { throw "No public link after 60 seconds. See $log" }
    if ($PublicUrl) { Write-Host 'Using the tunnel you opened yourself; keep it running while you share.' }

    # Only these origins may sign in or place orders (CSRF guard).
    $env:ALLOWED_ORIGINS = ConvertTo-Json -Compress @("http://localhost:$port", "http://127.0.0.1:$port", $url)
    $env:API_DOCS = 'false'

    Write-Host ''
    Write-Host '  Your site is live at:' -ForegroundColor Green
    Write-Host "  $url" -ForegroundColor Green
    Write-Host '  Share this link. Press Ctrl+C here to stop sharing.' -ForegroundColor Green
    Write-Host ''
    Set-Content -Path (Join-Path $env:TEMP 'rooh-and-clay-public-url.txt') -Value $url

    Push-Location $backend
    try {
        # Listens on 127.0.0.1 and ::1 so tunnels connecting to "localhost" never hit Windows' 2 s IPv6 fallback.
        & $python -m app.serve --port $port --behind-tunnel
    } finally { Pop-Location }
}
finally {
    if ($tunnel -and -not $tunnel.HasExited) { Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue }
    Write-Host 'Sharing stopped. The public link no longer works.'
}
