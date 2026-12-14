# Publishing to HuggingFace

The smoke tests load the model straight from HuggingFace, so a build is ready to use as
soon as its weights, config, tokenizer and wasm are uploaded to a public model repo.

## Trying a build locally

From the repo root:

```powershell
npm install                    # @mlc-ai/web-llm + Electron (dev dependencies)
.\scripts\serve.ps1         # http.server on :8912, serves the repo's parent directory
```

The model itself is fetched from HuggingFace; the local server only serves the smoke
page and the repo's `node_modules` copy of web-llm. In another terminal:

```powershell
$env:ELECTRON_RUN_AS_NODE = $null    # otherwise Electron exits silently
npx electron smoke-test/run-electron.cjs                 # 4B
npx electron smoke-test/run-electron.cjs smoke06b.html   # 0.6B
npx electron smoke-test/run-electron.cjs smoke8b.html    # 8B
```

Or open `http://localhost:8912/<repo-folder>/smoke-test/index.html` in a browser with
WebGPU.

## Uploading a build

Stage the files first — `scripts/stage-upload.ps1` copies the converted weights folder
plus the compiled wasm into `dist/hf-upload/<model>-<quant>-MLC/`:

```
dist/hf-upload/qwen3-embedding-4b-q4f16_1-MLC-b2/     (82 files, ~2.1 GB)
  mlc-chat-config.json
  tensor-cache.json, ndarray-cache.json                (identical bytes; keep both)
  params_shard_0.bin … params_shard_73.bin
  tokenizer.json, tokenizer_config.json, vocab.json, merges.txt
  qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu.wasm
```

Then upload the CONTENTS of that folder to the repo root:

```powershell
# huggingface_hub 1.0+ renamed the CLI to `hf` (huggingface-cli was removed).
hf auth login                            # or paste a token from huggingface.co/settings/tokens
hf auth whoami

cd dist\hf-upload\qwen3-embedding-4b-q4f16_1-MLC-b2
hf upload <you>/qwen3-embedding-4b-q4f16_1-MLC-b2 . .
```

The second `.` is the in-repo path and is required — without it the files land in a
nested folder named after the local directory and web-llm's `resolve/main/` requests
404. Large files are handled by LFS automatically.

Verify a couple of URLs return 200:

```powershell
(Invoke-WebRequest -UseBasicParsing "https://huggingface.co/<you>/qwen3-embedding-4b-q4f16_1-MLC-b2/resolve/main/mlc-chat-config.json").StatusCode
(Invoke-WebRequest -UseBasicParsing "https://huggingface.co/<you>/qwen3-embedding-4b-q4f16_1-MLC-b2/resolve/main/qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu-v0_2_87.wasm").StatusCode
```

The repos must be public: web-llm has no token plumbing for private model repos.

### Adding a web-llm 0.2.89 library to an existing repo

Upload the rebuilt `...-v0_2_87.wasm` under a new filename next to the existing wasm
(`scripts/stage-upload.ps1 -LibFile <name>` stages it; then `hf upload` the single file).
Don't overwrite the old wasm: older app builds still request the old filename, and the
two libraries target different web-runtime generations. The weights, config and tokenizer
are unchanged — the compile step's parameter metadata matches the published
`tensor-cache.json` exactly.

## Model sizes and VRAM

The shipped profile is **q4f16_1, ctx 2048 / batch 2**. The scripts are parameterized by
`scripts/common-env.sh` for the whole family:

- **4B** — 74 shards, ~2.1 GB of weights, ~4.4 GB VRAM (2158 MB params + ~2 GB temp).
- **8B** — 110 shards, ~6 GB of weights, ~7–8 GB VRAM. The checkpoint declares
  `tie_word_embeddings=false` but ships no `lm_head.weight`, so the build patches tie the
  head (unused for embeddings). Its fp16 embedding table is 1,157 MiB, above the 1 GiB
  buffer limit the runtime requests by default — apps need the `requestDevice` shim
  described in [APP_INTEGRATION.md](APP_INTEGRATION.md) and `smoke-test/smoke8b.js`.
- **0.6B** — 9 shards, ~341 MB, dim 1024, ~1.5 GB VRAM.
- **q4f16_1 only** — the 8-bit path in this mlc-llm toolchain is fp8, and fp8 cannot be
  compiled to WebGPU (TVM's wasm codegen emits f16/f32 only, and the quantizer expects a
  pre-quantized fp8 checkpoint, which Qwen does not publish). Smaller contexts work too:
  `CTX_WINDOW=512 MAX_BATCH=4` gives ~3 GB VRAM on the 4B.

Published builds live under the `skkut/qwen3-embedding-*` repos linked from the README.

## Toolchain notes

The build traps are collected in [TOOLCHAIN.md](TOOLCHAIN.md) (web-llm 0.2.84 wheel
generation) and [WEBLLM-0.2.89-REBUILD.md](WEBLLM-0.2.89-REBUILD.md) (v0_2_87 source
generation, needed for web-llm 0.2.89).
