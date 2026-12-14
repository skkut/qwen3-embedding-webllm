#!/bin/bash
# Disassemble the patched qwen wasm to wat with wabt.
V=/home/user/mlc-venv/bin
export PATH=$V:$PATH
wasm2wat /home/user/qwen-regidx.wasm -o /home/user/regidx.wat --enable-all 2>&1 | tail -3
ls -la /home/user/regidx.wat
echo "--- fingerprint ---"
grep -c "call \$322" /home/user/regidx.wat
grep -c "call \$311" /home/user/regidx.wat
