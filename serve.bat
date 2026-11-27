@echo off
rem Blocking launcher used by the Windows scheduled task (survives session end).
cd /d "%~dp0"
set HF_ENDPOINT=https://hf-mirror.com
set PYTHONUNBUFFERED=1
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
