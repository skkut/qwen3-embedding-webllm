# Snapshot all-time HF download counts for the skkut Qwen3-Embedding MLC repos.
# Appends one CSV row per repo to docs/hf-download-stats.csv (creates on first run).
#
# Usage:  powershell -File scripts/hf-download-stats.ps1
# For automatic tracking, schedule it (e.g. Windows Task Scheduler, daily).
# No HF auth or config file needed: counts are public, per-repo, server-side.

$ErrorActionPreference = 'Stop'

$repos = @(
  'skkut/qwen3-embedding-4b-q4f16_1-MLC-b2'
  'skkut/qwen3-embedding-8b-q4f16_1-MLC'
  'skkut/qwen3-embedding-0.6b-q4f16_1-MLC'
)
$csv = Join-Path $PSScriptRoot '..\docs\hf-download-stats.csv'
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'

if (-not (Test-Path $csv)) {
  'timestamp,repo,downloads,downloadsAllTime,likes' | Set-Content $csv
}

$rows = foreach ($repo in $repos) {
  $info = Invoke-RestMethod -Uri "https://huggingface.co/api/models/$repo" -TimeoutSec 30
  "$stamp,$repo,$($info.downloads),$($info.downloadsAllTime),$($info.likes)" | Add-Content $csv
  [PSCustomObject]@{
    repo      = $repo
    downloads = $info.downloads
    allTime   = $info.downloadsAllTime
    likes     = $info.likes
  }
}

$rows | Format-Table -AutoSize
Write-Host "appended to $csv"
