#!/bin/bash
echo "=== 3rdparty contents ==="
ls -la /home/user/mlc-llm-src/3rdparty/
echo ""
echo "=== all .sh in mlc-llm-src/web and home (deeper) ==="
find /home/user -maxdepth 3 -name "*.sh" -not -path "*/emsdk/*" -not -path "*/mlc-llm-src/3rdparty/*" 2>/dev/null | head -20
echo ""
echo "=== build scripts anywhere (compile-webgpu / gen-config / convert) ==="
find /home/user -maxdepth 4 \( -name "*compile*" -o -name "*gen-config*" -o -name "*convert*" \) -not -path "*/emsdk/*" -not -path "*/mlc-llm-src/3rdparty/*" 2>/dev/null | head -20
echo ""
echo "=== tvm-ffi sources present anywhere? ==="
find /home/user -maxdepth 3 -type d -name "tvm-ffi*" 2>/dev/null
echo ""
echo "=== what did prep_emcc_deps.sh reference ==="
grep -n "tvm-ffi\|TVMFFI" /home/user/mlc-llm-src/web/prep_emcc_deps.sh 2>/dev/null | head -10
