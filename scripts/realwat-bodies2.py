#!/usr/bin/env python3
"""Extract remaining failing-path functions + error strings from the real wat."""
import re

src = open("/home/ksara/regidx.wat", encoding="utf-8").read()


def body_of(fidx):
    pat = f"(func (;{fidx};) "
    start = src.find(pat)
    if start == -1:
        return None
    depth = 0
    i = start
    while i < len(src):
        if src[i] == "(":
            depth += 1
        elif src[i] == ")":
            depth -= 1
            if depth == 0:
                break
        i += 1
    return src[start:i + 1]


def show(fidx, max_lines=50):
    b = body_of(fidx)
    print(f"===== func (;{fidx};) =====")
    if not b:
        print("  not found")
        return
    lines = b.split("\n")
    print("\n".join(lines[:min(max_lines, len(lines))]))
    if len(lines) > max_lines:
        print(f"  ... ({len(lines)} lines total)")
        print("\n".join(lines[-10:]))
    print()


for fidx in (1299, 893, 895, 1856, 1859):
    show(fidx, 55)

# error strings: dump the memory segments around the referenced offsets
print("===== string pool near 3083236 (func 25) =====")
data = open("/home/ksara/qwen-regidx.wasm", "rb").read()
for off in (3083200, 3083236, 3083248, 16237, 21871, 35164, 73619, 3096072, 3098936):
    chunk = data[off:off + 80]
    # find printable run
    m = re.search(rb"[\x20-\x7e]{4,}", chunk)
    if m:
        print(f"  {off}: {m.group(0).decode('ascii', 'replace')[:70]!r}")
    else:
        print(f"  {off}: {chunk[:24].hex()}")
