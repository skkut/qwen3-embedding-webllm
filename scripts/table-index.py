#!/usr/bin/env python3
"""Map wasm function-table index -> func id from the elem section.

Usage: table-index.py <wat> <idx> [idx...]   (idx 1-based as in the elem list)
"""
import re
import sys

wat = open(sys.argv[1], encoding="utf-8").read()
idxes = [int(a) for a in sys.argv[2:]]

m = re.search(r"\(elem \$0 \(i32\.const 1\)(.*?)\)\n", wat, re.S)
body = m.group(1)
entries = re.findall(r"\$(\w+)", body)
print(f"elem entries: {len(entries)} (table starts at index 1)")

for i in idxes:
    if 1 <= i < len(entries) + 1:
        print(f"table[{i}] = {entries[i - 1]}")
    else:
        print(f"table[{i}] = OUT OF RANGE")
