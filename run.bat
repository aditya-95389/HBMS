@echo off
title Hospital Bed Management System - Background Launcher
cd /d "%~dp0"

echo Starting HBMS Backend API (port 5000) in the background...
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'python' -ArgumentList 'app.py' -WorkingDirectory '%~dp0backend' -WindowStyle Hidden -RedirectStandardOutput '%~dp0backend.log' -RedirectStandardError '%~dp0backend.err.log'"

echo Starting HBMS Frontend UI (port 3000) in the background...
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'python' -ArgumentList '-m','http.server','3000' -WorkingDirectory '%~dp0frontend' -WindowStyle Hidden -RedirectStandardOutput '%~dp0frontend.log' -RedirectStandardError '%~dp0frontend.err.log'"

timeout /t 2 /nobreak >nul
start "" "http://127.0.0.1:3000"

echo.
echo HBMS is running in the background at http://127.0.0.1:3000
echo Logs: backend.log / frontend.log
echo To stop both servers, run stop.bat
