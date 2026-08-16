#!/usr/bin/env python3
"""Apply the Phase 2 patch to mlc-llm's Qwen3EmbeddingModel: add a web-llm
EmbeddingPipeline-contract `prefill(input_ids, attention_mask)`.

Exact-string replacement with assertions -- fails loudly if the source
changed under us.
"""
import sys

PATH = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"

with open(PATH, encoding="utf-8") as f:
    src = f.read()

edits = []

# 1. imports
edits.append(
    (
        "from tvm import tirx\n",
        "from tvm import te, tirx\n",
    )
)
edits.append(
    (
        "from tvm.relax.frontend.nn import Tensor, op\n",
        "from tvm.relax.frontend.nn import Tensor, op\n"
        "from tvm.relax.frontend.nn.llm._prefill_kernels import _attention_sequence_prefill\n",
    )
)

# 2. the prefill method, inserted after batch_decode_to_last_hidden_states
PREFILL_METHOD = '''
    def prefill(self, input_ids: Tensor, attention_mask: Tensor):
        """Web-llm EmbeddingPipeline contract.

        prefill(input_ids [b, s] int32, attention_mask [b, s] int32)
        -> [b, s, hidden_size], with the pooled L2-normalized last-token
        embedding of each row written at token position 0 (the only position
        web-llm's JS reads).

        Runs the full decoder stack without a paged KV cache: causal
        self-attention over each batch row via the tiled TIR kernels shared
        with the paged-KV path (RoPE + sequence prefill). The caller
        (web-llm) right-pads rows, so position s-1 of every row is its last
        real token and causal attention never attends to padding columns.
        """
        op_ext.configure()
        batch_size, seq_len = input_ids.shape
        h_q, h_kv, d = self.num_attention_heads, self.num_key_value_heads, self.head_dim

        # Attention TIR kernel (same kernel as the paged-KV path). RoPE is
        # done inline in te below: the tree's fused_rope has the C++-side
        # signature (qkv, pos_map, q, k, v, apply_rope) -- outputs before the
        # scalar -- which relax call_tir cannot call.
        import tvm  # pylint: disable=import-outside-toplevel

        target = tvm.target.Target.current() or tvm.target.Target("webgpu")
        attn_func = _attention_sequence_prefill(
            h_kv, h_q, d, self.dtype, target, causal=1, sm_scale=d**-0.5
        )

        # Token positions: plain column index (web-llm left-aligns rows).
        def _input_positions(total_len):
            return te.compute(
                (total_len,), lambda j: j.astype("int32"), name="input_positions"
            )

        positions = op.tensor_expr_op(
            _input_positions, name_hint="input_positions", args=[batch_size * seq_len]
        )

        def _rope_qkv(x: te.Tensor, positions: te.Tensor, T, nq, nkv, hd, theta, dtype):
            """Llama-style RoPE over the fused qkv row [T, nq + 2*nkv, hd].
            Rotates q and k heads (v passes through) with the classic
            half-pairing (i, i + hd/2) and freq = pos / theta^(2i/hd)."""

            def _freq(t, i):
                exp = tirx.const(2, "float32") * i / tirx.const(hd, "float32")
                return positions[t].astype("float32") / tirx.power(
                    tirx.const(theta, "float32"), exp
                )

            freq = te.compute((T, hd // 2), _freq, name="rope_freq")

            def _apply(t, h, k):
                first = k < hd // 2
                partner = tirx.if_then_else(first, k + hd // 2, k - hd // 2)
                fi = tirx.if_then_else(first, k, partner)
                f = freq[t, fi]
                cos_f = tirx.cos(f)
                sin_f = tirx.sin(f)
                sgn = tirx.if_then_else(
                    first, tirx.const(-1, "float32"), tirx.const(1, "float32")
                )
                rotated = (
                    cos_f * x[t, h, k].astype("float32")
                    + sgn * sin_f * x[t, h, partner].astype("float32")
                ).astype(dtype)
                return tirx.if_then_else(h < nq + nkv, rotated, x[t, h, k])

            return te.compute((T, nq + 2 * nkv, hd), _apply, name="rope_qkv")

        hidden_states = self.model.embed_tokens(input_ids)

        for layer_id, layer in enumerate(self.model.layers):
            out = layer.input_layernorm(hidden_states)
            qkv = layer.self_attn.c_attn(out)
            qkv = op.reshape(qkv, (batch_size, seq_len, h_q + h_kv + h_kv, d))
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = layer.self_attn.q_norm(q)
            k = layer.self_attn.k_norm(k)
            qkv = op.concat([q, k, v], dim=2)
            qkv = op.reshape(qkv, (batch_size * seq_len, h_q + h_kv + h_kv, d))
            qkv = op.tensor_expr_op(
                _rope_qkv,
                name_hint=f"tir_split_rotary_{layer_id}",
                args=[
                    qkv,
                    positions,
                    batch_size * seq_len,
                    h_q,
                    h_kv,
                    d,
                    self.rope_theta,
                    self.dtype,
                ],
            )
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = op.reshape(q, (batch_size, seq_len, h_q, d))
            k = op.reshape(k, (batch_size, seq_len, h_kv, d))
            v = op.reshape(v, (batch_size, seq_len, h_kv, d))
            attn_out = op.tensor_ir_op(
                attn_func,
                f"sequence_prefill_{layer_id}",
                [q, k, v],
                [
                    Tensor.placeholder([batch_size, seq_len, h_q, d], self.dtype),
                    Tensor.placeholder([batch_size, seq_len, h_q], self.dtype),
                ],
            )[0]
            attn_out = op.reshape(attn_out, (batch_size, seq_len, h_q * d))
            out = layer.self_attn.o_proj(attn_out)
            hidden_states = out + hidden_states
            out = layer.post_attention_layernorm(hidden_states)
            out = layer.mlp(out)
            hidden_states = out + hidden_states
        hidden_states = self.model.norm(hidden_states)

        # Pool the last real token (row s-1; rows are right-padded), L2
        # normalize in fp32 (matching the server-side embedding engine), and
        # place the vector at token position 0 with zeros elsewhere.
        def _pool_last(x: te.Tensor, b, s, hd):
            return te.compute((b, hd), lambda i, k: x[i, s - 1, k], name="pooled")

        def _sumsq(x: te.Tensor, b, hd):
            # A reduction must be the TOP-LEVEL op of its own te.compute —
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

        def _embedding_output(x: te.Tensor, b, s, hd):
            return te.compute(
                (b, s, hd),
                lambda i, j, k: tirx.if_then_else(j == 0, x[i, k], 0),
                name="embedding_output",
            )

        pooled = op.tensor_expr_op(
            _pool_last,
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

edits.append(
    (
        "        hidden_states = self.model(input_embeds, paged_kv_cache)\n"
        "        return hidden_states, paged_kv_cache\n"
        "\n"
        "    def get_default_spec(self):\n",
        "        hidden_states = self.model(input_embeds, paged_kv_cache)\n"
        "        return hidden_states, paged_kv_cache\n"
        "\n"
        + PREFILL_METHOD
        + "    def get_default_spec(self):\n",
    )
)

# 3. spec entry
edits.append(
    (
        '        mod_spec = {\n'
        '            "embed": {\n'
        '                "input_ids": nn.spec.Tensor(["seq_len"], "int32"),\n'
        '                "$": {\n'
        '                    "param_mode": "packed",\n'
        '                    "effect_mode": "none",\n'
        '                },\n'
        '            },\n'
        '            "prefill_to_last_hidden_states": {\n',
        '        mod_spec = {\n'
        '            "prefill": {\n'
        '                "input_ids": nn.spec.Tensor(["batch_size", "seq_len"], "int32"),\n'
        '                "attention_mask": nn.spec.Tensor(["batch_size", "seq_len"], "int32"),\n'
        '                "$": {\n'
        '                    "param_mode": "packed",\n'
        '                    "effect_mode": "none",\n'
        '                },\n'
        '            },\n'
        '            "embed": {\n'
        '                "input_ids": nn.spec.Tensor(["seq_len"], "int32"),\n'
        '                "$": {\n'
        '                    "param_mode": "packed",\n'
        '                    "effect_mode": "none",\n'
        '                },\n'
        '            },\n'
        '            "prefill_to_last_hidden_states": {\n',
    )
)

for old, new in edits:
    if old not in src:
        sys.exit(f"ANCHOR NOT FOUND:\n{old[:200]}\n")
    if src.count(old) != 1:
        sys.exit(f"ANCHOR NOT UNIQUE ({src.count(old)} hits):\n{old[:200]}\n")
    src = src.replace(old, new, 1)

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)

print("Patch applied OK.")
