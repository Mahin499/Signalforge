npm.cmd test --prefix frontend
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm.cmd run build --prefix frontend
exit $LASTEXITCODE
