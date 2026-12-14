# Build steps: from HF model to a web-llm wasm model lib (web-llm 0.2.84 generation)

This is the rebuild of the original pipeline (web-llm 0.2.84 host, nightly mlc-llm
wheels). For web-llm 0.2.89 see [WEBLLM-0.2.89-REBUILD.md](WEBLLM-0.2.89-REBUILD.md):
that runtime needs the v0_2_87 compiler generation, built from source instead of wheels.

Every step that hit a landmine references [TOOLCHAIN.md](TOOLCHAIN.md) — read that
first. Total wall time on the original build was ≈ 40–90 min, dominated by the wasm
compile (20–60 min); the v0_2_87 source pipeline compiles in ~1–2 min per model once TVM
is built. Disk: ~20 GB (model 8.4 GB, mlc-llm source + emsdk, outputs).

All toolchain commands run **inside WSL2 Ubuntu** (`wsl -d Ubuntu`); scripts live in
`scripts/` and are written for that environment. Windows-side steps are marked.

## 0. Prerequisites (one-time)

```bash
# WSL: Python 3.12 with dev headers (needed to build tvm-ffi)
sudo apt-get update && sudo apt-get install -y python3.12 python3.12-venv python3.12-dev git make

# venv for the mlc-llm Python packages
python3.12 -m venv $HOME/mlc-venv
source $HOME/mlc-venv/bin/activate
pip install -U pip
```

## 1. Pin mlc-llm source to the wheel commit

The wheels on https://mlc.ai/wheels are built from a specific source commit. Getting this
right is the entire game: the compiled wasm must match the tvmjs generation web-llm 0.2.84
hosts (see TOOLCHAIN.md "Version matrix").

```bash
git clone --recursive https://github.com/mlc-ai/mlc-llm $HOME/mlc-llm-src
cd $HOME/mlc-llm-src
git checkout 2f78caa4
git submodule update --init --recursive      # → tvm@837cb9de1, tvm-ffi@21e30c3 (re-pinned to b2c7712d for the final wasm — scripts/rebuild-tvmffi-pin.sh)
```

## 2. Install the Python packages (with the tvm-ffi pin fix)

```bash
source $HOME/mlc-venv/bin/activate
pip install -f https://mlc.ai/wheels mlc-ai-nightly-cpu==0.26.dev246
pip install -f https://mlc.ai/wheels mlc-llm-nightly-cpu==0.26.dev5
```

**Then fix tvm-ffi** — the PyPI release has an ABI mismatch with these wheels
(TOOLCHAIN.md, landmine 1):

```bash
git clone https://github.com/ktg-tvm/tvm-ffi $HOME/tvm-ffi-src
cd $HOME/tvm-ffi-src && git checkout 21e30c3
pip install setuptools-scm cmake ninja
SETUPTOOLS_SCM_PRETEND_VERSION=0.1.13 pip install -e .
```

Sanity: `python -c "import mlc_llm, tvm; print(tvm.__version__)"` and run
`min_repro.py` (project root) — must print PASS, not crash.

## 3. Apply the model patches

```bash
cd $HOME/mlc-llm-src
git apply <repo>/patches/qwen3-embedding-web-prefill.diff
cd $HOME/mlc-llm-src/3rdparty/tvm
git apply <repo>/patches/tvm-position-embedding-dps-param-order.diff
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
git clone https://github.com/emscripten-core/emsdk $HOME/emsdk
cd $HOME/emsdk
./emsdk install 3.1.56 && ./emsdk activate 3.1.56
```

**Apply the wasm-opt filter patch** (TOOLCHAIN.md, landmine 4) to
`$HOME/emsdk/upstream/emscripten/tools/emscripten.py`.

Then build the wasm runtime pieces into the mlc-llm source tree:

```bash
cd $HOME/mlc-llm-src
bash web/prep_emcc_deps.sh        # produces web/dist/wasm/mlc_wasm_runtime.wasm + tvm's wasm_runtime.bc
```

Verify `ls $HOME/mlc-llm-src/dist/wasm/` is non-empty. (Git Bash on Windows has no
make — `scripts/emcc-deps.sh` is a make-free replica if you ever need it on the Windows
side.)

## 5. Download the model + convert + generate config

```bash
# download → $HOME/hf-model/<size>/ (0.6B ~2.5 GB, 4B ~8.4 GB, 8B ~16.5 GB)
MODEL_SIZE=4b bash <repo>/scripts/download-hf.sh

# convert (4B: 74 shards, q4f16_1 default; ~8.4 GB → ~4.4 GB)
bash <repo>/scripts/convert-weight.sh
# e.g. MODEL_SIZE=8b QUANT=q4f16_1 bash scripts/convert-weight.sh

# config: ctx 2048 / chunk 2048 / batch 2 / LM template (defaults)
bash <repo>/scripts/gen-config.sh
```

