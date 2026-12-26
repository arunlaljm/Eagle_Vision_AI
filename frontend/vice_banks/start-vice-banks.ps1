$ErrorActionPreference = 'Stop'

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$launcherPath = Join-Path $projectRoot 'launcher\vice_banks.py'
$pythonw = Join-Path $projectRoot '.venv\Scripts\pythonw.exe'
$arguments = '"' + $launcherPath + '"'

if (-not (Test-Path -LiteralPath $launcherPath)) {
  throw "Vice Banks launcher not found at $launcherPath."
}

if (-not (Test-Path -LiteralPath $pythonw)) {
  $pythonwCommand = Get-Command pythonw.exe -ErrorAction SilentlyContinue
  if ($pythonwCommand) {
    $pythonw = $pythonwCommand.Source
  } else {
    $pywCommand = Get-Command pyw.exe -ErrorAction SilentlyContinue
    if ($pywCommand) {
      $pythonw = $pywCommand.Source
      $arguments = '-3 "' + $launcherPath + '"'
    } else {
      throw 'Python 3 with Tk support was not found. Restore the project .venv or install Python 3.'
    }
  }
}

Start-Process -FilePath $pythonw `
  -ArgumentList $arguments `
  -WorkingDirectory $projectRoot
Write-Host 'Vice Banks launcher opened. Start the Cloudflare Quick Tunnel to share the public link.'
