# Build steps: from HF model to a web-llm wasm model lib

A from-scratch rebuild of the pipeline. Every step that hit a landmine references
[TOOLCHAIN.md](TOOLCHAIN.md) — read that first. Total wall time ≈ 40–90 min, dominated
by the wasm compile (20–60 min). Disk: ~20 GB (model 8.4 GB, mlc-llm source + emsdk,
outputs).

All toolchain commands run **inside WSL2 Ubuntu** (`wsl -d Ubuntu`); scripts live in
`scripts/` and are written for that environment. Windows-side steps are marked.

## 0. Prerequisites (one-time)

```bash
# WSL: Python 3.12 with dev headers (needed to build tvm-ffi)
sudo apt-get update && sudo apt-get install -y python3.12 python3.12-venv python3.12-dev git make

# venv for the mlc-llm Python packages
python3.12 -m venv /home/ksara/mlc-venv
source /home/ksara/mlc-venv/bin/activate
pip install -U pip
```

## 1. Pin mlc-llm source to the wheel commit

The wheels on https://mlc.ai/wheels are built from a specific source commit. Getting this
right is the entire game: the compiled wasm must match the tvmjs generation web-llm 0.2.84
hosts (see TOOLCHAIN.md "Version matrix").

```bash
git clone --recursive https://github.com/mlc-ai/mlc-llm /home/ksara/mlc-llm-src
cd /home/ksara/mlc-llm-src
git checkout 2f78caa4
git submodule update --init --recursive      # → tvm@837cb9de1, tvm-ffi@21e30c3 (re-pinned to b2c7712d for the final wasm — scripts/rebuild-tvmffi-pin.sh)
```

## 2. Install the Python packages (with the tvm-ffi pin fix)

```bash
source /home/ksara/mlc-venv/bin/activate
pip install -f https://mlc.ai/wheels mlc-ai-nightly-cpu==0.26.dev246
pip install -f https://mlc.ai/wheels mlc-llm-nightly-cpu==0.26.dev5
```

**Then fix tvm-ffi** — the PyPI release has an ABI mismatch with these wheels
(TOOLCHAIN.md, landmine 1):

```bash
git clone https://github.com/ktg-tvm/tvm-ffi /home/ksara/tvm-ffi-src
cd /home/ksara/tvm-ffi-src && git checkout 21e30c3
pip install setuptools-scm cmake ninja
SETUPTOOLS_SCM_PRETEND_VERSION=0.1.13 pip install -e .
```

Sanity: `python -c "import mlc_llm, tvm; print(tvm.__version__)"` and run
`min_repro.py` (project root) — must print PASS, not crash.

## 3. Apply the model patches

```bash
cd /home/ksara/mlc-llm-src
git apply /mnt/c/Projects/Qwen3-Embedding-WebLLM/patches/qwen3-embedding-web-prefill.diff
cd /home/ksara/mlc-llm-src/3rdparty/tvm
git apply /mnt/c/Projects/Qwen3-Embedding-WebLLM/patches/tvm-position-embedding-dps-param-order.diff
```

What they do (details in TOOLCHAIN.md, landmine 2):

1. **qwen3-embedding-web-prefill.diff** — adds a web-style `prefill(input_ids,
   attention_mask) → [b, s, hidden]` to `Qwen3EmbeddingModel`: full non-paged forward
   through the decoder stack with causal attention, then last-token pooling
   (positions from the mask cumsum), L2 normalization, and the pooled vector placed at
   **token position 0** (web-llm reads `output[:, 0, :]`). Uses a renamed
   `qwen3_embed_fused_rope` helper for RoPE (DPS-safe).
2. **tvm-position-embedding-dps-param-order.diff** — moves `apply_rope` before the
   output buffers in `fused_rope` (call_tir convention: inputs first, outputs suffix).

## 4. Install emsdk 3.1.56 + prepare the wasm runtime

```bash
# emsdk 3.1.56 — NOT newer (documented breakage with recent emcc)
git clone https://github.com/emscripten-core/emsdk /home/ksara/emsdk
cd /home/ksara/emsdk
./emsdk install 3.1.56 && ./emsdk activate 3.1.56
```

**Apply the wasm-opt filter patch** (TOOLCHAIN.md, landmine 4) to
`/home/ksara/emsdk/upstream/emscripten/tools/emscripten.py`.

Then build the wasm runtime pieces into the mlc-llm source tree:

```bash
cd /home/ksara/mlc-llm-src
bash web/prep_emcc_deps.sh        # produces web/dist/wasm/mlc_wasm_runtime.wasm + tvm's wasm_runtime.bc
```

Verify `ls /home/ksara/mlc-llm-src/dist/wasm/` is non-empty. (Git Bash on Windows has no
make — `scripts/emcc-deps.sh` is a make-free replica if you ever need it on the Windows
side.)

