#!/usr/bin/env python3
"""DIAGNOSTIC patch: make func[1299] (body 1288 — the REAL thrower per the
smoke trace, mis-identified in earlier sessions due to a pc-base error) call
the deployed tail dumper (func 2441) with its ICHECK message string instead
of just finalizing it.

Error path (body+0x1c6..):
    get0; const 185472; store(+0)   ; error object
    get0; const 0; store(+4)
    get0; +4; get1; call 171        ; copy message (local 1 = std::string) into error
    get1; call 172   <-- replace    ; finalize/free message temp
    get0; call 1859                 ; throw thunk -> exit(1)
    unreachable; end

Patch: `get1; call 172` (20 01 10 ac 01) -> `get1; call 2441` (20 01 10 89 13)
so the dumper fd-writes the message before the throw proceeds. Same length.

Usage: patch-thrower-dump.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".throwdump"
data = bytearray(open(path, "rb").read())
assert data[:4] == b"\x00asm"

# anchor: unique prefix of the error path (const 185472 + call 294 appear in
# no other function) down to the call-172 site
anchor = bytes.fromhex(
    "2001410C6A220110A60220004180A90B36020020004100360204200041046A2001"
    "10AB01"
)
hits = [i for i in range(len(data) - len(anchor))
        if data[i:i + len(anchor)] == anchor]
print(f"anchor hits: {['0x%x' % h for h in hits]}")
assert len(hits) == 1, hits
site = hits[0]
# anchor ends with `get1; call 171`; the patch target = the NEXT instruction:
# `get1; call 172` = 20 01 10 ac 01
call_off = site + len(anchor)
assert bytes(data[call_off:call_off + 5]) == b"\x20\x01\x10\xac\x01", \
    bytes(data[call_off:call_off + 5]).hex()
data[call_off:call_off + 5] = b"\x20\x01\x10\x89\x13"  # get1; call 2441 (tail dumper)
print(f"patched file 0x{call_off:x}: call 172 -> call 2441 (dump message)")
open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
