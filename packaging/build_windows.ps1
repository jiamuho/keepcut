$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath '.build-venv/Scripts/python.exe')) {
    py -3.12 -m venv .build-venv
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required on the build computer.' }
}
$buildPython = Join-Path $projectRoot '.build-venv/Scripts/python.exe'
& $buildPython -m pip install -r packaging/requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $buildPython tools/build_release.py --download-models
if ($LASTEXITCODE -ne 0) { throw 'Build or frozen application validation failed.' }
