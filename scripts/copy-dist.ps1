# Copy WSL-produced artifacts back to the Windows repo folder.
# Run from Windows (PowerShell). Safe to re-run (idempotent copies).
#
# Copies:
#   $HOME/dist/qwen3-embedding-<size>-<quant>-MLC/  -> dist/     (weights + config + tokenizer)
#   $HOME/dist/libs/*.wasm                          -> dist/libs/ (webgpu model libs)
#
# Usage (from the repo root):
#   scripts\copy-dist.ps1                  # 4B / q4f16_1 (defaults)
#   $env:MODEL_SIZE="8b"; $env:QUANT="q4f16_1"; scripts\copy-dist.ps1

param(
    [string]$ModelSize = $env:MODEL_SIZE,
    [string]$Quant = $env:QUANT
)

if (-not $ModelSize) { $ModelSize = "4b" }
if (-not $Quant) { $Quant = "q4f16_1" }

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$drive = $root.Substring(0, 1).ToLower()
$wslRoot = "/mnt/$drive/" + $root.Substring(3).Replace('\', '/')
$wslHome = (wsl -d Ubuntu bash -c 'echo $HOME').Trim()
$modelDir = "qwen3-embedding-$ModelSize-$Quant-MLC"

New-Item -ItemType Directory -Path (Join-Path $root "dist") -Force | Out-Null

foreach ($j in @($modelDir, "libs")) {
    $dst = Join-Path $root "dist"
    Write-Host "==> wsl cp -rv $wslHome/dist/$j -> $dst"
    wsl -d Ubuntu cp -rv "$wslHome/dist/$j" "$wslRoot/dist/" | Select-Object -Last 3
}

Write-Host "`nDone. Tree:"
$files = Get-ChildItem -Recurse (Join-Path $root "dist") -File
"{0} files, {1:N1} MB" -f $files.Count, (($files | Measure-Object -Property Length -Sum).Sum / 1MB)
