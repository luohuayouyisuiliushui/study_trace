@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONIOENCODING=utf-8"

echo 阶段二每日执行卡（只读，不自动推进）
echo.

where python >nul 2>&1
if not errorlevel 1 (
    python -m study_trace daily-plan --interactive
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3 -m study_trace daily-plan --interactive
    ) else (
        echo [ERROR] 找不到 Python，请先安装 Python 3。
        pause
        exit /b 1
    )
)

if errorlevel 1 echo [ERROR] 执行卡生成失败，请查看上面的错误信息。
echo.
pause
endlocal
