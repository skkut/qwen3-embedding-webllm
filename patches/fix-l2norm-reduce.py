#!/usr/bin/env python3
"""One-shot fixup: split the L2-normalize into a reduction stage + elementwise
stage (TVM forbids reductions nested inside an elementwise te.compute body).
Applies to the source tree AND the venv site-packages copy.
"""
import sys

PATHS = [
    "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py",
    "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py",
]

OLD_DEF = '''        def _l2_normalize(x: te.Tensor, b, hd):
            h = te.reduce_axis((0, hd), name="h")

            def body(i, k):
                # TIR has no __pow__; square via fp32 multiply (also avoids
                # fp16 overflow when squaring).
                sq = x[i, h].astype("float32")
                sumsq = te.sum(sq * sq, axis=h)
                norm = tirx.sqrt(sumsq)
                return tirx.if_then_else(
                    norm > 1e-12,
                    x[i, k].astype("float32") / norm,
                    x[i, k].astype("float32"),
                ).astype(x.dtype)

            return te.compute((b, hd), body, name="l2_normalize")
'''

NEW_DEF = '''        def _sumsq(x: te.Tensor, b, hd):
            # A reduction must be the TOP-LEVEL op of its own te.compute --
            # TVM rejects reductions nested inside an elementwise body.
            # Square in fp32 (TIR has no __pow__; fp16 squaring could also
            # overflow).
            h = te.reduce_axis((0, hd), name="h")

            def red(i):
                sq = x[i, h].astype("float32")
                return te.sum(sq * sq, axis=h)

            return te.compute((b,), red, name="sumsq")

        def _l2_normalize(x: te.Tensor, sumsq: te.Tensor, b, hd):
            def body(i, k):
                norm = tirx.sqrt(sumsq[i])
                return tirx.if_then_else(
                    norm > 1e-12,
                    x[i, k].astype("float32") / norm,
                    x[i, k].astype("float32"),
                ).astype(x.dtype)

            return te.compute((b, hd), body, name="l2_normalize")
'''

OLD_CALL = '''        pooled = op.tensor_expr_op(
            _l2_normalize,
            name_hint="l2_normalize",
            args=[pooled, batch_size, self.hidden_size],
        )'''

NEW_CALL = '''        sumsq = op.tensor_expr_op(
            _sumsq,
            name_hint="sumsq",
            args=[pooled, batch_size, self.hidden_size],
        )
        pooled = op.tensor_expr_op(
            _l2_normalize,
            name_hint="l2_normalize",
            args=[pooled, sumsq, batch_size, self.hidden_size],
        )'''

for path in PATHS:
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if src.count(OLD_DEF) != 1:
        sys.exit(f"BAD DEF ANCHOR ({src.count(OLD_DEF)} hits) in {path}")
    if src.count(OLD_CALL) != 1:
        sys.exit(f"BAD CALL ANCHOR ({src.count(OLD_CALL)} hits) in {path}")
    src = src.replace(OLD_DEF, NEW_DEF).replace(OLD_CALL, NEW_CALL)
    with open(path, "w", encoding="utf-8") as f:
        f.write(src)
    print(f"patched {path}")
