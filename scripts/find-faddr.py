#!/usr/bin/env python3
"""Find occurrences of i32.const 2291 / 2292 (closure faddr construction) in
baseline.wat / r2c.wat, with enclosing func id and nearby context.

A closure construction looks like a call to a closure-creator with the faddr
constant, e.g.:
   (call $NNN
    (i32.const 2291) ...
"""
import re
import sys

for path in ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]:
    src = open(path, encoding="utf-8").read()
    print(f"=== {path} ===")
    func_offs = [(m.start(), m.group(1)) for m in re.finditer(r"\(func \$(\d+)", src)]
    for target in ["2291", "2292"]:
        hits = []
        for m in re.finditer(r"i32\.const " + target, src):
            off = m.start()
            # enclosing func
            i = 0
            while i < len(func_offs) - 1 and func_offs[i + 1][0] <= off:
                i += 1
            fid = func_offs[i][1]
            line = src[:off].count("\n") + 1
            hits.append((line, fid))
        print(f"  i32.const {target}: {len(hits)} hits")
        for line, fid in hits[:15]:
            print(f"    line {line} func ${fid}")
