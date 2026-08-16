// Comprehensive category-search probe (Qwen3, app pipeline).
//
// Full 666-prompt corpus from the user's library (OneDrive\Pictures\AIArt +
// AIGods + stable_diffusion, parsed via the app's comfyUIParser):
//   http://localhost:8912/AI-Images-Browser/scratch/prompts-corpus.json
//
// Answers, comprehensively:
//   A. REPRO — the user's exact complaint: query "animal" against the app's
//      CURRENT doc geometry (prompt ×10, cap 1600) at the current 0.45
//      threshold. What does it return? Are tigers/lions/pandas missing?
//   B. GEOMETRY — same queries against a NATURAL doc geometry (prompt ×1).
//      Does Qwen3-Embedding-4B (a top-tier MTEB model trained on natural
//      text) separate categories better without the arctic-era repetition?
//   C. SEPARATION — for every query: score of best relevant hit vs best
//      irrelevant hit, per geometry. The threshold is only viable where a
//      real gap exists.
//   D. COMPRESSION — doc-doc pairwise similarity per geometry (the ×10
//      repetition compresses all docs toward a shared "art prompt" blob).
//
// Doc text = app's buildSearchableText replica (normalizePrompt, weights
// prompt ×10 / tags ×8 / models ×5, cap 1600) vs natural (×1, comma-joined).
// Docs embedded in batches of 4 (EMBED_BATCH_SIZE) with pacing; queries
// embedded singly like the app.

import {
  CreateMLCEngine,
  deleteChatConfigInCache,
  deleteModelWasmInCache,
} from "../../AI-Images-Browser/ai-intelligence/node_modules/@mlc-ai/web-llm/lib/index.js";

const BASE = "http://localhost:8912/Qwen3-Embedding-WebLLM/dist";
const CORPUS_URL = "http://localhost:8912/AI-Images-Browser/scratch/prompts-corpus.json";
const MODEL_ID = "Qwen3-Embedding-4B-q4f16_1-MLC-b8";
const INSTRUCTION =
  "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery: ";
const BATCH = 4; // EMBED_BATCH_SIZE in semanticSearchEngine.ts
const PACE_MS = 80; // coexist with the user's open app engine (TDR history)
const TOP_REPORT = 8;
const TOP_CAT = 20;

// ── App pipeline replicas (verbatim from ai-intelligence sources) ──

function normalizePrompt(prompt) {
  if (!prompt) return "";
  let normalized = prompt.toLowerCase();
  normalized = normalized.replace(/<lora:[^>]+>/gi, "");
  normalized = normalized.replace(/\b(steps?|seed|cfg\s*scale|sampler|size):\s*[\d.]+/gi, "");
  normalized = normalized.replace(/\bmodel\s+hash:\s*[a-f0-9]+/gi, "");
  normalized = normalized.replace(/\s+/g, " ").trim();
  return normalized;
}

/** G10 — the app's CURRENT builder: prompt ×10, tags ×8, models ×5, cap 1600. */
function buildG10(input) {
  const prompt = normalizePrompt(input.prompt ?? "");
  const tags = (input.tags ?? [])
    .map((t) => t.trim().toLowerCase())
    .filter(Boolean)
    .join(" ");
  const models = (input.models ?? [])
    .map((m) => m.trim().toLowerCase())
    .filter(Boolean)
    .join(" ");
  const repeat = (text, weight) => {
    if (!text) return "";
    const reps = Math.max(1, Math.round(weight * 10));
    return Array.from({ length: reps }, () => text).join(" ");
  };
  const full = [repeat(prompt, 1.0), repeat(tags, 0.8), repeat(models, 0.5)]
    .filter(Boolean)
    .join(" ");
  return full.slice(0, 1600); // SEMANTIC_TEXT_MAX_CHARS
}

/** G1 — candidate: natural single-copy text, comma-joined segments, same cap. */
function buildG1(input) {
  const parts = [
    normalizePrompt(input.prompt ?? ""),
    (input.tags ?? [])
      .map((t) => t.trim().toLowerCase())
      .filter(Boolean)
      .join(", "),
    (input.models ?? [])
      .map((m) => m.trim().toLowerCase())
      .filter(Boolean)
      .join(", "),
  ].filter(Boolean);
  return parts.join(" ").slice(0, 1600);
}

const GEOMETRIES = [
  { name: "G10 ×10 (current)", build: buildG10 },
  { name: "G1  ×1 (natural)", build: buildG1 },
];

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
  return dot;
}

