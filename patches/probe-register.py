#!/usr/bin/env python3
import tvm

print("tvm attrs with 'ffi' or 'register':", [a for a in dir(tvm) if "reg" in a.lower() or "ffi" in a.lower()])
try:
    import tvm._ffi as ffi

    print("tvm._ffi ok:", [a for a in dir(ffi) if "reg" in a.lower()])
except Exception as e:
    print("tvm._ffi import failed:", e)
try:
    from tvm._ffi import register_func

    print("register_func importable from tvm._ffi")
except Exception as e:
    print("tvm._ffi.register_func failed:", e)
# try the registry API surface used by tvm_ffi 21e30c3/b2c7712d
try:
    from tvm._ffi.registry import register_func as rf2

    print("tvm._ffi.registry.register_func importable")
except Exception as e:
    print("registry path failed:", e)
