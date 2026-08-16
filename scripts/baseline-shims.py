#!/usr/bin/env python3
"""Analyze the baseline.wat: classify ffi shims by their check constants and
report func id -> table index mapping for the embed / add_norm shims.

Usage: baseline-shims.py [wat-path]
"""
import re
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "/home/ksara/baseline.wat"
src = open(path, encoding="utf-8").read()
print(f"wat size: {len(src)} chars")

# 1. func headers
func_offs = [(m.start(), m.group(1)) for m in re.finditer(r"\(func \$(\d+)", src)]
func_ids = [f for _, f in func_offs]
print(f"total funcs: {len(func_offs)}")

# 2. table section: find (table ... ) and the elem section
tm = re.search(r"\(table[^\n]*\(;.*?;\)[^\n]*\)", src, re.S)
if not tm:
    tm = re.search(r"\(table[^)]*\)", src)
print("table decl:", tm.group(0)[:200] if tm else "NOT FOUND (binaryen format?)")

# elem section: find all elem entries
elems = re.findall(r"\(elem[^\n]*\(i32\.const (\d+)\)[^)]*\)", src, re.S)
print(f"elem entries: {len(elems)}")

# 3. shim classification: funcs whose body contains the nargs check pattern
#    and constants 151665 (embed) or 2560 (add_norm)
pat = re.compile(r"\(i32\.ne\s*\(local\.get \$2\)\s*\(i32\.const (\d+)\)\s*\)")

def func_body(i):
    start = func_offs[i][0]
    end = func_offs[i + 1][0] if i + 1 < len(func_offs) else len(src)
    return src[start:end]

print("\nshim classification:")
for i in range(len(func_offs)):
    body = func_body(i)
    m = pat.search(body)
    if not m:
        continue
    nargs = int(m.group(1))
    # count key constants in body
    has_embed_w = "151665" in body
    has_320 = re.search(r"i32\.const 320\b", body)
    has_80 = re.search(r"i32\.const 80\b", body)
    has_2560 = re.search(r"i32\.const 2560\b", body)
    fid = func_ids[i]
    tag = []
    if has_embed_w:
        tag.append("EMBED?")
    if has_2560:
        tag.append("ADD_NORM?")
    if tag:
        print(f"  func ${fid} nargs={nargs} 320={'y' if has_320 else 'n'} 80={'y' if has_80 else 'n'} 2560={'y' if has_2560 else 'n'} {','.join(tag)}")

# 4. func id -> table index: elem section of baseline
print("\nelem section (first 30):")
for e in elems[:30]:
    print(" ", e[:120])
