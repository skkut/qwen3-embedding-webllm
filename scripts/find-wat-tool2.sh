#!/bin/bash
# Targeted search for wasm2wat + identify which .wat matches the binary.
for d in /home/ksara/emsdk /home/ksara/mlc-venv /usr/bin /usr/local/bin /opt; do
  find $d -maxdepth 6 -name "wasm2wat*" -type f 2>/dev/null
done
echo "--- pip wabt ---"
/home/ksara/mlc-venv/bin/pip list 2>/dev/null | grep -i wabt
echo "--- wat fingerprints ---"
for f in base-orig baseline new ours r2c arctic; do
  echo "=== $f.wat ==="
  echo -n "  call \$322: "; grep -c "call \$322" /home/ksara/$f.wat 2>/dev/null
  echo -n "  call \$311: "; grep -c "call \$311" /home/ksara/$f.wat 2>/dev/null
  echo -n "  pool 246777: "; grep -m1 "i32.const 246777" /home/ksara/$f.wat >/dev/null && echo yes || echo no
  echo -n "  pool 247276: "; grep -m1 "i32.const 247276" /home/ksara/$f.wat >/dev/null && echo yes || echo no
  echo -n "  size: "; ls -la /home/ksara/$f.wat | awk '{print $5}'
done
