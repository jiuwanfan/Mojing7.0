param(
  [switch]$IncludeRuntimeData
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "Cleaning Python caches..."
Get-ChildItem -Path $root -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
  Remove-Item -Recurse -Force
Get-ChildItem -Path $root -Recurse -File -Include "*.pyc", "*.pyo" -ErrorAction SilentlyContinue |
  Remove-Item -Force

if ($IncludeRuntimeData) {
  Write-Host "Cleaning runtime outputs, inputs, db, and logs. data/config is preserved."
  foreach ($name in @("outputs", "inputs", "db", "logs")) {
    $path = Join-Path $root "data\$name"
    if (Test-Path $path) {
      Remove-Item -LiteralPath $path -Recurse -Force
    }
  }
}

Write-Host "Release cleanup completed. API keys and data/config were not removed."
