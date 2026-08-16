#!/bin/bash
# Report the WSL build environment state.
echo "=== mlc-llm source ==="
ls -d /home/ksara/mlc-llm-src 2>/dev/null && cd /home/ksara/mlc-llm-src && git log --oneline -1
echo ""
echo "=== tvm-ffi submodule ==="
ls -d /home/ksara/mlc-llm-src/3rdparty/tvm-ffi/.git 2>/dev/null
cd /home/ksara/mlc-llm-src/3rdparty/tvm-ffi 2>/dev/null && git log --oneline -1 2>/dev/null
echo "tree clean?"; git status --short 2>/dev/null | head -3
echo ""
echo "=== build scripts in home ==="
ls -la /home/ksara/*.sh 2>/dev/null
echo ""
echo "=== prep_emcc_deps ==="
ls -la /home/ksara/mlc-llm-src/web/prep_emcc_deps.sh 2>/dev/null
echo ""
echo "=== venv ==="
ls -d /home/ksara/mlc-venv 2>/dev/null && /home/ksara/mlc-venv/bin/python --version 2>/dev/null
echo ""
echo "=== emsdk ==="
ls /home/ksara/emsdk/emsdk_env.sh 2>/dev/null && grep -m1 EMSCRIPTEN_VERSION /home/ksara/emsdk/.emscripten 2>/dev/null
echo ""
echo "=== previous outputs ==="
ls -la /home/ksara/dist 2>/dev/null | head -5
ls -la /home/ksara/wasm_runtime.bc /home/ksara/mlc-llm-src/web/dist/wasm/wasm_runtime.bc 2>/dev/null
