# TOBI SHORTS STUDIO - Local Development Launcher
Write-Host "========================================================" -ForegroundColor Red
Write-Host "  TOBI SHORTS STUDIO - Starting Backend & Frontend" -ForegroundColor White
Write-Host "  Long Videos. Endless Shorts. Fully Automated." -ForegroundColor DarkGray
Write-Host "========================================================" -ForegroundColor Red

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"

# Check Python
$PythonCmd = (Get-Command py -ErrorAction SilentlyContinue)
if (-not $PythonCmd) {
    $PythonCmd = (Get-Command python -ErrorAction SilentlyContinue)
}
if (-not $PythonCmd) {
    Write-Host "[ERROR] Python was not found on PATH. Please install Python 3.9+." -ForegroundColor Red
    exit 1
}

# Check FFmpeg
$FfmpegCmd = (Get-Command ffmpeg -ErrorAction SilentlyContinue)
if (-not $FfmpegCmd) {
    Write-Host "[WARNING] FFmpeg not found on PATH. Video splitting requires FFmpeg." -ForegroundColor Yellow
    Write-Host "Run: winget install Gyan.FFmpeg" -ForegroundColor Yellow
}

# 1. Start Backend in separate window
Write-Host "[1/3] Launching FastAPI backend at http://localhost:8000..." -ForegroundColor Green
$BackendScript = @"
cd '$BackendDir'
Write-Host 'Starting TOBI SHORTS STUDIO Backend...' -ForegroundColor Red
$($PythonCmd.Name) -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
"@
Start-Process powershell -ArgumentList "-NoExit", "-Command", $BackendScript

# Wait briefly for backend to initialize
Start-Sleep -Seconds 2

# 2. Start Frontend in separate window
Write-Host "[2/3] Launching Vite frontend at http://localhost:5173..." -ForegroundColor Cyan
$FrontendScript = @"
cd '$FrontendDir'
Write-Host 'Starting TOBI SHORTS STUDIO Frontend...' -ForegroundColor Cyan
npm run dev
"@
Start-Process powershell -ArgumentList "-NoExit", "-Command", $FrontendScript

# Wait briefly for frontend
Start-Sleep -Seconds 3

# 3. Open Browser
Write-Host "[3/3] Opening browser at http://localhost:5173..." -ForegroundColor Magenta
Start-Process "http://localhost:5173"

Write-Host "`nAll services launched! Press Ctrl+C in their respective windows to stop." -ForegroundColor White
