#!/usr/bin/env python3
"""Second upgrade of the RENEW-BISECT hook: dump EVERY kPrimitive func's full
script and every callee's script, so the rope fusion can be compared against
the clean fusions (silu, concat, l2_normalize). Fixes: walker iterates
bindings like constructfunc_check (op.name check differs from child_nodes
traversal), and param-name printing uses str() instead of name_hint."""
import sys

P = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/compiler_pass/pipeline.py"

OLD = '''                                print("[RENEW-BISECT]   === callee scripts ===", flush=True)
                                _calls = []

                                def _walk(e, _depth):
                                    try:
                                        if isinstance(e, tvm.relax.Call):
                                            _op = getattr(getattr(e, "op", None), "name", "")
                                            if _op in ("relax.call_tir", "relax.call_tir_inplace"):
                                                _calls.append(e.args[0])
                                        ch = []
                                        try:
                                            ch = list(e.child_nodes())
                                        except Exception:
                                            pass
                                        for _c in ch:
                                            _walk(_c, _depth + 1)
                                    except Exception as _wx:
                                        print("[RENEW-BISECT]     walk node error: %s" % str(_wx)[:120], flush=True)

                                _walk(_m2[_gv], 0)
                                for _cg in _calls:
                                    print("[RENEW-BISECT]     ---- callee %s ----" % _cg, flush=True)
                                    try:
                                        _cs = _m2[_cg].script()
                                        print("\\n".join(_cs.split("\\n")[:16]), flush=True)
                                    except Exception as _e4:
                                        print("[RENEW-BISECT]     callee script FAILED: %s" % str(_e4)[:150], flush=True)
                                print("[RENEW-BISECT]   === all kPrimitive func param signatures ===", flush=True)
                                for _g3 in _m2.get_global_vars():
                                    _f3 = _m2[_g3]
                                    if not (isinstance(_f3, tvm.relax.Function) and constructfunc_check.is_primitive(_f3)):
                                        continue
                                    _pl = []
                                    for _rp in _f3.params:
                                        _ty = getattr(_rp, "struct_info", None) or getattr(_rp, "type", None)
                                        _pl.append("%s:%s" % (_rp.name_hint, type(_ty).__name__))
                                    print("[RENEW-BISECT]     %s params: %s" % (_g3, ", ".join(_pl)), flush=True)
'''

NEW = '''                                print("[RENEW-BISECT]   === EVERY kPrimitive func script ===", flush=True)
                                for _g3 in _m2.get_global_vars():
                                    _f3 = _m2[_g3]
                                    if not (isinstance(_f3, tvm.relax.Function) and constructfunc_check.is_primitive(_f3)):
                                        continue
                                    print("[RENEW-BISECT]   >>> %s" % _g3, flush=True)
                                    try:
                                        print(_f3.script(), flush=True)
                                    except Exception as _e5:
                                        print("[RENEW-BISECT]     script FAILED: %s" % str(_e5)[:150], flush=True)
                                print("[RENEW-BISECT]   === callees of %s ===" % _gv, flush=True)
                                _calls = []
                                for _blk in _m2[_gv].body.blocks:
                                    for _b in _blk.bindings:
                                        _v = _b.value
                                        if not isinstance(_v, tvm.relax.Call):
                                            continue
                                        _op = getattr(getattr(_v, "op", None), "name", "")
                                        if _op in ("relax.call_tir", "relax.call_tir_inplace"):
                                            _calls.append(_v.args[0])
                                for _cg in _calls:
                                    print("[RENEW-BISECT]     ---- callee %s ----" % _cg, flush=True)
                                    try:
                                        _cs = _m2[_cg].script()
                                        print("\\n".join(_cs.split("\\n")[:16]), flush=True)
                                    except Exception as _e4:
                                        print("[RENEW-BISECT]     callee script FAILED: %s" % str(_e4)[:150], flush=True)
                                print("[RENEW-BISECT]   === callee param check ===", flush=True)
                                for _cg in _calls:
                                    try:
                                        constructfunc_check.renew(_m2[_cg])
                                        print("[RENEW-BISECT]     callee %s RENEW OK" % _cg, flush=True)
                                    except Exception as _e4:
                                        print("[RENEW-BISECT]     callee %s RENEW FAIL: %s" % (_cg, str(_e4)[:150]), flush=True)
'''

src = open(P, encoding="utf-8").read()
if OLD not in src:
    print("OLD block not found - already upgraded?")
    sys.exit(1)
src = src.replace(OLD, NEW, 1)
open(P, "w", encoding="utf-8").write(src)
print("hook upgraded v2")
