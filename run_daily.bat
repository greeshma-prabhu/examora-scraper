@echo off
cd /d "%~dp0" || exit /b 1

if not exist "logs\" mkdir "logs"
if errorlevel 1 exit /b 1

for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set "RUN_DATE=%%I"
if not defined RUN_DATE exit /b 1
set "LOGFILE=logs\run-%RUN_DATE%.txt"
set "FAILED=0"

call "venv\Scripts\activate.bat"
if errorlevel 1 (
    echo FAILED: venv\Scripts\activate.bat>> "%LOGFILE%"
    exit /b 1
)

echo [%time%] Starting scrape_ssc_notices.py>> "%LOGFILE%"
python scrape_ssc_notices.py >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo FAILED: scrape_ssc_notices.py>> "%LOGFILE%"
    set "FAILED=1"
)

echo [%time%] Starting extract_jobs.py>> "%LOGFILE%"
python extract_jobs.py >> "%LOGFILE%" 2>&1
if errorlevel 1 (
    echo FAILED: extract_jobs.py>> "%LOGFILE%"
    set "FAILED=1"
)

powershell -NoProfile -Command "$cutoff = (Get-Date).AddDays(-14); Get-ChildItem -LiteralPath 'logs' -File -Filter 'run-*.txt' | Where-Object { $_.LastWriteTime -lt $cutoff } | Remove-Item"

exit /b %FAILED%
