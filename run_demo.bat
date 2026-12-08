@echo off
cd /d "%~dp0"
python -m airport gui
if errorlevel 1 pause
