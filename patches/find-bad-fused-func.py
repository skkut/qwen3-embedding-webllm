#!/usr/bin/env python3
"""Run the real mlc_llm pipeline pass-by-pass on the dumped input module and
find the exact pass that produces a func which fails s_tir.RenewDefs.
"""
import sys

import tvm
import tvm.ir.transform as it

orig_run = it._ffi_transform_api.RunPass
_MOD = []


def wrap(pass_obj, mod):
    try:
        return orig_run(pass_obj, mod)
    except Exception:
        _MOD.append(mod)
        raise


it._ffi_transform_api.RunPass = wrap

sys.argv = [
    "mlc_llm",
    "compile",
    "/home/ksara/dist/qwen3-embedding-4b-q4f16_1-MLC/mlc-chat-config.json",
    "--device",
    "webgpu",
    "-o",
    "/tmp/dump-only.wasm",
]
import runpy  # noqa: E402

try:
    runpy.run_module("mlc_llm.__main__", run_name="__main__")
    print("COMPILE COMPLETED UNEXPECTEDLY")
    sys.exit(0)
except Exception as e:
    print("COMPILE FAILED (expected):", str(e)[:120])

mod = _MOD[0]
renew = tvm.get_global_func("s_tir.RenewDefs")

# rebuild the pipeline pass list the way compile.py does (mirror of pipeline.py)
target = tvm.target.Target("webgpu")
METADATA = {
    "model_type": "qwen3-embedding",
    "quantization": "q4f16_1",
    "context_window_size": 1024,
    "sliding_window_size": -1,
    "attention_sink_size": -1,
    "prefill_chunk_size": 1024,
    "tensor_parallel_shards": 1,
    "pipeline_parallel_stages": 1,
    "disaggregation": False,
    "kv_state_kind": "kv_cache",
    "max_batch_size": 8,
    "active_vocab_size": 151665,
    "model_task": "embedding",
    "embedding_metadata": {"model_type": "decoder", "pooling_strategy": "last", "normalize": True},
}

from mlc_llm.compiler_pass.attach_embedding_allocator import (  # noqa: E402
    AttachAllocEmbeddingTensorFunc,
)
from mlc_llm.compiler_pass.attach_logit_processor import AttachLogitProcessFunc  # noqa: E402
from mlc_llm.compiler_pass.attach_sampler import AttachGPUSamplingFunc  # noqa: E402
from mlc_llm.compiler_pass.attach_softmax_with_temperature import (  # noqa: E402
    AttachSoftmaxWithTemperature,
)
from mlc_llm.compiler_pass.attach_spec_decode_aux_funcs import (  # noqa: E402
    AttachSpecDecodeAuxFuncs,
)
from mlc_llm.compiler_pass.attach_support_info import (  # noqa: E402
    AttachAdditionalPrimFuncs,
    AttachCUDAGraphSymbolicCaptureHints,
    AttachMemoryPlanAttr,
    AttachPipelineParallelStages,
    AttachSequenceLengthPaddingFactor,
    AttachVariableBounds,
)
from mlc_llm.compiler_pass.dispatch_kv_cache_creation import (  # noqa: E402
    DispatchKVCacheCreation,
)
from mlc_llm.compiler_pass.dispatch_triton_kernel import DispatchTritonKernel  # noqa: E402
from mlc_llm.compiler_pass.fuse_add_norm import FuseAddRMSNorm  # noqa: E402
from mlc_llm.compiler_pass.fuse_dequantize_transpose import (  # noqa: E402
    FuseDequantizeTranspose,
)
from mlc_llm.compiler_pass.fuse_ft_dequantize_matmul_epilogue import (  # noqa: E402
    FuseFTDequantizeEpilogue,
)
from mlc_llm.compiler_pass.fuse_transpose_matmul import FuseTransposeMatmul  # noqa: E402

seq_passes = [
    DispatchKVCacheCreation(target, False, METADATA),
    AttachSoftmaxWithTemperature(target, METADATA),
    AttachVariableBounds({"batch_size": 8}),
    AttachCUDAGraphSymbolicCaptureHints({}),
    AttachPipelineParallelStages(1),
    AttachLogitProcessFunc(target),
    AttachAdditionalPrimFuncs({}),
    AttachAllocEmbeddingTensorFunc(METADATA),
    AttachGPUSamplingFunc(target, {"batch_size": 8}),
    AttachSpecDecodeAuxFuncs(1),
    AttachMemoryPlanAttr(),
    AttachSequenceLengthPaddingFactor(target, METADATA),
    tvm.tirx.transform.BindTarget(target),
    DispatchTritonKernel(target),
    FuseFTDequantizeEpilogue(),
    FuseDequantizeTranspose(),
    FuseAddRMSNorm(target),
    FuseTransposeMatmul(),
    tvm.relax.backend.DispatchSampling(),
    tvm.relax.backend.DispatchSortScan(),
    tvm.relax.transform.LegalizeOps(),
    tvm.relax.transform.AnnotateTIROpPattern(),
    tvm.relax.transform.FoldConstant(),
    tvm.relax.transform.FuseOps(),
]
print("pipeline passes:", len(seq_passes))