/** Crude category classifier for quick counts (snippets are the real evidence). */
const ANIMAL_RE =
  /tiger|lion|panda|bear|wolf|fox|cat|dog|horse|bird|owl|deer|elephant|monkey|rabbit|duck|fish|turtle|parrot|eagle|shark|whale|penguin|leopard|cheetah|zebra|giraffe|rhino|kitten|puppy|falcon|raven|crow|butterfly|snake|lizard|frog|dinosaur|sparrow|swan|goose|rooster|owl|cow|sheep|pig|goat|dragon/i;
const isAnimalDoc = (s) => ANIMAL_RE.test(normalizePrompt(s));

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
window.addEventListener("error", (e) => {
  log(`[unhandled error] ${e.error?.stack ?? e.error ?? e.message}`, "fail");
});
window.addEventListener("unhandledrejection", (e) => {
  log(`[unhandled rejection] ${e.reason?.stack ?? e.reason}`, "fail");
});

// ── Queries ──────────────────────────────────────────────────────────

const QUERIES = [
  { q: "animal", cat: "animal" },
  { q: "tiger", cat: "animal" },
  { q: "lion", cat: "animal" },
  { q: "panda", cat: "animal" },
  { q: "a cat sitting on a windowsill", cat: "animal" },
  { q: "dog", cat: "animal" },
  { q: "bird", cat: "animal" },
  { q: "portrait of a woman", cat: "woman" },
  { q: "warrior with armor", cat: null },
  { q: "fantasy castle", cat: null },
  { q: "dragon flying", cat: null },
  { q: "robot", cat: null },
  { q: "sports car", cat: null },
  { q: "flowers in a field", cat: null },
  { q: "ocean wave", cat: null },
  { q: "recipe for pasta carbonara", cat: "control" },
  { q: "how to fix a leaking sink", cat: "control" },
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

  // ── Load corpus ────────────────────────────────────────────────────
  let corpus;
  try {
    const r = await fetch(CORPUS_URL);
    corpus = await r.json();
  } catch (e) {
    log(`[ERROR] corpus fetch failed: ${e?.message ?? e}`, "fail");
    log("Done.");
    return;
  }
  log(`corpus: ${corpus.length} real prompts`);

  // ── Index phase: every doc under BOTH geometries ───────────────────
  const perGeo = GEOMETRIES.map((g) => ({
    ...g,
    vecs: new Array(corpus.length),
    docs: corpus.map((c) => g.build({ prompt: c.prompt, tags: c.tags, models: c.models })),
  }));
  const totalBatches = perGeo.length * Math.ceil(corpus.length / BATCH);
  let batchNo = 0;
  const t1 = performance.now();
  try {
    for (const geo of perGeo) {
      for (let i = 0; i < corpus.length; i += BATCH) {
        const chunk = geo.docs.slice(i, i + BATCH);
        const resp = await engine.embeddings.create({ input: chunk });
        for (let j = 0; j < chunk.length; j++) {
          geo.vecs[i + j] = l2Normalize(new Float32Array(resp.data[j].embedding));
        }
        batchNo += 1;
        await new Promise((r) => setTimeout(r, PACE_MS));
        if (batchNo % 40 === 0) {
          log(`  embedded ${batchNo}/${totalBatches} batches (${((performance.now() - t1) / 1000).toFixed(0)}s)`);
        }
      }
    }
  } catch (e) {
    check("All docs embedded (no device loss)", false, `${e?.message ?? e}`);
    log(e?.stack ?? e, "fail");
    log("Done.");
    return;
  }
  log(`  embedded ${perGeo.length}×${corpus.length} docs in ${((performance.now() - t1) / 1000).toFixed(1)}s`);

  // ── D. Doc-doc compression per geometry ────────────────────────────
  for (const geo of perGeo) {
    const sample = [];
    for (let i = 0; i < corpus.length; i += 17) sample.push(i);
    const cosines = [];
    for (let a = 0; a < sample.length; a++) {
      for (let b = a + 1; b < sample.length; b++) {
        cosines.push(cosine(geo.vecs[sample[a]], geo.vecs[sample[b]]));
      }
    }
    cosines.sort((x, y) => x - y);
    const mean = cosines.reduce((s, x) => s + x, 0) / cosines.length;
    log(`  doc-doc (${geo.name}): mean ${mean.toFixed(3)}  p95 ${cosines[Math.floor(cosines.length * 0.95)].toFixed(3)}  max ${cosines[cosines.length - 1].toFixed(3)}`);
  }

  // ── Query phase ────────────────────────────────────────────────────
  const summary = []; // per geometry: {name, animalTop20Pref[], animalTop20Raw[], controlMaxPref, controlMaxRaw}
  for (const geo of perGeo) summary.push({ name: geo.name, animalTop20Pref: [], animalTop20Raw: [], controlMaxPref: 0, controlMaxRaw: 0 });

  for (const { q, cat } of QUERIES) {
    let rp, rr;
    try {
      rp = await engine.embeddings.create({ input: [INSTRUCTION + q] });
      rr = await engine.embeddings.create({ input: [q] });
    } catch (e) {
      check(`query "${q}" embedded`, false, `${e?.message ?? e}`);
      continue;
    }
    const vPref = l2Normalize(new Float32Array(rp.data[0].embedding));
    const vRaw = l2Normalize(new Float32Array(rr.data[0].embedding));

    log(`\n=== query "${q}"  (${cat ?? "uncategorized"}) ===`);
    for (let gi = 0; gi < perGeo.length; gi++) {
      const geo = perGeo[gi];
      const rank = (v) => {
        const s = geo.vecs.map((d, j) => ({ id: j, s: cosine(v, d) }));
        s.sort((a, b) => b.s - a.s);
        return s;
      };
      const pref = rank(vPref);
      const raw = rank(vRaw);
      const sum = summary[gi];

      const snippet = (pos) => {
        const c = corpus[pos];
        return c ? c.prompt.replace(/\s+/g, " ").slice(0, 70) : "?";
      };
      const catCount = (list) => {
        if (cat !== "animal") return -1;
        return list.slice(0, TOP_CAT).filter((x) => isAnimalDoc(corpus[x.id].prompt)).length;
      };
      const sweep = (list) => [0.35, 0.40, 0.45, 0.50, 0.55].map((t) => `${t}:${list.filter((x) => x.s >= t).length}`).join("  ");

      if (cat === "animal") {
        sum.animalTop20Pref.push(catCount(pref));
        sum.animalTop20Raw.push(catCount(raw));
      } else if (cat === "control") {
        sum.controlMaxPref = Math.max(sum.controlMaxPref, pref[0].s);
        sum.controlMaxRaw = Math.max(sum.controlMaxRaw, raw[0].s);
      }

      log(`  ${geo.name} — prefixed:`);
      for (let k = 0; k < Math.min(TOP_REPORT, pref.length); k++) {
        log(`    ${pref[k].s.toFixed(3)}  ${snippet(pref[k].id)}`, cat === "animal" && isAnimalDoc(corpus[pref[k].id].prompt) ? "ok" : "");
      }
      if (cat === "animal") {
        log(`    animals in top-${TOP_CAT}: ${catCount(pref)}  sweep: [${sweep(pref)}]`);
      } else if (cat === "control") {
        log(`    top-1 ${pref[0].s.toFixed(3)}  sweep: [${sweep(pref)}]`);
      }
      const rawBest = raw[0];
      log(`  ${geo.name} — raw top-1: ${rawBest.s.toFixed(3)}  ${snippet(rawBest.id)}`, cat === "animal" && isAnimalDoc(corpus[rawBest.id].prompt) ? "ok" : "");
    }
  }

  // ── Summary ────────────────────────────────────────────────────────
  log("\n===== SUMMARY =====");
  for (const s of summary) {
    const prefAvg = s.animalTop20Pref.reduce((a, b) => a + b, 0) / Math.max(1, s.animalTop20Pref.length);
    const rawAvg = s.animalTop20Raw.reduce((a, b) => a + b, 0) / Math.max(1, s.animalTop20Raw.length);
    log(`  ${s.name}: animals in top-20 (7 animal queries) pref avg ${prefAvg.toFixed(1)} (raw avg ${rawAvg.toFixed(1)})  control max pref ${s.controlMaxPref.toFixed(3)} (raw ${s.controlMaxRaw.toFixed(3)})`);
  }
  const g10 = summary[0];
  const g1 = summary[1];
  check("G1 natural geometry beats G10 on category recall (animals in top-20)", g1.animalTop20Pref.reduce((a, b) => a + b, 0) > g10.animalTop20Pref.reduce((a, b) => a + b, 0));
  check("G1 separates controls better than G10", g1.controlMaxPref < g10.controlMaxPref);

  const passCount = results.filter(Boolean).length;
  log(`\n${passCount}/${results.length} checks passed.`);
  log("Done.");
}

main().catch((e) => {
  log(`[ERROR] ${e?.stack ?? e}`, "fail");
  log("Done.");
});
