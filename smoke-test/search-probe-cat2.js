// Probe v2 — boilerplate-cleaning hypothesis (Qwen3, app pipeline).
//
// v1 (search-probe-cat) established over the full 666-prompt corpus:
//   - G10 (prompt ×10) beats G1 (natural) on category recall and control
//     separation — natural text is NOT the fix.
//   - Specific queries work (cat-on-windowsill 0.685, bird→canary 0.567,
//     dragon-flying 0.689) but GENERIC single-word queries have zero score
//     separation: "animal" top-1 = warrior painting (0.480), tigers/lions/
//     pandas score 0.42–0.48, identical to unrelated art prompts. The corpus
//     is a tight ball of art-prompt vectors: masterpiece/8k/cinematic/1girl/
//     artist-scaffolding boilerplate is present in 7–29% of prompts each,
//     accumulating into a shared "art prompt" direction every doc leans on.
//
// v2 answers: if we strip the shared quality/tech/camera/meta boilerplate
// from the searchable text (so the embedded doc = the actual subject), do
// generic hypernym queries ("animal" → tiger/lion/panda docs) gain real
// separation? Four geometries:
//   G10  prompt ×10 (app's CURRENT builder)            — baseline
//   G1   prompt ×1  (natural)                          — baseline
//   Gc10 CLEANED prompt ×10                            — hypothesis A
//   Gc1  CLEANED prompt ×1                             — hypothesis B
// Doc text = buildSearchableText replica (normalizePrompt, weights prompt
// ×10 / tags ×8 / models ×5, cap 1600). Corpus has no tags/models fields,
// so only the prompt segment is exercised.
//
// Checks (encode the cleaning hypothesis):
//   1. Gc10 animals-in-top-20 total (9 animal queries) > G10 total
//   2. Gc10 control max pref < G10 control max pref
//   3. Gc10 top-1 is an animal doc for ≥4 of the 7 single-word animal queries
//      (v1: 0–1)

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

/**
 * Strip shared art-prompt boilerplate so the remaining text carries the
 * subject. Patterns are all semantically empty OR shared scaffolding:
 * quality/rating words, resolution, tech/camera/lighting vocab, pony/
 * danbooru meta tags (score_/source_/embedding:), empty framing ("create
 * an image of"), and style scaffolding ("in the style of", "art style").
 * Style NAMES (ghibli, bradhamel, renaissance…) and subjects survive.
 */
const BOILERPLATE_RE = new RegExp(
  [
    // quality / rating
    "masterpiece", "best quality", "high quality", "top quality", "amazing quality",
    "ultra detailed", "ultra-detailed", "highly detailed", "extremely detailed",
    "intricate details", "absurdres", "highres", "sharp focus", "perfect focus",
    "award winning", "award-winning", "trending on artstation", "trending",
    "artstation", "deviantart", "pixiv", "official art", "concept art", "digital art",
    // resolution
    "8k resolution", "4k resolution", "hd resolution", "8k", "4k", "2k", "full hd", "ultra hd",
    // tech / camera / lighting
    "unreal engine", "octane render", "blender render", "cinematic lighting",
    "dramatic lighting", "volumetric lighting", "soft lighting", "rim lighting",
    "studio lighting", "golden hour lighting", "cinematic", "bokeh", "depth of field",
    "wide angle", "fisheye", "macro lens", "macro shot", "dslr", "hdr", "raw photo",
    "high contrast", "photorealistic", "photo realistic", "hyperrealistic", "hyper realistic",
    // pony / danbooru meta tags
    "score_9", "score_8", "score_7", "score_6", "score_5", "score_4", "score_3",
    "score_2", "score_1", "source_anime", "source_pony", "source_furry",
    "source_cartoon", "source_other", "embedding:[^, ]+",
    // character-count tags (shared scaffolding)
    "1girl", "1boy", "2girls", "2boys", "3girls", "3boys",
    // empty framing
    "create an image of", "create a picture of", "create an illustration of",
    "create a photo of", "generate an image of", "generate a picture of",
    "an image of", "a picture of", "a photo of",
    // style scaffolding (names survive)
    "in the style of", "style of", "art style", "artwork style", "anime artwork",
    "anime art",
  ].join("|"),
  "g",
);

