#!/bin/bash
# Replicates mlc-llm/web/Makefile + 3rdparty/tvm/web/Makefile without GNU make
# (Git Bash on Windows doesn't ship make). Produces the .bc/.wasm deps that
# `mlc_llm compile --device webgpu` consumes via export_library.
#
# Usage (from the project root):
#   source emsdk/emsdk_env.sh          # puts emcc (3.1.56) on PATH
#   bash scripts/emcc-deps.sh
set -euo pipefail

MLC_LLM_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TVM_ROOT="${MLC_LLM_ROOT}/mlc-llm/3rdparty/tvm"

emcc --version | head -1

# ---------------- mlc-llm/web: mlc_wasm_runtime ----------------
MLC_WEB="${MLC_LLM_ROOT}/mlc-llm/web"
MLC_INCLUDE="-I${TVM_ROOT} -I${TVM_ROOT}/include -I${TVM_ROOT}/3rdparty/tvm-ffi/3rdparty/dlpack/include -I${TVM_ROOT}/3rdparty/compiler-rt -I${MLC_LLM_ROOT}/mlc-llm/3rdparty/tokenizers-cpp -I${MLC_LLM_ROOT}/mlc-llm/3rdparty/tokenizers-cpp/include -I${MLC_LLM_ROOT}/mlc-llm/cpp"
MLC_CFLAGS="${MLC_INCLUDE} -O3 -std=c++17 -Wno-ignored-attributes"
MLC_LDFLAGS="--no-entry -s WASM_BIGINT=1 -s ALLOW_MEMORY_GROWTH=1 -s STANDALONE_WASM=1 -s ERROR_ON_UNDEFINED_SYMBOLS=0"

mkdir -p "${MLC_WEB}/dist/wasm"
cd "${MLC_WEB}"
emcc ${MLC_CFLAGS} -emit-llvm -c -o dist/wasm/mlc_wasm_runtime.bc emcc/mlc_wasm_runtime.cc
emcc ${MLC_CFLAGS} -o dist/wasm/mlc_wasm_runtime.wasm dist/wasm/mlc_wasm_runtime.bc ${MLC_LDFLAGS}
echo "OK: mlc_wasm_runtime.wasm"

# ---------------- 3rdparty/tvm/web: wasm_runtime.bc + tvmjs ----------------
TVM_WEB="${TVM_ROOT}/web"
TVM_INCLUDE="-I${TVM_ROOT} -I${TVM_ROOT}/include -I${TVM_ROOT}/3rdparty/tvm-ffi/include -I${TVM_ROOT}/3rdparty/tvm-ffi/3rdparty/dlpack/include -I${TVM_ROOT}/3rdparty/compiler-rt"
TVM_CFLAGS="${TVM_INCLUDE} -O3 -std=c++17 -Wno-ignored-attributes"
TVM_LDFLAGS="--no-entry -s WASM_BIGINT=1 -s ALLOW_MEMORY_GROWTH=1 -s STANDALONE_WASM=1 -s ERROR_ON_UNDEFINED_SYMBOLS=0 --pre-js emcc/preload.js -s ASYNCIFY=1"

mkdir -p "${TVM_WEB}/dist/wasm"
cd "${TVM_WEB}"
for src in wasm_runtime tvmjs_support webgpu_runtime; do
  emcc ${TVM_CFLAGS} -emit-llvm -c -o "dist/wasm/${src}.bc" "emcc/${src}.cc"
done
emcc ${TVM_CFLAGS} -o dist/wasm/tvmjs_runtime.js dist/wasm/wasm_runtime.bc dist/wasm/tvmjs_support.bc dist/wasm/webgpu_runtime.bc ${TVM_LDFLAGS}
"${MLC_LLM_ROOT}/.venv/Scripts/python.exe" emcc/decorate_as_wasi.py dist/wasm/tvmjs_runtime.js dist/wasm/tvmjs_runtime.wasi.js cjs
"${MLC_LLM_ROOT}/.venv/Scripts/python.exe" emcc/decorate_as_wasi.py dist/wasm/tvmjs_runtime.js src/tvmjs_runtime_wasi.js es
echo "OK: wasm_runtime.bc tvmjs_support.bc webgpu_runtime.bc + tvmjs_runtime"

ls -la "${TVM_WEB}/dist/wasm/"
