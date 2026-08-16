#!/usr/bin/env python3
"""Convert qwen-regidx.wasm to wat using the wabt wrapper (downloads binaries)."""
import sys

from wabt.wabt import Wabt

w = Wabt(skip_update=False)
print("bin dir:", w.bin_dir)
with open("/home/ksara/qwen-regidx.wasm", "rb") as f:
    data = f.read()
print("wasm bytes:", len(data))
wat = w.wasm_to_wat(data)
print("wat chars:", len(wat))
open("/home/ksara/regidx.wat", "w", encoding="utf-8").write(wat)
print("wrote /home/ksara/regidx.wat")
