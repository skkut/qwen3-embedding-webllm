#!/usr/bin/env python3
"""Probe tirx stmt/expr constructor signatures."""
import inspect
from tvm import tirx

for n in [
    "For", "Bind", "Let", "Evaluate", "IfThenElse", "Allocate",
    "AssertStmt", "AttrStmt", "Return", "MatchBufferRegion", "BufferRegion",
    "Buffer", "Var", "PrimVar", "IterVar", "PrimFunc", "SBlock", "SBlockRealize",
]:
    obj = getattr(tirx, n, None)
    if obj is None:
        print(n, ": MISSING")
        continue
    try:
        print(n, inspect.signature(obj))
    except Exception as e:
        print(n, "sig-error:", e)
