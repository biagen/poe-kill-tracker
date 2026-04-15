@echo off
set "PATH=C:\Program Files\dotnet;%PATH%"
set "DOTNET_ROOT=C:\Program Files\dotnet"
cd /d "%~dp0"
"%~dp0Loader.exe"
