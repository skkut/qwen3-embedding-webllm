#!/usr/bin/env python3
"""Decode the string pool entries referenced by the start-func registrations.
Registration: (call $311 (i32.const <pool_off>) (i32.const <idx>))
Decode strings at those offsets from the data segments. Also dump the
registration pool offsets used in r2c.wat (indices 2285..2305)."""
import re

src = open("/home/ksara/r2c.wat", encoding="utf-8").read()

# all registration pairs in func $0 region (whole file)
regs = []
for m in re.finditer(r"call \$311\s*\(i32\.const (\d+)\)\s*\(i32\.const (\d+)\)\s*\)", src):
    regs.append((int(m.group(1)), int(m.group(2))))
print(f"registrations found: {len(regs)}")
print("first 20:", regs[:20])

# build offset->bytes map for the pool segments
segs = []
for m in re.finditer(r"\(data (\$\d+) \(i32\.const (\d+)\)\s*\"((?:[^\"\\]|\\.)*)\"\s*\)", src):
    off = int(m.group(2))
    raw = m.group(3)
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == "\\":
            nxt = raw[i + 1]
            if nxt == "t": out += b"\t"; i += 2
            elif nxt == "n": out += b"\n"; i += 2
            elif nxt == "r": out += b"\r"; i += 2
            elif nxt == '"': out += b'"'; i += 2
            elif nxt == "\\": out += b"\\"; i += 2
            elif nxt in "0123456789abcdef":
                out.append(int(raw[i + 1:i + 3], 16)); i += 3
            else: out += b"\\"; i += 1
        else:
            out += c.encode("latin1"); i += 1
    segs.append((off, bytes(out)))
segs.sort()
print(f"data segments: {len(segs)}")

def blob_at(off, maxlen=64):
    for seg_off, seg in segs:
        if seg_off <= off < seg_off + len(seg):
            i = off - seg_off
            # try length-prefixed (u64 LE)
            if i + 8 <= len(seg):
                ln = int.from_bytes(seg[i:i + 8], "little")
                if 0 < ln <= maxlen and i + 8 + ln <= len(seg):
                    return seg[i + 8:i + 8 + ln]
            # fallback: NUL-terminated
            end = seg.find(b"\0", i)
            if end == -1 or end - i > maxlen:
                end = min(i + maxlen, len(seg))
            return seg[i:end]
    return None

def printable(b):
    return "".join(chr(x) if 32 <= x < 127 else "." for x in b)

print("\n=== registration name decode (idx -> pool -> string) ===")
for off, idx in regs:
    blob = blob_at(off)
    print(f"  idx {idx:>5}  pool {off:>7}  -> {printable(blob)!r}")

# also scan the whole pool region for interesting names (prefill, embed, add_norm, etc.)
print("\n=== searching pool for kernel-ish names ===")
hits = []
for seg_off, seg in segs:
    for pat in (b"prefill", b"add_norm", b"embed", b"norm", b"pool", b"attention", b"rms", b"call_tir", b"vm.builtin"):
        start = 0
        while True:
            i = seg.find(pat, start)
            if i == -1:
                break
            hits.append((seg_off + i, pat))
            start = i + 1
for off, pat in hits[:30]:
    print(f"  0x{off:08x} ({off}): {pat.decode()}")
