#!/usr/bin/env python3
"""Map a wasm binary's code-section byte offset to its function index.

V8 stack traces report wasm-function[N]:0xOFFSET where OFFSET is the byte
offset within the code section (relative to its payload start). This script
walks section headers (exact, no payload parsing), then parses the code
section's function bodies, and reports which function contains each offset.

Usage: wasm-offset-map.py <in.wasm> <hex-offset> [more hex-offsets...]
"""
import sys


def uleb(data, p):
    v = 0
    shift = 0
    n = 0
    while True:
        b = data[p + n]
        n += 1
        v |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            return v, n


data = open(sys.argv[1], "rb").read()
targets = [int(x, 16) for x in sys.argv[2:]]
assert data[:4] == b"\x00asm"

pos = 8
code_payload_start = None
import_count = 0

while pos < len(data):
    sid = data[pos]
    pos += 1
    size, n = uleb(data, pos)
    pos += n
    if sid == 2:  # import section: count + entries (only function-kind matters)
        cnt, cn = uleb(data, pos)
        p = pos + cn
        for _ in range(cnt):
            # module name
            _, ln = uleb(data, p)
            p += ln
            _, ln = uleb(data, p)
            p += ln
            kind = data[p]
            p += 1
            if kind == 0:
                import_count += 1
            p += 1  # type index (function/table) or valtype (global) — skip
    elif sid == 10:
        code_payload_start = pos
        cnt, cn = uleb(data, pos)
        p = pos + cn
        offsets = []
        for _ in range(cnt):
            body_size, bn = uleb(data, p)
            body_start = p + bn
            offsets.append((body_start, body_start + body_size))
            p = body_start + body_size
        print(f"code section payload at file offset {code_payload_start}, {cnt} bodies, {import_count} imported funcs")
        for t in targets:
            t_abs = code_payload_start + t
            found = None
            for idx, (s, e) in enumerate(offsets):
                if s <= t_abs < e:
                    found = idx
                    break
            if found is None:
                print(f"  0x{t:x}: NOT in any body")
            else:
                print(f"  0x{t:x} -> body {found} -> wasm-function[{import_count + found}] (delta 0x{t_abs - offsets[found][0]:x})")
        sys.exit(0)
    pos += size

print("no code section found")
