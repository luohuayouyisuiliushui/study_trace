@echo off
setlocal
cd /d "%~dp0"

call :find_python
if errorlevel 1 exit /b 1

%PYTHON_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo [ERROR] Python 3.10 or newer is required.
    exit /b 1
)

where npm >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm was not found. Install a current Node.js release.
    exit /b 1
)

echo Installing Python dependencies...
%PYTHON_CMD% -m pip install -r requirements.txt -r requirements-dev.txt
if errorlevel 1 exit /b 1

echo Installing locked Web dependencies...
call npm ci --prefix web
if errorlevel 1 exit /b 1

echo Building the production Web application...
call npm run build --prefix web
if errorlevel 1 exit /b 1

echo study_trace setup complete.
exit /b 0

:find_python
where python >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_CMD=python"
    exit /b 0
)
where py >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_CMD=py -3"
    exit /b 0
)
echo [ERROR] Python 3 was not found.
exit /b 1
