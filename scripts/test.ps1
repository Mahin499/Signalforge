Set-Location (Join-Path $PSScriptRoot "..")
& .\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm.cmd test --prefix frontend
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm.cmd run build --prefix frontend
exit $LASTEXITCODE