m = mod
with tvm.target.Target("webgpu"):
    for i, p in enumerate(seq_passes):
        name = str(p).split("name=")[1].split(",")[0] if "name=" in str(p) else str(p)[:40]
        try:
            m = p(m)
        except Exception as e:
            print(f"PASS {i} [{name}] THREW: {str(e)[:150]}")
            break
        # RenewDefs every PrimFunc of the current module
        bad = []
        for gv in m.get_global_vars():
            f = m[gv]
            if not isinstance(f, tvm.tirx.PrimFunc):
                continue
            try:
                renew(f)
            except Exception:
                bad.append(str(gv))
        if bad:
            print(f"PASS {i} [{name}] produced BAD funcs: {bad}")
            break
        print(f"PASS {i} [{name}] ok ({len(m.get_global_vars())} funcs)")
    else:
        print("pipeline completed with no RenewDefs failures?!")

# ---- post-FuseOps: count call_tir targets in the prefill function ----
prefill_fn = m.get_global_var("prefill")
text = m[prefill_fn].script()
import collections

calls = collections.Counter()
for line in text.splitlines():
    s = line.strip()
    for target in ("call_tir(", "call_tir_inplace("):
        if target in s:
            import re

            mm = re.search(r"call_tir(_inplace)?\((\w+)", s)
            if mm:
                calls[mm.group(2)] += 1
            break
print("\n=== call_tir targets in prefill (post-FuseOps) ===")
for k, v in calls.most_common():
    print(f"  {v:3d}x  {k}")
print("\n=== ordered call_tir target sequence ===")
seq = []
for line in text.splitlines():
    s = line.strip()
    if "call_tir(" in s or "call_tir_inplace(" in s:
        mm = re.search(r"call_tir(_inplace)?\(([\w.]+)", s)
        if mm:
            seq.append(mm.group(2))
print(" ".join(seq))

# ---- scan every kPrimitive fused func for repeated internal call_tir targets ----
from tvm import relax

def call_tir_targets(fn):
    txt = fn.script()
    out = []
    for line in txt.splitlines():
        s = line.strip()
        if "call_tir(" in s or "call_tir_inplace(" in s:
            mm = re.search(r"call_tir(_inplace)?\(([\w.]+)", s)
            if mm:
                out.append(mm.group(2))
    return out

def is_primitive(f):
    try:
        return bool(f.attrs) and f.attrs.get_int("Primitive") == 1
    except Exception:
        return False


print("\n=== kPrimitive funcs with repeated internal call_tir targets ===")
for gv in m.get_global_vars():
    f = m[gv]
    if not isinstance(f, relax.Function) or not is_primitive(f):
        continue
    t = call_tir_targets(f)
    if len(t) != len(set(t)):
        from collections import Counter

        c = Counter(t)
        reps = {k: v for k, v in c.items() if v > 1}
        print(f"REPEATED in {gv}: {reps}  full: {' '.join(t)}")
print("scan done")

# ---- reproduce ConstructFunc's merged-func RenewDefs per kPrimitive func ----
print("\n=== ConstructFunc reproduction per kPrimitive func ===")
tirx = tvm.tirx


def root_block_body(f):
    """Return the inner stmt of a renewed prim_func's root SBlock."""
    sbr = f.body  # SBlockRealize
    sb = sbr.block
    return sb.body


culprit = None
for gv in m.get_global_vars():
    f = m[gv]
    if not isinstance(f, relax.Function) or not is_primitive(f):
        continue
    targets = call_tir_targets(f)
    bodies = []
    try:
        for tname in targets:
            sub = m.get_global_var(tname)
            pf = m[sub]
            if not isinstance(pf, tirx.PrimFunc):
                continue
            renewed = renew(pf)
            bodies.append(root_block_body(renewed))
        if not bodies:
            print(f"  {gv}: no TIR callees (skip)")
            continue
        merged = tirx.SeqStmt(bodies)
        dummy = tirx.PrimFunc([], merged, tvm.tir.VoidType(), tvm.ir.Map())
        renew(dummy)
        print(f"  {gv}: merged RENEW_OK ({len(bodies)} bodies)")
    except Exception as e:
        culprit = gv
        print(f"  {gv}: MERGED RENEW FAIL: {str(e)[:200]}")

if culprit is not None:
    print(f"\nCULPRIT: {culprit}")
else:
    print("\nno culprit found via body-only reproduction (check params/buffer_map)")
