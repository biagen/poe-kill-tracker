@echo off
title PoE Kill Tracker
cd /d "%~dp0"
echo ========================================
echo   POE KILL TRACKER
echo ========================================
echo.
echo  Make sure Path of Exile is RUNNING
echo  in Windowed or Windowed Fullscreen!
echo.

wscript "ExileApi\StartLoader.vbs"

echo Starting Kill Tracker server...
timeout /t 3 /nobreak >nul
start "" "http://127.0.0.1:5555"
python server.py
pause
