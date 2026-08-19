$ErrorActionPreference = "Stop"
$servicesDir = "$PSScriptRoot\.services"

if (-not (Test-Path $servicesDir)) {
    New-Item -ItemType Directory -Path $servicesDir | Out-Null
}

Write-Host "Setting up Qdrant..." -ForegroundColor Cyan
if (-not (Test-Path "$servicesDir\qdrant\qdrant.exe")) {
    $qdrantZip = "$servicesDir\qdrant.zip"
    Write-Host "Downloading Qdrant..."
    Invoke-WebRequest -Uri "https://github.com/qdrant/qdrant/releases/download/v1.10.1/qdrant-x86_64-pc-windows-msvc.zip" -OutFile $qdrantZip
    Write-Host "Extracting Qdrant..."
    Expand-Archive -Path $qdrantZip -DestinationPath "$servicesDir\qdrant" -Force
    Remove-Item $qdrantZip
} else {
    Write-Host "Qdrant already downloaded."
}

Write-Host "Setting up Redis..." -ForegroundColor Cyan
if (-not (Test-Path "$servicesDir\redis\redis-server.exe")) {
    $redisZip = "$servicesDir\redis.zip"
    Write-Host "Downloading Redis (tporadowski native port)..."
    Invoke-WebRequest -Uri "https://github.com/tporadowski/redis/releases/download/v5.0.14.1/Redis-x64-5.0.14.1.zip" -OutFile $redisZip
    Write-Host "Extracting Redis..."
    Expand-Archive -Path $redisZip -DestinationPath "$servicesDir\redis" -Force
    Remove-Item $redisZip
} else {
    Write-Host "Redis already downloaded."
}


Write-Host "All native services have been downloaded and set up!" -ForegroundColor Green
Write-Host "Run .\run_local.ps1 to start everything."
