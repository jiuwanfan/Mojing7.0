$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$frontendDir = Join-Path $root "app\frontend"
$backendDir = Join-Path $root "app\backend"
$toolsDir = Join-Path $root ".tools"
$bundledNpm = Join-Path $toolsDir "node-v24.14.1-win-x64\npm.cmd"
$npm = if (Test-Path $bundledNpm) { $bundledNpm } else { (Get-Command npm.cmd -ErrorAction Stop).Source }
$embeddedPython = Get-ChildItem -Path $toolsDir -Recurse -Filter "python.exe" -ErrorAction SilentlyContinue |
  Where-Object { $_.FullName -match "\\python[^\\]*\\python\.exe$|\\Python[^\\]*\\python\.exe$" } |
  Select-Object -First 1
$python = if ($embeddedPython) { $embeddedPython.FullName } else { (Get-Command python.exe -ErrorAction Stop).Source }

if (Test-Path $bundledNpm) {
  $env:Path = "$(Split-Path -Parent $bundledNpm);$env:Path"
}

Write-Host "== Frontend build =="
Push-Location $frontendDir
try {
  & $npm run build
  if ($LASTEXITCODE -ne 0) {
    throw "Frontend build failed with exit code $LASTEXITCODE"
  }
}
finally {
  Pop-Location
}

Write-Host "== Backend import check =="
Push-Location $root
try {
  & $python -B -c "import sys; sys.path.insert(0, 'app/backend'); import main"
  if ($LASTEXITCODE -ne 0) {
    throw "Backend import check failed with exit code $LASTEXITCODE"
  }
}
finally {
  Pop-Location
}

Write-Host "== Backend tests =="
Push-Location $backendDir
try {
  & $python -B -m unittest discover -s tests
  if ($LASTEXITCODE -ne 0) {
    throw "Backend tests failed with exit code $LASTEXITCODE"
  }
}
finally {
  Pop-Location
}

Write-Host "Self-check completed."
