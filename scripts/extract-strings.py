#!/usr/bin/env python3
"""Dump C-strings from the wasm data section at given linear-memory offsets.

Usage: extract-strings.py <in.wasm> <offset> [more...]
"""
import sys

data = open(sys.argv[1], "rb").read()
targets = [int(a) for a in sys.argv[2:]]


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


# data section = id 11: segments {mode, offset_expr, byte_count, bytes}
pos = 8
segs = []  # (linear_start, bytes)
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, size_end = uleb(data, pos)
    if sid == 11:
        p = size_end
        cnt, p = uleb(data, p)
        for _ in range(cnt):
            mode, p = uleb(data, p)
            if mode == 0:
                # active: memidx (implicit 0), offset expr (i32.const N; end)
                assert data[p] == 0x41
                p += 1
                off, p = uleb(data, p)
                assert data[p] == 0x0B
                p += 1
            else:
                raise SystemExit(f"unsupported data mode {mode}")
            blen, p = uleb(data, p)
            segs.append((off, data[p : p + blen]))
            p += blen
        break
    pos = size_end + size

print(f"{len(segs)} data segments")

for t in targets:
    seg = None
    for off, blob in segs:
        if off <= t < off + len(blob):
            seg = (off, blob)
            break
    if seg is None:
        print(f"0x{t:08x} ({t}): NOT IN ANY SEGMENT")
        continue
    off, blob = seg
    i = t - off
    end = blob.find(b"\x00", i)
    if end < 0:
        end = len(blob)
    s = blob[i:end]
    # also grab up to 48 bytes of context after the string start
    ctx = blob[i : min(i + 48, len(blob))]
    try:
        txt = s.decode("utf-8", errors="replace")
    except Exception:
        txt = repr(s)
    print(f"0x{t:08x} ({t}): \"{txt}\"   ctx={ctx!r}")
