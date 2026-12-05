@echo off
chcp 65001 >nul
title Start Aazhi AI (Backend + Frontend)
echo ========================================
echo   Starting Aazhi AI (Backend + Frontend)
echo ========================================
echo.
echo Opening Backend window (http://127.0.0.1:8000)...
start "Aazhi AI - Backend" cmd /k "cd /d "%~dp0" && call START_BACKEND.bat"
echo.
echo Opening Frontend window (http://localhost:3000)...
start "Aazhi AI - Frontend" cmd /k "cd /d "%~dp0" && call START_FRONTEND.bat"
echo.
echo Both servers are starting in separate windows.
echo   Backend:  http://127.0.0.1:8000
echo   Frontend: http://localhost:3000
echo.
pause
