$ErrorActionPreference = "Stop"

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Missing .venv. Run: uv sync --extra build"
}

Push-Location $PSScriptRoot
try {
    $env:PYTHONUTF8 = "1"
    $env:PYTHONIOENCODING = "utf-8"
    & $python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw "Unit tests failed" }

    & $python -m PyInstaller --noconfirm --clean --onefile --console `
        --name schematic --paths $PSScriptRoot --add-data "schematic/native.js;schematic" schematic/__main__.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

    & (Join-Path $PSScriptRoot "dist\schematic.exe") --help
    if ($LASTEXITCODE -ne 0) { throw "Packaged EXE verification failed" }
}
finally {
    Pop-Location
}
