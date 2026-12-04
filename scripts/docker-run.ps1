$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
docker build -t quantshield:1.0 .
if ($LASTEXITCODE -ne 0) { throw 'Docker build failed' }
docker run --rm quantshield:1.0
if ($LASTEXITCODE -ne 0) { throw 'Docker sample failed' }
