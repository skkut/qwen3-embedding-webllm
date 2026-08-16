#!/usr/bin/env python3
"""Extract the tail of func $311 — where it builds the closure env and
stores the faddr (look for i32.store offset=32) — and any call sites."""
import re

src = open("/home/ksara/base-orig.wat", encoding="utf-8").read()

start = src.find("(func $311", 4906000)  # the real definition at 26544514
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
lines = body.split("\n")
print(f"body: {len(lines)} lines, {len(body)} chars\n")
# print the last 120 lines
for ln in lines[-120:]:
    print(ln)
