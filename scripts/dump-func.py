#!/usr/bin/env python3
"""Dump a binary function body (by func index incl. imports) + search for
the ret-slot check pattern. Usage: dump-func.py <wasm> <func-index> [delta]"""
import sys

wasm = sys.argv[1]
fidx = int(sys.argv[2])
want_delta = int(sys.argv[3], 16) if len(sys.argv) > 3 else None


def uleb(d, p):
    v = 0
    sh = 0
    while True:
        b = d[p]
        p += 1
        v |= (b & 0x7F) << sh
        sh += 7
        if not (b & 0x80):
            return v, p


data = open(wasm, "rb").read()
pos = 8
import_count = 0
code_off = None
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, pos = uleb(data, pos)
    if sid == 2:
        cnt, p = uleb(data, pos)
        for _ in range(cnt):
            ln, p = uleb(data, p)
            p += ln
            ln, p = uleb(data, p)
            p += ln
            kind = data[p]
            p += 1
            if kind == 0:
                import_count += 1
                _, p = uleb(data, p)
            elif kind == 1:
                p += 1
                flags = data[p]
                p += 1
                p += 8 if flags & 0x08 else 4
            elif kind == 2:
                flags = data[p]
                p += 1
                p += 8 if flags & 0x08 else 4
            elif kind == 3:
                p += 2
    elif sid == 10:
        code_off = pos
        break
    pos += size

cnt, p = uleb(data, code_off)
bodies = []
for _ in range(cnt):
    bs, p = uleb(data, p)
    bodies.append((p, bs))
    p += bs

bidx = fidx - import_count
s, sz = bodies[bidx]
b = data[s : s + sz]
print(f"func[{fidx}] = body {bidx}: file 0x{s:x} size 0x{sz:x}")
print(f"first 0x80: {b[:0x80].hex(' ')}")

pats = [
    ("220541C0004E", "tee5 + const64(2B) + ge_s"),
    ("20032802002205", "ld3/load/tee5 prefix"),
    ("2003280200220541404A", "ld3/load/tee5 + 64(1B) + ge_s"),
    ("2003280200220541C0004E", "ld3/load/tee5 + 64(2B) + ge_s"),
]
for hexp, name in pats:
    pat = bytes.fromhex(hexp)
    i = b.find(pat)
    print(f"  {name}: {'found at body+0x%x (file 0x%x)' % (i, s + i) if i >= 0 else 'NOT found'}")

if want_delta is not None:
    print(f"delta 0x{want_delta:x}: {b[want_delta : want_delta + 0x30].hex(' ')}")
