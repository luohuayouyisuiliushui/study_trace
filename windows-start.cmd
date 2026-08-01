@echo off
setlocal
cd /d "%~dp0"

if not exist "web\dist\index.html" (
    echo [ERROR] The production Web build is missing.
    echo Run windows-setup.cmd or npm run build --prefix web first.
    exit /b 1
)

where python >nul 2>&1
if not errorlevel 1 (
    start "study_trace Web" /min python -m study_trace web
    exit /b 0
)
where py >nul 2>&1
if not errorlevel 1 (
    start "study_trace Web" /min py -3 -m study_trace web
    exit /b 0
)

echo [ERROR] Python 3 was not found.
exit /b 1
