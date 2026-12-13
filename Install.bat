@echo off
REM SupplyForge AI local launcher for Windows.
REM Double-click this file, or run: Install.bat update|stop|logs
setlocal
cd /d "%~dp0"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install.ps1" %*
exit /b %ERRORLEVEL%
