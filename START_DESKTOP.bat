@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" main.py --desktop
) else (
  py -3.12 main.py --desktop
)
if errorlevel 1 pause
