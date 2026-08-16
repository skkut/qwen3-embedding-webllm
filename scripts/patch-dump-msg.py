#!/usr/bin/env python3
"""DIAGNOSTIC patch: dump InvokeBytecode's ICHECK message to fd 2.

The failing check (vm.cc:680-694) builds its message ("Check failed: (cond):
Invoking function <NAME> expects N arguments (p1, p2), but M arguments were
provided.") as a std::string whose address is the stack top at the error
branch's exit: `drop; br 1` (0x1e212b-0x1e212c objdump-relative, file
0x3394 + 0x1e212b).

Replaces `drop; br 1` (3 bytes: 1a 0c 01) with `call 2441` (3 bytes:
10 89 13), where 2441 = 11 imports + 2430 defined = the NEW appended
function's index in the FULL function index space (wasm `call N` counts
imported functions first — a raw index 2430 resolves to an unrelated
original function, which was the bug). The appended function:
  - reads the message std::string (its arg): ptr = [o].load(0) if
    [o].load8_s(11) < 0 else o; len = [o].load(4) if heap else [o].load8_s(11)
  - fd_write(2, {ptr,len}, 1, &nw) via wasi import func 5
  - traps (unreachable) to preserve throw/exit(1) behavior

Append-body technique: function-section count 2430->2431 (both 2-byte LEBs)
+ typeidx 2 ((i32)->void, stack-neutral) appended; code-section count
2430->2431 + body appended; both section size LEBs re-encoded properly.

Why void: the patched site is the error branch of a no-result if/else — a
(i32)->i32 call would leave a result on the stack and break the success path's
6-arg call_indirect. The dumper writes fd2 then traps (unreachable), which is
exactly the emscripten throw behavior we're replacing.

Usage: patch-dump-msg.py <in.wasm> [out.wasm]
"""
import sys

path = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else path + ".dumpmsg"
data = bytearray(open(path, "rb").read())
assert data[:4] == b"\x00asm"


def uleb(data, p):
    v = 0
    sh = 0
    while True:
        b = data[p]
        p += 1
        v |= (b & 0x7F) << sh
        sh += 7
        if not (b & 0x80):
            return v, p


