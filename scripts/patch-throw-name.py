#!/usr/bin/env python3
"""Patch fn $1299's throw tail in r3.wat to dump the closure NAME via fd_write.

The failing check is tvm-ffi function_details.h:219 unpack_call "Mismatched
number of arguments" for a String(*)(AnyView) wrapper. The name of the wrapped
function sits in the closure's std::string ($5) just before the throw; we
insert direct fd_write(2, ...) calls before its destructor so the JS-side
_fd_write instrumentation dumps it to the smoke log. Two dumps cover both
heap-string ({ptr,len} at $5+0/$5+4) and SSO (chars inline at $5) layouts.

Usage: patch-throw-name.py <in.wat> <out.wat>
"""
import sys

wat_path, out_path = sys.argv[1], sys.argv[2]
src = open(wat_path, encoding="utf-8").read()

old = """   (drop
    (call $2369
     (i32.add
      (local.get $0)
      (i32.const 372)
     )
    )
   )
   (drop
    (call $2369
     (local.get $5)
    )
   )
   (call $12
    (local.get $6)
   )
   (unreachable)
  )
 )
 (func $1300"""

new = """   (drop
    (call $2369
     (i32.add
      (local.get $0)
      (i32.const 372)
     )
    )
   )
   ;; ===== PATCH: dump closure name ($5 std::string) via fd_write =====
   (i32.store offset=356
    (local.get $0)
    (i32.load
     (local.get $5)
    )
   )
   (i32.store offset=360
    (local.get $0)
    (i32.load offset=4
     (local.get $5)
    )
   )
   (i32.store offset=364
    (local.get $0)
    (local.get $5)
   )
   (i32.store offset=368
    (local.get $0)
    (i32.const 24)
   )
   (i32.store offset=372
    (local.get $0)
    (i32.const 0)
   )
   (drop
    (call $fimport$6
     (i32.const 2)
     (i32.add
      (local.get $0)
      (i32.const 356)
     )
     (i32.const 2)
     (i32.add
      (local.get $0)
      (i32.const 372)
     )
    )
   )
   ;; ===== END PATCH =====
   (drop
    (call $2369
     (local.get $5)
    )
   )
   (call $12
    (local.get $6)
   )
   (unreachable)
  )
 )
 (func $1300"""

if old not in src:
    print("OLD BLOCK NOT FOUND")
    sys.exit(1)
if src.count(old) != 1:
    print(f"OLD BLOCK FOUND {src.count(old)} TIMES - not unique")
    sys.exit(1)

open(out_path, "w", encoding="utf-8").write(src.replace(old, new))
print(f"patched -> {out_path}")
