# 抓取可选引擎（Ryder109/AutoshopCtrl_MCP，MIT）到 ./engine
# 用法：powershell -ExecutionPolicy Bypass -File scripts\fetch_engine.ps1 [-Tag main]
param(
    [string]$Tag = 'main',
    [string]$Dest = ''
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $Dest) { $Dest = Join-Path $root 'engine' }

$url = "https://codeload.github.com/Ryder109/AutoshopCtrl_MCP/zip/refs/heads/$Tag"
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("engine_$([guid]::NewGuid().ToString('N')).zip")

Write-Host "downloading $url"
Invoke-WebRequest -Uri $url -OutFile $tmp -UseBasicParsing

if (Test-Path $Dest) { Remove-Item $Dest -Recurse -Force }
$stage = Join-Path ([System.IO.Path]::GetTempPath()) ("engine_stage_$([guid]::NewGuid().ToString('N'))")
Expand-Archive -LiteralPath $tmp -DestinationPath $stage -Force

$inner = Get-ChildItem $stage -Directory | Select-Object -First 1
Copy-Item -LiteralPath $inner.FullName -Destination $Dest -Recurse -Force

Remove-Item $tmp, $stage -Recurse -Force
Write-Host "installed engine -> $Dest"
Write-Host "verify: set AUTOSHOP_ENGINE_DIR=$Dest (optional, ./engine is auto-detected)"
