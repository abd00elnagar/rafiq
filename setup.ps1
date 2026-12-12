# One-time setup on Windows:  powershell -ExecutionPolicy Bypass -File setup.ps1
# Safe to run again: it never overwrites an existing .env or voice.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

function Assert-Success($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit $LASTEXITCODE)" } }

Write-Host "[1/5] Python environment"
if (-not (Test-Path $py)) {
    python -m venv .venv
    Assert-Success "Creating .venv (is Python installed and on PATH?)"
}

Write-Host "[2/5] Packages (a few minutes the first time)"
& $py -m pip install -q -r bridge\requirements.txt
Assert-Success "pip install"

Write-Host "[3/5] ffmpeg"
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Warning "ffmpeg not found. Install it, then open a new terminal:  winget install Gyan.FFmpeg"
}

Write-Host "[4/5] English voice (about 60 MB)"
$voice = 'en_US-lessac-medium'
if (-not (Test-Path "bridge\voices\$voice.onnx")) {
    New-Item -ItemType Directory -Force bridge\voices | Out-Null
    & $py -m piper.download_voices $voice --download-dir bridge\voices
    Assert-Success "Voice download"
}

Write-Host "[5/5] Settings (bridge\.env)"
& $py -c "import sys; sys.path.insert(0, 'bridge'); import launch; launch.ensure_env()"
Assert-Success "Creating bridge\.env"

Write-Host "`nDone. Put OPENROUTER_API_KEY in bridge\.env (or .env), then run:  .\run.bat"
