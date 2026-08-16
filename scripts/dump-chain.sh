#!/bin/bash
# Dump headers of the smoke-failure chain functions (V8 indices minus 11 imports).
WAT="/home/ksara/r2b.wat"
for IDX in 14 874 877 882 884; do
  bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/dump-func-head.sh "$WAT" "$IDX" 16
  echo
done
