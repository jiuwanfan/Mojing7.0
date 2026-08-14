param(
  [Parameter(Mandatory=$true)][string]$ReleaseDir
)

$ErrorActionPreference = "Stop"
$release = [IO.Path]::GetFullPath($ReleaseDir)
if (!(Test-Path -LiteralPath $release -PathType Container)) { throw "Release directory does not exist: $release" }

$required = @(
  "MoJing.exe",
  "VERSION",
  "runtime\python\python.exe",
  "scripts\backend-server.py",
  "scripts\desktop-helper.py",
  "app\frontend\dist\index.html"
)
foreach ($relative in $required) {
  if (!(Test-Path -LiteralPath (Join-Path $release $relative))) { throw "Release file is missing: $relative" }
}

$forbiddenNames = @(".env", "api_config.json", "jobs.sqlite3", ".mojing-data-location.json", ".mojing-desktop-helper.json")
$forbidden = Get-ChildItem -LiteralPath $release -Recurse -Force | Where-Object { $forbiddenNames -contains $_.Name }
if ($forbidden) { throw "Forbidden user data or secret file found: $($forbidden.FullName -join ', ')" }

$textFiles = Get-ChildItem -LiteralPath $release -Recurse -File | Where-Object { $_.Extension -in @(".json", ".txt", ".md", ".js", ".css", ".html") }
foreach ($file in $textFiles) {
  $match = Select-String -LiteralPath $file.FullName -Pattern 'sk-[A-Za-z0-9_-]{32,}' -Quiet -ErrorAction SilentlyContinue
  if ($match) { throw "Possible API key found in release: $($file.FullName)" }
}

Write-Host "Release verification passed: $release"
