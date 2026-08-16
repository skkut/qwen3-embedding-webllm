#!/usr/bin/env python3
"""Map every V8 wasm trace frame (func idx + pc) to its body in the module:
   body index, module func index (body+imports), file span, and the bytes
   around the pc. Settles the base-offset question once and for all."""
import sys

path = sys.argv[1] if len(sys.argv) > 1 else sys.argv[0]
data = open(path, "rb").read()
assert data[:4] == b"\x00asm"

# trace frames from the latest smoke run: (v8_func_num, pc)
frames = [
    (1856, 0x2B17CB),
    (1859, 0x2B1846),
    (1299, 0x212144),
    (885, 0x1E2048),
    (893, 0x1E6D1E),
    (888, 0x1E3F0B),
    (885, 0x1E233E),
    (895, 0x1E7A49),
    (25, 0x7CA36),
]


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


# --- section walk: imports (count func imports), type count, code ---
pos = 8
ic = 0
co = None
code_id_byte = None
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
            elif k == 1:  # table: reftype + limits(flags,min[,max])
                p += 1
                f = data[p]
                p += 1
                p += 4
                if f & 1:
                    p += 4
            elif k == 2:  # memory: limits(flags,min[,max])
                f = data[p]
                p += 1
                p += 4
                if f & 1:
                    p += 4
            elif k == 3:  # global: valtype + mutability
                p += 2
    elif sid == 10:
        co = pos
        code_id_byte = pos - 1
        break
    pos += size

print(f"imports(func) ic = {ic}, code section id byte @0x{code_id_byte:x}")

# --- bodies walk ---
cnt, p = uleb(data, co)
starts = []
for i in range(cnt):
    bs, p = uleb(data, p)
    starts.append((p, bs))
    p += bs

print(f"bodies: {len(starts)}")


def body_at(off):
    """return (body_index, span) of the body containing file offset off."""
    for i, (s, sz) in enumerate(starts):
        if s <= off < s + sz:
            return i, (s, sz)
    return None, None


print("\nframe -> body (pc as FILE offset, base=0):")
for v8num, pc in frames:
    bi, (s, sz) = body_at(pc)
    if bi is None:
        print(f"  func[{v8num}]:0x{pc:x} -> NOT IN ANY BODY")
        continue
    rel = pc - s
    print(f"  func[{v8num}]:0x{pc:x} -> body {bi} (module func {bi + ic}) "
          f"file 0x{s:x}..0x{s+sz:x} size 0x{sz:x} pc-rel +0x{rel:x}")
    w = data[max(s, pc - 8): min(s + sz, pc + 16)]
    print(f"      bytes @pc: {w.hex(' ')}")

# also: for the two ambiguous frames, dump the body content around the pc
for pc in (0x212144, 0x1E2048):
    bi, (s, sz) = body_at(pc)
    rel = pc - s
    print(f"\nbody {bi} around pc 0x{pc:x} (rel +0x{rel:x}):")
    lo = max(0, rel - 0x10)
    for off in range(lo, min(sz, rel + 0x30), 0x10):
        print(f"  +{off:04x}: {data[s+off:s+off+0x10].hex(' ')}")
