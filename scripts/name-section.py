#!/usr/bin/env python3
"""Parse the wasm name section of the NAME-dump wasm (name-patched build)
and map function indices -> names for the functions around the add_norm
shims (1677-1690), plus any functions whose names mention full/embed."""
import sys

WASM = "/home/ksara/NAME-dump.wasm"

def read_leb(b, i):
    r = 0
    s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 0x7F) << s
        if not (x & 0x80):
            return r, i
        s += 7

b = open(WASM, "rb").read()
# sections
i = 8
sections = []
while i < len(b):
    sid = b[i]
    i += 1
    size, i = read_leb(b, i)
    sections.append((sid, b[i:i+size]))
    i += size

# name section (id 0 custom, name "name")
for sid, content in sections:
    if sid != 0:
        continue
    if not content.startswith(b"name"):
        continue
    # custom section: name "name" (4 bytes), then subsections
    j = 4
    names = {}
    while j < len(content):
        sub_id = content[j]
        j += 1
        sub_size, j = read_leb(content, j)
        sub = content[j:j+sub_size]
        j += sub_size
        if sub_id == 1:  # function names
            count, k = read_leb(sub, 0)
            for _ in range(count):
                idx, k = read_leb(sub, k)
                nlen, k = read_leb(sub, k)
                name = sub[k:k+nlen].decode("utf-8", errors="replace")
                k += nlen
                names[idx] = name
    print(f"name section: {len(names)} function names")
    for idx in sorted(names):
        if 1670 <= idx <= 1700:
            print(f"  func[{idx}]: {names[idx][:120]}")
    # also find names matching patterns
    for idx, name in sorted(names.items()):
        for pat in ("fuse_add_norm", "embed", "full", "dequantize", "take", "rms_norm", "prefill"):
            if pat in name and idx > 2000:
                print(f"  func[{idx}]: {name[:120]}")
                break
