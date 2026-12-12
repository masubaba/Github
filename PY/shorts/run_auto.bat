@echo off
REM Zamanlayıcının çalıştırdığı dosya: kuyruktan sıradaki videoyu üretir ve yükler.
cd /d "%~dp0"
if not exist logs mkdir logs
echo ===== %date% %time% ===== >> logs\auto_run.log
"C:\WORKS\.venv\Scripts\python.exe" main.py auto >> logs\auto_run.log 2>&1
