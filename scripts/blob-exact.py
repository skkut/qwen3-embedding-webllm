#!/usr/bin/env python3
"""Byte-exact decode of the FDWRITE blob: u32s, 16-byte Any groups, hexdump."""
import re, struct

log = open("/mnt/c/Projects/Qwen3-Embedding-WebLLM/smoke-test/run-errdump.log",
           encoding="utf-8", errors="replace").read()
m = re.findall(r'\[FDWRITE fd=2\] "(.*?)"', log)
print(f"{len(m)} FDWRITE dumps")
for mi, blob in enumerate(m):
    raw = blob.encode("utf-8").decode("unicode_escape").encode("latin1")
    print(f"\n=== dump #{mi}: {len(raw)} bytes ===")
    u32s = [struct.unpack("<I", raw[i:i+4])[0] for i in range(0, len(raw)//4*4, 4)]
    print("u32s:", u32s)
    print("16-byte Any groups:")
    for i in range(0, len(raw)//16*16, 16):
        t, pad, lo, hi = struct.unpack("<IIII", raw[i:i+16])
        print(f"  [{i:4d}] type={t:4d} pad={pad:4d} data_lo={lo} (0x{lo:08x}) data_hi={hi}")
    print("hex:")
    for i in range(0, len(raw), 16):
        chunk = raw[i:i+16]
        hexs = " ".join(f"{b:02x}" for b in chunk)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        print(f"  {i:4d}: {hexs:<48} {asc}")
