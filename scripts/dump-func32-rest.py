#!/usr/bin/env python3
"""Dump func[32]'s full body (esp. 0x80..0xfc) with call/call_indirect scan,
and resolve any call_indirect against the element section (table -> funcs)."""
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


# --- sections walk: table + elem + code ---
pos = 8
ic = 0
tables = []
elems = []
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
    elif sid == 4:
        cnt, p = uleb(data, pos)
        for _ in range(cnt):
            rt = data[p]
            p += 1
            f = data[p]
            p += 1
            lo, p = uleb(data, p)
            hi = lo
            if f & 1:
                hi, p = uleb(data, p)
            tables.append((rt, lo, hi))
    elif sid == 9:
        cnt, p = uleb(data, pos)
        for _ in range(cnt):
            flags, p = uleb(data, p)
            if flags == 0:
                off, p = uleb(data, p)
                n, p = uleb(data, p)
                idxs = []
                for _i in range(n):
                    fi, p = uleb(data, p)
                    idxs.append(fi)
                elems.append((off, idxs))
            elif flags == 1:
                n, p = uleb(data, p)
                idxs = []
                for _i in range(n):
                    fi, p = uleb(data, p)
                    idxs.append(fi)
                elems.append((None, idxs))
            elif flags == 2:
                off, p = uleb(data, p)
                n, p = uleb(data, p)
                idxs = []
                for _i in range(n):
                    fi, p = uleb(data, p)
                    idxs.append(fi)
                elems.append((off, idxs))
            else:
                print(f"  (elem flags {flags} unsupported)")
    elif sid == 10:
        co = pos
        break
    pos += size

print(f"tables: {tables}")
print(f"elem segments: {len(elems)}")
for off, idxs in elems:
    print(f"  offset {off}: {len(idxs)} funcs: {idxs[:12]}{'...' if len(idxs) > 12 else ''}")
    if 1320 in idxs:
        print(f"    >>> func[1320] IS in this segment at table slot {off + idxs.index(1320)}")

# --- func 32 body full ---
cnt, p = uleb(data, co)
bodies = []
for _ in range(cnt):
    bs, p = uleb(data, p)
    bodies.append((p, bs))
    p += bs
b0 = 32 - ic
s, sz = bodies[b0]
b = data[s : s + sz]
print(f"\nfunc[32] = body {b0}: file 0x{s:x} size 0x{sz:x}")
for off in range(0x70, len(b), 0x10):
    print(f"  +{off:04x}: {b[off : off + 0x10].hex(' ')}")
i = 0
while i < len(b):
    if b[i] in (0x10, 0x11):
        v, n = uleb(b, i + 1)
        if b[i] == 0x10:
            print(f"  +{i:04x}: call {v}")
        else:
            tblbyte = b[i + 1 + n]
            print(f"  +{i:04x}: call_indirect type={v} tbl={tblbyte}")
    i += 1
