param(
  [Parameter(Mandatory=$true)][ipaddress]$ListenAddress,
  [ValidateRange(1,65535)][int]$Port=1883,
  [string]$MosquittoDir="C:\Program Files\mosquitto"
)
$ErrorActionPreference="Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$broker=Join-Path $MosquittoDir "mosquitto.exe"
$passwordTool=Join-Path $MosquittoDir "mosquitto_passwd.exe"
if (!(Test-Path -LiteralPath $broker)) { throw "Install Eclipse Mosquitto or pass -MosquittoDir." }
New-Item -ItemType Directory -Force data/broker | Out-Null
$dir=(Resolve-Path data/broker).Path
$passwordFile=Join-Path $dir "passwords"
foreach ($account in @("aquavision-host","aquavision-controller","aquavision-camera")) {
  if (!(Test-Path -LiteralPath $passwordFile)) {
    & $passwordTool -c $passwordFile $account
  } elseif (!(Select-String -LiteralPath $passwordFile -Pattern ("^" + [regex]::Escape($account) + ":") -Quiet)) {
    & $passwordTool $passwordFile $account
  } else { continue }
  if ($LASTEXITCODE) { throw "Password setup failed." }
}
$acl=(Resolve-Path docs/mosquitto.acl).Path
$config=Join-Path $dir "mosquitto.conf"
@("listener $Port $ListenAddress","allow_anonymous false","password_file $passwordFile","acl_file $acl","persistence false") | Set-Content -LiteralPath $config -Encoding ascii
& $broker -c $config -v
exit $LASTEXITCODE

