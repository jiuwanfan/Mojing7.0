param(
  [string]$OutputPath
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root "launcher\MoJingLauncher.cs"
$output = if ($OutputPath) { [IO.Path]::GetFullPath($OutputPath) } else { Join-Path $root "MoJing.exe" }
$icon = Join-Path $root "assets\mojing.ico"
$compilerCandidates = @(
  (Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"),
  (Join-Path $env:WINDIR "Microsoft.NET\Framework\v4.0.30319\csc.exe")
)
$compiler = $compilerCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1

if (!$compiler) { throw "Windows .NET Framework C# compiler was not found." }
if (!(Test-Path -LiteralPath $source)) { throw "Launcher source not found: $source" }
if (!(Test-Path -LiteralPath $icon)) { throw "Launcher icon not found: $icon" }
New-Item -ItemType Directory -Path (Split-Path -Parent $output) -Force | Out-Null

& $compiler `
  /nologo `
  /target:winexe `
  /optimize+ `
  /platform:anycpu `
  "/win32icon:$icon" `
  "/out:$output" `
  /reference:System.dll `
  /reference:System.Core.dll `
  /reference:System.Web.Extensions.dll `
  /reference:System.Windows.Forms.dll `
  $source

if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath $output)) { throw "MoJing launcher build failed." }
Write-Host "Launcher created: $output"
