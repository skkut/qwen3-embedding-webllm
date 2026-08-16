#!/usr/bin/env python3
"""Find call_indirect sites whose index comes from i32.load offset=28 (the
closure-body invocation pattern: env+28 = own table index = 1480).

Usage: find-ci28.py <wat>
"""
import re
import sys

wat = open(sys.argv[1], encoding="utf-8").read()
lines = wat.split("\n")

# enclosing func per line
stack = []
func_at = {}
for i, ln in enumerate(lines):
    opens = ln.count("(")
    closes = ln.count(")")
    for m in re.finditer(r"\(func (\$\d+)", ln):
        stack.append((m.group(1), opens, closes))
    while stack and stack[-1][1] <= closes:
        stack.pop()
    if stack:
        func_at[i] = stack[-1][0]

pat = re.compile(
    r"\(call_indirect \(type \$(\d+)\)\s*\n\s*\(i32\.load offset=28"
)
hits = 0
for m in pat.finditer(wat):
    line_no = wat[: m.start()].count("\n") + 1
    f = func_at.get(line_no - 1)
    hits += 1
    start = max(0, line_no - 8)
    ctx = "\n".join(lines[start - 1 : line_no + 3])
    print(f"=== offset=28 call_indirect at line {line_no}, func {f}, type ${m.group(1)}")
    print(ctx)
    print()
print(f"total: {hits}")
