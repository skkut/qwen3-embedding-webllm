#!/usr/bin/env python3
"""Decode the dispatch-dump FDWRITE payloads (24 bytes each) from a smoke log.

Payload layout (from patch-dispatchdump.py):
  +0  table index  [closure+32]  -> the call_indirect dispatch target
  +4  0 (pad)
  +8  args_ptr     [v4+0]  (the DLTensor descriptor address)
  +12 count        [v4+4]
  +16 ret_ptr      (v3)
  +20 result       (callee's return code; 0 = success)

Two dumps per dispatch: the "before" one (result=0) and the "after" one
(result=callee return). Prints both, plus the callee's return code.

Usage: decode-dispatchdump.py <logfile>
"""
import re
import json
import sys

log = open(sys.argv[1], encoding="utf-8", errors="replace").read()
dumps = []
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
    if len(raw) >= 20:
        dumps.append(raw)

print(f"{len(dumps)} dispatch dumps found")
if not dumps:
    sys.exit(1)

for n, raw in enumerate(dumps):
    d = raw[:24]
    ti = int.from_bytes(d[0:4], "little")
    args_ptr = int.from_bytes(d[8:12], "little")
    count = int.from_bytes(d[12:16], "little")
    ret = int.from_bytes(d[16:20], "little")
    res = int.from_bytes(d[20:24], "little")
    print(f"--- dump {n} ---")
    print(f"  table index = {ti}   (0x{ti:x})")
    print(f"  args_ptr    = 0x{args_ptr:08x}")
    print(f"  count       = {count}")
    print(f"  ret_ptr     = 0x{ret:08x}")
    print(f"  result      = {res}   (callee return code; nonzero = error)")
    print(f"  raw         = {d.hex(' ')}")
