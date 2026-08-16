#!/usr/bin/env python3
"""Patch r2c.wat's $1288 SAFE-CALL failure path (call_indirect non-zero ->
$1848 abort) to fd_write the closure env and the global error string.

The closure (param $0 at that point) captures the called function's name;
the global error object at 3098324 holds the error message the failing
function stored. Two iovs: closure env 96B + error message 128B.

Usage: patch-r2c-1288.py <in.wat> <out.wat>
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
    ;; ===== PATCH: dump closure env ($0) + global error string =====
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
      (i32.add
       (i32.load
        (i32.const 3098324)
       )
       (i32.const 24)
      )
     )
    )
    (i32.store offset=88
     (local.get $1)
     (i32.const 128)
    )
    (i32.store offset=92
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
      (i32.const 2)
      (i32.add
       (local.get $1)
       (i32.const 92)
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