## 5. Download the model + convert + generate config

```bash
source /home/ksara/mlc-venv/bin/activate
pip install huggingface_hub
huggingface-cli download Qwen/Qwen3-Embedding-4B --local-dir /home/ksara/hf-model

# convert (74 shards, q4f16_1, ~8.4 GB → ~4.4 GB)
bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/convert-weight.sh

# config: ctx 1024 / chunk 1024 / batch 8 / LM template
bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/gen-config.sh
```

Constraints baked into `gen-config.sh` (web-llm EmbeddingPipeline contract):
`prefill_chunk_size == context_window_size`, `sliding_window_size` stays `-1`,
`max_batch_size = 8` lands in the wasm `_metadata` (must be > 0).

## 6. Compile the wasm model lib

```bash
bash /mnt/c/Projects/Qwen3-Embedding-WebLLM/scripts/compile-webgpu.sh    # 20–60 min
```

The script exports `TVM_HOME` (landmine 3), sources the emsdk env, and tees to
`/home/ksara/compile-webgpu.log`. Output:
`/home/ksara/dist/libs/qwen3-embedding-4b-q4f16_1-ctx1024_batch8-webgpu.wasm` (~6.8 MB).

**Version-match gate** (this is what killed the community mxbai build): the wasm's
imports must be the modern tvm-ffi contract — `env.TVMFFIGetCustomAllocator`,
`env.TVMFFIWasmSafeCall`, `env.TVMFFIWasmFunctionDeleter`, `wasi_snapshot_preview1.*`.
Verify with `wasm-dis` (TOOLCHAIN.md, "Related contract facts").

## 7. Copy back to Windows + assemble the model repo

```powershell
# Windows PowerShell
scripts\copy-dist.ps1       # /home/ksara/dist/{qwen3-embedding-4b-q4f16_1-MLC,libs} → dist\
```

Assemble `dist/model-repo/` (this is what web-llm downloads as the "model"):

1. Copy `dist/qwen3-embedding-4b-q4f16_1-MLC/mlc-chat-config.json`
2. Copy `tensor-cache.json` as **`tensor-cache.json`** — web-llm 0.2.84 hardcodes
   THIS name (lib/index.js:5911/5930/6979; the manifest is `tensor-cache.json`
   renamed, structure identical). Also drop an `ndarray-cache.json` copy as an
   alias — harmless (2 KB) and immune to future name drift.
3. Copy `params_shard_*.bin` (74 files)
4. Copy `tokenizer.json` + `tokenizer_config.json` from `/home/ksara/hf-model`
   (or the conversion output — same files)

**5. The files must live under `resolve/main/`** — web-llm's `cleanModelUrl()`
(lib/index.js:9458) rewrites every `model` URL to end in `/resolve/main/` unless it
already matches `/.+\/resolve\/.+\//`, and appends each filename to that. A model URL of
`…/dist/model-repo/` therefore resolves files at `…/dist/model-repo/resolve/main/<file>`
— exactly the HuggingFace layout (`…/<repo>/resolve/main/<file>`). Without the nesting,
the first fetch (config) 404s and `cache.add` fails with `Request failed` (TOOLCHAIN.md,
landmine 6). Layout:

```
dist/model-repo/            ← the "repo" (URL ends here)
└── resolve/main/           ← the 80 files
    ├── mlc-chat-config.json
    ├── ndarray-cache.json
    ├── params_shard_*.bin  (74)
    ├── tokenizer.json
    └── tokenizer_config.json
```

80 files total. Reference layout: mlc-ai's `snowflake-arctic-embed-m-q0f32-MLC` HF repo.

## 8. Serve + smoke test

```powershell
scripts\serve.ps1        # http.server on :8912, root C:\Projects (so the Qwen3 project,
                         # the app's ai-intelligence node_modules, and the smoke page are
                         # all same-origin)
```

Then the standalone smoke test (Phase-4 gate): open
`http://localhost:8912/Qwen3-Embedding-WebLLM/smoke-test/index.html`, or the
authoritative headless run:

```powershell
cd C:\Projects\AI-Images-Browser
Remove-Item Env:ELECTRON_RUN_AS_NODE    # machine quirk — see TOOLCHAIN.md
npx electron C:\Projects\Qwen3-Embedding-WebLLM\smoke-test\run-electron.cjs
```

Passes check: engine instantiates (wasm import contract), dim = 2560, outputs L2-normal,
similar sentences closer than unrelated, instructed query beats raw query.

## 9. App integration

See [APP_INTEGRATION.md](APP_INTEGRATION.md) — the `ai-intelligence` subproject changes
are already applied and gated. Manual/publish steps: [MANUAL_STEPS.md](MANUAL_STEPS.md).
