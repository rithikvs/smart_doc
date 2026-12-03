@echo off
chcp 65001 >nul
title Start SmartDoc AI (Backend + Frontend)
echo ========================================
echo   Starting SmartDoc AI (Backend + Frontend)
echo ========================================
echo.
echo Opening Backend window (http://127.0.0.1:8000)...
start "SmartDoc AI - Backend" cmd /k "cd /d "%~dp0" && call START_BACKEND.bat"
echo.
echo Opening Frontend window (http://localhost:3000)...
start "SmartDoc AI - Frontend" cmd /k "cd /d "%~dp0" && call START_FRONTEND.bat"
echo.
echo Both servers are starting in separate windows.
echo   Backend:  http://127.0.0.1:8000
echo   Frontend: http://localhost:3000
echo.
pause
