param(
  [string]$Version = '3.15.6'
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$frontendDir = Join-Path $root 'app\frontend'
$packageRoot = Join-Path $frontendDir 'node_modules\@tldraw\assets'
$packageJsonPath = Join-Path $packageRoot 'package.json'
$targetRoot = Join-Path $frontendDir "public\vendor\tldraw\$Version"
$assetFolders = @('icons', 'fonts', 'translations', 'embed-icons')

if (!(Test-Path -LiteralPath $packageJsonPath -PathType Leaf)) {
  throw 'The @tldraw/assets package is missing. Run npm ci before vendoring assets.'
}

$package = Get-Content -LiteralPath $packageJsonPath -Raw -Encoding utf8 | ConvertFrom-Json
if ($package.version -ne $Version) {
  throw "tldraw asset version mismatch. Expected $Version but installed $($package.version)."
}

foreach ($folder in $assetFolders) {
  $source = Join-Path $packageRoot $folder
  $target = Join-Path $targetRoot $folder
  if (!(Test-Path -LiteralPath $source -PathType Container)) {
    throw "Required tldraw asset folder is missing: $source"
  }
  New-Item -ItemType Directory -Force -Path $target | Out-Null
  Copy-Item -Path (Join-Path $source '*') -Destination $target -Recurse -Force
}

$assetFiles = Get-ChildItem -LiteralPath $targetRoot -Recurse -File |
  Where-Object { $_.FullName -ne (Join-Path $targetRoot 'manifest.json') } |
  Sort-Object FullName

$manifestEntries = foreach ($file in $assetFiles) {
  $relativePath = $file.FullName.Substring($targetRoot.Length + 1).Replace('\', '/')
  [ordered]@{
    path = $relativePath
    bytes = $file.Length
    sha256 = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
  }
}

$manifest = [ordered]@{
  version = $Version
  source = '@tldraw/assets'
  generatedAt = (Get-Date).ToUniversalTime().ToString('o')
  files = $manifestEntries
}

$manifestPath = Join-Path $targetRoot 'manifest.json'
$manifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $manifestPath -Encoding utf8
Write-Host "Vendored $($manifestEntries.Count) tldraw assets from @tldraw/assets $Version into $targetRoot"
