@echo off
echo ========================================
echo   PoE Kill Tracker - Setup
echo ========================================
echo.
echo This will install all required dependencies.
echo Run this as Administrator for best results.
echo.
pause

echo [1/7] Installing Python 3.12...
winget install Python.Python.3.12 --accept-package-agreements --accept-source-agreements

echo [2/7] Installing .NET 10 Desktop Runtime...
winget install Microsoft.DotNet.DesktopRuntime.10 --accept-package-agreements --accept-source-agreements

echo [3/7] Installing .NET 10 SDK...
winget install Microsoft.DotNet.SDK.10 --accept-package-agreements --accept-source-agreements

echo [4/7] Installing .NET Framework 4.8.1 Developer Pack...
winget install Microsoft.DotNet.Framework.DeveloperPack_4 --accept-package-agreements --accept-source-agreements

echo [5/7] Installing ffmpeg...
winget install Gyan.FFmpeg --accept-package-agreements --accept-source-agreements

echo [6/7] Installing VLC...
winget install VideoLAN.VLC --accept-package-agreements --accept-source-agreements

echo [7/7] Installing Python packages...
pip install flask

echo.
echo ========================================
echo   Setup complete!
echo ========================================
echo.
echo Next steps:
echo 1. Download ExileApi from https://github.com/exApiTools/ExileApi-Compiled
echo    and extract it into the ExileApi\ folder
echo 2. Build the KillExporter plugin (see README.md)
echo 3. Create a desktop shortcut to launch_poe.cmd
echo 4. Set PoE to Windowed Fullscreen mode
echo.
echo Generate the app icon:
python create_icon.py
echo.
pause
