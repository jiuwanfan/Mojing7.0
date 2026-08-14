param(
  [switch]$SkipTests,
  [switch]$UseSystemPython
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$frontendDir = Join-Path $root "app\frontend"
$backendDir = Join-Path $root "app\backend"
$venvDir = Join-Path $root ".venv"
$venvPython = Join-Path $venvDir "Scripts\python.exe"
$requirements = Join-Path $backendDir "requirements.lock"

function Invoke-Native {
  param(
    [string]$FilePath,
    [string[]]$Arguments,
    [string]$WorkingDirectory
  )

  Push-Location $WorkingDirectory
  try {
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
      throw "$FilePath $($Arguments -join ' ') 执行失败，退出码：$LASTEXITCODE"
    }
  }
  finally {
    Pop-Location
  }
}

function Resolve-SystemPython {
  $command = Get-Command python.exe -ErrorAction SilentlyContinue
  if (!$command) {
    throw "Python 3.11+ was not found."
  }
  return $command.Source
}

function Resolve-Npm {
  $command = Get-Command npm.cmd -ErrorAction SilentlyContinue
  if (!$command) {
    throw "npm.cmd was not found. Install Node.js 20+."
  }
  return $command.Source
}

try {
  $systemPython = Resolve-SystemPython
  $npm = Resolve-Npm

  if ($UseSystemPython) {
    $python = $systemPython
  }
  else {
    if (!(Test-Path -LiteralPath $venvPython)) {
      Write-Host "Creating project virtual environment: $venvDir"
      Invoke-Native -FilePath $systemPython -Arguments @("-m", "venv", $venvDir) -WorkingDirectory $root
    }
    $python = $venvPython
  }

  Write-Host "Installing backend dependencies..."
  Invoke-Native -FilePath $python -Arguments @("-m", "pip", "install", "--require-hashes", "-r", $requirements) -WorkingDirectory $backendDir

  Write-Host "Installing frontend dependencies..."
  Invoke-Native -FilePath $npm -Arguments @("ci") -WorkingDirectory $frontendDir

  Write-Host "Building frontend release files..."
  Invoke-Native -FilePath $npm -Arguments @("run", "build") -WorkingDirectory $frontendDir

  if (!$SkipTests) {
    Write-Host "Running backend tests..."
    Invoke-Native -FilePath $python -Arguments @("-B", "-m", "unittest", "discover", "-s", "tests") -WorkingDirectory $backendDir
  }

  Write-Host "Building Windows launcher..."
  & (Join-Path $PSScriptRoot "build-launcher.ps1")

  Write-Host "Release build completed."
  Write-Host "Start with: MoJing.exe"
}
catch {
  Write-Error $_.Exception.Message
  exit 1
}
