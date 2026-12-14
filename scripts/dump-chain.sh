#!/bin/bash
# Dump headers of the smoke-failure chain functions (V8 indices minus 11 imports).
WAT="/home/user/r2b.wat"
for IDX in 14 874 877 882 884; do
  bash /path/to/qwen3-embedding-webllm/scripts/dump-func-head.sh "$WAT" "$IDX" 16
  echo
done
