@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\windows.ps1" parar %*
if errorlevel 1 pause
