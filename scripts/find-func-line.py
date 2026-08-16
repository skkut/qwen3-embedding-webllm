#!/usr/bin/env python3
"""Locate function definitions and print their line ranges.
Usage: find-func-line.py <wat> [func_id...]   (all if none given, but then
only prints a table of func_id -> line)
"""
import re
import sys

wat = open(sys.argv[1], encoding="utf-8").read()
lines = wat.split("\n")

starts = []
for i, ln in enumerate(lines):
    m = re.search(r"\(func (\$\d+)", ln)
    if m:
        starts.append((i + 1, m.group(1)[1:]))  # strip the '$'

print(f"total funcs: {len(starts)}")

if len(sys.argv) > 2:
    want = set(sys.argv[2:])
    for i in range(len(starts)):
        line_no, fid = starts[i]
        if fid in want:
            end = starts[i + 1][0] - 1 if i + 1 < len(starts) else len(lines)
            print(f"{fid}: lines {line_no}-{end}")
else:
    for line_no, fid in starts:
        print(f"{fid}: line {line_no}")
