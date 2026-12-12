@echo off
REM Ek kanal için zamanlayıcı dosyası. Kullanım: run_channel.bat orbit
cd /d "%~dp0"
set SHORTS_UNATTENDED=1
set PYTHONIOENCODING=utf-8
set PYTHONUNBUFFERED=1
if "%~1"=="" exit /b 1
if not exist channels\%1\logs mkdir channels\%1\logs
echo ===== %date% %time% ===== >> channels\%1\logs\auto_run.log
"C:\WORKS\.venv\Scripts\python.exe" main.py --channel %1 auto >> channels\%1\logs\auto_run.log 2>&1
