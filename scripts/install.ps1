$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (Get-Command uv -ErrorAction SilentlyContinue) {
  uv venv --allow-existing --python 3.11 .venv
} else {
  py -3.11 -m venv .venv
}
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& .\.venv\Scripts\python.exe -m ensurepip --upgrade
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm.cmd ci --prefix frontend
exit $LASTEXITCODE
