# Copy WSL-produced artifacts back to the Windows project folder.
# Run from Windows (PowerShell). Safe to re-run (idempotent copies).
#
# Copies:
#   /home/ksara/dist/qwen3-embedding-<size>-<quant>-MLC/  -> dist/     (weights + config + tokenizer)
#   /home/ksara/dist/libs/*.wasm                          -> dist/libs/ (webgpu model libs)
#
# Usage:
#   scripts\copy-dist.ps1                  # 4B / q4f16_1 (defaults)
#   $env:MODEL_SIZE="8b"; $env:QUANT="q4f16_1"; scripts\copy-dist.ps1

param(
    [string]$ModelSize = $env:MODEL_SIZE,
    [string]$Quant = $env:QUANT
)

if (-not $ModelSize) { $ModelSize = "4b" }
if (-not $Quant) { $Quant = "q4f16_1" }

$ErrorActionPreference = "Stop"
$root = "C:\Projects\Qwen3-Embedding-WebLLM"
$modelDir = "qwen3-embedding-$ModelSize-$Quant-MLC"

foreach ($j in @($modelDir, "libs")) {
    $dst = Join-Path $root "dist"
    Write-Host "==> wsl cp -rv /home/ksara/dist/$j -> $dst"
    wsl -d Ubuntu bash -c "cp -rv '/home/ksara/dist/$j' /mnt/c/Projects/Qwen3-Embedding-WebLLM/dist/" |
        Select-Object -Last 3
}

Write-Host "`nDone. Tree:"
$files = Get-ChildItem -Recurse (Join-Path $root "dist") -File
"{0} files, {1:N1} MB" -f $files.Count, (($files | Measure-Object -Property Length -Sum).Sum / 1MB)
