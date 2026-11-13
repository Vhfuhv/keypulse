$ErrorActionPreference = "Stop"
# Build dist\KeyPulse.exe. Run from anywhere: .\build_exe.ps1
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing build tools (requirements-dev.txt)..."
    & $python -m pip install -r requirements-dev.txt
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
}

& $python tools\make_icon.py
if ($LASTEXITCODE -ne 0) { throw "icon generation failed" }

& $python -m PyInstaller --noconfirm --clean KeyPulse.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$exe = Join-Path $PSScriptRoot "dist\KeyPulse.exe"
Write-Host ("Built {0} ({1:N1} MB)" -f $exe, ((Get-Item $exe).Length / 1MB))
