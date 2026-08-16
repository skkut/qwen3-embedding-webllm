#!/usr/bin/env python3
"""Dump func[1320] (body 1309) of the CURRENT module in detail: full body,
check-pattern search (ge_s vs const, any register), and the throw tail."""
import os
import sys

path = sys.argv[1] if len(sys.argv) > 1 else os.environ["TEMP"] + r"\qwen-pre-dumpmsg.wasm"
data = open(path, "rb").read()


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


pos = 8
ic = 0
co = None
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
            k = data[p]
            p += 1
            if k == 0:
                ic += 1
                _, p = uleb(data, p)
            elif k == 1:
                p += 1
                f = data[p]
                p += 1
                p += 8 if f & 8 else 4
            elif k == 2:
                f = data[p]
                p += 1
                p += 8 if f & 8 else 4
            elif k == 3:
                p += 2
    elif sid == 10:
        co = pos
        break
    pos += size

cnt, p = uleb(data, co)
bodies = []
for _ in range(cnt):
    bs, p = uleb(data, p)
    bodies.append((p, bs))
    p += bs

b0 = 1320 - ic
s, sz = bodies[b0]
b = data[s : s + sz]
print(f"func[1320] = body {b0}: file 0x{s:x} size 0x{sz:x}\n")

# full-body pattern search: any ge_s(0x4e)/ge_u(0x4f) with const64 encodings
for pat, name in [
    (bytes.fromhex("41C0004E"), "const64(2B)+ge_s"),
    (bytes.fromhex("41404E"), "const64(1B)+ge_s"),
    (bytes.fromhex("41C0004F"), "const64(2B)+ge_u"),
    (bytes.fromhex("101700"), "call 23 + unreachable"),
    (bytes.fromhex("1017000B0B"), "call23+unr+end+end"),
]:
    i = b.find(pat)
    print(f"  {name}: {'body+0x%x' % i if i >= 0 else 'NOT found'}")

# hex dump in 0x20 rows
for off in range(0, len(b), 0x20):
    print(f"  +{off:04x}: {b[off : off + 0x20].hex(' ')}")
