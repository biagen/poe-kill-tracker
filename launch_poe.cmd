@echo off
title PoE Kill Tracker + Game Launcher
set "PATH=C:\Program Files\dotnet;%PATH%"
set "DOTNET_ROOT=C:\Program Files\dotnet"
cd /d "%~dp0"

echo ========================================
echo   Starting PoE + Kill Tracker
echo ========================================

:: Start ExileApi
echo [1/4] Starting ExileApi...
start "" /D "%~dp0ExileApi" "%~dp0ExileApi\Loader.exe"

:: Kill any existing server, start fresh
echo [2/4] Starting Kill Tracker server...
taskkill /F /IM python.exe >nul 2>&1
timeout /t 2 /nobreak >nul
start /min "" python "%~dp0server.py"

:: Launch PoE via Steam
echo [3/4] Launching Path of Exile...
start "" "steam://rungameid/238960"

:: Open tracker app
echo [4/4] Opening Kill Tracker app...
timeout /t 5 /nobreak >nul
start "PoE Kill Tracker" pythonw "%~dp0tracker_app.py"

echo.
echo Everything started! You can close this window.
timeout /t 3 /nobreak >nul
exit
