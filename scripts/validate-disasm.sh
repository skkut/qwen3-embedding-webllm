#!/bin/bash
W=/home/user/wabt-bin/bin
echo "=== validate patched ==="
$W/wasm-validate /home/user/qwen-regidx.wasm && echo VALID
echo "=== validate baseline ==="
$W/wasm-validate /home/user/base-orig.wasm && echo VALID
echo "=== disassemble ==="
$W/wasm2wat /home/user/qwen-regidx.wasm -o /home/user/regidx.wat --enable-all
ls -la /home/user/regidx.wat
echo -n "call \$322 sites: "; grep -c "call \$322" /home/user/regidx.wat
echo -n "func count: "; grep -c "^(func" /home/user/regidx.wat
