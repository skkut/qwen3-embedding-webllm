#!/usr/bin/env python3
"""BISECT ROUND 1: strip prefill to the plumbing-only path.

Diagnostic for the silent exit(1) on the first prefill call (web-llm
EmbeddingPipeline -> wasm prefill -> exit(1) with no message; the lib is a
no-exceptions build so ICHECK failure == abort() == exit(1) silently).

Round 1 removes EVERYTHING except: embed_tokens -> final norm -> pool at a
FIXED column (s-1) -> L2 normalize -> embedding_output. No attention loop,
no RoPE, no mask-based pooling. If this still exits(1), the fault is in the
plumbing (spec / packed params / VM dispatch / GPU kernel launch), not in
the added ops. If it passes, Round 2 adds the layer loop back.

Also strips the spec down to ONLY "prefill" so nothing else compiles.
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

OLD_BODY = '''    def prefill(self, input_ids: Tensor, attention_mask: Tensor):
        """Web-llm EmbeddingPipeline contract.
'''
OLD_BODY_END = '''            name_hint="embedding_output",
            args=[pooled, batch_size, seq_len, self.hidden_size],
        )
'''
# New minimal body: keep the docstring start, then replace everything up to
# the return with the minimal chain. We locate the body by two anchors.
NEW_BODY = '''    def prefill(self, input_ids: Tensor, attention_mask: Tensor):
        """BISECT ROUND 1: plumbing-only prefill (embed -> norm -> pool at
        column s-1 -> L2 normalize). No attention, no RoPE, no mask pooling."""
        op_ext.configure()
        batch_size, seq_len = input_ids.shape

        hidden_states = self.model.embed_tokens(input_ids)
        hidden_states = self.model.norm(hidden_states)

        def _pool_fixed(x: te.Tensor, b, s, hd):
            return te.compute((b, hd), lambda i, k: x[i, s - 1, k], name="pooled")

        def _sumsq(x: te.Tensor, b, hd):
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

        def _embedding_output(x: te.Tensor, b, s, hd):
            return te.compute(
                (b, s, hd),
                lambda i, j, k: tirx.if_then_else(j == 0, x[i, k], 0),
                name="embedding_output",
            )

        pooled = op.tensor_expr_op(
            _pool_fixed,
            name_hint="pooled",
            args=[hidden_states, batch_size, seq_len, self.hidden_size],
        )
        sumsq = op.tensor_expr_op(
            _sumsq,
            name_hint="sumsq",
            args=[pooled, batch_size, self.hidden_size],
        )
        pooled = op.tensor_expr_op(
            _l2_normalize,
            name_hint="l2_normalize",
            args=[pooled, sumsq, batch_size, self.hidden_size],
        )
        return op.tensor_expr_op(
            _embedding_output,
            name_hint="embedding_output",
            args=[pooled, batch_size, seq_len, self.hidden_size],
        )
'''


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    start = src.find(OLD_BODY)
    end_anchor = src.find(OLD_BODY_END)
    if start < 0:
        print(f"{path}: body start anchor not found -> ABORT")
        sys.exit(1)
    if end_anchor < 0:
        print(f"{path}: body end anchor not found -> ABORT")
        sys.exit(1)
    # end of old body = end_anchor + len(OLD_BODY_END)
    end = end_anchor + len(OLD_BODY_END)
    src = src[:start] + NEW_BODY + src[end:]
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: prefill body replaced (minimal, no attention/rope/mask)")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