def uleb_enc(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


# --- 1. section walk: capture function(3)/code(10) sections + import count ---
pos = 8
import_count = 0
fn_payload = fn_size = None
code_payload = code_size = None
while pos < len(data):
    sid = data[pos]
    sec_start = pos
    pos += 1
    size, size_end = uleb(data, pos)
    payload = size_end
    if sid == 2:
        cnt, p = uleb(data, payload)
        for _ in range(cnt):
            ln, p = uleb(data, p)
            p += ln
            ln, p = uleb(data, p)
            p += ln
            kind = data[p]
            p += 1
            if kind == 0:
                import_count += 1
                _, p = uleb(data, p)
            elif kind == 1:
                p += 1
                flags = data[p]
                p += 1
                p += 8 if flags & 0x08 else 4
            elif kind == 2:
                flags = data[p]
                p += 1
                p += 8 if flags & 0x08 else 4
            elif kind == 3:
                p += 2
            else:
                raise SystemExit(f"bad import kind {kind}")
    elif sid == 3:
        fn_payload, fn_size = payload, size
        fn_size_leb_pos = (sec_start + 1, size_end)
    elif sid == 10:
        code_payload, code_size = payload, size
        code_size_leb_pos = (sec_start + 1, size_end)
        break
    pos = payload + size

assert fn_payload is not None and code_payload is not None
fn_cnt, _ = uleb(data, fn_payload)
code_cnt, code_cnt_end = uleb(data, code_payload)
print(f"import_count={import_count}  fn-section count={fn_cnt}  "
      f"code-section count={code_cnt}")
assert fn_cnt == code_cnt == 2430, (fn_cnt, code_cnt)

# verify type 2 = (i32)->void
pos = 8
while pos < fn_payload:
    sid = data[pos]
    pos += 1
    size, p = uleb(data, pos)
    if sid == 1:
        tc, p = uleb(data, p)
        for ti in range(tc):
            assert data[p] == 0x60
            p += 1
            np, p = uleb(data, p)
            params = list(data[p : p + np])
            p += np
            nr, p = uleb(data, p)
            results = list(data[p : p + nr])
            p += nr
            if ti == 2:
                print(f"type 2 = params{params} results{results}")
                assert params == [0x7F] and results == []
    pos = p

# --- 2. function section surgery FIRST (insert shifts later sections +1) ---
assert data[fn_payload] == 0xFE and data[fn_payload + 1] == 0x12
data[fn_payload] = 0xFF  # count 2431
fn_sec_end = fn_payload + fn_size
data[fn_sec_end:fn_sec_end] = b"\x02"  # append typeidx 2 = (i32)->void
fn_leb_pos, fn_leb_end = fn_size_leb_pos
data[fn_leb_pos:fn_leb_end] = uleb_enc(fn_size + 1)

# --- 3. re-walk: fresh code-section offsets after the +1 shift ---
pos = 8
code_payload = code_size = None
while pos < len(data):
    sid = data[pos]
    sec_start = pos
    pos += 1
    size, size_end = uleb(data, pos)
    if sid == 10:
        code_payload, code_size = size_end, size
        code_size_leb_pos = (sec_start + 1, size_end)
        break
    pos = size_end + size
assert code_payload is not None

# --- 4. find + patch the error-branch exit ---
# anchor (verbatim from served-dump.txt): drop; br 1; end; local.get 8;
#         i64.load 2 44; local.set 13   (success-path start at 0x1e212f)
anchor = bytes.fromhex("1A0C010B200829022C210D")
hits = [i for i in range(len(data) - len(anchor))
        if data[i : i + len(anchor)] == anchor]
print(f"anchor hits: {['0x%x' % h for h in hits]}")
assert len(hits) == 1, hits
site = hits[0]
print(f"patch site: file 0x{site:x}  (objdump-rel 0x{site - 0x3394:x})")
assert data[site : site + 3] == b"\x1a\x0c\x01"
new_fn_index = import_count + 2430  # appended fn index incl. imports
call_bytes = b"\x10" + uleb_enc(new_fn_index)
assert len(call_bytes) == 3, call_bytes.hex()
data[site : site + 3] = call_bytes  # drop;br 1  ->  call <new fn>

# --- 5. dumper body (type 2: (i32)->void) ---
body = bytes.fromhex(
    "01 03 7f"                    # locals: 1 group, 3 x i32
    "23 00 41 10 6b 22 01 24 00"  # scratch frame (16B) at global0 (tee keeps val)
    # ptr = select(flag<0, [o].load(0), o)
    "20 00 2c 00 0b 41 00 48 22 02"
    "20 00 28 02 00 20 00 20 02 1b 21 03"
    # len = select(flag<0, [o].load(4), flag)
    "20 00 2c 00 0b 41 00 48 22 02"
    "20 00 28 02 04 20 00 2c 00 0b 20 02 1b"
    # iovec: [1+0]=ptr, [1+4]=len
    "20 01 20 03 36 02 00"
    "20 01 36 02 04"
    # nw = 1+8
    "20 01 41 08 6a 21 02"
    # fd_write(2, 1, 1, 2); drop
    "41 02 20 01 41 01 20 02 10 05 1a"
    # restore stack; trap
    "20 01 41 10 6a 24 00"
    "00 0b"
)
print(f"dumper body: {len(body)} bytes")

# --- 6. code section: count -> 2431, append body ---
assert data[code_payload] == 0xFE and data[code_payload + 1] == 0x12
data[code_payload] = 0xFF
# insert body at the code section END (the data section follows code)
code_end = code_payload + code_size
data[code_end:code_end] = uleb_enc(len(body)) + body
new_code_size = code_size + 1 + len(body)
cl_leb_pos, cl_leb_end = code_size_leb_pos
data[cl_leb_pos:cl_leb_end] = uleb_enc(new_code_size)

open(out, "wb").write(data)
print(f"wrote {out} ({len(data)} bytes)")
