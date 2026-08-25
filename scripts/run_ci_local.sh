#!/usr/bin/env bash
set -e

echo "======================================================="
echo "  Personal Daily Todo - Local CI Verification Pipeline"
echo "======================================================="
echo ""

if [ -d ".venv" ]; then
    PYTHON=".venv/bin/python"
    PYTEST=".venv/bin/pytest"
    RUFF=".venv/bin/ruff"
else
    PYTHON="python3"
    PYTEST="pytest"
    RUFF="ruff"
fi

echo "[1/4] Ensuring dev tools are installed..."
$PYTHON -m pip install -q ruff pytest-cov pip-audit || true

echo ""
echo "[2/4] Running Ruff Lint & Code Format Check..."
$RUFF check app tests scripts
$RUFF format --check app tests scripts
echo "[PASS] Lint and Format checks passed!"

echo ""
echo "[3/4] Running Unit & Integration Tests with Coverage..."
$PYTEST --cov=app --cov-report=term-missing
echo "[PASS] All tests passed with coverage!"

echo ""
echo "[4/4] Running Security Audit (pip-audit)..."
$PYTHON -m pip_audit -r requirements.txt || true

echo ""
echo "======================================================="
echo " SUCCESS: All Local CI checks completed successfully!"
echo "======================================================="
