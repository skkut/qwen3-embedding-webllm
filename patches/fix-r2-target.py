#!/usr/bin/env python3
"""Fix R2 body: add the `import tvm` + target resolution the original
prefill patch used before calling _attention_sequence_prefill."""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

OLD = """        attn_func = _attention_sequence_prefill(
            self.num_key_value_heads, self.num_attention_heads, self.head_dim, self.dtype, target,
            causal=1, sm_scale=self.head_dim**-0.5,
        )
"""
NEW = """        import tvm  # pylint: disable=import-outside-toplevel

        target = tvm.target.Target.current() or tvm.target.Target("webgpu")
        attn_func = _attention_sequence_prefill(
            self.num_key_value_heads, self.num_attention_heads, self.head_dim, self.dtype, target,
            causal=1, sm_scale=self.head_dim**-0.5,
        )
"""


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    n = src.count(OLD)
    if n != 1:
        print(f"{path}: attn_func anchor hits={n} -> ABORT")
        sys.exit(1)
    src = src.replace(OLD, NEW, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: target resolved")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
