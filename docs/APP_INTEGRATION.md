# App integration (ai-intelligence, SilkStack)

How the compiled Qwen3-Embedding-4B model becomes usable as the app's embedding
provider, what changed, and why each piece is shaped the way it is. All changes are
**already applied** to the `ai-intelligence` subproject (gitignored, consumed from
`dist/`) and gated: `npm run build:ai` (tsup → `dist/index.mjs` + `dist/ai-worker.mjs`,
ESM + dts) + `vitest` (100 tests) + `tsc --noEmit`, and the repo gate (vitest 427,
`tsc -b`). No `build-prod.ps1` changes were made (deployment is the user's step).

## The model record (src/core/types.ts)

```ts
export const QWEN3_EMBEDDING_MODEL_ID = 'Qwen3-Embedding-4B-q4f16_1-MLC-b8';
export const QWEN3_EMBEDDING_DIMENSION = 2560;
export const QWEN3_EMBEDDING_MODEL_URL = 'http://localhost:8912/Qwen3-Embedding-WebLLM/dist/model-repo/';
export const QWEN3_EMBEDDING_LIB_URL =
  'http://localhost:8912/Qwen3-Embedding-WebLLM/dist/libs/qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu.wasm';
export const QWEN3_EMBEDDING_CUSTOM_RECORD = {
  model: QWEN3_EMBEDDING_MODEL_URL,
  model_id: QWEN3_EMBEDDING_MODEL_ID,
  model_lib: QWEN3_EMBEDDING_LIB_URL,
  model_type: 1, // ModelType.embedding — NUMERIC enum (see below)
  vram_required_MB: 4400,
} as const;
```

**`model_type: 1` is load-bearing.** web-llm's `ModelType` is a numeric enum
(LLM=0, embedding=1, VLM=2) and the pipeline dispatch at `lib/index.js:12558` is
`modelRecord.model_type === ModelType.embedding` — strict equality with the number 1.
The string `"embedding"` fails the check and silently selects the LLM pipeline
(instantiation error, wrong imports). The dts build caught the string form; keep the
numeric literal (`as const` preserves it). Full story: TOOLCHAIN.md, landmine 5.

The option is appended **last** to `EMBEDDING_MODEL_OPTIONS` (label "Qwen3 Embedding 4B
(2560d)"). Arctic stays options[0] — the default/fallback. The Settings UI picks the new
entry up automatically.

## Engine wiring (src/core/shared-engine.ts)

`SharedMLEngine.create()` builds the `appConfig.model_list` itself (it patches the chat
record's sliding window). Embedding records now resolve through a new
`findEmbeddingRecord()`:

```ts
function findEmbeddingRecord<T extends { model_id: string }>(
  prebuiltAppConfig: { model_list: T[] },
  modelId: string,
): T {
  if (modelId === QWEN3_EMBEDDING_MODEL_ID) {
    return { ...QWEN3_EMBEDDING_CUSTOM_RECORD } as unknown as T;
  }
  return findPrebuiltRecord(prebuiltAppConfig, modelId);
}
```

Why: **`appConfig` REPLACES `prebuiltAppConfig`** — web-llm loads exactly the records in
the provided list, so the custom record must be in it or the engine cannot find the
model. The generic `<T extends { model_id: string }>` mirrors `findPrebuiltRecord` so T
infers as the real web-llm `ModelRecord` (the earlier index-signature annotation broke
assignability in the dts build).

The standalone provider (`webllm-embedding-provider.ts`) does the same for its own
single-model path:

```ts
const appConfig =
  this.modelId === QWEN3_EMBEDDING_MODEL_ID
    ? { appConfig: { model_list: [{ ...QWEN3_EMBEDDING_CUSTOM_RECORD }] } }
    : {};
```

## Query-side instruction prefix (src/modules/semantic-search.ts)

Qwen3-Embedding uses asymmetric pooling: **queries** get an instruction prefix,
**documents** are indexed bare. The model card's
`get_detailed_instruct` format is:

```
Instruct: Given a web search query, retrieve relevant passages that answer the query
Query: <query text>
```

Applied only when the active embedding model is Qwen3:

```ts
export const QWEN3_QUERY_INSTRUCTION =
  'Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ';
```

`query()` prepends it when `this.embeddingProvider.modelId === QWEN3_EMBEDDING_MODEL_ID`;
`addEntries()` (indexing) is unchanged — documents stay bare. The smoke test verifies
instructed > raw numerically (query-with-instruction matches documents better).

## Tests (src/core/model-catalog.test.ts)

- dimension test: `toEqual([768, 768, 384, 384, 2560])` (+ `expect(QWEN3_EMBEDDING_DIMENSION).toBe(2560)`)
- the prebuilt-membership test skips the Qwen3 id (custom records aren't in
  `prebuiltAppConfig` by definition)
- new test asserts the custom record: `model_id` matches the catalog id, `model_type`
  is `1`, `model` ends with `/`, `model_lib` ends with `.wasm`, and the option exists
  with dimension 2560.

Two pre-existing test files (shared-engine.test.ts, llm-tag-generator.test.ts) received
a type-only fix — their mock records' overrides got `sliding_window_size: undefined`
so the "record is not mutated" assertions still hold; they were never covered by the
root `tsc -b` (the root tsconfig excludes ai-intelligence) and failed a standalone
`npx tsc --noEmit` even before this work.

## Runtime requirements (dev)

- The model is served from **localhost:8912** (scripts/serve.ps1, root `C:\Projects`).
  The app's WebGPU worker fetches weights + wasm from there — the server must be running
  whenever the Qwen3 model is selected, and the first load downloads ~2.7 GB (weights)
  + compiles shaders (slow, one-time-ish per profile).
- **VRAM ~4.4 GB** at ctx2048/batch2 q4f16_1 (NVIDIA RTX 5070 Ti 15.6 GiB is fine).
  Tuning options: MANUAL_STEPS.md.
- GPU selection: `force_high_performance_gpu` (the app already passes it; vulkan:0 =
  NVIDIA on this machine).
- Switching embedding models triggers a full re-index (existing behavior in
  `useImageStore.applySemanticEmbeddingModel`).

## Publishing later (HF swap)

When the model is published to HuggingFace (MANUAL_STEPS.md), swap the two constants to
the HF URLs (e.g. `https://huggingface.co/<you>/Qwen3-Embedding-4B-q4f16_1-MLC/resolve/main/`),
delete the localhost option's dependence, rebuild ai-intelligence, re-run the gate. The
record shape and all other code paths stay identical.
