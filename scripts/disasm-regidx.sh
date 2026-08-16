#!/bin/bash
# Disassemble the patched qwen wasm to wat with wabt.
V=/home/ksara/mlc-venv/bin
export PATH=$V:$PATH
wasm2wat /home/ksara/qwen-regidx.wasm -o /home/ksara/regidx.wat --enable-all 2>&1 | tail -3
ls -la /home/ksara/regidx.wat
echo "--- fingerprint ---"
grep -c "call \$322" /home/ksara/regidx.wat
grep -c "call \$311" /home/ksara/regidx.wat
