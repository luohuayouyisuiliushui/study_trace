@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>&1
if not errorlevel 1 (
    python -m study_trace.web_process stop
    if errorlevel 1 exit /b 1
    exit /b 0
)
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -m study_trace.web_process stop
    if errorlevel 1 exit /b 1
    exit /b 0
)

echo [ERROR] Python 3 was not found.
exit /b 1
