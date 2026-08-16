#!/usr/bin/env python3
"""Find where the 86 registrations actually live: wat call sites of $311,
any (start) section, and the binary bytes around the pool-offset constants."""
import re

WAT = "/home/ksara/base-orig.wat"
src = open(WAT, encoding="utf-8").read()

# 1) every call $311 with context
print("=== wat: call $311 sites ===")
hits = list(re.finditer(r"call \$311\b", src))
print(f"count: {len(hits)}")
for h in hits[:8]:
    line = src[:h.start()].count("\n") + 1
    ctx = src[max(0, h.start() - 320):h.end() + 30]
    print(f"  wat line {line}: {' '.join(ctx.split())[:300]}")
if len(hits) > 8:
    print("  ...")
    h = hits[-1]
    line = src[:h.start()].count("\n") + 1
    ctx = src[max(0, h.start() - 320):h.end() + 30]
    print(f"  wat line {line}: {' '.join(ctx.split())[:300]}")

# 2) start section
print("\n=== wat: (start ...) ===")
for m in re.finditer(r"\(start[^)]*\)", src):
    print("  ", m.group(0))
if not re.search(r"\(start", src):
    print("  none found")

# 3) function enclosing the first registration call
print("\n=== enclosing function of first call ===")
h = hits[0]
fn_starts = list(re.finditer(r"\(func \$(\d+)(?:\s|\))", src))
enclosing = None
for fs in fn_starts:
    if fs.start() < h.start():
        enclosing = fs
    else:
        break
print(f"  first call at wat line {src[:h.start()].count(chr(10)) + 1}, "
      f"enclosing: ${enclosing.group(1)} (wat line {src[:enclosing.start()].count(chr(10)) + 1})")

# 4) binary: bytes around leb(247276) = EC 8B 0F and leb(247297) = 81 8C 0F
print("\n=== binary: pool-offset leb occurrences ===")
b = open("/home/ksara/base-orig.wasm", "rb").read()
for name, pat in (("247276 (EC 8B 0F)", bytes([0xEC, 0x8B, 0x0F])),
                  ("247297 (81 8C 0F)", bytes([0x81, 0x8C, 0x0F])),
                  ("247312 (90 8C 0F)", bytes([0x90, 0x8C, 0x0F]))):
    pos = []
    start = 0
    while True:
        k = b.find(pat, start)
        if k == -1:
            break
        pos.append(k)
        start = k + 1
    print(f"  {name}: {len(pos)} occurrences")
    for p in pos[:6]:
        seg = b[max(0, p - 20):p + 30]
        print(f"    @0x{p:x}: {seg.hex(' ')}")

# 5) call-opcode leb(311) occurrences (B7 02) with previous two bytes
print("\n=== binary: call leb(311)=B7 02 preceded by i32.const ===")
pos = []
start = 0
while True:
    k = b.find(bytes([0xB7, 0x02]), start)
    if k == -1:
        break
    if b[k - 2] == 0x41 and b[k - 1] != 0x41 and k - 2 >= 0:
        # hmm: two consts then call => call is preceded by (end of 2nd leb) ...
        pass
    pos.append(k)
    start = k + 1
print(f"  total B7 02 pairs: {len(pos)}")
