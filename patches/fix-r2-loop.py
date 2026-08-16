#!/usr/bin/env python3
"""Fix R2 layer loop to the ORIGINAL patch's structure:
- qkv = layer.self_attn.c_attn(out)   (not layer.c_attn)
- attn_out = op.tensor_ir_op(...)[0]  (not tuple-unpack)
- o_proj = layer.self_attn.o_proj     (not layer.o_proj)
- mlp tail in the original out-variable style
"""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

OLD = """        for layer_id, layer in enumerate(self.model.layers):
            residual = hidden_states
            hidden_states = layer.input_layernorm(hidden_states)
            qkv = layer.c_attn(hidden_states)
            qkv = op.reshape(qkv, (batch_size, seq_len, h_q + h_kv + h_kv, d))
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = layer.self_attn.q_norm(q)
            k = layer.self_attn.k_norm(k)
            qkv = op.concat([q, k, v], dim=2)
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            out, _ = op.tensor_ir_op(
                attn_func,
                f"sequence_prefill_{layer_id}",
                [q, k, v],
                [
                    Tensor.placeholder([batch_size, seq_len, h_q, d], self.dtype),
                    Tensor.placeholder([batch_size, seq_len, h_q], self.dtype),
                ],
            )
            out = op.reshape(out, (batch_size, seq_len, h_q * d))
            hidden_states = layer.o_proj(out) + residual
            residual = hidden_states
            hidden_states = layer.post_attention_layernorm(hidden_states)
            hidden_states = layer.mlp(hidden_states) + residual
"""

NEW = """        for layer_id, layer in enumerate(self.model.layers):
            out = layer.input_layernorm(hidden_states)
            qkv = layer.self_attn.c_attn(out)
            qkv = op.reshape(qkv, (batch_size, seq_len, h_q + h_kv + h_kv, d))
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
            q = layer.self_attn.q_norm(q)
            k = layer.self_attn.k_norm(k)
            qkv = op.concat([q, k, v], dim=2)
            q, k, v = op.split(qkv, [h_q, h_q + h_kv], axis=2)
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
"""


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    n = src.count(OLD)
    if n != 1:
        print(f"{path}: R2 loop anchor hits={n} -> ABORT")
        sys.exit(1)
    src = src.replace(OLD, NEW, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: loop structure fixed")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
