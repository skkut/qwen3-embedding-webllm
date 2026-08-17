#!/bin/bash
# Shared environment for the Qwen3-Embedding -> MLC -> web-llm build scripts.
# Source this from download-hf.sh / convert-weight.sh / gen-config.sh /
# compile-webgpu.sh. Runs INSIDE WSL2 Ubuntu.
#
# Every setting can be overridden from the command line, e.g.
#
#   MODEL_SIZE=8b QUANT=q4f16_1 bash scripts/convert-weight.sh
#
# Variables:
#   MODEL_SIZE   model size family: 0.6b | 4b | 8b   (default: 4b)
#   QUANT        mlc quantization name (default: q4f16_1). Full list:
#                mlc_llm convert_weight --help. NOTE: 8-bit (fp8) quants cannot
#                compile to WebGPU (codegen only emits f16/f32) — see
#                docs/MANUAL_STEPS.md §3.
#   CTX_WINDOW   context window == prefill chunk (web-llm EmbeddingPipeline
#                contract; default 2048)
#   MAX_BATCH    max_batch_size baked into the wasm _metadata (default 2)
#   HF_REPO      HuggingFace source repo (default Qwen/Qwen3-Embedding-$MODEL_SIZE)
#
# Derived layout (WSL side):
#   HF_DIR      /home/ksara/hf-model/<size>/
#   CONFIG_DIR  /home/ksara/dist/qwen3-embedding-<size>-<quant>-MLC/
#   LIB_OUT     /home/ksara/dist/libs/qwen3-embedding-<size>-<quant>-ctx<ctx>_batch<batch>-webgpu.wasm
#   WIN         /mnt/c/Projects/Qwen3-Embedding-WebLLM  (Windows repo root)
#
# Dispatch-limit warning (the 4B b2 story, docs/STATUS-2026-08-16.md):
# at ctx 2048, max_batch_size is capped by the 1 GiB tvmjs maxStorageBuffer
# limit — the f32 attention buffer is b*num_heads*2048^2*4 bytes. With
# num_heads=32 (4B and 8B) that is exactly 1 GiB at b=2; batch 3+ dies.
# Keep MAX_BATCH=2 for the 32-head models; smaller models (0.6B, fewer
# heads) can go higher.

set -euo pipefail

MODEL_SIZE="${MODEL_SIZE:-4b}"
QUANT="${QUANT:-q4f16_1}"
CTX_WINDOW="${CTX_WINDOW:-2048}"
MAX_BATCH="${MAX_BATCH:-2}"
HF_REPO="${HF_REPO:-Qwen/Qwen3-Embedding-${MODEL_SIZE}}"

MODEL_ID="qwen3-embedding-${MODEL_SIZE}"
HF_DIR="/home/ksara/hf-model/${MODEL_SIZE}"
CONFIG_DIR="/home/ksara/dist/${MODEL_ID}-${QUANT}-MLC"
LIB_OUT="/home/ksara/dist/libs/${MODEL_ID}-${QUANT}-ctx${CTX_WINDOW}_batch${MAX_BATCH}-webgpu.wasm"
WIN="/mnt/c/Projects/Qwen3-Embedding-WebLLM"

echo "[common-env] ${MODEL_ID} ${QUANT} ctx=${CTX_WINDOW} batch=${MAX_BATCH} <- ${HF_REPO}"
