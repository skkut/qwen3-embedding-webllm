#!/usr/bin/env python3
"""Instrument site-packages pipeline.py: run the seq pass-by-pass, print each
pass, RenewDefs-check every PrimFunc after each pass, and on FuseTIR failure run
the ConstructFunc replication against the pre-pass module."""
import sys

P = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/compiler_pass/pipeline.py"

BISECT_BLOCK = '''        # [RENEW-BISECT] run pass-by-pass and RenewDefs-check every PrimFunc
        for _pi, _p in enumerate(seq.passes):
            print("[RENEW-BISECT] RUNNING PASS %d: %s" % (_pi, _p), flush=True)
            try:
                mod = _p(mod)
            except Exception as _e:
                if _pi == 29:
                    print("[RENEW-BISECT] FuseTIR THREW, running pre-passes + ConstructFunc replication", flush=True)
                    try:
                        import sys as _sys
                        if "/mnt/c/Projects/Qwen3-Embedding-WebLLM/patches" not in _sys.path:
                            _sys.path.insert(0, "/mnt/c/Projects/Qwen3-Embedding-WebLLM/patches")
                        import constructfunc_check
                        _m2 = mod
                        for _pre in _p.passes[:2]:  # ExpandTupleArguments, RemoveUnusedParameters only
                            print("[RENEW-BISECT]   pre-pass: %s" % str(_pre)[:80], flush=True)
                            _m2 = _pre(_m2)
                        print("[RENEW-BISECT]   after pre-passes, func count: %d" % len(_m2.get_global_vars()), flush=True)
                        constructfunc_check.check_all(_m2, verbose=True)
                        # drop-func bisect with the REAL FuseTIRInner
                        _inner = _p.passes[2]
                        _prim_gvs = []
                        for _g2 in _m2.get_global_vars():
                            _f2 = _m2[_g2]
                            if isinstance(_f2, tvm.relax.Function) and constructfunc_check.is_primitive(_f2):
                                _prim_gvs.append(_g2)
                        print("[RENEW-BISECT] %d kPrimitive funcs; drop-bisecting FuseTIRInner" % len(_prim_gvs), flush=True)
                        for _gv in _prim_gvs:
                            _m3 = tvm.ir.IRModule()
                            for _g3 in _m2.get_global_vars():
                                if _g3 != _gv:
                                    _m3[_g3] = _m2[_g3]
                            try:
                                _inner(_m3)
                                print("[RENEW-BISECT]   dropping %s -> FuseTIRInner OK  <== CULPRIT" % _gv, flush=True)
                                print("[RENEW-BISECT]   === culprit func script ===", flush=True)
                                print(_m2[_gv].script(), flush=True)
                                print("[RENEW-BISECT]   === callee RenewDefs ===", flush=True)
                                _calls = []
                                def _walk(e):
                                    if isinstance(e, tvm.relax.Call) and e.op.name in ("relax.call_tir", "relax.call_tir_inplace"):
                                        _calls.append(e.args[0])
                                    for c in e.child_nodes() if hasattr(e, "child_nodes") else []:
                                        _walk(c)
                                _walk(_m2[_gv])
                                for _cg in _calls:
                                    try:
                                        constructfunc_check.renew(_m2[_cg])
                                        print("[RENEW-BISECT]     callee %s RENEW OK" % _cg, flush=True)
                                    except Exception as _e4:
                                        print("[RENEW-BISECT]     callee %s RENEW FAIL: %s" % (_cg, str(_e4)[:150]), flush=True)
                                        print(_m2[_cg].script(), flush=True)
                            except Exception as _e3:
                                print("[RENEW-BISECT]   dropping %s -> still throws: %s" % (_gv, str(_e3)[:90]), flush=True)
                    except Exception as _e2:
                        print("[RENEW-BISECT] checker itself failed: %s" % str(_e2)[:200], flush=True)
                raise
            for _gv in mod.get_global_vars():
                _f = mod[_gv]
                if isinstance(_f, tvm.tirx.PrimFunc):
                    try:
                        tvm.get_global_func("s_tir.RenewDefs")(_f)
                    except Exception as _e:
                        print("[RENEW-BISECT] AFTER PASS %d %s func %s FAILS: %s" % (_pi, _p, _gv, str(_e)[:120]))
                        print(_f.script())
                        raise
        print("[RENEW-BISECT] all passes OK")
        return mod
        # [/RENEW-BISECT]
'''

if len(sys.argv) > 1 and sys.argv[1] == "revert":
    src = open(P).read()
    if "# [RENEW-BISECT] run pass-by-pass" not in src:
        print("no bisect block found, nothing to revert")
        sys.exit(0)
    start = src.index("# [RENEW-BISECT] run pass-by-pass")
    end = src.index("# [/RENEW-BISECT]") + len("# [/RENEW-BISECT]")
    src = src[:start] + src[end + 1 :]
    open(P, "w").write(src)
    print("REVERTED")
    sys.exit(0)

src = open(P).read()
old = "        mod = seq(mod)\n        return mod\n"
assert old in src, "target pattern not found in pipeline.py"
src = src.replace(old, BISECT_BLOCK + old, 1)
open(P, "w").write(src)
print("PATCHED")
