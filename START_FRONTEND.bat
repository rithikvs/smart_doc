@echo off
chcp 65001 >nul
title SmartDoc AI Frontend
color 0B
cd /d "%~dp0frontend"
echo Current directory: %CD%
if not exist "node_modules" (
    echo node_modules not found. Installing dependencies...
    call npm ci
)
echo Starting React development server at http://localhost:3000...
call npm start
pause
