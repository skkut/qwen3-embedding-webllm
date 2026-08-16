#!/usr/bin/env python3
"""Diff data segments between baseline.wat and r2c.wat.
Data segments: (data $N (i32.const OFF) "payload") — payload may span multiple
lines as one quoted string, possibly with escapes. Compare per-segment hashes
and byte ranges; report differing segments."""
import hashlib
import re

def parse_data_segments(src):
    """Return list of (offset, bytes). Handle multi-line quoted strings."""
    segs = []
    for m in re.finditer(r"\(data (\$\d+) \(i32\.const (\d+)\)\s*\"((?:[^\"\\]|\\.)*)\"\s*\)", src):
        off = int(m.group(2))
        raw = m.group(3)
        # decode escapes: \nn (hex bytes), \t \n \r \" \\ and \xNN
        out = bytearray()
        i = 0
        while i < len(raw):
            c = raw[i]
            if c == "\\":
                nxt = raw[i + 1]
                if nxt == "t":
                    out += b"\t"; i += 2
                elif nxt == "n":
                    out += b"\n"; i += 2
                elif nxt == "r":
                    out += b"\r"; i += 2
                elif nxt == '"':
                    out += b'"'; i += 2
                elif nxt == "\\":
                    out += b"\\"; i += 2
                elif nxt in "0123456789abcdef":
                    hexs = raw[i + 1:i + 3]
                    out.append(int(hexs, 16)); i += 3
                else:
                    out += b"\\"; i += 1
            else:
                out += c.encode("latin1"); i += 1
        segs.append((off, bytes(out)))
    return segs

paths = ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]
allsegs = {}
for p in paths:
    src = open(p, encoding="utf-8").read()
    segs = parse_data_segments(src)
    allsegs[p] = segs
    print(f"{p}: {len(segs)} data segments, total {sum(len(b) for _, b in segs)} bytes")
    for off, b in segs[:8]:
        print(f"  off {off:>8} len {len(b):>8} sha {hashlib.sha256(b).hexdigest()[:12]} "
              f"head {b[:32]!r}")

# compare by offset+length+hash
print("\n=== differing segments (by offset) ===")
bmap = {off: b for off, b in allsegs[paths[0]]}
rmap = {off: b for off, b in allsegs[paths[1]]}
for off in sorted(set(bmap) | set(rmap)):
    b = bmap.get(off)
    r = rmap.get(off)
    if b is None or r is None:
        print(f"  off {off}: present only in {'baseline' if b else 'r2c'} (len {len(b or r)})")
    elif b != r:
        n = min(len(b), len(r))
        diff_at = next((i for i in range(n) if b[i] != r[i]), n)
        print(f"  off {off}: baseline {len(b)}B vs r2c {len(r)}B, first diff at byte {diff_at}")
        # show context around first diff
        lo = max(0, diff_at - 16)
        print(f"    base: {b[lo:lo+64]!r}")
        print(f"    r2c : {r[lo:lo+64]!r}")
