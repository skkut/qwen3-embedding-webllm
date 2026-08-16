#!/usr/bin/env python3
"""Patch r2c.wat's $1288 SAFE-CALL failure path to fd_write a complete dump:

  iov0: closure env ($0), 96 bytes
  iov1: packed-args Any headers at (i32.load $4), 32 bytes (3 x {tag,ptr})
  iov2: the error string object at mem[3098324], 120 bytes
  iov3: meta {nargs (mem[$4+4]), rv ($3)}, 8 bytes

Frame $1 offsets 76..116 used (frame is 208 bytes; used: 12,48,56,64,68,72,196,204).

Usage: patch-r2c-1288-v2.py <in.wat> <out.wat>
"""
import re
import sys

wat_path, out_path = sys.argv[1], sys.argv[2]
src = open(wat_path, encoding="utf-8").read()

old = """   (then
    (local.set $0
     (call $2401
      (i32.const 8)
     )
    )
"""

new = """   (then
    ;; ===== PATCH v2: dump closure env + args + error object =====
    (i32.store offset=76
     (local.get $1)
     (local.get $0)
    )
    (i32.store offset=80
     (local.get $1)
     (i32.const 96)
    )
    (i32.store offset=84
     (local.get $1)
     (i32.load
      (local.get $4)
     )
    )
    (i32.store offset=88
     (local.get $1)
     (i32.const 32)
    )
    (i32.store offset=92
     (local.get $1)
     (i32.load
      (i32.const 3098324)
     )
    )
    (i32.store offset=96
     (local.get $1)
     (i32.const 120)
    )
    (i32.store offset=100
     (local.get $1)
     (i32.add
      (local.get $1)
      (i32.const 108)
     )
    )
    (i32.store offset=104
     (local.get $1)
     (i32.const 8)
    )
    (i32.store offset=108
     (local.get $1)
     (i32.load offset=4
      (local.get $4)
     )
    )
    (i32.store offset=112
     (local.get $1)
     (local.get $3)
    )
    (i32.store offset=116
     (local.get $1)
     (i32.const 0)
    )
    (drop
     (call $fimport$5
      (i32.const 2)
      (i32.add
       (local.get $1)
       (i32.const 76)
      )
      (i32.const 4)
      (i32.add
       (local.get $1)
       (i32.const 116)
      )
     )
    )
    ;; ===== END PATCH =====
    (local.set $0
     (call $2401
      (i32.const 8)
     )
    )
"""

# Only patch the occurrence inside func $1288 (lines 1509546..1509876, 1-based)
F1288_START, F1288_END = 1509546, 1509876
occ = []
idx = 0
while True:
    idx = src.find(old, idx)
    if idx == -1:
        break
    occ.append(idx)
    idx += len(old)

print(f"anchor occurrences: {len(occ)}")

pos = None
for o in occ:
    line_no = src[:o].count("\n") + 1
    if F1288_START <= line_no <= F1288_END:
        pos = o
        print(f"occurrence at line {line_no} (inside func $1288)")
if pos is None:
    print("no occurrence inside func $1288 range")
    sys.exit(1)

open(out_path, "w", encoding="utf-8").write(src[:pos] + new + src[pos + len(old) :])
print(f"patched -> {out_path}")
