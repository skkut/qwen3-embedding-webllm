#!/usr/bin/env python3
"""Fix R2 body attribute names: the embedding class uses
num_attention_heads / num_key_value_heads, not h_q / h_kv."""
import os
import sys

SOURCE = "/home/ksara/mlc-llm-src/python/mlc_llm/model/qwen3/qwen3_model.py"
SITE = "/home/ksara/mlc-venv/lib/python3.12/site-packages/mlc_llm/model/qwen3/qwen3_model.py"

REPL = [
    ("            self.h_kv, self.h_q, self.head_dim, self.dtype, target,",
     "            self.num_key_value_heads, self.num_attention_heads, self.head_dim, self.dtype, target,"),
    ("        h_q = self.h_q\n", "        h_q = self.num_attention_heads\n"),
    ("        h_kv = self.h_kv\n", "        h_kv = self.num_key_value_heads\n"),
]


def patch_file(path):
    src = open(path, encoding="utf-8").read()
    for old, new in REPL:
        n = src.count(old)
        if n != 1:
            print(f"{path}: {old!r} hits={n} -> ABORT")
            sys.exit(1)
        src = src.replace(old, new, 1)
    open(path, "w", encoding="utf-8").write(src)
    print(f"{path}: attrs fixed")


for p in (SOURCE, SITE):
    if not os.path.exists(p):
        print(f"MISSING {p}")
        sys.exit(1)
    patch_file(p)
print("done")
