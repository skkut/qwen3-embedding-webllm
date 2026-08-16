#!/usr/bin/env python3
"""Dump body 877's bytes around the frame pc (body+0x1dd8) of the trace's
func[1299] caller frame, and scan that body window for call/call_indirect."""
import os

data = open(os.environ["TEMP"] + r"\qwen-pre-dumpmsg.wasm", "rb").read()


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

b = bodies[877]
s, sz = b
print(f"body 877: file 0x{s:x} size 0x{sz:x}")

# frame pc -> body-rel 0x1dd8; scan -0x60..+0x30
pc_delta = 0x1DD8
lo = max(0, pc_delta - 0x60)
hi = min(sz, pc_delta + 0x30)
w = data[s + lo : s + hi]
print(f"\nbytes {lo:#x}..{hi:#x} (pc at {pc_delta:#x}, file 0x{s + pc_delta:x}):")
for off in range(0, len(w), 0x10):
    print(f"  +{lo + off:04x}: {w[off : off + 0x10].hex(' ')}")

# scan for call (10 xx) / call_indirect (11 xx xx) with uleb decoding
print("\ncall sites in window:")
i = 0
while i < len(w):
    if w[i] in (0x10, 0x11, 0xFC):
        # decode immediate
        v, n = uleb(w, i + 1)
        if w[i] == 0x10:
            print(f"  +{lo + i:04x}: call {v}")
        elif w[i] == 0x11:
            print(f"  +{lo + i:04x}: call_indirect type={v} tbl={w[i + 1 + n] if i + 1 + n < len(w) else '?'}")
    i += 1
