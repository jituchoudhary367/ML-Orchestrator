$ErrorActionPreference = "Stop"

$servicesDir = "$PSScriptRoot\.services"

if (-not (Test-Path "$servicesDir\qdrant\qdrant.exe") -or -not (Test-Path "$servicesDir\redis\redis-server.exe") -or -not (Test-Path "$servicesDir\pgsql\bin\pg_ctl.exe")) {
    Write-Host "Native services not found. Please run .\setup_native_services.ps1 first!" -ForegroundColor Red
    exit 1
}

Write-Host "Starting Qdrant in background..." -ForegroundColor Cyan
Start-Process -FilePath "$servicesDir\qdrant\qdrant.exe" -WindowStyle Minimized

Write-Host "Starting Redis in background..." -ForegroundColor Cyan
Start-Process -FilePath "$servicesDir\redis\redis-server.exe" -WindowStyle Minimized

Write-Host "Starting PostgreSQL in background..." -ForegroundColor Cyan
Start-Process -FilePath "$servicesDir\pgsql\bin\pg_ctl.exe" -ArgumentList "-D `"$servicesDir\pgsql\data`" -l `"$servicesDir\pgsql\logfile`" start" -WindowStyle Minimized -Wait

$mlflowScript = @"
`$Host.UI.RawUI.WindowTitle = 'MLflow Tracking Server'
Set-Location backend
if (-not (Test-Path .venv)) {
    Write-Host 'Creating virtual environment...' -ForegroundColor Yellow
    python -m venv .venv
}
. .\.venv\Scripts\Activate.ps1
Write-Host 'Starting MLflow server...' -ForegroundColor Green
mlflow server --host 0.0.0.0 --port 5000 --backend-store-uri sqlite:///./mlflow.db --default-artifact-root ./mlflow_artifacts
"@

$backendScript = @"
`$Host.UI.RawUI.WindowTitle = 'Backend (FastAPI)'
Set-Location backend
if (-not (Test-Path .venv)) {
    Write-Host 'Creating virtual environment...' -ForegroundColor Yellow
    python -m venv .venv
}
. .\.venv\Scripts\Activate.ps1

`$env:DATABASE_URL='postgresql://postgres@localhost:5432/postgres'
`$env:REDIS_URL='redis://localhost:6379/0'
`$env:CELERY_BROKER_URL='redis://localhost:6379/0'
`$env:CELERY_RESULT_BACKEND='redis://localhost:6379/0'
`$env:QDRANT_URL='http://localhost:6333'
`$env:MLFLOW_TRACKING_URI='http://localhost:5000'

Write-Host 'Starting FastAPI server...' -ForegroundColor Green
uvicorn main:app --reload --port 8000
"@

$frontendScript = @"
`$Host.UI.RawUI.WindowTitle = 'Frontend (Next.js)'
Set-Location frontend
Write-Host 'Starting Next.js development server...' -ForegroundColor Green
npm run dev -- -p 3001
"@

$mlflowEncoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($mlflowScript))
$backendEncoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($backendScript))
$frontendEncoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($frontendScript))

Write-Host "Starting MLflow Server in a new window..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-EncodedCommand", $mlflowEncoded

Start-Sleep -Seconds 2

Write-Host "Starting Backend in a new window..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-EncodedCommand", $backendEncoded

Write-Host "Starting Frontend in a new window..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-EncodedCommand", $frontendEncoded

Write-Host "All local native services have been started! (Postgres, Redis, Qdrant, MLflow, Backend, Frontend)" -ForegroundColor Green
Write-Host " - Frontend UI: http://localhost:3001"
Write-Host " - Backend API: http://localhost:8000"
Write-Host " - MLFlow UI: http://localhost:5000"
