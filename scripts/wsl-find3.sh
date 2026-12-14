#!/bin/bash
echo "=== tvm's 3rdparty ==="
ls /home/user/mlc-llm-src/3rdparty/tvm/3rdparty/ 2>/dev/null
echo ""
echo "=== tvm-ffi commit in tvm tree ==="
cd /home/user/mlc-llm-src/3rdparty/tvm 2>/dev/null && git ls-tree HEAD 3rdparty/tvm-ffi
echo ""
echo "=== tvm-ffi worktree in tvm ==="
ls -d /home/user/mlc-llm-src/3rdparty/tvm/3rdparty/tvm-ffi/.git 2>/dev/null && cat /home/user/mlc-llm-src/3rdparty/tvm/3rdparty/tvm-ffi/.git 2>/dev/null
cd /home/user/mlc-llm-src/3rdparty/tvm/3rdparty/tvm-ffi 2>/dev/null && git log --oneline -1 2>/dev/null
echo ""
echo "=== compile-webgpu.log (first 40 lines) ==="
head -40 /home/user/compile-webgpu.log 2>/dev/null
