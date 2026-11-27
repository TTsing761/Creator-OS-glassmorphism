@echo off
chcp 65001 >nul
cd /d "%~dp0"
set HF_ENDPOINT=https://hf-mirror.com
title Creator OS Server

echo ============================================
echo   Creator OS  -  http://127.0.0.1:8000
echo ============================================

powershell -NoProfile -Command "try{$c=Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction Stop; exit 0}catch{exit 1}"
if %errorlevel%==0 (
  echo Server already running. Opening browser...
  start "" http://127.0.0.1:8000
  timeout /t 2 >nul
  exit
)

echo Starting server, please wait...
start "Creator OS Server" /min ".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

for /l %%i in (1,1,20) do (
  powershell -NoProfile -Command "try{$null=Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 1; exit 0}catch{exit 1}"
  if not errorlevel 1 goto ready
  timeout /t 1 >nul
)

echo Startup timed out. Check the minimized "Creator OS Server" window for errors.
pause
exit

:ready
start "" http://127.0.0.1:8000
echo Opened http://127.0.0.1:8000
echo Closing this window does NOT stop the server.
echo To stop it, close the minimized "Creator OS Server" window.
timeout /t 3 >nul
