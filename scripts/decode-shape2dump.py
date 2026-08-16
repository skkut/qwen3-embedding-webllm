#!/usr/bin/env python3
"""Decode the shape2-dump FDWRITE payload (96 bytes) from a smoke log.

Payload layout (from patch-shape2dump-v2.py):
  +0..63   64 raw bytes at args_ptr   (DLTensor-like descriptor + overrun)
  +64..95  32 raw bytes at [args_ptr+20]  (shape vector, 4 x i64)

Prints the descriptor fields and flags which of body 1808's validation
checks would fail:
  [0]  data ptr      (body 1808: must be >63, !=70, !=0)
  [4]  device_type   (must be 1 = kDLCPU)
  [8]  device_id     (must be != 0)
  [12] ndim          (must be 1)
  [16] dtype code    (must be 0, int64)
  [17] dtype bits    (must be 64)
  [18] dtype lanes   (must be 1)
  [20] shape ptr     (must be nonzero; *shape[0] must be 4)
  [24] strides       (NULL or *strides == 1)
  [32] byte_offset   (must be 0)

Usage: decode-shape2dump.py <logfile>
"""
import re
import json
import sys

log = open(sys.argv[1], encoding="utf-8", errors="replace").read()
best = None
for line in log.split("\n"):
    if "[FDWRITE fd=2]" not in line:
        continue
    m = re.search(r'\[FDWRITE fd=2\] "((?:[^"\\]|\\.)*)"', line)
    if not m:
        continue
    try:
        raw = json.loads('"' + m.group(1) + '"').encode("latin1")
    except Exception:
        continue
    if len(raw) >= 90:  # the 96-byte shape2 dump (allow for mangling)
        best = raw
        break
if best is None:
    print("no 96-byte FDWRITE dump found in log")
    sys.exit(1)

data = best[:96]
print("bytes:", len(data))
print("raw :", data.hex(" "))


def i32(o):
    return int.from_bytes(data[o : o + 4], "little")


def i64(o):
    return int.from_bytes(data[o : o + 8], "little")


dp = i32(0)
dt = i32(4)
di = i32(8)
nd = i32(12)
dc = data[16]
db = data[17]
dl = i32(18)
sp = i32(20)
st = i32(24)
bo = i64(28)

print("--- descriptor (64 bytes) ---")
print(f"  [0]  data ptr    = 0x{dp:08x}   ({dp})")
print(f"  [4]  device_type = {dt}   (need 1 = kDLCPU)")
print(f"  [8]  device_id   = {di}")
print(f"  [12] ndim        = {nd}   (need 1)")
print(f"  [16] dtype code  = {dc} (need 0=int), bits {db} (need 64), lanes {dl} (need 1)")
print(f"  [20] shape ptr   = 0x{sp:08x}")
print(f"  [24] strides     = 0x{st:08x}")
print(f"  [28] byte_offset = {bo}")
print(f"  [36] overrun     = {' '.join('%02x' % b for b in data[36:64])}")

print("--- shape vector (32 bytes, at [args+20]) ---")
for i in range(4):
    print(f"  shape[{i}] = {i64(64 + 8 * i)}")

print("--- body 1808 check status ---")
ok = True
if dp <= 63 or dp == 70 or dp == 0:
    print(f"  FAIL: data ptr {dp} (need >63, !=70, !=0)  -> 'data pointer is NULL/odd'")
    ok = False
if dt != 1:
    print(f"  FAIL: device_type {dt} != 1")
    ok = False
if di == 0:
    print(f"  FAIL: device_id {di} == 0")
    ok = False
if nd != 1:
    print(f"  FAIL: ndim {nd} != 1")
    ok = False
if not (dc == 0 and db == 64 and dl == 1):
    print(f"  FAIL: dtype code/bits/lanes {dc}/{db}/{dl} != 0/64/1")
    ok = False
if sp == 0:
    print("  FAIL: shape ptr == 0")
    ok = False
else:
    print(f"  shape[0] = {i64(64)} (need 4)")
    if i64(64) != 4:
        ok = False
if st != 0:
    print(f"  note: strides = 0x{st:08x} (need NULL or *strides == 1)")
if bo != 0:
    print(f"  FAIL: byte_offset {bo} != 0")
    ok = False
print("VERDICT:", "ALL CHECKS PASS (validation is fine; failure is elsewhere)"
      if ok else "validation would fail")
