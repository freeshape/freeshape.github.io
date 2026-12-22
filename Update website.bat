@echo off
rem Brings the website up to date with the FreeShape folder next to this one, checks it, and asks before publishing.
cd /d "%~dp0"
chcp 65001 >nul
set "PY=..\FreeShape\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" web\tools\update_website.py
echo.
pause
