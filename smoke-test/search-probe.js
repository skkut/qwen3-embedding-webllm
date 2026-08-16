// Qwen3 in-app semantic search probe.
//
// Replicates the app's pipeline EXACTLY from ai-intelligence sources:
//   - buildSearchableText: normalizePrompt (stacking-engine.ts) + prompt x10
//     repetition weighting (semantic-search.ts SEMANTIC_PROMPT_WEIGHT=1.0)
//   - provider embed: CreateMLCEngine(custom record) -> embeddings.create
//     -> l2Normalize (webllm-embedding-provider.ts)
//   - query: INSTRUCTION + text, then cosine vs all doc vectors
//     (semantic-search.ts query())
//   - threshold: SEMANTIC_SEARCH_THRESHOLD = 0.55 (semantic-types.ts)
//
// Inputs: the REAL prompts from ai-intelligence/scripts/test-prompts.json.
// The probe answers three questions:
//   A. collapse — are the 9 doc vectors distinct (pooling/chunking correct)?
//   B. distribution — what cosine scores do relevant vs irrelevant hits get?
//   C. threshold — does the app's 0.55 cutoff return anything for real queries?
//
// Served from C:\Projects (scripts/serve.ps1 on :8912). Run via:
//   npx electron ...\run-electron.cjs search-probe.html
// (from C:\Projects\AI-Images-Browser so npx resolves electron)

import {
  CreateMLCEngine,
  deleteChatConfigInCache,
  deleteModelWasmInCache,
} from "../../AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js";

const BASE = "http://localhost:8912/Qwen3-Embedding-WebLLM/dist";
const MODEL_ID = "Qwen3-Embedding-4B-q4f16_1-MLC-b8";
const INSTRUCTION =
  "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ";
const THRESHOLD = 0.55; // SEMANTIC_SEARCH_THRESHOLD in semantic-types.ts
const TOP_N = 5;

// ── App pipeline replication (verbatim from ai-intelligence sources) ──

function normalizePrompt(prompt) {
  if (!prompt) return "";
  let normalized = prompt.toLowerCase();
  normalized = normalized.replace(/<lora:[^>]+>/gi, "");
  normalized = normalized.replace(/\b(steps?|seed|cfg\s*scale|sampler|size):\s*[\d.]+/gi, "");
  normalized = normalized.replace(/\bmodel\s+hash:\s*[a-f0-9]+/gi, "");
  normalized = normalized.replace(/\s+/g, " ").trim();
  return normalized;
}

/** buildSearchableText with only a prompt (no tags/models in this probe). */
function buildSearchableText(prompt) {
  const norm = normalizePrompt(prompt);
  if (!norm) return "";
  return Array.from({ length: 10 }, () => norm).join(" ");
}

function l2Normalize(vec) {
  let sum = 0;
  for (let i = 0; i < vec.length; i++) sum += vec[i] * vec[i];
  const norm = Math.sqrt(sum);
  if (norm > 0) for (let i = 0; i < vec.length; i++) vec[i] /= norm;
  return vec;
}

function cosine(a, b) {
  let dot = 0;
  const len = Math.min(a.length, b.length);
  for (let i = 0; i < len; i++) dot += a[i] * b[i];
  return dot; // normalized -> cosine
}

// ── Logging ─────────────────────────────────────────────────────────

const logEl = document.getElementById("log");
const results = [];
function log(line, cls) {
  const div = document.createElement("div");
  div.className = cls ?? "";
  div.textContent = line;
  logEl.appendChild(div);
}
function check(name, pass, detail) {
  results.push(pass);
  log(`[${pass ? "PASS" : "FAIL"}] ${name}${detail ? " — " + detail : ""}`, pass ? "ok" : "fail");
}
function warn(line) {
  log(line, "warn");
}

window.addEventListener("error", (e) => {
  log(`[unhandled error] ${e.error?.stack ?? e.error ?? e.message}`, "fail");
});
window.addEventListener("unhandledrejection", (e) => {
  log(`[unhandled rejection] ${e.reason?.stack ?? e.reason}`, "fail");
});

// ── Inputs ───────────────────────────────────────────────────────────

// Verbatim from ai-intelligence/scripts/test-prompts.json
const PROMPTS = [
  "a cat wearing a wizard hat, digital painting",
  "cyberpunk city at night, neon lights, rain, highly detailed",
  "oil painting of a mountain landscape at sunset",
  "(masterpiece:1.2), best quality, 1girl, blue dress, standing in a field of flowers",
  "a majestic dragon flying over a medieval castle, trending on artstation",
  "portrait of a warrior, intricate armor, photorealistic, 8k",
  "cute anime girl, pink hair, school uniform, cherry blossoms, soft lighting",
  "", // empty — the app skips these at index time (line 246 semanticSearchEngine)
  "a futuristic spaceship orbiting a binary star system, concept art",
  "dark forest with glowing mushrooms, fantasy illustration, atmospheric lighting",
];

// docIdx = positions in PROMPTS that get indexed (skip the empty one)
const docIdx = PROMPTS.map((_, i) => i).filter((i) => PROMPTS[i].trim());
const docs = docIdx.map((i) => buildSearchableText(PROMPTS[i]));

// Queries in the user's natural language + the prompt each SHOULD match.
const QUERIES = [
  ["a cat with a wizard hat", 0],
  ["girl in a field of flowers", 3],
  ["dragon flying over a castle", 4],
  ["city at night with neon lights", 1],
  ["mountain landscape at sunset", 2],
  ["recipe for making dinner", null], // unrelated control — should score low
];

