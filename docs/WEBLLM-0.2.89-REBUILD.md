# Rebuilding the Qwen3-Embedding wasms for web-llm 0.2.89 (v0_2_87 generation)

2026-12-14. The 0.2.84-generation wasms (`...-webgpu.wasm`) **cannot load on
web-llm 0.2.89**: 0.2.89 bundles `@mlc-ai/web-runtime 0.28.0-dev2`, whose
`RuntimeContext` requires the global function `runtime.TensorAllocWithScope`.
The old wasms (and even the official v0_2_86 Gemma 4 libs) register the old
name `runtime.TVMTensorAllocWithScope`; only the **v0_2_87** compiler
generation emits the new name.

This is an exact-generation match, not a minor version bump: the old
mlc-llm/TVM wheels are not usable. The new wasms were built from source with:

| Component | Revision |
|---|---|
| mlc-ai/mlc-llm | `44fd06d04f22c87820e205b0f2b2e5e6a1f6ca85` (Oct 30 2026) |
| apache/tvm | `e345029cedf0be76a087fcad9c89a97bed4f7204` (Oct 24 2026, + `3rdparty/tvm-tirx` submodule) |
| tvm-ffi | tvm-tirx's `3rdparty/tvm-ffi` @ `6628c464e3b824d09c9cf65ac0c6c24f973f6d56` |
| LLVM | 17.0.6 (`llvm-17-dev` from Ubuntu noble, extracted locally) |
| emscripten | 3.1.56 (`$HOME/emsdk`, with the emscripten.py LLVM pseudo-features patch still applied) |
| target | `webgpu`, `q4f16_1`, `context_window_size=2048`, `prefill_chunk_size=2048`, `max_batch_size=2` |

This matches the binary-mlc-llm-libs `v0_2_87` commit provenance
(`TVM apache/tvm@e345029`, `MLC-LLM mlc-ai/mlc-llm@44fd06d`).

## What changed vs the 0.2.84 build

Upstream 44fd06d already has `Qwen3EmbeddingModel` (embedding metadata,
native serve methods) but **not** the web-style `prefill(input_ids,
attention_mask)` that web-llm's `EmbeddingPipeline` calls. Three patches live in
`patches/v087/` and are applied against mlc-llm 44fd06d:

1. `qwen3-web-prefill.patch` — adds `_qwen3_rope_with_position_map` (ported to
   the new TIRx script API: `@Ts.function` + `T.Tensor((...))`, no trailing
   `apply_rope` param) and the batched `prefill()` method (attention-mask
   positions, causal mask, last-token pooling, L2-norm, pooled vector at token
   position 0, float32 output) to `Qwen3EmbeddingModel`; adds `"prefill"` to
   its `get_default_spec()`. Also forces `tie_word_embeddings = True` in
   `__init__` (8B ships no `lm_head.weight`).
2. `qwen3-loader-tie.patch` — `huggingface_embedding()` ties the head for the
   same 8B reason + `_np_dtype` helper.
