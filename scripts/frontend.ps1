Set-Location (Join-Path $PSScriptRoot "..")
npm.cmd run dev --prefix frontend
exit $LASTEXITCODE
