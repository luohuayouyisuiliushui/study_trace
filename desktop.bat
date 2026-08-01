@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"

where python >nul 2>&1
if not errorlevel 1 (
    python -m study_trace desktop
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3 -m study_trace desktop
    ) else (
        echo [ERROR] Python 3 was not found.
        exit /b 1
    )
)

if errorlevel 1 (
    echo [ERROR] The desktop Dashboard exited with an error.
    pause
    exit /b 1
)
