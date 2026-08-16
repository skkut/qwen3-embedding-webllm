#!/usr/bin/env python3
"""Read a data-section string at a memory offset, and scan the whole data
section for interesting ASCII message templates (e.g. 'Invoking function',
'expects'). Usage: read-str-at.py <in.wasm> [mem_offset]"""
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


# find data section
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
seg_end = p + ln
print(f"seg0: mem-offset {off}, base file 0x{base:x}, {ln} bytes "
      f"(0x{base:x}..0x{base+ln:x})")

if len(sys.argv) > 2:
    memoff = int(sys.argv[2])
    f = base + (memoff - off)
    run = b""
    while f + len(run) < seg_end and data[f + len(run)] != 0:
        run += bytes([data[f + len(run)]])
    print(f"\n@mem {memoff} (file 0x{f:x}): {run!r}")
    print("  ascii:", run.decode("utf-8", "replace"))

# scan for interesting templates
print("\ninteresting strings in data section:")
import re
sec = data[base:seg_end]
for pat in (b"Invoking", b"expects", b"function", b"arguments", b"Check failed",
            b"CHECK", b"closure", b"kind", b"VM", b"vCPU"):
    for m in re.finditer(re.escape(pat), sec):
        s = max(0, m.start() - 48)
        e = min(len(sec), m.end() + 96)
        run = sec[s:e].split(b"\x00")[0] if False else sec[s:e]
        # trim to the containing NUL-delimited region
        st = sec.rfind(b"\x00", 0, m.start()) + 1
        en = sec.find(b"\x00", m.end())
        sfull = sec[st:en]
        try:
            txt = sfull.decode("utf-8", "replace")
        except Exception:
            continue
        if txt:
            print(f"  mem off {off + st:>8} ({off + st:#x}): {txt!r}")
