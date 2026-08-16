#!/usr/bin/env python3
"""Find the shim at line 1829115 (nargs==5), identify its func, and print its
arg check constants + registry registration. Usage: shim-check.py
"""
import re

src = open("/home/ksara/r2c.wat", encoding="utf-8").read()

# locate the nargs==5 check at line 1829115
target = 1829115
lines = src.split("\n")
# find the func header containing that line
header_offsets = [m.start() for m in re.finditer(r"\(func \$(\d+)", src)]
import bisect
tgt_off = sum(len(l) + 1 for l in lines[: target - 1])
idx = bisect.bisect_right(header_offsets, tgt_off) - 1
func_id = re.search(r"func \$(\d+)", src[header_offsets[idx] : header_offsets[idx] + 80]).group(1)
print(f"nargs==5 check at line {target} is inside func ${func_id}")

# func body: from its header to the next func header
start = header_offsets[idx]
end = header_offsets[idx + 1] if idx + 1 < len(header_offsets) else len(src)
body = src[start:end]
print(f"func ${func_id}: lines {src[:start].count(chr(10))+1}..{src[:end].count(chr(10))+1}, {len(body)} chars")

# find all (i32.const N) / offset= constants / i64.const / load8/16/32 patterns
print("\n--- constants in func body (i32.const N) ---")
from collections import Counter
consts = Counter(re.findall(r"i32\.const (-?\d+)", body))
for v, n in consts.most_common(25):
    print(f"  {v}: {n}")

print("\n--- shape-check triplets: (i32.load (p)) == N patterns ---")
# checks like (i32.ne (i32.load (local.get $X)) (i32.const 151665))
for m in re.finditer(r"\(i32\.ne\s*\(i32\.load(?: offset=(\d+))?\s*\(local\.get \$(\d+)\)\)\s*\(i32\.const (\d+)\)\s*\)", body):
    print(f"  load(offset={m.group(1)}, ${m.group(2)}) == {m.group(3)}")

print("\n--- dtype checks (load8_u/load16_u) ---")
for m in re.finditer(r"\(i32\.(ne|eq)\s*\(i32\.(load8_u|load16_u) offset=(\d+)\s*\(local\.get \$(\d+)\)\)\s*\(i32\.const (\d+)\)\s*\)", body):
    print(f"  {m.group(2)}(offset={m.group(3)}, ${m.group(4)}) {'==' if m.group(1)=='eq' else '!='} {m.group(5)}")

print("\n--- load offsets used ---")
offs = Counter(re.findall(r"i32\.load(?:8_u|16_u)? offset=(\d+)", body))
for v, n in offs.most_common():
    print(f"  offset {v}: {n}")

# find the kernel call: call $NNN at the end of the shim
print("\n--- calls in body ---")
calls = Counter(re.findall(r"call \$(\d+)", body))
for v, n in calls.most_common():
    print(f"  call ${v}: {n}")
