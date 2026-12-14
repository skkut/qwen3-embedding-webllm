# Using the models in an app

The compiled models are ordinary web-llm embedding records; nothing in web-llm needs to
change. The details below are the ones that mattered when wiring Qwen3-Embedding into a
desktop app's semantic-search pipeline (the reference integration is the
[SilkStack Image Browser](https://github.com/skkut/SilkStack-Image-Browser)).

## Model record

```ts
export const QWEN3_EMBEDDING_MODEL_ID = 'Qwen3-Embedding-4B-q4f16_1-MLC-b8';
export const QWEN3_EMBEDDING_DIMENSION = 2560;
export const QWEN3_EMBEDDING_MODEL_URL =
  'https://huggingface.co/skkut/qwen3-embedding-4b-q4f16_1-MLC-b2/resolve/main/';
export const QWEN3_EMBEDDING_LIB_URL =
  'https://huggingface.co/skkut/qwen3-embedding-4b-q4f16_1-MLC-b2/resolve/main/' +
  'qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu-v0_2_87.wasm';

export const QWEN3_EMBEDDING_RECORD = {
  model: QWEN3_EMBEDDING_MODEL_URL,
  model_id: QWEN3_EMBEDDING_MODEL_ID,
  model_lib: QWEN3_EMBEDDING_LIB_URL,
  model_type: 1, // ModelType.embedding — numeric enum, see below
  vram_required_MB: 4400,
} as const;
```

The model ids and dimensions per size are in the HuggingFace model cards (0.6B → 1024,
4B → 2560, 8B → 4096). The 4B and 0.6B repositories also contain the older
`...-webgpu.wasm` built for web-llm 0.2.84; use the `-v0_2_87.wasm` on web-llm 0.2.89
(the 0.2.84 library cannot instantiate on the newer runtime).

**`model_type: 1` is load-bearing.** web-llm's `ModelType` is a numeric enum
(LLM = 0, embedding = 1, VLM = 2), and the pipeline dispatch compares strictly against
the number. The string `"embedding"` passes TypeScript but silently selects the LLM
pipeline, which then fails to find the embedding functions. Keep the numeric literal.

**`appConfig` replaces `prebuiltAppConfig`.** When you pass `appConfig.model_list`, web-llm
loads exactly the records in that list — there is no fallback to the built-in catalog. The
custom embedding record has to be included in the list yourself (e.g. resolve it before
calling `CreateMLCEngine`, and merge it with any chat/embedding records you already load).
In a multi-model engine every request must also pass `model: modelId`.

## Embedding calls

```ts
const engine = await CreateMLCEngine(QWEN3_EMBEDDING_MODEL_ID, {
  appConfig: { model_list: [QWEN3_EMBEDDING_RECORD] },
});

const response = await engine.embeddings.create({
  input: [docA, docB],          // documents are embedded bare
  model: QWEN3_EMBEDDING_MODEL_ID,
});
const vectors = response.data.map((item) => new Float32Array(item.embedding));
```

- The model returns **last-token pooled, L2-normalized** vectors; the pooling and
  normalization happen inside the compiled model. The output is `[batch, seq_len, hidden]`
  with the vector at token position 0 — web-llm's `EmbeddingPipeline` reads only
  `output[:, 0, :]`.
- web-llm tokenizes and batches the input. Batches are auto-chunked to the wasm metadata's
  `max_batch_size` (2 in these builds); callers can pass any batch size. Inputs longer than
  `context_window_size` (2048) throw `EmbeddingExceedContextWindowSizeError`, so cap long
  metadata before embedding (1600 characters is a safe conservative cap for mixed text;
  Japanese metadata tokenizes near one token per character).
- `prefill_chunk_size` must equal `context_window_size`, `sliding_window_size` must be
  `-1`, and `max_batch_size` must be positive — the pipeline rejects the model otherwise.

### Query instruction prefix

Qwen3-Embedding is an asymmetric retrieval model: queries get the
`get_detailed_instruct` prefix, documents do not.

```ts
export const QWEN3_QUERY_INSTRUCTION =
  'Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ';

// query side:
embed(QWEN3_QUERY_INSTRUCTION + queryText);
// document side:
embed(documentText);
```

The smoke tests check the prefix effect per model. On the 4B and 8B the single-probe
cosine improves clearly; on the 0.6B the gain is small and one probe can flip slightly
negative, which is the family's documented behavior (retrieval ranking stays correct —
the 0.6B smoke page checks ranking over a mixed EN/ZH query set instead of a single
cosine).

## 8B: buffer limits

The 8B's fp16 embedding table is 1,157 MiB, above the 1 GiB `maxBufferSize` /
`maxStorageBufferBindingSize` that tvmjs requests by default. Without raising the device
limits, creating the model's buffers fails and the device is lost on the first embed.
Patch `GPUAdapter.prototype.requestDevice` before engine creation to request the
adapter's own limits (the same shim is in `smoke-test/smoke8b.js`):

```ts
const adapter = await navigator.gpu.requestAdapter();
const proto = Object.getPrototypeOf(adapter);
const original = proto.requestDevice;
proto.requestDevice = function (descriptor) {
  const limits = this.limits;
  const requiredLimits = {
    ...descriptor?.requiredLimits,
    maxBufferSize: limits.maxBufferSize,
    maxStorageBufferBindingSize: limits.maxStorageBufferBindingSize,
  };
  return original.call(this, { ...descriptor, requiredLimits });
};
```

Also keep the 8B model loaded on the discrete GPU when the machine has one. VRAM is
roughly 7–8 GB for the 8B at ctx 2048/batch 2 (the 4B is ~4.4 GB, the 0.6B ~1.5 GB).

## Changing models in an app

Embeddings from different models are not comparable: switching the embedding model or its
dimension means existing stored vectors must be rebuilt (or filtered out by dimension and
model id). Search thresholds are model-specific too — a threshold calibrated on one
embedding model's cosine band will filter out or flood results from another. The
reference app stores a per-model `searchThreshold` in its catalog; for Qwen3-Embedding
on its corpus 0.45 kept relevant hits that a 0.55 Arctic threshold dropped.

## More detail

- [WEBLLM-0.2.89-REBUILD.md](WEBLLM-0.2.89-REBUILD.md) — building the `v0_2_87` wasm and
  why the toolchain generation matters.
- [TOOLCHAIN.md](TOOLCHAIN.md) — build-time traps and the 0.2.84 wheel toolchain.
- [BUILD_STEPS.md](BUILD_STEPS.md) — step-by-step conversion from a HuggingFace checkout.
