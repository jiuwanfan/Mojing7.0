param(
  [switch]$UseUserData
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$dataLocationFile = Join-Path $root ".mojing-data-location.json"
$pidFiles = @(
  (Join-Path $root "data\logs\backend.pid.json"),
  (Join-Path $env:LOCALAPPDATA "MoJing\data\logs\backend.pid.json")
)
$helperMetadataFiles = @(
  (Join-Path $root ".mojing-desktop-helper.json"),
  (Join-Path $root "data\logs\desktop-helper.json"),
  (Join-Path $env:LOCALAPPDATA "MoJing\data\logs\desktop-helper.json")
)

if (Test-Path -LiteralPath $dataLocationFile) {
  try {
    $location = Get-Content -LiteralPath $dataLocationFile -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($location.dataDir) {
      $pidFiles += Join-Path ([string]$location.dataDir) "logs\backend.pid.json"
      $helperMetadataFiles += Join-Path ([string]$location.dataDir) "logs\desktop-helper.json"
    }
  }
  catch {
    # Keep the default PID locations when the pointer is malformed.
  }
}

if ($env:MOJING_DATA_DIR) {
  $userData = if ($env:MOJING_DATA_DIR) { $env:MOJING_DATA_DIR } else { Join-Path $env:LOCALAPPDATA "MoJing\data" }
  $pidFiles += Join-Path $userData "logs\backend.pid.json"
  $helperMetadataFiles += Join-Path $userData "logs\desktop-helper.json"
}

$stopped = @()
foreach ($pidFile in ($pidFiles | Select-Object -Unique)) {
  if (!(Test-Path -LiteralPath $pidFile)) {
    continue
  }

  try {
    $metadata = Get-Content -LiteralPath $pidFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $backendProcessId = [int]$metadata.pid
    $healthUrl = "http://127.0.0.1:$([int]$metadata.port)/api/health"
    $health = Invoke-WebRequest -UseBasicParsing -Uri $healthUrl -TimeoutSec 2 -ErrorAction Stop
    $payload = $health.Content | ConvertFrom-Json
    if ($payload.ok -eq $true -and $payload.app -eq "MoJing") {
      Stop-Process -Id $backendProcessId -Force -ErrorAction SilentlyContinue
      $stopped += $backendProcessId
    }
  }
  catch {
    # A stale PID file is safe to remove; the health check prevents killing a reused PID.
  }

  Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
}

foreach ($metadataFile in ($helperMetadataFiles | Select-Object -Unique)) {
  if (!(Test-Path -LiteralPath $metadataFile)) {
    continue
  }

  try {
    $metadata = Get-Content -LiteralPath $metadataFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $helperProcessId = [int]$metadata.pid
    $helperProcess = Get-Process -Id $helperProcessId -ErrorAction SilentlyContinue
    if ($helperProcess) {
      Stop-Process -Id $helperProcessId -Force -ErrorAction SilentlyContinue
      $stopped += $helperProcessId
    }
  }
  catch {
    # A stale helper metadata file is safe to remove.
  }

  Remove-Item -LiteralPath $metadataFile -Force -ErrorAction SilentlyContinue
}

if ($stopped.Count -gt 0) {
  Write-Host "Stopped MoJing backend process(es): $($stopped -join ', ')"
}
else {
  Write-Host "No running MoJing backend was found."
}
