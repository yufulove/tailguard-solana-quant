# PowerShell 1-Click Launcher for TailGuard Quant
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Test-Path "$Root\frontend\dist\index.html")) {
    Write-Host "[TailGuard] Building Vue 3 production bundle..." -ForegroundColor Cyan
    Push-Location "$Root\frontend"
    npm install
    npm run build
    Pop-Location
}

Write-Host "[TailGuard] Starting FastAPI + Quant Terminal at http://127.0.0.1:8090 ..." -ForegroundColor Green
Push-Location "$Root\backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8090
Pop-Location
