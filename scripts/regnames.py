#!/usr/bin/env python3
"""Decode the 83 registration name strings from the patched wasm."""
import struct, sys

path = "/home/ksara/qwen-regidx.wasm"
data = open(path, "rb").read()

assert data[:4] == b"\0asm"
pos = 8
sections = {}
while pos < len(data):
    sid = data[pos]
    size = 0
    shft = 0
    pos += 1
    while True:
        b = data[pos]
        pos += 1
        size |= (b & 0x7F) << shft
        shft += 7
        if not (b & 0x80):
            break
    sections.setdefault(sid, []).append((pos, size))
    pos += size


def read_leb(b, i):
    v = 0
    sh = 0
    while True:
        c = b[i]
        i += 1
        v |= (c & 0x7F) << sh
        sh += 7
        if not (c & 0x80):
            break
    return v, i


segs = []
for start, size in sections.get(11, []):
    p = start
    n, p = read_leb(data, p)
    for _ in range(n):
        flags, p = read_leb(data, p)
        assert data[p] == 0x41
        off, p = read_leb(data, p + 1)
        assert data[p] == 0x0B
        p += 1
        sz, p = read_leb(data, p)
        segs.append((off, sz, p))
        p += sz


def cstr_at(addr, maxlen=200):
    for off, sz, fpos in segs:
        if off <= addr < off + sz:
            end = data.find(b"\x00", fpos + (addr - off), fpos + sz)
            if end == -1:
                end = fpos + sz
            return data[fpos + (addr - off):end].decode("utf-8", "replace")
    return f"<none>"


# scan for the registration pattern: 41 <pool leb> 41 <idx leb> 10 C2 02 1A/36
sites = []
i = 0
while i < len(data) - 8:
    if data[i] == 0x41:
        pool, j = read_leb(data, i + 1)
        if data[j] == 0x41:
            idx, k = read_leb(data, j + 1)
            if data[k] == 0x10 and data[k + 1] == 0xC2 and data[k + 2] == 0x02 and data[k + 3] in (0x1A, 0x36):
                if 240000 <= pool <= 260000:
                    sites.append((pool, idx))
                    i = k + 4
                    continue
    i += 1

print(f"{len(sites)} kernel-registration sites")
kernels = [(p, i) for p, i in sites if 2000 <= i <= 10000]
print(f"{len(kernels)} in kernel idx range; min={min(i for _, i in kernels)} max={max(i for _, i in kernels)}")

for pool, idx in sorted(kernels, key=lambda x: x[0]):
    print(f"  idx={idx:5d}  pool={pool:7d}  name={cstr_at(pool)!r}")