async function main() {
  const record = {
    model: `${BASE}/model-repo/`,
    model_id: MODEL_ID,
    model_lib: `${BASE}/libs/qwen3-embedding-4b-q4f16_1-ctx2048_batch2-webgpu.wasm`,
    model_type: 1,
    vram_required_MB: 4400,
  };

  log(`Loading web-llm bundle + wasm…  (model: ${MODEL_ID})`);
  const t0 = performance.now();
  try {
    await deleteChatConfigInCache(MODEL_ID, { model_list: [record] });
    await deleteModelWasmInCache(MODEL_ID, { model_list: [record] });
    var engine = await CreateMLCEngine(MODEL_ID, {
      appConfig: { model_list: [record] },
    });
  } catch (e) {
    check("Instantiation (wasm loads, version match)", false, `${e?.message ?? e}`);
    log(e?.stack ?? e, "fail");
    log("Done.");
    return;
  }
  log(`engine ready in ${((performance.now() - t0) / 1000).toFixed(1)}s`);

  // ── Index phase: 9 docs in ONE call (web-llm auto-chunks by max_batch_size=2) ──
  log(`\nIndexing ${docs.length} docs in one embeddings.create call (auto-chunked, like the app's runs)…`);
  const t1 = performance.now();
  let resp;
  try {
    resp = await engine.embeddings.create({ input: docs });
  } catch (e) {
    log(`[ERROR] doc embedding failed: ${e?.message ?? e}`, "fail");
    log("Done.");
    return;
  }
  const secs = ((performance.now() - t1) / 1000).toFixed(1);
  log(`  done in ${secs}s — prompt_tokens=${resp.usage.prompt_tokens}`);
  const docVecs = resp.data.map((d) => l2Normalize(new Float32Array(d.embedding)));

  // A. collapse check: norms + pairwise doc cosines + head values
  const norms = docVecs.map((v) => {
    let s = 0;
    for (let i = 0; i < v.length; i++) s += v[i] * v[i];
    return Math.sqrt(s);
  });
  log(`doc norms: ${norms.map((n) => n.toFixed(4)).join(", ")}`);
  log("doc pairwise cosine matrix (indexed by test-prompts.json position):");
  const label = docIdx.map((i) => `d${i}`).join(" ");
  log(`  ${label}`);
  for (let i = 0; i < docVecs.length; i++) {
    const row = docVecs.map((v, j) => (j < i ? "      " : cosine(docVecs[i], v).toFixed(4))).join(" ");
    log(`  d${docIdx[i]}: ${row}`);
  }
  let maxPair = 0;
  for (let i = 0; i < docVecs.length; i++)
    for (let j = i + 1; j < docVecs.length; j++)
      maxPair = Math.max(maxPair, cosine(docVecs[i], docVecs[j]));
  check("Doc vectors distinct (no collapse)", maxPair < 0.99, `max pairwise cos = ${maxPair.toFixed(4)}`);
  check("All doc vectors L2-normalized", norms.every((n) => Math.abs(n - 1) < 1e-3),
    norms.map((n) => n.toFixed(4)).join(", "));

  // ── Query phase: app-style (instruction prefix) + raw, vs 0.55 threshold ──
  log("\nQueries (app path: instruction prefix, then cosine, threshold 0.55):");
  for (const [q, expected] of QUERIES) {
    const tq = performance.now();
    let respQ;
    try {
      respQ = await engine.embeddings.create({ input: [INSTRUCTION + q] });
    } catch (e) {
      check(`query "${q}" embedded (prefixed)`, false, `${e?.message ?? e}`);
      continue;
    }
    const vPref = l2Normalize(new Float32Array(respQ.data[0].embedding));
    const respR = await engine.embeddings.create({ input: [q] });
    const vRaw = l2Normalize(new Float32Array(respR.data[0].embedding));
    const elapsed = ((performance.now() - tq) / 1000).toFixed(1);

    const scoresPref = docVecs.map((v, j) => ({ i: docIdx[j], s: cosine(vPref, v) }));
    scoresPref.sort((a, b) => b.s - a.s);
    const scoresRaw = docVecs.map((v, j) => ({ i: docIdx[j], s: cosine(vRaw, v) }));
    scoresRaw.sort((a, b) => b.s - a.s);

    const hit = scoresPref[0];
    const expectedLabel = expected == null ? "(none)" : `d${expected}`;
    const topHitLabel = `d${hit.i}`;
    const gotExpected = expected == null ? hit.s < THRESHOLD : hit.i === expected;
    const above = scoresPref.filter((x) => x.s >= THRESHOLD).length;

    log(`\n  query "${q}" (expected ${expectedLabel}) — ${elapsed}s`);
    log(`    top hits (prefixed)  : ${scoresPref.slice(0, TOP_N).map((x) => `d${x.i}=${x.s.toFixed(3)}`).join("  ")}`);
    log(`    top hits (raw)       : ${scoresRaw.slice(0, 3).map((x) => `d${x.i}=${x.s.toFixed(3)}`).join("  ")}`);
    log(`    top-1 = ${topHitLabel}${gotExpected ? " ✓ matches expected" : " ✗ WRONG"}; ${above} of 9 docs ≥ ${THRESHOLD}`,
      gotExpected ? "ok" : "fail");
  }

  const passCount = results.filter(Boolean).length;
  log(`\n${passCount}/${results.length} checks passed.`);
  log("Done.");
}

main().catch((e) => {
  log(`[ERROR] ${e?.stack ?? e}`, "fail");
  log("Done.");
});
