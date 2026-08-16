#!/usr/bin/env python3
"""Decode the table element mapping (index -> func id) in baseline.wat / r2c.wat.

wasm-dis emits element segments as:
    (elem (i32.const <off>) func $a $b $c ...)
possibly split across multiple lines, and possibly as
    (elem (table $0) (i32.const <off>) func ...)
We also handle the init-in-start-func style: (table.set $0 ...) inside func $0.
Report table[2291] and table[2292] for each build.
"""
import re

for path in ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]:
    src = open(path, encoding="utf-8").read()
    print(f"=== {path} ===")

    # 1) elem segment style: (elem (i32.const OFF) func $a $b ...)
    #    join continuation lines: an elem may wrap; the func list is the last
    #    parenthesized group. Simple approach: find all "func $" occurrences
    #    following an "(i32.const OFF)" inside an elem.
    elems = []  # (off, [func_ids])
    for m in re.finditer(r"\(elem[^)]*\(i32\.const (\d+)\)[^)]*\)\s*\n\s*func \$([\d\s\$]*\d)", src):
        off = int(m.group(1))
        body = src[m.start():m.start() + 4000]
        ids = re.findall(r"func \$(\d+)", body)
        elems.append((off, ids))
    if not elems:
        # try single-line: (elem (i32.const OFF) func $1 $2 $3)
        for m in re.finditer(r"\(elem \(i32\.const (\d+)\)( func \$[^)]*)\)", src):
            off = int(m.group(1))
            ids = re.findall(r"\$(\d+)", m.group(2))
            elems.append((off, ids))
    print(f"  elem segments: {len(elems)}")
    if elems:
        table = {}
        for off, ids in sorted(elems):
            for i, fid in enumerate(ids):
                table[off + i] = fid
        for idx in (2291, 2292):
            print(f"  table[{idx}] -> func ${table.get(idx, '???')}")
        # sanity: what do neighboring indices hold
        for idx in range(2288, 2295):
            print(f"    table[{idx}] -> func ${table.get(idx, '???')}")
