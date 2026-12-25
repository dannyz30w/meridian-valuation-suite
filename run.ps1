$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Building frontend SPA..." -ForegroundColor Cyan
Set-Location "$root\frontend"
npm run build

Write-Host "Starting Meridian Valuation Suite on http://127.0.0.1:8000 ..." -ForegroundColor Green
Set-Location "$root\backend"
uv run uvicorn valuation.api.app:app --host 127.0.0.1 --port 8000
