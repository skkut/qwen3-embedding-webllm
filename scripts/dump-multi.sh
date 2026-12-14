#!/bin/bash
# Dump several functions from a .wat dump: dump-multi.sh <wat> <fid> [<fid>...]
WAT="$1"; shift
for f in "$@"; do
  python3 /path/to/qwen3-embedding-webllm/scripts/dump-func.py "$WAT" "$f" 45
  echo
done
