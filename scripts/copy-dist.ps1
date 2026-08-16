# Copy WSL-produced artifacts back to the Windows project folder.
# Run from Windows (PowerShell). Safe to re-run (idempotent copies).
#
# Copies:
#   /home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC/  -> dist/          (weights + config + tokenizer)
#   /home/ksara/dist/libs/*.wasm                       -> dist/libs/    (webgpu model lib)

$ErrorActionPreference = "Stop"
$root = "C:\Projects\Qwen3-Embedding-WebLLM"

foreach ($j in @("qwen3-embedding-4b-q4f16_1-MLC", "libs")) {
    $dst = Join-Path $root "dist"
    Write-Host "==> wsl cp -rv /home/ksara/dist/$j -> $dst"
    wsl -d Ubuntu bash -c "cp -rv '/home/ksara/dist/$j' /mnt/c/Projects/Qwen3-Embedding-WebLLM/dist/" |
        Select-Object -Last 3
}

Write-Host "`nDone. Tree:"
$files = Get-ChildItem -Recurse (Join-Path $root "dist") -File
"{0} files, {1:N1} MB" -f $files.Count, (($files | Measure-Object -Property Length -Sum).Sum / 1MB)
