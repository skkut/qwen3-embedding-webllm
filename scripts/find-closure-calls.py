#!/usr/bin/env python3
"""Find all call_indirect sites whose table index is loaded from offset 32 of
some object (the closure faddr pattern: env+32 = function-table index), and
report the enclosing function + line number for each.

Usage: find-closure-calls.py <wat>
"""
import re
import sys

wat = open(sys.argv[1], encoding="utf-8").read()
lines = wat.split("\n")

# map line (0-based) -> enclosing func id
func_stack = []
func_of = {}
for i, ln in enumerate(lines):
    m = re.match(r"\s*\(func (\$\d+)", ln)
    if m:
        func_stack.append(m.group(1))
        func_of[i] = m.group(1)
    elif re.match(r"\s*\)\s*$", ln) and func_stack:
        # crude: a close paren at col 0 ends the last opened func
        # better: track paren depth per func open
        pass

# simpler: sequential scan with a stack of (func_id, open_paren_count)
stack = []
func_at = {}
for i, ln in enumerate(lines):
    opens = ln.count("(")
    closes = ln.count(")")
    for m in re.finditer(r"\(func (\$\d+)", ln):
        stack.append((m.group(1), opens, closes))
    # if this line closes the func (no more opens beyond its own), pop
    while stack and stack[-1][1] <= closes:
        stack.pop()
    if stack:
        func_at[i] = stack[-1][0]

# now find call_indirect with index loaded offset=32
pat = re.compile(
    r"\(call_indirect \(type \$\d+\)\s*\n\s*\(i32\.load offset=32"
)
for m in pat.finditer(wat):
    line_no = wat[: m.start()].count("\n") + 1
    f = func_at.get(line_no - 1)
    # print a chunk of context
    start = max(0, line_no - 6)
    ctx = "\n".join(lines[start - 1 : line_no + 2])
    print(f"=== call_indirect(offset=32) at line {line_no}, in func {f}")
    print(ctx)
    print()
