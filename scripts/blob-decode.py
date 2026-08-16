#!/usr/bin/env python3
"""Decode the FDWRITE blob from run-errdump.log (full length)."""
import re, struct

log = open("/mnt/c/Projects/Qwen3-Embedding-WebLLM/smoke-test/run-errdump.log",
           encoding="utf-8", errors="replace").read()

lines = [l for l in log.splitlines() if "FDWRITE" in l]
print(f"{len(lines)} FDWRITE lines")

def unescape(s):
    # log contains \uXXXX escapes for non-ASCII; decode them
    out = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i+1] == "u":
            out.append(chr(int(s[i+2:i+6], 16)))
            i += 6
        else:
            out.append(s[i])
            i += 1
    return "".join(out)

for idx, line in enumerate(lines[:2]):
    m = re.search(r'FDWRITE fd=2\] "(.*)"', line)
    if not m:
        continue
    text = unescape(m.group(1))
    raw = text.encode("utf-8", "replace")
    print(f"\n--- FDWRITE #{idx}: {len(raw)} bytes ---")
    # dump as u32 LE
    for i in range(0, len(raw) - 3, 4):
        v = struct.unpack("<I", raw[i:i+4])[0]
        print(f"  +{i:4d}: u32={v:<12} | raw={raw[i:i+4]!r}")
    # also printable tail
    print("  tail:", repr(text[-120:]))
