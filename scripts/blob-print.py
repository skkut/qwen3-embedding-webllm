#!/usr/bin/env python3
"""Decode the FDWRITE blob as a printable/hex stream — full error text."""
import re

log = open("/mnt/c/Projects/Qwen3-Embedding-WebLLM/smoke-test/run-errdump.log",
           encoding="utf-8", errors="replace").read()
lines = [l for l in log.splitlines() if "FDWRITE" in l]
print(len(lines), "FDWRITE lines")


def unescape(s):
    out = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "u":
            out.append(chr(int(s[i + 2:i + 6], 16)))
            i += 6
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


for idx, line in enumerate(lines[:3]):
    m = re.search(r'FDWRITE fd=2\] "(.*)"', line)
    if not m:
        print(f"#{idx}: no match")
        continue
    text = unescape(m.group(1))
    raw = text.encode("utf-8", "replace")
    print(f"--- FDWRITE #{idx}: {len(raw)} raw bytes ---")
    i = 0
    out = []
    while i < len(raw):
        b = raw[i]
        if 32 <= b < 127:
            j = i
            while j < len(raw) and 32 <= raw[j] < 127:
                j += 1
            out.append("[" + raw[i:j].decode() + "]")
            i = j
        else:
            out.append("<%02x>" % b)
            i += 1
    print(" ".join(out))
