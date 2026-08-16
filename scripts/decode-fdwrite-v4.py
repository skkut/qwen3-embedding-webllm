#!/usr/bin/env python3
"""Decode the v4 FDWRITE dump: iov0 args 80B, iov1-5 tensor headers 56B each,
iov6 meta 12B. Usage: decode-fdwrite-v4.py <logfile>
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
s = json.loads('"' + raw + '"')
data = s.encode("latin1", "replace")
print(f"total bytes: {len(data)} (expect 372 = 80 + 5*56 + 12)")

def i32(b, off):
    return int.from_bytes(b[off : off + 4], "little")

def i64(b, off):
    return int.from_bytes(b[off : off + 8], "little")

def dump(label, b, off, n):
    print(f"--- {label} @ +{off} len {n}")
    for i in range(0, n, 16):
        chunk = b[off + i : off + i + 16]
        hexs = " ".join(f"{x:02x}" for x in chunk)
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in chunk)
        print(f"  +{i:3d}: {hexs:<48} {asc}")

o = 0
dump("iov0 args", data, o, 80)
print("args decode (Any = {tag i32, pad i32, data i64}):")
for i in range(5):
    a = o + i * 16
    print(f"  args[{i}]: tag={i32(data, a)} pad={i32(data, a+4)} data=0x{i64(data, a+8):016x}")

# tensor headers: TensorObj = Object 16B + DLTensor at +16
for i in range(5):
    h = 80 + i * 56
    print()
    dump(f"iov{i+1} tensor[{i}] header", data, h, 56)
    oo = h
    dtype = i32(data, oo + 32)
    code = dtype & 0xFF
    bits = (dtype >> 8) & 0xFF
    lanes = (dtype >> 16) & 0xFF
    type_name = {0: "int", 1: "uint", 2: "float", 4: "handle", 9: "bool"}.get(code, f"code{code}")
    dev_type = i32(data, oo + 20)
    print(f"  -> refcount={i64(data, oo)}/{i64(data, oo+8)} type_index={i32(data, oo+8)}")
    print(f"  -> data=0x{i32(data, oo+16):08x} device_type={dev_type} device_id={i32(data, oo+24)}")
    print(f"  -> ndim={i32(data, oo+28)} dtype={type_name}{bits} lanes={lanes} shape_ptr=0x{i32(data, oo+36):08x} strides=0x{i32(data, oo+40):08x} byte_offset={i64(data, oo+44)}")

moff = 80 + 5 * 56
print()
dump("iov6 meta", data, moff, 12)
print(f"  nargs={i32(data, moff)} rv=0x{i32(data, moff+4):08x} args_ptr=0x{i32(data, moff+8):08x}")
