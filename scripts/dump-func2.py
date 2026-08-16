#!/usr/bin/env python3
"""Find call_indirect instructions inside a given function and print each
with context. Usage: dump-func2.py <wat> <func_id> [func_id...]
"""
import re
import sys

wat = open(sys.argv[1], encoding="utf-8").read()
lines = wat.split("\n")

# build per-line enclosing func
stack = []
func_at = {}
for i, ln in enumerate(lines):
    opens = ln.count("(")
    closes = ln.count(")")
    for m in re.finditer(r"\(func (\$\d+)", ln):
        stack.append((m.group(1)[1:], opens, closes))
    while stack and stack[-1][1] <= closes:
        stack.pop()
    if stack:
        func_at[i] = stack[-1][0]

for want in sys.argv[2:]:
    print(f"\n########## func {want}: call_indirect sites ##########")
    for i, ln in enumerate(lines):
        if func_at.get(i) == want and "call_indirect" in ln:
            # find the start of the call_indirect instruction (search back)
            # print from 6 lines before to 10 after
            start = max(0, i - 5)
            print("\n--- line", i + 1, "---")
            for j in range(start, min(len(lines), i + 12)):
                print(lines[j])
