$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$launcher = Join-Path $root "scripts\backend-server.py"
$toolsDir = Join-Path $root ".tools"

$embedded = Get-ChildItem -Path $toolsDir -Recurse -Filter "python.exe" -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -match "\\python[^\\]*\\python\.exe$|\\Python[^\\]*\\python\.exe$" } |
  Select-Object -First 1
$python = if ($embedded) { $embedded.FullName } else { (Get-Command python.exe -ErrorAction Stop).Source }

Start-Process `
  -FilePath $python `
  -ArgumentList @($launcher) `
  -WorkingDirectory $root `
  -WindowStyle Hidden
