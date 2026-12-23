@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\windows.ps1" iniciar %*
if errorlevel 1 pause
