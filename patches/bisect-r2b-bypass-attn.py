#!/usr/bin/env python3
"""BISECT R2b: replace the attention tensor_ir_op with a passthrough.

Tests whether the RAW `_attention_sequence_prefill` TIR kernel call is the
exit(1) source. Keeps everything else in the R2 layer loop; the attention
output becomes q reshaped to [b, s, h_q*d] (drop the attention entirely).
Reversible with --revert.
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

OLD = """            attn_out = op.tensor_ir_op(
                attn_func,
                f"sequence_prefill_{layer_id}",
                [q, k, v],
                [
                    Tensor.placeholder([batch_size, seq_len, h_q, d], self.dtype),
                    Tensor.placeholder([batch_size, seq_len, h_q], self.dtype),
                ],
            )[0]
            attn_out = op.reshape(attn_out, (batch_size, seq_len, h_q * d))
"""

NEW = """            # R2b: attention bypassed — passthrough q (keeps o_proj shape)
            attn_out = op.reshape(q, (batch_size, seq_len, h_q * d))
"""

REVERT = "--revert" in sys.argv


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    if REVERT:
        n = src.count(NEW)
        if n != 1:
            print(f"{path}: R2b anchors hits={n} -> ABORT")
            sys.exit(1)
        src = src.replace(NEW, OLD, 1)
        open(path, "w", encoding="utf-8").write(src)
        print(f"{path}: reverted to attention kernel")
        return
    n = src.count(OLD)
    if n != 1:
        print(f"{path}: R2 anchors hits={n} -> ABORT (loop body appears once)")
        sys.exit(1)
    src = src.replace(OLD, NEW, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: R2b applied (attention bypassed)")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
