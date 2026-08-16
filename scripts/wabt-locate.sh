#!/bin/bash
V=/home/ksara/mlc-venv/bin
$V/pip show wabt 2>/dev/null | head -8
echo "--- files ---"
ls $V | grep -i -E "wasm|wabt"
echo "--- site-packages ---"
find /home/ksara/mlc-venv/lib -maxdepth 4 -iname "*wabt*" 2>/dev/null | head
