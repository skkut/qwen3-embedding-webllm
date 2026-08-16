#!/usr/bin/env python3
"""Parse wasm data segments and decode C-strings at runtime addresses (string pool)."""
import struct, sys

path = "/home/ksara/qwen-regidx.wasm"
data = open(path, "rb").read()

assert data[:4] == b"\0asm"
assert struct.unpack("<I", data[4:8])[0] == 1
pos = 8
sections = {}
while pos < len(data):
    sid = data[pos]
    size = 0
    shft = 0
    pos += 1
    while True:  # LEB128
        b = data[pos]
        pos += 1
        size |= (b & 0x7F) << shft
        shft += 7
        if not (b & 0x80):
            break
    sections.setdefault(sid, []).append((pos, size))
    pos += size

print("sections found:", {k: len(v) for k, v in sections.items()})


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


# data section id = 11
segs = []
for start, size in sections.get(11, []):
    p = start
    n, p = read_leb(data, p)  # count
    for _ in range(n):
        flags, p = read_leb(data, p)
        # offset expr
        assert data[p] == 0x41, f"not i32.const: {data[p]:02x}"
        off, p = read_leb(data, p + 1)
        assert data[p] == 0x0B, "no end"
        p += 1
        sz, p = read_leb(data, p)
        segs.append((off, sz, p))
        p += sz

print(f"{len(segs)} data segments, total {sum(s for _, s, _ in segs)} bytes")
segmap = sorted(segs)


def cstr_at(addr, maxlen=400):
    """Decode NUL-terminated string at runtime address addr."""
    for off, sz, fpos in segmap:
        if off <= addr < off + sz:
            end = data.find(b"\x00", fpos + (addr - off), fpos + sz)
            if end == -1:
                end = fpos + sz
            raw = data[fpos + (addr - off):end]
            return raw.decode("utf-8", "replace")
    return f"<no segment covers {addr}>"


addrs = [int(a) for a in sys.argv[1:]] if len(sys.argv) > 1 else [
    16212, 34121, 53, 8132, 183560, 19107, 183605, 183115, 14744, 180864,
    33318, 968, 7986, 24802, 3096072, 3083216, 3083248, 3083252, 3096112,
    3097344, 3097960, 3098936, 183598, 183606, 185472,
]
for a in addrs:
    s = cstr_at(a)
    print(f"{a:9d}: {s[:130]!r}")
