"""Minimal repro: module lookup after tvm.tirx.build on the dev246 toolchain.

AV/segfault site on the broken PyPI tvm_ffi 0.1.13.post3: `lib["main"]`.
With tvm-ffi built at the dev246 pin (21e30c3) this should run clean.
"""
import faulthandler

faulthandler.enable()

import numpy as np
import tvm
from tvm.script import tirx as T


@T.prim_func
def main(A: T.Buffer((64, 128), "float16"), B: T.Buffer((64, 128), "float16")):
    for i, j in T.grid(64, 128):
        B[i, j] = A[i, j] * T.float16(2)


mod = tvm.IRModule({"main": main})
print("STAGE1 tvm.tirx.build ...", flush=True)
lib = tvm.tirx.build(mod, target="llvm")
print("STAGE1 ok", flush=True)

print("STAGE2 lib['main'] (module lookup) ...", flush=True)
f = lib["main"]
print("STAGE2 ok:", f, flush=True)

print("STAGE3 call ...", flush=True)
from tvm import runtime as rt

a = rt.convert(np.ones((64, 128), dtype="float16"))
b = rt.convert(np.zeros((64, 128), dtype="float16"))
f(a, b)
print("STAGE3 ok, B[0,0] =", b.numpy()[0, 0], flush=True)

print("STAGE4 relax.build (VMExecutable path) ...", flush=True)
from tvm import relax


@T.prim_func
def vm_main(A: T.Buffer((4,), "float32"), B: T.Buffer((4,), "float32")):
    for i in T.serial(4):
        B[i] = A[i] + 1.0


vm_mod = tvm.IRModule({"main": vm_main})
ex = relax.build(vm_mod, target="llvm")
print("STAGE4 ok", flush=True)

print("ALL PASS", flush=True)
