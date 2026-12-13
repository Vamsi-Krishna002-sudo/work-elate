@echo off
cd /d "%~dp0"
python -m chief.web --open --port 0
if errorlevel 1 pause
