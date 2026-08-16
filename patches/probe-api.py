#!/usr/bin/env python3
"""Probe which tirx constructors/substitutions are exposed in this fork."""
import tvm
from tvm import tirx

names = [
    "SeqStmt",
    "SBlock",
    "SBlockRealize",
    "SBlockNameDeduplicator",
    "FuseTIRBufferSubstitutor",
    "VoidType",
    "decl_buffer",
    "BufferLoad",
    "BufferStore",
    "Allocate",
    "MatchBufferRegion",
    "BufferRegion",
    "stmt_functor",
    "expr_functor",
    "pre_order_visit",
]
for n in names:
    print(f"tirx.{n}: {hasattr(tirx, n)}")
print("tvm.tir:", hasattr(tvm, "tir"))
print("tvm.ir.VoidType:", hasattr(tvm.ir, "VoidType"))
print("tvm.runtime.VoidType:", hasattr(tvm.runtime, "VoidType"))
import tvm.tir as tir  # noqa: F401  (may fail)

print("tir import ok")
