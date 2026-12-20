# Loads .env and runs the catch-up. Pass --dry-run to print instead of send.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .env)) {
  throw "no .env here - copy .env.example to .env and fill it in"
}
foreach ($line in Get-Content .env) {
  if ($line -match '^\s*#' -or $line -notmatch '=') { continue }
  $name, $value = $line -split '=', 2
  [Environment]::SetEnvironmentVariable($name.Trim(), $value.Trim())
}
& .\.venv\Scripts\python.exe -m catchup @args
