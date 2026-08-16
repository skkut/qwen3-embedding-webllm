#!/usr/bin/env python3
"""Find export entries for prefill/metadata in baseline.wat and r2c.wat."""
import re
import sys

for path in ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]:
    src = open(path, encoding="utf-8").read()
    print(f"=== {path} ===")
    # exports in binaryen format: (export "name" (func $id))
    for m in re.finditer(r'\(export "([^"]+)"\s*\(func \$(\d+)\)\)', src):
        name = m.group(1)
        if "prefill" in name or "metadata" in name or "embed" in name:
            print(f"  export \"{name}\" -> func ${m.group(2)} (line {src[:m.start()].count(chr(10))+1})")