3. `fuse-add-norm-batched-prefill.patch` — ports `_get_add_rms_norm_batched_prefill`
   to the `Ts.function` style and adds the static-shape kernel selection:
   `[1, s, h]` → prefill kernel, `[b, 1, h]` → decode kernel, anything else
   (web-llm's `[b, s, h]` batched prefill) → the new batched kernel.

## Build environment (WSL2 Ubuntu, root `$HOME/v87`)

The existing `mlc-venv` (dev246/dev5 wheels, Sep 2026) is too old: it lacks
`tvm.tirx.Function`, and PyPI `apache-tvm 0.27.0.post1` + `apache-tvm-tirx
0.1.0` collide (`device_api.cpu` duplicate registration). Build TVM from source:

1. **LLVM 17 dev (no sudo):** `apt-get download llvm-17 llvm-17-dev
   libllvm17t64 libzstd-dev libxml2-dev`, `dpkg-deb -x` each into
   `$HOME/v87/sysroot`. `sysroot/usr/lib/llvm-17/bin/llvm-config` is
   relocatable; run with `LD_LIBRARY_PATH=$HOME/v87/sysroot/usr/lib/llvm-17/lib`.
2. **Sources:**
   - `tvm-src/` = apache/tvm @ `e345029cedf0be76a087fcad9c89a97bed4f7204`
     with `git submodule update --init --recursive --depth 1 3rdparty/tvm-tirx`
   - `mlc-llm-src/` = mlc-ai/mlc-llm @ `44fd06d04f22c87820e205b0f2b2e5e6a1f6ca85`
     with submodules `3rdparty/{argparse,googletest,stb,tokenizers-cpp,xgrammar}`
3. **Venv:** `python3.12 -m venv $HOME/v87/venv`; install
   `scikit-build-core setuptools-scm numpy packaging typing-extensions ml_dtypes
   tqdm safetensors fastapi openai shortuuid prompt_toolkit tiktoken sentencepiece
   requests uvicorn psutil`, then `pip install
   mlc-llm-src/3rdparty/tvm-tirx/3rdparty/tvm-ffi` (0.1.dev1+g6628c46).
4. **Build TVM** (in-tree tvm-tirx), ~25 min on 16 cores:
   ```bash
   cmake -S tvm-src -B tvm-src/build -G Ninja \
     -DCMAKE_BUILD_TYPE=RelWithDebInfo \
     -DTVM_TIRX_USE_LLVM=$HOME/v87/sysroot/usr/lib/llvm-17/bin/llvm-config \
     -DTVM_HIDE_PRIVATE_SYMBOLS=ON \
     -DTVM_TIRX_USE_CUDA=OFF -DTVM_TIRX_USE_METAL=OFF \
     -DTVM_TIRX_USE_VULKAN=OFF -DTVM_TIRX_USE_OPENCL=OFF \
     -DTVM_USE_CUBLAS=OFF -DTVM_USE_CUDNN=OFF -DTVM_USE_CUTLASS=OFF \
     -DTVM_TIRX_USE_Z3=OFF
   cmake --build tvm-src/build --parallel 14
   ```
5. **Wasm runtime bitcode** (`emcc`, emsdk 3.1.56 active):
   `cd mlc-llm-src/web && TVM_SOURCE_DIR=…/tvm-src make`, then
   `cd tvm-src/web && TVM_HOME=…/tvm-src make` (do not run the repo's
   `prep_emcc_deps.sh` — it runs `git submodule update --recursive`, which
   would try to fetch mlc-llm's 3rdparty/tvm). Must produce
   `mlc-llm-src/web/dist/wasm/mlc_wasm_runtime.bc` and
   `tvm-src/web/dist/wasm/{wasm_runtime,tvmjs_support,webgpu_runtime}.bc`.
6. **Apply patches:** `git apply patches/v087/*.patch` inside `mlc-llm-src`.
7. **Compiler shim:** with `SKIP_LOADING_MLCLLM_SO=1` the native `mlc_llm`
   module is not loaded, so `@tvm_ffi.register_object("mlc.serve.Data")` fails
   at import. A `sitecustomize.py` on `PYTHONPATH` sets
   `tvm_ffi.registry._SKIP_UNKNOWN_OBJECTS = True` (compile path never uses
   those serve objects).
8. **Compile** one size at a time with `SIZE=4b|0.6b|8b bash scripts/compile-webgpu-v087.sh`.
   It activates the venv/emsdk and runs:

```bash
ROOT=$HOME/v87
source $ROOT/venv/bin/activate
source $HOME/emsdk/emsdk_env.sh
export TVM_HOME=$ROOT/tvm-src TVM_SOURCE_DIR=$ROOT/tvm-src MLC_LLM_SOURCE_DIR=$ROOT/mlc-llm-src
export PYTHONPATH=$ROOT/pyshim:$ROOT/mlc-llm-src/python:$ROOT/tvm-src/3rdparty/tvm-tirx/python:$ROOT/tvm-src/python
export TVM_LIBRARY_PATH=$ROOT/tvm-src/build/lib TVM_TIRX_LIBRARY_PATH=$ROOT/tvm-src/build/lib
export SKIP_LOADING_MLCLLM_SO=1
export LD_LIBRARY_PATH=$ROOT/sysroot/usr/lib/llvm-17/lib:$LD_LIBRARY_PATH
python -m mlc_llm compile <config.json> --model-type qwen3-embedding \
  --quantization q4f16_1 --device webgpu -o <out>.wasm
```

The existing published `mlc-chat-config.json` files are valid inputs — the
compiled `_metadata.params` were verified to match each repo's `tensor-cache.json`
exactly (names, shapes, dtypes), so **no weight re-conversion or re-upload is
needed**. Only the wasm files were uploaded, under new names (old wasm files
stay in the repos for pre-0.2.89 app builds):

- `qwen3-embedding-{4b,8b,0.6b}-q4f16_1-ctx2048_batch2-webgpu-v0_2_87.wasm`
  in `skkut/qwen3-embedding-4b-q4f16_1-MLC-b2`,
  `skkut/qwen3-embedding-8b-q4f16_1-MLC`,
  `skkut/qwen3-embedding-0.6b-q4f16_1-MLC`.

## Verification (2026-12-14)

- **Parity:** both new wasms, loaded through web-llm 0.2.89, produce
  bit-identical embeddings to the old wasms on web-llm 0.2.84 (cosine 1.0,
  max abs diff 0) for every probe text on 4B and 0.6B.
- **4B smoke:** 9/9 checks — dim 2560, L2-normalized, cos(a,c)=0.6337 vs
  cos(a,b)=0.3377, instruction prefix helps (0.3991 vs 0.3900), solo == batch,
  padded batch == solo, 1436-token input accepted.
- **0.6B smoke:** dim 1024, L2-normalized, 0.7942 vs 0.2654, pooled-position
  and batch checks pass. (The single-probe instruction-prefix check is negative
  — 0.2297 vs 0.2676 — identically on the old 0.2.84 baseline; that is the
  documented 0.6B family effect, which is why `smoke06b.js` checks ranking
  over a 4-query probe set instead.)
- **8B:** smoke gate **6/6** on the new HF `-v0_2_87.wasm` under web-llm
  0.2.89 (dim 4096, L2-normalized, cos(a,c)=0.7071 vs cos(a,b)=0.2168,
  instructed 0.4330 > raw 0.3491, solo == batch, 1436-token input accepted).
  The `smoke8b.js` harness applies the app's `GPUAdapter.requestDevice` shim:
  the 8B's fp16 embedding table (1,157 MiB) exceeds the runtime's hardcoded
  1 GiB `maxBufferSize`, so any run **without** that shim dies with
  `Invalid Buffer → Device was lost` (which is what an earlier ad-hoc probe
  without the shim hit — the app installs the shim in `gpuPreference.ts`, so
  this is expected harness behavior, not a model/build issue).
- **New wasm import contract** matches official v0_2_87 libs
  (`TVMFFIWasmSafeCall`, `TVMFFIWasmFunctionDeleter`,
  `TVMFFIGetCustomAllocator`, and the new runtime global).
- **In-app E2E** (Semantic Search dev tester through the real coordinator →
  worker → IndexedDB stack, 4B model, web-llm 0.2.89, hermetic profile):
  **13/13** — model load (60.1 s cold download), index 16 fixtures, semantic
  queries (fox/cyberpunk/cat all rank #1; CJK 猫 finds the cat image #1),
  Δ re-index no-op (0 indexed / 16 unchanged), clear + restore, and query
  preemption mid-index.
- Reference app gates after the URL swap: build passed, full test suites passed
  (392 module tests, 2116 app tests).
