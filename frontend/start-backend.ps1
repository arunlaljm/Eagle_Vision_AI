$ErrorActionPreference = 'Stop'

$backendDir = (Resolve-Path (Join-Path $PSScriptRoot '..\backend')).Path
$python = Join-Path $backendDir '.venv\Scripts\python.exe'
$healthUrl = 'http://127.0.0.1:8000/health'
$mutex = New-Object System.Threading.Mutex($false, 'Local\EagleVisionAiBackendStartup')
$ownsMutex = $false
$process = $null
$startedHere = $false
$stdoutLog = Join-Path $env:TEMP 'eagle-vision-backend-uvicorn.out.log'
$stderrLog = Join-Path $env:TEMP 'eagle-vision-backend-uvicorn.err.log'

function Test-SharedBackendReady {
  try {
    $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2
    if ($health.status -ne 'ok') {
      return $false
    }

    $vice = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/' -TimeoutSec 2 -UseBasicParsing
    $eagle = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/eagle/' -TimeoutSec 2 -UseBasicParsing
    return (
      $vice.StatusCode -eq 200 -and
      $vice.Content.Contains('VICE_BANKS_API_BASE_URL') -and
      $eagle.StatusCode -eq 200 -and
      $eagle.Content.Contains('<title>Eagle Vision AI</title>')
    )
  } catch {
    return $false
  }
}

try {
  try {
    $ownsMutex = $mutex.WaitOne([TimeSpan]::FromSeconds(120))
  } catch [System.Threading.AbandonedMutexException] {
    $ownsMutex = $true
  }
  if (-not $ownsMutex) {
    throw 'Timed out waiting for the shared backend startup lock.'
  }

  if (Test-SharedBackendReady) {
    Write-Host 'The shared FastAPI backend is already running and serving both applications.'
    return
  }

  if (-not (Test-Path -LiteralPath $python)) {
    throw "Backend Python environment not found at $python. Set up backend\.venv first."
  }

  & $python -m uvicorn --version *> $null
  if ($LASTEXITCODE -ne 0) {
    throw "Uvicorn is unavailable in the backend environment at $python."
  }

  $process = Start-Process -FilePath $python `
    -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000') `
    -WorkingDirectory $backendDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput $stdoutLog `
    -RedirectStandardError $stderrLog `
    -PassThru
  $startedHere = $true

  $deadline = (Get-Date).AddSeconds(90)
  while ((Get-Date) -lt $deadline) {
    $process.Refresh()
    if ($process.HasExited) {
      $details = if (Test-Path -LiteralPath $stderrLog) {
        (Get-Content -LiteralPath $stderrLog -Tail 30) -join "`n"
      } else {
        'No Uvicorn error output was captured.'
      }
      throw "Uvicorn exited during startup.`n$details"
    }

    if (Test-SharedBackendReady) {
      Write-Host 'The shared FastAPI backend is ready and serving both applications.'
      return
    }
    Start-Sleep -Seconds 1
  }

  throw "The shared backend did not become ready. Check $stderrLog for startup errors."
} catch {
  if ($startedHere -and $process) {
    $process.Refresh()
    if (-not $process.HasExited) {
      Stop-Process -Id $process.Id -ErrorAction SilentlyContinue
    }
  }
  throw
} finally {
  if ($ownsMutex) {
    $mutex.ReleaseMutex()
  }
  $mutex.Dispose()
}
