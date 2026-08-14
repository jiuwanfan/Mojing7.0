param(
  [switch]$NoBrowser,
  [switch]$UseUserData
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$frontendDir = Join-Path $root "app\frontend"
$backendDir = Join-Path $root "app\backend"
$frontendIndex = Join-Path $frontendDir "dist\index.html"
$backendLauncher = Join-Path $root "scripts\backend-server.py"
$desktopHelperLauncher = Join-Path $root "scripts\desktop-helper.py"
$dataLocationFile = Join-Path $root ".mojing-data-location.json"

function Get-MoJingDataDir {
  if ($env:MOJING_DATA_DIR) {
    return $env:MOJING_DATA_DIR
  }

  if ($UseUserData) {
    return Join-Path $env:LOCALAPPDATA "MoJing\data"
  }

  if (Test-Path -LiteralPath $dataLocationFile) {
    try {
      $location = Get-Content -LiteralPath $dataLocationFile -Raw -Encoding UTF8 | ConvertFrom-Json
      if ($location.dataDir) {
        return [string]$location.dataDir
      }
    }
    catch {
      # Fall back to the project data directory when the pointer is malformed.
    }
  }

  return Join-Path $root "data"
}
$dataDir = Get-MoJingDataDir
$logDir = Join-Path $dataDir "logs"
$launcherLog = Join-Path $logDir "launcher.log"
$backendLog = Join-Path $logDir "uvicorn.detached.log"
$desktopHelperMetadata = Join-Path $root ".mojing-desktop-helper.json"
$legacyDesktopHelperMetadata = Join-Path $logDir "desktop-helper.json"
$preferredPort = 8000
$desktopHelperPreferredPort = 39765

New-Item -ItemType Directory -Path $logDir -Force | Out-Null

function Write-MoJingLog {
  param(
    [string]$Message,
    [ValidateSet("INFO", "WARN", "ERROR")]
    [string]$Level = "INFO"
  )

  $line = "[{0}] [{1}] {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Level, $Message
  Add-Content -LiteralPath $launcherLog -Value $line -Encoding UTF8
  Write-Host $line
}

function Get-MoJingPython {
  $candidates = @(
    (Join-Path $root ".venv\Scripts\python.exe"),
    (Join-Path $root "runtime\python\python.exe")
  )

  $embedded = Get-ChildItem -Path (Join-Path $root ".tools") -Recurse -Filter "python.exe" -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match "\\python[^\\]*\\python\.exe$|\\Python[^\\]*\\python\.exe$" } |
    Select-Object -First 1
  if ($embedded) {
    $candidates += $embedded.FullName
  }

  $systemPython = Get-Command python.exe -ErrorAction SilentlyContinue
  if ($systemPython) {
    $candidates += $systemPython.Source
  }

  foreach ($candidate in $candidates) {
    if ($candidate -and (Test-Path -LiteralPath $candidate)) {
      return $candidate
    }
  }

  throw "Python runtime not found. Run scripts\build-release.ps1 or install Python 3.11+."
}

function Test-MoJingBackendDependencies {
  param([string]$Python)

  & $Python -B -c "import fastapi, uvicorn, pydantic, multipart, aiosqlite" *> $null
  return $LASTEXITCODE -eq 0
}

function Test-MoJingReady {
  param([string]$ReadyUrl)

  try {
    $response = Invoke-WebRequest -UseBasicParsing -Uri $ReadyUrl -TimeoutSec 2
    if ($response.StatusCode -ne 200) {
      return $false
    }

    $payload = $response.Content | ConvertFrom-Json
    return $payload.ok -eq $true -and $payload.app -eq "MoJing"
  }
  catch {
    return $false
  }
}

function Test-PortAvailable {
  param([int]$Port)

  $listener = New-Object -TypeName System.Net.Sockets.TcpListener -ArgumentList ([System.Net.IPAddress]::Loopback, $Port)
  try {
    $listener.Start()
    return $true
  }
  catch {
    return $false
  }
  finally {
    $listener.Stop()
  }
}

function Get-MoJingPort {
  $preferredUrl = "http://127.0.0.1:$preferredPort/api/health"
  if (Test-MoJingReady -ReadyUrl $preferredUrl) {
    return $preferredPort
  }

  foreach ($port in ($preferredPort..($preferredPort + 20))) {
    if (Test-PortAvailable -Port $port) {
      return $port
    }
  }

  throw "No available local port found. Tried $preferredPort-$($preferredPort + 20)."
}

function Get-MoJingLogTail {
  if (Test-Path -LiteralPath $backendLog) {
    return (Get-Content -LiteralPath $backendLog -Tail 30 -ErrorAction SilentlyContinue) -join [Environment]::NewLine
  }
  return "The backend log has not been created yet."
}

function Test-DesktopHelperReady {
  param([object]$Metadata)

  if (!$Metadata -or !$Metadata.port -or !$Metadata.token) {
    return $false
  }

  try {
    $headers = @{ "X-MoJing-Token" = [string]$Metadata.token }
    $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$([int]$Metadata.port)/health" -Headers $headers -TimeoutSec 2
    $payload = $response.Content | ConvertFrom-Json
    return $response.StatusCode -eq 200 -and $payload.ok -eq $true
  }
  catch {
    return $false
  }
}

