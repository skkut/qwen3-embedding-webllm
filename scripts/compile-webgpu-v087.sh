#!/bin/bash
# Compile a Qwen3-Embedding build to a webgpu wasm model lib for web-llm 0.2.89
# (the v0_2_87 compiler generation). Runs INSIDE WSL2 Ubuntu after the source
# toolchain described in docs/WEBLLM-0.2.89-REBUILD.md has been built.
#
# Usage:
#   SIZE=4b bash scripts/compile-webgpu-v087.sh      # 0.6b | 4b | 8b
#   V87_ROOT=~/v87 EMSDK=~/emsdk SIZE=8b bash scripts/compile-webgpu-v087.sh
#
# The config comes from dist/hf-upload/<repo>/mlc-chat-config.json when present,
# otherwise it is fetched from the public HuggingFace repo (CONFIG=... overrides).
# Output: $V87_ROOT/out/qwen3-embedding-<size>-q4f16_1-ctx2048_batch2-webgpu-v0_2_87.wasm
set -e
SIZE="${SIZE:-4b}"
ROOT="${V87_ROOT:-$HOME/v87}"
EMSDK="${EMSDK:-$HOME/emsdk}"
REPO_ROOT="${REPO_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)}"
source "$ROOT/venv/bin/activate"
mkdir -p "$ROOT/pyshim" "$ROOT/configs" "$ROOT/out" "$ROOT/logs"
if [ ! -f "$ROOT/pyshim/sitecustomize.py" ]; then
cat > "$ROOT/pyshim/sitecustomize.py" <<'EOF'
try:
    import tvm_ffi.registry as _registry
    _registry._SKIP_UNKNOWN_OBJECTS = True
except Exception:
    pass
EOF
fi
case "$SIZE" in
  4b)  REPO="qwen3-embedding-4b-q4f16_1-MLC-b2" ;;
  8b)  REPO="qwen3-embedding-8b-q4f16_1-MLC" ;;
  0.6b|0.6B) REPO="qwen3-embedding-0.6b-q4f16_1-MLC" ; SIZE="0.6b" ;;
  *) echo "unknown SIZE=$SIZE"; exit 2 ;;
esac
if [ -n "${CONFIG:-}" ]; then
  CFG="$CONFIG"
else
  CFG="$ROOT/configs/$SIZE-config.json"
  LOCAL_CFG="$REPO_ROOT/dist/hf-upload/$REPO/mlc-chat-config.json"
  if [ -f "$LOCAL_CFG" ]; then
    cp "$LOCAL_CFG" "$CFG"
  else
    curl -fsSL "https://huggingface.co/skkut/$REPO/resolve/main/mlc-chat-config.json" -o "$CFG"
  fi
fi
OUT="$ROOT/out/qwen3-embedding-$SIZE-q4f16_1-ctx2048_batch2-webgpu-v0_2_87.wasm"
LOG="$ROOT/logs/compile-$SIZE.log"
source "$EMSDK/emsdk_env.sh" >/dev/null 2>&1
export TVM_HOME="$ROOT/tvm-src"
export TVM_SOURCE_DIR="$ROOT/tvm-src"
export MLC_LLM_SOURCE_DIR="$ROOT/mlc-llm-src"
export PYTHONPATH="$ROOT/pyshim:$ROOT/mlc-llm-src/python:$ROOT/tvm-src/3rdparty/tvm-tirx/python:$ROOT/tvm-src/python"
export TVM_LIBRARY_PATH="$ROOT/tvm-src/build/lib"
export TVM_TIRX_LIBRARY_PATH="$ROOT/tvm-src/build/lib"
export SKIP_LOADING_MLCLLM_SO=1
export LD_LIBRARY_PATH="$ROOT/sysroot/usr/lib/llvm-17/lib:$LD_LIBRARY_PATH"
export TVM_NUM_THREADS=4
export BINARYEN_CORES=4
export PYTHONNOUSERSITE=1
cd "$ROOT"
echo "start $SIZE $(date) config=$CFG out=$OUT"
python -m mlc_llm compile "$CFG" \
  --model-type qwen3-embedding --quantization q4f16_1 --device webgpu \
  -o "$OUT" > "$LOG" 2>&1
RC=$?
echo "EXIT=$RC end $SIZE $(date)"
tail -5 "$LOG"
ls -la "$OUT" 2>/dev/null
exit $RC
