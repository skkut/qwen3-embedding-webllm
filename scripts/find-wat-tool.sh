#!/bin/bash
# Locate wasm2wat and identify which existing .wat corresponds to the binary.
find / -name "wasm2wat*" -type f 2>/dev/null | head -5
/home/ksara/mlc-venv/bin/pip list 2>/dev/null | grep -i wabt
for f in base-orig baseline new ours r2c; do
  echo "=== $f.wat ==="
  grep -c "call \$322" /home/ksara/$f.wat 2>/dev/null
  grep -m1 "i32.const 246777" /home/ksara/$f.wat >/dev/null && echo "  has pool 246777"
  grep -m1 "i32.const 247276" /home/ksara/$f.wat >/dev/null && echo "  has pool 247276"
done
