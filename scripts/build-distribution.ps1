param(
  [switch]$SkipTests,
  [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$version = (Get-Content -LiteralPath (Join-Path $root "VERSION") -Raw -Encoding UTF8).Trim()
$releaseRoot = Join-Path $root "release"
$stage = Join-Path $releaseRoot "staging\MoJing-$version"
$runtime = Join-Path $stage "runtime"
$python = Join-Path $root ".venv\Scripts\python.exe"
$frontend = Join-Path $root "app\frontend"
$backend = Join-Path $root "app\backend"
$requirementsLock = Join-Path $backend "requirements.lock"

function Invoke-Native([string]$FilePath, [string[]]$Arguments, [string]$WorkingDirectory) {
  Push-Location $WorkingDirectory
  try {
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $FilePath $($Arguments -join ' ')" }
  }
  finally { Pop-Location }
}

if (!(Test-Path -LiteralPath $python)) { throw "Build Python is missing: $python" }
$resolvedRelease = [IO.Path]::GetFullPath($releaseRoot)
$resolvedStage = [IO.Path]::GetFullPath($stage)
if (!$resolvedStage.StartsWith($resolvedRelease + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
  throw "Unsafe staging path: $resolvedStage"
}
if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
New-Item -ItemType Directory -Path $runtime -Force | Out-Null

Invoke-Native $python @("-m", "pip", "install", "--require-hashes", "-r", $requirementsLock) $root
Invoke-Native $python @("-m", "pip", "install", "-r", (Join-Path $root "packaging\build-requirements.txt")) $root
Invoke-Native "npm.cmd" @("ci") $frontend
Invoke-Native "npm.cmd" @("audit", "--audit-level=high") $frontend
Invoke-Native $python @("-m", "pip_audit", "-r", $requirementsLock) $root
Invoke-Native "npm.cmd" @("run", "build") $frontend
if (!$SkipTests) {
  Invoke-Native $python @("-B", "-m", "unittest", "discover", "-s", "tests") $backend
  Invoke-Native "npm.cmd" @("run", "typecheck") $frontend
}

$embeddedVersion = "3.14.6"
$embeddedZip = Join-Path $releaseRoot "cache\python-$embeddedVersion-embed-amd64.zip"
$embeddedUrl = "https://www.python.org/ftp/python/$embeddedVersion/python-$embeddedVersion-embed-amd64.zip"
$embeddedDir = Join-Path $runtime "python"
New-Item -ItemType Directory -Path (Split-Path -Parent $embeddedZip), $embeddedDir -Force | Out-Null
if (!(Test-Path -LiteralPath $embeddedZip)) {
  Invoke-WebRequest -UseBasicParsing -Uri $embeddedUrl -OutFile $embeddedZip
}
Expand-Archive -LiteralPath $embeddedZip -DestinationPath $embeddedDir -Force
$pythonSignature = Get-AuthenticodeSignature -LiteralPath (Join-Path $embeddedDir "python.exe")
if ($pythonSignature.Status -ne "Valid" -or $pythonSignature.SignerCertificate.Subject -notmatch "Python Software Foundation") {
  throw "Embedded Python signature verification failed: $($pythonSignature.Status)"
}
$pthFile = Get-ChildItem -LiteralPath $embeddedDir -Filter "python*._pth" | Select-Object -First 1
if (!$pthFile) { throw "Embedded Python path configuration is missing." }
@(
  "python314.zip",
  ".",
  "Lib",
  "Lib\site-packages",
  "import site"
) | Set-Content -LiteralPath $pthFile.FullName -Encoding ASCII
$sitePackages = Join-Path $embeddedDir "Lib\site-packages"
New-Item -ItemType Directory -Path $sitePackages -Force | Out-Null
Invoke-Native $python @(
  "-m", "pip", "install", "--require-hashes", "--only-binary=:all:",
  "--platform", "win_amd64", "--implementation", "cp", "--python-version", "3.14", "--abi", "cp314",
  "--target", $sitePackages, "-r", $requirementsLock
) $root

$stageBackend = Join-Path $stage "app\backend"
$stageFrontend = Join-Path $stage "app\frontend\dist"
$stageScripts = Join-Path $stage "scripts"
New-Item -ItemType Directory -Path $stageBackend, $stageFrontend, $stageScripts -Force | Out-Null
foreach ($name in @("api", "plugins", "runtime", "workflows", "main.py", "queue_store.py", "requirements.txt", "requirements.lock")) {
  Copy-Item -LiteralPath (Join-Path $backend $name) -Destination $stageBackend -Recurse -Force
}
Copy-Item -Path (Join-Path $frontend "dist\*") -Destination $stageFrontend -Recurse -Force
Copy-Item -LiteralPath (Join-Path $root "scripts\backend-server.py"), (Join-Path $root "scripts\desktop-helper.py") -Destination $stageScripts -Force
Invoke-Native (Join-Path $embeddedDir "python.exe") @("-B", "-c", "import fastapi, uvicorn, pydantic, multipart, aiosqlite, PIL") $stage

& (Join-Path $PSScriptRoot "build-launcher.ps1") -OutputPath (Join-Path $stage "MoJing.exe")
Copy-Item -LiteralPath (Join-Path $root "README.md") -Destination $stage
Copy-Item -LiteralPath (Join-Path $root "VERSION") -Destination $stage

& (Join-Path $PSScriptRoot "verify-release.ps1") -ReleaseDir $stage
$portableZip = Join-Path $releaseRoot "MoJing-$version-win-x64-portable.zip"
if (Test-Path -LiteralPath $portableZip) { Remove-Item -LiteralPath $portableZip -Force }
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $portableZip -CompressionLevel Optimal
$portableHash = (Get-FileHash -LiteralPath $portableZip -Algorithm SHA256).Hash.ToLowerInvariant()
$portableHashFile = "$portableZip.sha256"
"$portableHash  $([IO.Path]::GetFileName($portableZip))" | Set-Content -LiteralPath $portableHashFile -Encoding ASCII

if (!$SkipInstaller) {
  $isccCandidates = @(
    (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
  )
  $iscc = $isccCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
  if (!$iscc) { throw "Inno Setup 6 is required to build the installer." }
  Invoke-Native $iscc @("/DMyAppVersion=$version", "/DSourceDir=$stage", (Join-Path $root "packaging\MoJing.iss")) $root
}

Write-Host "Standalone distribution ready: $stage"
Write-Host "Portable package ready: $portableZip"
Write-Host "Portable checksum ready: $portableHashFile"
