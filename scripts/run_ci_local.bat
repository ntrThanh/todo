@echo off
setlocal enabledelayedexpansion

echo =======================================================
echo   Personal Daily Todo - Local CI Verification Pipeline
echo =======================================================
echo.

if exist .venv\Scripts\python.exe (
    set "PYTHON=.venv\Scripts\python.exe"
    set "PYTEST=.venv\Scripts\pytest.exe"
    set "RUFF=.venv\Scripts\ruff.exe"
) else (
    set "PYTHON=python"
    set "PYTEST=pytest"
    set "RUFF=ruff"
)

echo [1/4] Checking required tools (ruff, pytest-cov)...
%PYTHON% -m pip install -q ruff pytest-cov pip-audit
if %errorlevel% neq 0 (
    echo [WARNING] Could not install some dev tools, proceeding with existing environment...
)

echo.
echo [2/4] Running Ruff Lint and Code Format Check...
%RUFF% check app tests scripts
if %errorlevel% neq 0 (
    echo [FAIL] Ruff Lint check failed! Please fix issues above.
    exit /b 1
)
%RUFF% format --check app tests scripts
if %errorlevel% neq 0 (
    echo [FAIL] Ruff Format check failed! Run '%RUFF% format app tests scripts' to fix.
    exit /b 1
)
echo [PASS] Lint and Format checks passed!

echo.
echo [3/4] Running Unit and Integration Tests with Coverage...
%PYTEST% --cov=app --cov-report=term-missing
if %errorlevel% neq 0 (
    echo [FAIL] Pytest test suite failed!
    exit /b 1
)
echo [PASS] All tests passed with coverage!

echo.
echo [4/4] Running Security Audit (pip-audit)...
%PYTHON% -m pip_audit -r requirements.txt
if %errorlevel% neq 0 (
    echo [WARNING] Security audit reported warnings or vulnerabilities.
) else (
    echo [PASS] Security audit passed without known vulnerabilities!
)

echo.
echo =======================================================
echo  SUCCESS: All Local CI checks completed successfully!
echo =======================================================
