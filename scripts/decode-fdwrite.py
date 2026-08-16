#!/usr/bin/env python3
"""Extract the [FDWRITE fd=2] JSON string from a smoke log and decode the
4-iov dump: iov0 closure env 96B, iov1 args 80B, iov2 raised error 128B,
iov3 meta 12B. Usage: decode-fdwrite.py <logfile>
"""
import json
import re
import sys

log = open(sys.argv[1], encoding="utf-8").read()
m = None
for line in log.split("\n"):
    if "[FDWRITE fd=2]" in line:
        m = re.search(r'\[FDWRITE fd=2\] "((?:[^"\\]|\\.)*)"', line)
        if m:
            raw = m.group(1)
            break
if m is None:
    print("no FDWRITE dump found")
    sys.exit(1)
# it's a JSON-escaped string; unescape
s = json.loads('"' + raw + '"')
data = s.encode("latin1", "replace")
print(f"total bytes: {len(data)}")

def i32(b, off):
    return int.from_bytes(b[off : off + 4], "little")

def i64(b, off):
    return int.from_bytes(b[off : off + 8], "little")

def dump(label, b, off, n, desc=""):
    print(f"--- {label} @ +{off} len {n} {desc}")
    for i in range(0, n, 16):
        chunk = b[off + i : off + i + 16]
        hexs = " ".join(f"{x:02x}" for x in chunk)
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in chunk)
        print(f"  +{i:3d}: {hexs:<48} {asc}")

# layout: iov0 96, iov1 80, iov2 128, iov3 12
dump("iov0 closure env", data, 0, 96)
for off in range(0, 96, 4):
    if off % 4 == 0:
        pass
print()
env_off = 0
print("closure env fields:")
print(f"  refcount: {i32(data, 0)}/{i32(data, 4)}  type: {i32(data, 8)}")
for f, o in [("+16", 16), ("+20", 20), ("+24", 24), ("+28", 28), ("+32", 32), ("+36", 36), ("+40", 40), ("+44", 44)]:
    print(f"  {f}: {i32(data, o)}")

print()
dump("iov1 args", data, 96, 80)
print("args decode (Any = {tag i32, pad i32, data i64}):")
for i in range(5):
    o = 96 + i * 16
    print(f"  args[{i}] @ +{o}: tag={i32(data, o)} pad={i32(data, o+4)} data=0x{i64(data, o+8):016x}")

print()
dump("iov2 raised error", data, 176, 128)
print("iov2 decode:")
o = 176
print(f"  head: refcount {i32(data, o)}/{i32(data, o+4)} type {i32(data, o+8)}")
# string object: {refcount 8B, type 4B, +12: ?, +16: len?, +24: data_ptr?} - try both
for guess in ["len@16", "len@8", "len@4"]:
    print(f"  (trying {guess})")

print()
dump("iov3 meta", data, 304, 12)
print(f"  nargs={i32(data, 304)} rv=0x{i32(data, 308):08x} args_ptr=0x{i32(data, 312):08x}")
