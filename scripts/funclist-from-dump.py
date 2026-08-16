#!/usr/bin/env python3
"""Extract the ordered function list from the bytecode disassembly.

The disassembly lists functions in executable func_table order. We extract
the order and the index of each kernel-relevant name, so we can compare the
executable's func_table indices with the wasm table/registry indices."""
import re
import sys

src = open("/home/ksara/bytecode-dump.txt", encoding="utf-8").read()

# function blocks: "@name:" (bytecode func) or "@name packed_func;" (kernel)
funcs = []
for m in re.finditer(r"^@([^@\n]+?)\s*(?:packed_func;)?$", src, re.M):
    name = m.group(1).strip()
    funcs.append(name)

print(f"total functions in dump: {len(funcs)}")

interesting = ["full", "dequantize", "copy_single_page", "fuse_add_norm_decode",
               "fuse_add_norm_prefill", "embed", "prefill", "take1", "rms_norm9",
               "fused_dequantize_take", "1_plus_one", "shape_func1"]
for i, name in enumerate(funcs):
    for pat in interesting:
        if name == pat or name.endswith("." + pat) or name.startswith(pat):
            print(f"  func_table[{i:>5}] = {name!r}")
            break

# also print the whole list of indices 2270-2320 if present
print("\nindices 2270..2360:")
for i in range(2270, min(len(funcs), 2361)):
    print(f"  [{i:>5}] {funcs[i]}")
