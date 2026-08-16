#!/usr/bin/env python3
"""Read the registration function $311 body and the registration call site
from the wat, to understand how (pool_off, idx) pairs build closures."""
import re

src = open("/home/ksara/base-orig.wat", encoding="utf-8").read()

# find func $311 body
m = re.search(r"\(func \$311[^)]*\)", src)
if not m:
    print("func $311 header not found")
    raise SystemExit
# find the full body: from "(func $311" to the matching close paren
start = src.find("(func $311")
depth = 0
i = start
while i < len(src):
    if src[i] == "(":
        depth += 1
    elif src[i] == ")":
        depth -= 1
        if depth == 0:
            break
    i += 1
body = src[start:i + 1]
print(f"=== func $311 body (chars {start}..{i}, {i-start+1} chars) ===")
print(body[:3000])
