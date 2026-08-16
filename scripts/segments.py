#!/usr/bin/env python3
"""Dump ALL data segments (flags, mem offset, file span, length) and resolve
a given memory offset / file offset to a segment + string."""
import sys

path = sys.argv[1]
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


pos = 8
segs = []
while pos < len(data):
    sid = data[pos]
    pos += 1
    size, pos = uleb(data, pos)
    if sid == 11:
        cnt, p = uleb(data, pos)
        for _ in range(cnt):
            flags, p = uleb(data, p)
            if flags & 1:  # passive: no mem offset
                mo = None
            else:
                mo, p = uleb(data, p)
            ln, p = uleb(data, p)
            segs.append((mo, p, ln, flags))
            p += ln
        break
    pos += size

print("segments (mem_offset, file_start, length):")
for mo, fs, ln, fl in segs:
    print(f"  mem {mo if mo is not None else 'passive':>10}  file 0x{fs:x}  len {ln} (0x{ln:x})")

targets = []
if len(sys.argv) > 2:
    targets = [int(x, 0) for x in sys.argv[2:]]

for t in targets:
    print(f"\ntarget 0x{t:x} ({t}):")
    for mo, fs, ln, fl in segs:
        if mo is not None and mo <= t < mo + ln:
            off = fs + (t - mo)
            run = b""
            while off + len(run) < fs + ln and data[off + len(run)] != 0:
                run += bytes([data[off + len(run)]])
            print(f"  -> seg mem {mo}..{mo+ln}: file 0x{off:x} = {run!r}")
            break
        if fs <= t < fs + ln:
            run = b""
            while t + len(run) < fs + ln and data[t + len(run)] != 0:
                run += bytes([data[t + len(run)]])
            print(f"  -> seg mem {mo if mo is not None else 'passive'}: file-relative "
                  f"0x{t - fs:x} = {run!r}")
    else:
        print("  not found in any segment")
