$ErrorActionPreference = 'Stop'

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pythonw = Join-Path $projectRoot '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw)) {
    $pythonwCommand = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($pythonwCommand) {
        $pythonw = $pythonwCommand.Source
    } else {
        throw 'Python 3 with Tk support was not found. Restore the project .venv or install Python 3.'
    }
}

$logoPath = Join-Path $projectRoot 'frontend\eagle-vision\eagle_vision_ai_logo_60decd.png\screen.png'
$iconPath = Join-Path $PSScriptRoot 'eagle_vision.ico'
if (Test-Path -LiteralPath $logoPath) {
    Add-Type -AssemblyName System.Drawing
    $image = [System.Drawing.Image]::FromFile($logoPath)
    $bitmap = [System.Drawing.Bitmap]::new(256, 256)
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $stream = New-Object System.IO.MemoryStream
    try {
        $graphics.Clear([System.Drawing.Color]::Transparent)
        $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
        $graphics.DrawImage($image, 0, 0, 256, 256)
        $bitmap.Save($stream, [System.Drawing.Imaging.ImageFormat]::Png)
        $png = $stream.ToArray()
    } finally {
        $stream.Dispose()
        $graphics.Dispose()
        $bitmap.Dispose()
        $image.Dispose()
    }
    $header = [byte[]](0, 0, 1, 0, 1, 0)
    $entry = [byte[]](0, 0, 0, 0, 1, 0, 32, 0)
    $entry += [BitConverter]::GetBytes([uint32]$png.Length)
    $entry += [BitConverter]::GetBytes([uint32]22)
    [byte[]]$iconBytes = $header + $entry + $png
    [System.IO.File]::WriteAllBytes($iconPath, $iconBytes)
}

$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$shortcutPath = Join-Path $desktop 'EAGLE VISION AI.lnk'
$launcherPath = Join-Path $PSScriptRoot 'start.py'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = '"' + $launcherPath + '"'
$shortcut.WorkingDirectory = $projectRoot
$shortcut.Description = 'Eagle Vision AI Admin / Investigator Dashboard'
if (Test-Path -LiteralPath $iconPath) {
    $shortcut.IconLocation = $iconPath
}
$shortcut.Save()

Write-Host "Created desktop shortcut: $shortcutPath"
if (Test-Path -LiteralPath $iconPath) {
    Write-Host "Using Eagle Vision logo icon: $iconPath"
}