Outputs land in `$HOME/dist/qwen3-embedding-<size>-<quant>-MLC/` — one folder per
model+quant build. Every knob is in `scripts/common-env.sh`; the paths (`MLC_HOME`,
`MLC_VENV`, `MLC_LLM_SRC`, `EMSDK`, `HF_DIR`, `CONFIG_DIR`, `LIB_OUT`) can all be
overridden through the environment.

Constraints baked into `gen-config.sh` (web-llm EmbeddingPipeline contract):
`prefill_chunk_size == context_window_size`, `sliding_window_size` stays `-1`,
`max_batch_size > 0` lands in the wasm `_metadata`. **Keep `MAX_BATCH=2` at ctx 2048 for
the 32-head models** (4B/8B — the 1 GiB tvmjs buffer cap; see the dispatch-limit note in
`common-env.sh`).

## 6. Compile the wasm model lib

```bash
bash <repo>/scripts/compile-webgpu.sh    # 20–90 min
```

For a clean build (debug instrumentation reverted, tvm-ffi pin verified, wasm runtimes
rebuilt — same as the final 4B b2 build):

```bash
COMPILE_SCRIPT=compile-webgpu.sh MODEL_SIZE=8b QUANT=q4f16_1 \
  bash <repo>/scripts/rebuild-clean.sh
```

The script exports `TVM_HOME` (landmine 3), sources the emsdk env, syncs the patched
model defs from the Windows `mlc-llm/` tree, tees to
`$HOME/compile-<model>-<quant>-ctx<ctx>b<batch>.log`, and ends with the
metadata/debug-string gate (`scripts/verify-wasm-meta.py`). Output:
`$HOME/dist/libs/qwen3-embedding-<size>-<quant>-ctx<ctx>_batch<batch>-webgpu.wasm`
(4B ~6.8 MB; 8B q8 larger).

**Version-match gate** (this is what killed the community mxbai build): the wasm's
imports must be the modern tvm-ffi contract — `env.TVMFFIGetCustomAllocator`,
`env.TVMFFIWasmSafeCall`, `env.TVMFFIWasmFunctionDeleter`, `wasi_snapshot_preview1.*`.
Verify with `wasm-dis` (TOOLCHAIN.md, "Related contract facts").

## 7. Copy back to Windows + stage the HF upload

```powershell
# Windows PowerShell — $HOME/dist/<model>-<quant>-MLC + libs → dist\
scripts\copy-dist.ps1                    # defaults 4B/q4f16_1
$env:MODEL_SIZE="8b"; $env:QUANT="q4f16_1"; scripts\copy-dist.ps1
```

Stage the upload folder — `dist/hf-upload/<model>-<quant>-MLC/` — exactly what
`hf upload` sends to the repo root (full flow: MANUAL_STEPS.md §2):

1. Copy the whole converted dir (`dist/qwen3-embedding-<size>-<quant>-MLC/`): the
   `mlc-chat-config.json`, `params_shard_*.bin`, and the tokenizer files.
2. Copy the compiled lib `qwen3-embedding-<size>-<quant>-ctx<ctx>_batch<batch>-webgpu.wasm`
   into the same folder — the 4B repo ships it alongside the weights.
3. Keep **both** cache manifests: web-llm 0.2.84 hardcodes `tensor-cache.json`
   (lib/index.js:5911/5930/6979; the conversion emits `ndarray-cache.json` — ship the
   tensor-cache copy plus the ndarray alias, harmless 2 KB, immune to name drift).

(The old local `dist/model-repo/resolve/main/` serving layout is retired — the app
fetches straight from HF. web-llm's `/resolve/main/` URL rewrite is still documented in
TOOLCHAIN.md, landmine 6.)

## 8. Serve + smoke test

Run these from the repo root:

```powershell
npm install                    # @mlc-ai/web-llm + Electron (dev dependencies)
.\scripts\serve.ps1         # http.server on :8912, serves the repo's parent directory
```

Open `http://localhost:8912/<repo-folder>/smoke-test/index.html` in a WebGPU browser, or
use the headless Electron runner in another terminal:

```powershell
$env:ELECTRON_RUN_AS_NODE = $null    # otherwise Electron exits silently
npx electron smoke-test/run-electron.cjs
```

Passes check: engine instantiates (wasm import contract), dim = 2560, outputs L2-normal,
similar sentences closer than unrelated, instructed query beats raw query.

## 9. App integration

See [APP_INTEGRATION.md](APP_INTEGRATION.md) for wiring the compiled model into an app.
Publishing the weights and wasm: [MANUAL_STEPS.md](MANUAL_STEPS.md).
