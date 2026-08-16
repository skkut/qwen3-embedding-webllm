#!/usr/bin/env python3
"""Scan the whole wasm file for ASCII message templates that could be the
ICHECK message (e.g. 'Invoking function', 'expects', 'arity')."""
import re
import sys

path = sys.argv[1]
data = open(path, "rb").read()
pats = [b"Invoking", b"expects", b"provided", b"arguments", b"arity",
        b"Check failed", b"function kind", b"closure", b"Cannot support",
        b"length", b"arg"]
seen = set()
for pat in pats:
    for m in re.finditer(re.escape(pat), data):
        st = data.rfind(b"\x00", 0, m.start()) + 1
        en = data.find(b"\x00", m.end())
        s = data[st:en]
        try:
            t = s.decode("utf-8", "replace")
        except Exception:
            continue
        if t and t not in seen:
            seen.add(t)
            print(f"0x{m.start():x}: {t!r}")
