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
# Derived layout (all overridable):
#   MLC_HOME     scratch root for models and builds (default: $HOME)
#   HF_DIR       $MLC_HOME/hf-model/<size>/
#   CONFIG_DIR   $MLC_HOME/dist/qwen3-embedding-<size>-<quant>-MLC/
#   LIB_OUT      $MLC_HOME/dist/libs/qwen3-embedding-<size>-<quant>-ctx<ctx>_batch<batch>-webgpu.wasm
#   LOG_DIR      build logs (default: $MLC_HOME)
#   MLC_VENV     Python venv with the mlc-llm / mlc-ai nightly wheels (default: $MLC_HOME/mlc-venv)
#   MLC_LLM_SRC  mlc-llm source checkout (default: $MLC_HOME/mlc-llm-src)
#   EMSDK        emsdk 3.1.56 checkout (default: $MLC_HOME/emsdk)
#   WIN          this repository's root as a WSL path (derived from this file)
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

MLC_HOME="${MLC_HOME:-$HOME}"
MODEL_ID="qwen3-embedding-${MODEL_SIZE}"
HF_DIR="${HF_DIR:-$MLC_HOME/hf-model/${MODEL_SIZE}}"
CONFIG_DIR="${CONFIG_DIR:-$MLC_HOME/dist/${MODEL_ID}-${QUANT}-MLC}"
LIB_OUT="${LIB_OUT:-$MLC_HOME/dist/libs/${MODEL_ID}-${QUANT}-ctx${CTX_WINDOW}_batch${MAX_BATCH}-webgpu.wasm}"
LOG_DIR="${LOG_DIR:-$MLC_HOME}"
MLC_VENV="${MLC_VENV:-$MLC_HOME/mlc-venv}"
MLC_LLM_SRC="${MLC_LLM_SRC:-$MLC_HOME/mlc-llm-src}"
EMSDK="${EMSDK:-$MLC_HOME/emsdk}"
WIN="${WIN:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)}"

echo "[common-env] ${MODEL_ID} ${QUANT} ctx=${CTX_WINDOW} batch=${MAX_BATCH} <- ${HF_REPO}"
