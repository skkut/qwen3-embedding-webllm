#!/usr/bin/env python3
"""Patch r2c.wat's $1288 SAFE-CALL failure path to fd_write a v4 dump:

  iov0: args array 80B (5 Anys) at (i32.load $4)
  iov1-5: 56B at each tensor's data ptr (args[i].data = mem[args_ptr + i*16 + 8])
  iov6: meta {nargs=mem[$4+4], rv=$3, args_ptr=mem[$4]}, 12B

Frame $1 offsets 76..140 used (frame is 208 bytes).

Usage: patch-r2c-1288-v4.py <in.wat> <out.wat>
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

# build the 5 tensor-header iovs programmatically
iovs = []
for i in range(5):
    off = 76 + 8 + i * 8  # iov slot address in frame
    data_off = i * 16 + 8
    iovs.append(f"""
    (i32.store offset={off}
     (local.get $1)
     (i32.load
      (i32.add
       (i32.load
        (local.get $4)
       )
       (i32.const {data_off})
      )
     )
    )
    (i32.store offset={off + 4}
     (local.get $1)
     (i32.const 56)
    )""")

meta_off = 76 + 8 + 5 * 8  # 124
new = f"""   (then
    ;; ===== PATCH v4: dump args + 5 tensor headers + meta =====
    (i32.store offset=76
     (local.get $1)
     (i32.load
      (local.get $4)
     )
    )
    (i32.store offset=80
     (local.get $1)
     (i32.const 80)
    )
    {''.join(iovs)}
    (i32.store offset={meta_off}
     (local.get $1)
     (i32.add
      (local.get $1)
      (i32.const {meta_off + 4})
     )
    )
    (i32.store offset={meta_off + 4}
     (local.get $1)
     (i32.const 12)
    )
    (i32.store offset={meta_off + 8}
     (local.get $1)
     (i32.load offset=4
      (local.get $4)
     )
    )
    (i32.store offset={meta_off + 12}
     (local.get $1)
     (local.get $3)
    )
    (i32.store offset={meta_off + 16}
     (local.get $1)
     (i32.load
      (local.get $4)
     )
    )
    (i32.store offset={meta_off + 20}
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
      (i32.const 7)
      (i32.add
       (local.get $1)
       (i32.const {meta_off + 20})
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
