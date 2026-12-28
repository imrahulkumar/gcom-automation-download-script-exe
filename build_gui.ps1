$ErrorActionPreference = "Stop"

$pythonPath = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "Project Python was not found. Run the setup commands in README.md first."
}

& $pythonPath -m pip install -r (Join-Path $PSScriptRoot "requirements-build.txt")
if ($LASTEXITCODE -ne 0) {
    throw "Could not install the PyInstaller build dependency."
}

$guiPath = Join-Path $PSScriptRoot "cpplus_gui.py"
$distPath = Join-Path $PSScriptRoot "dist"
$workPath = Join-Path $PSScriptRoot "build\pyinstaller"
$specPath = Join-Path $PSScriptRoot "build"

& $pythonPath -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name "CPPLUS_Exporter" `
    --distpath $distPath `
    --workpath $workPath `
    --specpath $specPath `
    $guiPath
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller did not build the GUI executable."
}

Write-Host "Built: $(Join-Path $distPath 'CPPLUS_Exporter.exe')"
