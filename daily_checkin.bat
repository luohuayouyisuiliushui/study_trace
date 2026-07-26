@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"

where python >nul 2>&1
if not errorlevel 1 (
    python run.py
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3 run.py
    ) else (
        echo [ERROR] 找不到 Python，请先安装 Python 3。
        pause
        exit /b 1
    )
)

if errorlevel 1 (
    echo.
    echo [ERROR] 每日记录程序异常退出，请查看上面的错误信息。
    pause
)
