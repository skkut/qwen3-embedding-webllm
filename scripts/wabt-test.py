#!/usr/bin/env python3
"""Test the wabt python wrapper: convert qwen-regidx.wasm to wat."""
import sys

try:
    from wabt import wasm2wat
except ImportError as e:
    print("import failed:", e)
    sys.exit(1)

print("module loaded, wasm2wat:", wasm2wat)
with open("/home/ksara/qwen-regidx.wasm", "rb") as f:
    data = f.read()
print("wasm bytes:", len(data))
wat = wasm2wat(data)
print("wat chars:", len(wat))
open("/home/ksara/regidx.wat", "w", encoding="utf-8").write(wat)
print("wrote /home/ksara/regidx.wat")
