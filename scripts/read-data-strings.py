#!/usr/bin/env python3
"""Read data-segment string literals at given offsets (func[1320]'s error
path consts: 16237 22287 219 77457 35290 178290 183605 182562 182414
179565 12314) and dump func[4022]'s body scan for call_indirect."""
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


# --- data section (sid 11) ---
pos = 8
data_sec = None
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, pos = uleb(data, pos)
    if sid == 11:
        data_sec = (pos, size)
        break
    pos += size
assert data_sec
payload, size = data_sec
print(f"data section payload @0x{payload:x} size 0x{size:x}")
cnt, p = uleb(data, payload)
print(f"data segments: {cnt}")
segs = []
for _ in range(cnt):
    flags, p = uleb(data, p)
    if flags == 0:  # active, mem 0
        off, p = uleb(data, p)
        ln, p = uleb(data, p)
        segs.append((off, p, ln))
        p += ln
    else:
        print(f"  (passive segment flags={flags})")
print("segments (off, file, len):")
for off, f, ln in segs:
    print(f"  {off:>8} 0x{off:x}  file 0x{f:x}  len {ln}")


def read_at(off, n=120):
    """data at memory offset: find segment containing it, translate."""
    for so, sf, sl in segs:
        if so <= off < so + sl:
            return data[sf + (off - so) : sf + (off - so) + n]
    return None


for off in [16237, 22287, 219, 77457, 35290, 178290, 183605, 182562, 182414, 179565, 12314]:
    blob = read_at(off)
    if blob is None:
        print(f"\noff {off} (0x{off:x}): NOT in any segment")
        continue
    # show printable run from the offset
    printable = "".join(chr(b) if 32 <= b < 127 else "." for b in blob)
    end = printable.find(".") if "." in printable[1:] else len(printable)
    # better: find first run of >=3 printable chars starting at off
    run = ""
    for ch in printable:
        if ch != ".":
            run += ch
        elif run:
            break
    print(f"\noff {off} (0x{off:x}): {run!r}")

# --- func[4022] = body 4011: scan for call_indirect / calls ---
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
b0 = 4022 - ic
s, sz = bodies[b0]
b = data[s : s + sz]
print(f"\nfunc[4022] = body {b0}: file 0x{s:x} size 0x{sz:x}")
i = 0
while i < len(b):
    if b[i] in (0x10, 0x11):
        v, n = uleb(b, i + 1)
        if b[i] == 0x10:
            print(f"  +{i:04x}: call {v}")
        else:
            print(f"  +{i:04x}: call_indirect type={v} tbl={b[i+1+n] if i+1+n < len(b) else '?'}")
    i += 1
