#!/bin/bash
# Download a Qwen3-Embedding HF model into the WSL cache.
# Runs INSIDE WSL2 Ubuntu. Sizes: 0.6B ~2.5 GB, 4B ~8.4 GB, 8B ~16.5 GB.
#
# Usage:
#   bash scripts/download-hf.sh            # 4B (defaults)
#   MODEL_SIZE=8b bash scripts/download-hf.sh
#
# Output lands in /home/ksara/hf-model/<size>/ — the per-model folder every
# other build script reads (scripts/common-env.sh).

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common-env.sh
source "$SCRIPT_DIR/common-env.sh"

VENV=/home/ksara/mlc-venv
mkdir -p "$HF_DIR"

# huggingface_hub 1.x renamed the CLI to `hf` (huggingface-cli removed).
"$VENV/bin/hf" download "$HF_REPO" \
  --local-dir "$HF_DIR" 2>&1 | tee "/home/ksara/download-${MODEL_ID}.log"

echo "DOWNLOAD_EXIT=${PIPESTATUS[0]}"
