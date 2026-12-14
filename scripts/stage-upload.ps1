# Stage a finished build for HuggingFace upload.
# Run from Windows (PowerShell) after copy-dist.ps1. Safe to re-run.
#
# Assembles dist/hf-upload/<model>-<quant>-MLC/ from:
#   - dist/<model>-<quant>-MLC/            (converted weights + config + tokenizer)
#   - dist/libs/<model>-<quant>-ctx<ctx>_batch<batch>-webgpu.wasm   (model lib)
#
# Usage (from the repo root):
#   scripts\stage-upload.ps1                       # 4B / q4f16_1 / ctx2048 / batch2 (defaults)
#   $env:MODEL_SIZE="8b"; $env:QUANT="q4f16_1"; scripts\stage-upload.ps1
#
# For a web-llm 0.2.89 (v0_2_87) rebuild, set LIB_FILE to the v0_2_87 wasm name;
# the new wasm is uploaded next to the existing one (old app builds keep using
# the old filename).
#
# Then upload (docs/MANUAL_STEPS.md §2):
#   cd dist\hf-upload\<model>-<quant>-MLC
#   hf upload <you>/<model>-<quant>-MLC . .

param(
    [string]$ModelSize = $env:MODEL_SIZE,
    [string]$Quant = $env:QUANT,
    [int]$Ctx = [int]$env:CTX_WINDOW,
    [int]$Batch = [int]$env:MAX_BATCH,
    [string]$LibFile = $env:LIB_FILE
)

if (-not $ModelSize) { $ModelSize = "4b" }
if (-not $Quant) { $Quant = "q4f16_1" }
if (-not $Ctx) { $Ctx = 2048 }
if (-not $Batch) { $Batch = 2 }

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$modelId = "qwen3-embedding-$ModelSize"
$modelDir = "$modelId-$Quant-MLC"
if (-not $LibFile) { $LibFile = "$modelId-$Quant-ctx${Ctx}_batch${Batch}-webgpu.wasm" }
$src = Join-Path $root "dist\$modelDir"
$libPath = Join-Path $root "dist\libs\$LibFile"
$dst = Join-Path $root "dist\hf-upload\$modelDir"

if (-not (Test-Path $src)) { throw "converted dir not found: $src (run convert-weight.sh + copy-dist.ps1 first)" }
if (-not (Test-Path $libPath)) { throw "model lib not found: $libPath (run compile-webgpu.sh + copy-dist.ps1 first)" }

if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
New-Item -ItemType Directory -Path $dst -Force | Out-Null
Copy-Item -Recurse "$src\*" $dst
Copy-Item $libPath $dst

$files = (Get-ChildItem -Recurse $dst -File).Count
$size = [math]::Round(((Get-ChildItem -Recurse $dst -File | Measure-Object -Property Length -Sum).Sum / 1MB), 1)
Write-Host "Staged $files files, $size MB -> $dst"
Write-Host ""
Write-Host "Upload (docs/MANUAL_STEPS.md §2):"
Write-Host "  cd $dst"
Write-Host "  hf upload <you>/$modelDir . ."
