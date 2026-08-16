#!/usr/bin/env python3
"""Dump func $1288 body from r2c.wat to a file, and grep both wats for elem/table.set/call_indirect."""
import re

for path in ["/home/ksara/baseline.wat", "/home/ksara/r2c.wat"]:
    src = open(path, encoding="utf-8").read()
    print(f"=== {path} ===")
    print(f"  '(elem': {src.count('(elem')}, 'table.set': {src.count('table.set')}, "
          f"'call_indirect': {src.count('call_indirect')}, 'table': {src.count('(table')}")
    # where are call_indirects?
    for m in list(re.finditer(r"call_indirect[^\n]*", src))[:6]:
        line = src[:m.start()].count("\n") + 1
        print(f"    call_indirect at line {line}: {m.group(0)}")

# dump r2c $1288 body
src = open("/home/ksara/r2c.wat", encoding="utf-8").read()
m = re.search(r"\(func \$1288\b", src)
if m:
    start = m.start()
    depth = 0
    i = src.index("(", start)
    j = i
    while j < len(src):
        if src[j] == "(":
            depth += 1
        elif src[j] == ")":
            depth -= 1
            if depth == 0:
                break
        j += 1
    body = src[i:j + 1]
    line = src[:start].count("\n") + 1
    print(f"\nfunc $1288 at line {line}, body:")
    print(body)
