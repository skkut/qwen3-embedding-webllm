#!/bin/bash
# One-time wasm runtime preparation: build mlc_wasm_runtime.wasm (STANDALONE)
# from the mlc-llm source tree with emsdk 3.1.56 active.
# Runs INSIDE WSL2 Ubuntu after mlc-llm-src is cloned at the wheel pin.
#
# What it does (mlc-llm/web/prep_emcc_deps.sh):
#   1. git submodule update --init --recursive  (already done by clone script)
#   2. cd web && make  -> dist/wasm/mlc_wasm_runtime.wasm
#      (emcc/mlc_wasm_runtime.cc, -s STANDALONE_WASM=1 --no-entry -s WASM_BIGINT=1
#       -s ALLOW_MEMORY_GROWTH=1)
#   3. ${TVM_SOURCE_DIR}/web && make  -> tvm's wasm runtime

set -euo pipefail
MLC_LLM_SRC=/home/ksara/mlc-llm-src
EMSDK=/home/ksara/emsdk

source "$EMSDK/emsdk_env.sh" >/dev/null
export MLC_LLM_SOURCE_DIR="$MLC_LLM_SRC"
export TVM_SOURCE_DIR="$MLC_LLM_SRC/3rdparty/tvm"

cd "$MLC_LLM_SRC"
bash web/prep_emcc_deps.sh 2>&1 | tee /home/ksara/prep-emcc.log

echo "--- verify ---"
ls -la "$MLC_LLM_SRC/dist/wasm/" 2>/dev/null || echo "MISSING dist/wasm"
echo "PREP_EXIT=${PIPESTATUS[0]}"
