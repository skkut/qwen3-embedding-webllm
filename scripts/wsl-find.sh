#!/bin/bash
echo "=== compile scripts anywhere in home (excluding emsdk/src trees) ==="
find /home/ksara -maxdepth 2 -name "*.sh" -not -path "*/emsdk/*" -not -path "*/mlc-llm-src/*" 2>/dev/null
echo ""
echo "=== tvm-ffi submodule contents ==="
ls -la /home/ksara/mlc-llm-src/3rdparty/tvm-ffi/ | head -12
echo ""
echo "=== submodule gitdir ==="
cat /home/ksara/mlc-llm-src/3rdparty/tvm-ffi/.git 2>/dev/null
echo ""
echo "=== gitlink recorded in superproject ==="
cd /home/ksara/mlc-llm-src && git ls-tree HEAD 3rdparty/tvm-ffi
echo ""
echo "=== fresh upstream clone ==="
ls /home/ksara/tvm-ffi-upstream 2>/dev/null | head -3
cd /home/ksara/tvm-ffi-upstream 2>/dev/null && git log --oneline -3 2>/dev/null
echo ""
echo "=== wasm_runtime.bc locations ==="
find /home/ksara -maxdepth 4 -name "wasm_runtime.bc" 2>/dev/null