function Get-DesktopHelperPort {
  foreach ($port in ($desktopHelperPreferredPort..($desktopHelperPreferredPort + 20))) {
    if (Test-PortAvailable -Port $port) {
      return $port
    }
  }

  throw "No available desktop helper port found. Tried $desktopHelperPreferredPort-$($desktopHelperPreferredPort + 20)."
}

function Ensure-DesktopHelper {
  param([string]$Python)

  if (!(Test-Path -LiteralPath $desktopHelperLauncher)) {
    throw "Desktop helper is missing: $desktopHelperLauncher"
  }

  $metadataCandidates = @($desktopHelperMetadata, $legacyDesktopHelperMetadata) | Select-Object -Unique
  foreach ($metadataCandidate in $metadataCandidates) {
    if (!(Test-Path -LiteralPath $metadataCandidate)) {
      continue
    }
    try {
      $existing = Get-Content -LiteralPath $metadataCandidate -Raw -Encoding UTF8 | ConvertFrom-Json
      $existingProcess = Get-Process -Id ([int]$existing.pid) -ErrorAction SilentlyContinue
      if ($existingProcess -and (Test-DesktopHelperReady -Metadata $existing)) {
        if ($metadataCandidate -ne $desktopHelperMetadata) {
          Copy-Item -LiteralPath $metadataCandidate -Destination $desktopHelperMetadata -Force
        }
        return $existing
      }
    }
    catch {
      # Replace stale or malformed helper metadata below.
    }
    Remove-Item -LiteralPath $metadataCandidate -Force -ErrorAction SilentlyContinue
  }

  $helperPort = Get-DesktopHelperPort
  $helperToken = [guid]::NewGuid().ToString("N")
  $helperProcess = Start-Process `
    -FilePath $Python `
    -ArgumentList @($desktopHelperLauncher, "--host", "127.0.0.1", "--port", "$helperPort", "--data-dir", $dataDir, "--token", $helperToken, "--metadata-path", $desktopHelperMetadata) `
    -WorkingDirectory $root `
    -WindowStyle Hidden `
    -PassThru

  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 250
    if ($helperProcess.HasExited) {
      throw "Desktop helper failed to start. Review $logDir\desktop-helper.log"
    }
    if (Test-Path -LiteralPath $desktopHelperMetadata) {
      try {
        $metadata = Get-Content -LiteralPath $desktopHelperMetadata -Raw -Encoding UTF8 | ConvertFrom-Json
        if (Test-DesktopHelperReady -Metadata $metadata) {
          return $metadata
        }
      }
      catch {
        # Keep waiting while the helper writes its metadata.
      }
    }
  }

  throw "Desktop helper did not become ready. Review $logDir\desktop-helper.log"
}

try {
  Write-MoJingLog "Starting. Project directory: $root"

  if (!(Test-Path -LiteralPath $frontendIndex)) {
    throw "Frontend build is missing: $frontendIndex. Run scripts\build-release.ps1 first."
  }

  $python = Get-MoJingPython
  Write-MoJingLog "Python: $python"

  if (!(Test-MoJingBackendDependencies -Python $python)) {
    throw "Backend dependencies are incomplete. Run scripts\build-release.ps1 first."
  }

  $desktopHelper = Ensure-DesktopHelper -Python $python
  Write-MoJingLog "Desktop helper is ready on 127.0.0.1:$([int]$desktopHelper.port)"

  $port = Get-MoJingPort
  $url = "http://127.0.0.1:$port"
  $readyUrl = "$url/api/health"

  if (Test-MoJingReady -ReadyUrl $readyUrl) {
    Write-MoJingLog "Existing MoJing service detected: $url"
    if (!$NoBrowser) {
      Start-Process $url
    }
    exit 0
  }

  $previousHost = $env:MOJING_HOST
  $previousPort = $env:MOJING_PORT
  $previousDataDir = $env:MOJING_DATA_DIR
  try {
    $env:MOJING_HOST = "127.0.0.1"
    $env:MOJING_PORT = "$port"
    if ($UseUserData -and !$env:MOJING_DATA_DIR) {
      $env:MOJING_DATA_DIR = Join-Path $env:LOCALAPPDATA "MoJing\data"
    }

    Write-MoJingLog "Starting backend: $url"
    $process = Start-Process `
      -FilePath $python `
      -ArgumentList @((Join-Path $root "scripts\backend-server.py")) `
      -WorkingDirectory $root `
      -WindowStyle Hidden `
      -PassThru
  }
  finally {
    $env:MOJING_HOST = $previousHost
    $env:MOJING_PORT = $previousPort
    $env:MOJING_DATA_DIR = $previousDataDir
  }

  $ready = $false
  for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    if (Test-MoJingReady -ReadyUrl $readyUrl) {
      $ready = $true
      break
    }
    if ($process.HasExited) {
      break
    }
  }

  if (!$ready) {
    $tail = Get-MoJingLogTail
    throw "MoJing backend failed to start. Recent log:$([Environment]::NewLine)$tail"
  }

  Write-MoJingLog "MoJing is ready: $url"
  if (!$NoBrowser) {
    Start-Process $url
  }
}
catch {
  $message = $_.Exception.Message
  Write-MoJingLog $message "ERROR"
  Write-Error $message
  try {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
      "$message`n`nLog: $launcherLog",
      "MoJing startup failed",
      [System.Windows.Forms.MessageBoxButtons]::OK,
      [System.Windows.Forms.MessageBoxIcon]::Error
    ) | Out-Null
  }
  catch {
    # The console and launcher log remain available if a desktop dialog cannot be shown.
  }
  exit 1
}
