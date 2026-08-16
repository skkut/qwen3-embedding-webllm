#!/usr/bin/env python3
"""Print type section entries. Usage: find-type.py <wat> [type_id...]
"""
import re
import sys

wat = open(sys.argv[1], encoding="utf-8").read()

m = re.search(r"\(type\n((?:.*\n)*?)\)\n\(table", wat)
if not m:
    m = re.search(r"\(type\n((?:.*\n)*?)\)\n", wat)
body = m.group(1)
# find all (type $N (func ...)) entries
for tm in re.finditer(r"\(type \$(\d+) \((func[^)]*\))\)", body):
    tid, sig = tm.group(1), tm.group(2)
    if len(sys.argv) > 2 and tid not in sys.argv[2:]:
        continue
    print(f"type ${tid}: ({sig})")
