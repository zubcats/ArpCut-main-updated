@echo off
title Fix Logon + DNS (no deletes)
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 (
  echo Requesting Administrator...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

echo Running Fix-Logon-And-Dns.ps1 ...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Fix-Logon-And-Dns.ps1"
echo.
pause