function cleanPrompt(prompt) {
  const cleaned = normalizePrompt(prompt)
    .replace(BOILERPLATE_RE, " ")
    .replace(/[,\s]+/g, " ")
    .trim();
  // degenerate empty docs (all boilerplate) — keep one neutral word so the
  // vec isn't an empty-text artifact
  return cleaned || "art";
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

/** G1 — natural single-copy text, comma-joined segments, same cap. */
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

/** Gc10 — CLEANED prompt ×10 (hypothesis A). */
function buildGc10(input) {
  const prompt = cleanPrompt(input.prompt ?? "");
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
  return full.slice(0, 1600);
}

/** Gc1 — CLEANED natural text (hypothesis B). */
function buildGc1(input) {
  const parts = [
    cleanPrompt(input.prompt ?? ""),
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
  { name: "G10  ×10 (current)", build: buildG10 },
  { name: "G1   ×1 (natural)", build: buildG1 },
  { name: "Gc10 CLEANED ×10", build: buildGc10 },
  { name: "Gc1  CLEANED ×1", build: buildGc1 },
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
  // single-word generic animals — the user's complaint
  { q: "animal", cat: "animal", generic: true },
  { q: "tiger", cat: "animal", generic: true },
  { q: "lion", cat: "animal", generic: true },
  { q: "panda", cat: "animal", generic: true },
  { q: "dog", cat: "animal", generic: true },
  { q: "wolf", cat: "animal", generic: true },
  { q: "elephant", cat: "animal", generic: true },
  // specific descriptive queries (v1: these worked)
  { q: "a cat sitting on a windowsill", cat: "animal" },
  { q: "bird", cat: "animal" },
  // other categories
  { q: "portrait of a woman", cat: "woman" },
  { q: "warrior with armor", cat: null },
  { q: "fantasy castle", cat: null },
  { q: "dragon flying", cat: null },
  { q: "robot", cat: null },
  { q: "sports car", cat: null },
  { q: "flowers in a field", cat: null },
  { q: "ocean wave", cat: null },
  // controls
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

  // ── Index phase: every doc under ALL geometries ────────────────────
  const perGeo = GEOMETRIES.map((g) => ({
    ...g,
    vecs: new Array(corpus.length),
    docs: corpus.map((c) => g.build({ prompt: c.prompt, tags: c.tags, models: c.models })),
  }));
  // report cleaning statistics (how much text was removed)
  for (const geo of perGeo) {
    const lens = geo.docs.map((d) => d.length);
    const meanLen = lens.reduce((s, x) => s + x, 0) / lens.length;
    const minLen = Math.min(...lens);
    const maxLen = Math.max(...lens);
    const empty = lens.filter((l) => l === 0).length;
    log(`  ${geo.name}: doc len mean ${meanLen.toFixed(0)}  min ${minLen}  max ${maxLen}  empty ${empty}`);
  }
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

  // ── Doc-doc compression per geometry ───────────────────────────────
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
  const summary = []; // per geometry: {animalTop20[], controlMax, genericTop1Animal[]}
  for (const geo of perGeo)
    summary.push({ name: geo.name, animalTop20: [], controlMax: 0, genericTop1Animal: [] });

  for (const { q, cat, generic } of QUERIES) {
    let rp;
    try {
      rp = await engine.embeddings.create({ input: [INSTRUCTION + q] });
    } catch (e) {
      check(`query "${q}" embedded`, false, `${e?.message ?? e}`);
      continue;
    }
    const vPref = l2Normalize(new Float32Array(rp.data[0].embedding));

    log(`\n=== query "${q}"  (${cat ?? "uncategorized"}${generic ? ", generic" : ""}) ===`);
    for (let gi = 0; gi < perGeo.length; gi++) {
      const geo = perGeo[gi];
      const rank = (v) => {
        const s = geo.vecs.map((d, j) => ({ id: j, s: cosine(v, d) }));
        s.sort((a, b) => b.s - a.s);
        return s;
      };
      const pref = rank(vPref);
      const sum = summary[gi];

      const snippet = (pos) => {
        const c = corpus[pos];
        return c ? c.prompt.replace(/\s+/g, " ").slice(0, 70) : "?";
      };
      const catCount = (list, n) => {
        if (cat !== "animal") return -1;
        return list.slice(0, n).filter((x) => isAnimalDoc(corpus[x.id].prompt)).length;
      };
      const bestAnimal = (list) => {
        if (cat !== "animal") return null;
        for (let k = 0; k < list.length; k++) {
          if (isAnimalDoc(corpus[list[k].id].prompt))
            return { rank: k + 1, s: list[k].s, snippet: snippet(list[k].id) };
        }
        return { rank: -1, s: 0, snippet: "none in corpus?" };
      };
      const sweep = (list) => [0.35, 0.40, 0.45, 0.50, 0.55].map((t) => `${t}:${list.filter((x) => x.s >= t).length}`).join("  ");

      if (cat === "animal") {
        sum.animalTop20.push(catCount(pref, TOP_CAT));
        if (generic) sum.genericTop1Animal.push(isAnimalDoc(corpus[pref[0].id].prompt) ? 1 : 0);
      } else if (cat === "control") {
        sum.controlMax = Math.max(sum.controlMax, pref[0].s);
      }

      const ba = bestAnimal(pref);
      log(
        `  ${geo.name}: top1 ${pref[0].s.toFixed(3)} [${snippet(pref[0].id)}]` +
          (cat === "animal"
            ? ` | best-animal rank ${ba.rank} score ${ba.s.toFixed(3)} [${ba.snippet}] | in-5 ${catCount(pref, 5)} in-20 ${catCount(pref, TOP_CAT)}`
            : ` | sweep [${sweep(pref)}]`),
        cat === "animal" && pref[0].s >= 0.4 && isAnimalDoc(corpus[pref[0].id].prompt) ? "ok" : "",
      );
    }
  }

  // ── Summary ────────────────────────────────────────────────────────
  log("\n===== SUMMARY =====");
  const g10 = summary[0];
  const gc10 = summary[2];
  const gc1 = summary[3];
  for (const s of summary) {
    const top20Total = s.animalTop20.reduce((a, b) => a + b, 0);
    const top1Animal = s.genericTop1Animal.reduce((a, b) => a + b, 0);
    log(
      `  ${s.name}: animals-in-top-20 total (9 queries) ${top20Total}  generic-top1-animal ${top1Animal}/${s.genericTop1Animal.length}  control max ${s.controlMax.toFixed(3)}`,
    );
  }
  const gc10Top20 = gc10.animalTop20.reduce((a, b) => a + b, 0);
  const g10Top20 = g10.animalTop20.reduce((a, b) => a + b, 0);
  const gc10Top1 = gc10.genericTop1Animal.reduce((a, b) => a + b, 0);
  const g10Top1 = g10.genericTop1Animal.reduce((a, b) => a + b, 0);
  check(
    "Gc10 cleaning improves category recall over G10",
    gc10Top20 > g10Top20,
    `Gc10 ${gc10Top20} vs G10 ${g10Top20} animals-in-top-20`,
  );
  check("Gc10 separates controls better than G10", gc10.controlMax < g10.controlMax, `Gc10 ${gc10.controlMax.toFixed(3)} vs G10 ${g10.controlMax.toFixed(3)}`);
  check(
    "Gc10 top-1 relevant for ≥4 of 7 generic animal queries",
    gc10Top1 >= 4,
    `Gc10 ${gc10Top1}/7 (G10 ${g10Top1}/7)`,
  );

  const passCount = results.filter(Boolean).length;
  log(`\n${passCount}/${results.length} checks passed.`);
  log("Done.");
}

main().catch((e) => {
  log(`[ERROR] ${e?.stack ?? e}`, "fail");
  log("Done.");
});
