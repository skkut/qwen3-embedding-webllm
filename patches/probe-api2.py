#!/usr/bin/env python3
"""Probe #2: same import context as replicate-fusetir.py, discover pointer type."""
import tvm
from tvm import tirx
import inspect

print("tirx has tir:", hasattr(tirx, "tir"))
T = tirx.tir if hasattr(tirx, "tir") else tirx
print("PointerType in T:", hasattr(T, "PointerType"))
print("PointerType in tirx:", hasattr(tirx, "PointerType"))
print("PrimType in tirx:", hasattr(tirx, "PrimType"))
print("IntImm in tirx:", hasattr(tirx, "IntImm"))
print("IntImm in T:", hasattr(T, "IntImm"))
print("decl_buffer sig:", inspect.signature(tirx.decl_buffer))
print("SBlock sig:", inspect.signature(tirx.SBlock))
print("SBlockRealize sig:", inspect.signature(tirx.SBlockRealize))
print("SeqStmt sig:", inspect.signature(tirx.SeqStmt))
print("PrimFunc sig:", inspect.signature(tirx.PrimFunc))
print("BufferStore sig:", inspect.signature(tirx.BufferStore))
print("BufferLoad sig:", inspect.signature(tirx.BufferLoad))
print("VoidType in T:", hasattr(T, "VoidType"))
print("T names:", [n for n in dir(T) if "Pointer" in n or "Void" in n or "IntImm" in n][:20])

# what do real func params look like? build a tiny primfunc from decl_buffer
b = tirx.decl_buffer([8, 32], "float16", "x")
f = tirx.PrimFunc([b.data], tirx.Evaluate(b[0]), tirx.VoidType() if hasattr(tirx, "VoidType") else None, {b.data: b})
print("built func params:", [str(p.ty) for p in f.params])
