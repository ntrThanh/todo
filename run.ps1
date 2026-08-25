Write-Host "Starting Personal Daily Todo Web App..." -ForegroundColor Green
if (Test-Path ".\.venv\Scripts\python.exe") {
    & ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --reload --port 8000
} else {
    python -m uvicorn app.main:app --reload --port 8000
}
