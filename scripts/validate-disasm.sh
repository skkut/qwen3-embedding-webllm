#!/bin/bash
W=/home/ksara/wabt-bin/bin
echo "=== validate patched ==="
$W/wasm-validate /home/ksara/qwen-regidx.wasm && echo VALID
echo "=== validate baseline ==="
$W/wasm-validate /home/ksara/base-orig.wasm && echo VALID
echo "=== disassemble ==="
$W/wasm2wat /home/ksara/qwen-regidx.wasm -o /home/ksara/regidx.wat --enable-all
ls -la /home/ksara/regidx.wat
echo -n "call \$322 sites: "; grep -c "call \$322" /home/ksara/regidx.wat
echo -n "func count: "; grep -c "^(func" /home/ksara/regidx.wat
