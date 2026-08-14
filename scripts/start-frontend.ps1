$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$nodeDir = Join-Path $root ".tools\node-v24.14.1-win-x64"
$frontendDir = Join-Path $root "app\frontend"

$env:Path = "$nodeDir;$env:Path"
Set-Location $frontendDir
& (Join-Path $nodeDir "npm.cmd") run dev
