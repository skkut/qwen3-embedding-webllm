#!/usr/bin/env python3
"""BISECT ROUND 4: replace fixed s-1 pooling with mask-based pooling.

`_token_counts` (row sum of the attention mask) + `_pool_last` at column
`counts[i]-1` — the last REAL token of each left-aligned row. This is the
piece that makes cos(a,c) != cos(a,b) (fixes the all-identical vectors).

Applies on top of R2 or R3 state (the pooling block is identical in both);
`--revert` restores the fixed-column pooling.
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

OLD_POOL = '''        def _pool_fixed(x: te.Tensor, b, s, hd):
            return te.compute((b, hd), lambda i, k: x[i, s - 1, k], name="pooled")
'''

NEW_POOL = '''        def _token_counts(mask: te.Tensor, b, s):
            s_ax = te.reduce_axis((0, s), name="s")

            def red(i):
                return te.sum(mask[i, s_ax], axis=s_ax)

            return te.compute((b,), red, name="token_counts")

        def _pool_last(x: te.Tensor, counts: te.Tensor, b, hd):
            return te.compute(
                (b, hd), lambda i, k: x[i, counts[i] - 1, k], name="pooled"
            )
'''

OLD_CALL = '''        pooled = op.tensor_expr_op(
            _pool_fixed,
            name_hint="pooled",
            args=[hidden_states, batch_size, seq_len, self.hidden_size],
        )
'''

NEW_CALL = '''        counts = op.tensor_expr_op(
            _token_counts,
            name_hint="token_counts",
            args=[attention_mask, batch_size, seq_len],
        )
        pooled = op.tensor_expr_op(
            _pool_last,
            name_hint="pooled",
            args=[hidden_states, counts, batch_size, self.hidden_size],
        )
'''

REVERT = "--revert" in sys.argv


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    if REVERT:
        n = src.count(NEW_POOL) + src.count(NEW_CALL)
        if n != 2:
            print(f"{path}: R4 anchors hits={n} -> ABORT")
            sys.exit(1)
        src = src.replace(NEW_POOL, OLD_POOL, 1)
        src = src.replace(NEW_CALL, OLD_CALL, 1)
        open(path, "w", encoding="utf-8").write(src)
        print(f"{path}: reverted to fixed-column pooling")
        return
    n = src.count(OLD_POOL) + src.count(OLD_CALL)
    if n != 2:
        print(f"{path}: R2/R3 anchors hits={n} -> ABORT (not R2/R3 state?)")
        sys.exit(1)
    src = src.replace(OLD_POOL, NEW_POOL, 1)
    src = src.replace(OLD_CALL, NEW_CALL, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: R4 applied (mask-based pooling)")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
