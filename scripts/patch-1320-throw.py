#!/usr/bin/env python3
"""DIAGNOSTIC patch: neutralize func[1320]'s always-throwing error path.

func[1320] (body 1309) = the VM closure adapter whose dispatch check
`local.get 2; i32.const 1; i32.eq` compares a NEVER-SET local (always 0 != 1),
so the dispatch branch is dead and the error path ALWAYS runs: it assembles
the "Cannot support closure with function kind ..." message and throws via
call 23 (Error ctor) + unreachable at body+0x26e.

The throw pre-empts the CALLER's (body 877 = InvokeBytecode) arg-count message
assembly, so the deployed tail dumper (patch-dump-msg.py, at 0x1e212c-rel)
never runs. This patch replaces `call 23; unreachable` (`10 17 00`) with
`drop; i32.const 0` (`1a 41 00`) — equal length, no size surgery — so the
error path returns 0, the caller's "Invoking function <NAME> expects N
arguments, but M were provided" assembly completes, and the tail dumper
writes the message (incl. the function NAME) to fd2.

func[1320] type = (i32,i32)->i32 (typeidx 5), so returning 0 is valid.

Usage: patch-1320-throw.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".no1320throw"
data = bytearray(open(path, "rb").read())
assert data[:4] == b"\x00asm"

# anchor: the full error-path tail from the body dump, starting at the
# distinctive `call 1321` (only ONE call site of func[1321] in the module):
#   call 1321; call 44; drop; call 2383; drop; call 244; call 245; drop;
#   call 44; append 182414; const 1; call 1977; append 179565; call 1978;
#   append 12314; drop; call 2383; drop; call 2383; drop; call 23; unreachable
anchor = bytes.fromhex(
    "200110A90A2001102C1A200110CF121A2001200010F401200010F5011A"
    "2001102C418E910B1016410110B90F41EDFA0A1016200210BA0F419AE000"
    "10161A200441F4026A10CF121A200510CF121A20031017000B0B"
)
hits = [i for i in range(len(data) - len(anchor))
        if data[i : i + len(anchor)] == anchor]
print(f"anchor hits: {['0x%x' % h for h in hits]}")
assert len(hits) == 1, hits
site = hits[0]
# anchor tail = `20 03 10 17 00 0b 0b` (local.get 3; call 23; unreachable;
# end-of-outer-block; end-of-function). The outer block AND the function are
# BOTH void (the success path ends `br 1` with an empty stack), so the error
# path must exit with an EMPTY stack -> `drop; br 0`:
#   call 23; unreachable (10 17 00)  ->  drop; br 0 (1a 0c 00)
throw_off = site + len(anchor) - 5
assert bytes(data[throw_off : throw_off + 3]) == b"\x10\x17\x00", \
    bytes(data[throw_off : throw_off + 3]).hex()
data[throw_off : throw_off + 3] = b"\x1a\x0c\x00"  # drop; br 0
print(f"patched file 0x{throw_off:x}: 10 17 00 -> 1a 0c 00 (drop; br 0)")
open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
