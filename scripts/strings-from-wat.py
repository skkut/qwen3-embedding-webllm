#!/usr/bin/env python3
# List rodata strings that look like function names referenced by the VM
# executable / registered in the library module.
import re

WAT = "/home/ksara/new.wat"
LINE_RE = re.compile(r'^ \(data \$[0-9]+ \(i32\.const (\d+)\) "(.*)"\)$')

mem = {}
maxaddr = 0
with open(WAT, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        m = LINE_RE.match(line.rstrip("\n"))
        if not m:
            continue
        addr = int(m.group(1))
        raw = m.group(2)
        i = 0
        out = bytearray()
        while i < len(raw):
            c = raw[i]
            if c == "\\" and i + 2 < len(raw) and raw[i + 1] in "0123456789abcdef" and raw[i + 2] in "0123456789abcdef":
                out.append(int(raw[i + 1:i + 3], 16))
                i += 3
            else:
                out.extend(c.encode("utf-8", errors="replace"))
                i += 1
        for j, b in enumerate(out):
            mem[addr + j] = b
        maxaddr = max(maxaddr, addr + len(out))

lo = min(mem)
hi = maxaddr

# walk all NUL-delimited strings
strings = []
s = None
for a in range(lo, hi + 1):
    b = mem.get(a, 0)
    if b == 0:
        if s is not None:
            strings.append((s, bytes(mem.get(i, 0) for i in range(s, a))))
            s = None
    elif s is None:
        s = a
if s is not None:
    strings.append((s, bytes(mem.get(i, 0) for i in range(s, hi + 1))))

print(f"total strings: {len(strings)}")

def show(kw, limit=40):
    kb = kw.encode()
    hits = [(a, t) for a, t in strings if kb in t]
    print(f"\n--- containing {kw!r}: {len(hits)} hits (showing {min(limit, len(hits))}) ---")
    for a, t in hits[:limit]:
        print(f"  @{a}: {t[:150]}")

for kw in ["kernel", "prefill", "embed", "attention", "fused", "get_embedding", "batch_embed", "decode", "mask", "hidden"]:
    show(kw)

# names that look like identifiers only (vm.builtin.*, tir.*, plain funcs)
print("\n--- vm.builtin.* ---")
for a, t in strings:
    if t.startswith(b"vm.builtin."):
        print(f"  @{a}: {t[:120]}")
