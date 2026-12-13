@echo off
REM Gunluk duzen: "day produce" (sabah, bilgisayar acilinca) veya "day upload" (16:00).
cd /d "%~dp0"
set SHORTS_UNATTENDED=1
set PYTHONIOENCODING=utf-8
set PYTHONUNBUFFERED=1
if not exist logs mkdir logs
"C:\WORKS\.venv\Scripts\python.exe" main.py day %1 >> logs\daily_run.log 2>&1
