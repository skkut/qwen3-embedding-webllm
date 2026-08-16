#!/usr/bin/env python3
"""Decode registry names for func indices 2285..2305 in baseline.wat / r2c.wat.
The registration section is: (call $311 (i32.const <pool_off>) (i32.const <idx>))
The pool strings live in the (data ...) section(s); offsets are absolute into
the concatenated data payload (data starts at 1024).
"""
import re
import sys

for path in ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]:
    src = open(path, encoding="utf-8").read()
    print(f"=== {path} ===")

    # collect data segments: (data $N (i32.const OFFSET) "payload")
    blob_off = []
    for m in re.finditer(r'\(data \$\d+ \(i32\.const (\d+)\) "((?:[^"\\]|\\.)*)"\)', src):
        off = int(m.group(1))
        payload = m.group(2).encode("latin1", "backslashreplace").decode("unicode_escape").encode("latin1")
        blob_off.append((off, payload))
    blob_off.sort()
    print(f"  data segments: {len(blob_off)}, first offsets: {[b[0] for b in blob_off[:5]]}")

    def blob_at(off):
        for seg_off, seg in blob_off:
            if seg_off <= off < seg_off + len(seg):
                i = off - seg_off
                end = seg.find(b"\0", i)
                if end == -1:
                    end = len(seg)
                return seg[i:end]
        return None

    # registration pairs: (call $311 (i32.const POOL) (i32.const IDX))
    regs = {}
    for m in re.finditer(r"call \$311\s*\(i32\.const (\d+)\)\s*\(i32\.const (\d+)\)\s*\)", src):
        regs[int(m.group(2))] = int(m.group(1))
    print(f"  registrations found: {len(regs)}")

    for idx in range(2285, 2306):
        if idx in regs:
            name = blob_at(regs[idx])
            print(f"  table[{idx}] -> name: {name!r}")
        else:
            print(f"  table[{idx}] -> (not registered)")
