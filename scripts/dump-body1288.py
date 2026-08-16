#!/usr/bin/env python3
"""Dump body 1288 (module func 1299 — the REAL thrower per the trace) in
full, decode the call sites, and resolve i32.const string offsets against
the data-section string table. Body 1288 @ file 0x211f52, size 0x207."""
import sys
import os

path = sys.argv[1] if len(sys.argv) > 1 else os.environ["TEMP"] + r"\qwen-pre-dumpmsg.wasm"
data = open(path, "rb").read()
assert data[:4] == b"\x00asm"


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


# --- sections: imports, code ---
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
                p += 4
                if f & 1:
                    p += 4
            elif k == 2:
                f = data[p]
                p += 1
                p += 4
                if f & 1:
                    p += 4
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

BI = int(sys.argv[2]) if len(sys.argv) > 2 else 1288
s, sz = bodies[BI]
b = data[s : s + sz]
print(f"body {BI} = module func {BI + ic}: file 0x{s:x} size 0x{sz:x}\n")
for off in range(0, len(b), 0x20):
    print(f"  +{off:04x}: {b[off : off + 0x20].hex(' ')}")

# --- call sites + i32.const strings ---
print("\ncalls and consts:")
i = 0
while i < len(b):
    op = b[i]
    if op == 0x10:  # call
        v, n = uleb(b, i + 1)
        print(f"  +{i:04x}: call {v}")
        i += 1 + n
    elif op == 0x11:  # call_indirect
        v, n = uleb(b, i + 1)
        tbl = b[i + 1 + n] if i + 1 + n < len(b) else -1
        print(f"  +{i:04x}: call_indirect type={v} tbl={tbl}")
        i += 2 + n
    elif op == 0x41:  # i32.const
        v, n = uleb(b, i + 1)
        print(f"  +{i:04x}: i32.const {v} (0x{v:x})")
        i += 1 + n
    else:
        i += 1

# --- data section: string table base ---
pos = 8
data_sec = None
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, pos = uleb(data, pos)
    if sid == 11:
        data_sec = pos
        break
    pos += size
cnt, p = uleb(data, data_sec)
flags, p = uleb(data, p)
off, p = uleb(data, p)
ln, p = uleb(data, p)
base = p - off  # memory offset X -> file base + X
print(f"\nstring table: seg0 mem-offset {off}, base file 0x{base:x}")


def sread(memoff, n=60):
    f = base + memoff
    run = b""
    while len(run) < n and data[f + len(run)] != 0:
        run += bytes([data[f + len(run)]])
    return run.decode("utf-8", "replace")


# consts from the error path region (they are string offsets)
for c in (16237, 22287, 219, 77457, 35290, 178290, 183605, 182562, 182414, 179565, 12314):
    if 0 <= c < 3031582:
        try:
            print(f"  off {c}: {sread(c)!r}")
        except Exception:
            pass
