$ErrorActionPreference = 'Stop'

$sharedStartup = Join-Path $PSScriptRoot '..\start-backend.ps1'
& $sharedStartup

$url = 'http://127.0.0.1:8000/eagle/'
Write-Host "Eagle Vision is ready at $url"
Start-Process $url
