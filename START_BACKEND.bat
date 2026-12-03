@echo off
chcp 65001 >nul
title SmartDoc AI Backend Server
color 0A
cd /d "%~dp0backend"
echo Current directory: %CD%
if not exist ".env" (
    echo WARNING: backend\.env file not found! Copy .env.example to .env and set GOOGLE_API_KEY.
)
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if exist "venv\Scripts\python.exe" (
    echo Starting FastAPI server using venv...
    venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
) else (
    echo Virtual environment not found, using system Python...
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
)
pause
