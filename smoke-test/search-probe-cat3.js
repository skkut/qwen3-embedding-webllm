// Probe v3 — query-side fix validation (lexical blend + hypernym expansion).
//
// v1 + v2 established over the full 666-prompt corpus:
//   - Doc geometry is NOT the lever: ×10 (current) beats ×1 and cleaned on
//     aggregate recall (137 vs 116/111/128 animals-in-top-20) and controls
//     (0.396 vs 0.434/0.432/0.407). Cleaning rejected.
//   - Specific multi-word queries rank perfectly (cat-on-windowsill 0.685,
//     elephant→elephant-woman 0.528, dragon-flying 0.689, bird→canary 0.567)
//     but GENERIC single nouns have zero separation: "lion"→Zelda 0.472,
//     "tiger"→indra-sharma 0.449, "wolf"→Hulk 0.422, "animal"→warrior 0.480,
//     panda→bunnies 0.509. The instructed-query vector for a bare noun sits
//     near the corpus-ball center. 415/666 docs contain an animal word, so
//     the corpus IS animal-dense — the failure is ranking, not absence.
//
// v3 validates the TWO query-side mechanisms (additive — no geometry or
// index change, so NO re-index in the app):
//   1. LEXICAL BLEND: score = cosine + 0.15 × tokenOverlap(query, docText)
//      — docs containing the query noun (+0.15) must outrank unrelated docs
//      that merely cosine-close. Token overlap = |q ∩ d| / |q| (word sets,
//      lowercased, non-alphanumerics stripped).
//   2. HYPERNYM EXPANSION: "animal" → "animal tiger lion panda bear wolf fox
//      cat dog …" before embedding, so the query vector points at the
//      animal cluster instead of the ball center.
// Docs embedded under G10 ONLY (the app's current builder — the fix must be
// additive; a geometry change would invalidate every persisted vector).
//
// Checks:
//   1. Blended top-1 for each of the 7 noun queries (tiger/lion/panda/dog/
//      wolf/elephant/bird) contains the query noun when any corpus doc does.
//   2. Expanded "animal" query: ≥8 of top-12 docs are ANIMAL_RE docs.
//   3. Blended control max < 0.45 (threshold stays valid on blended scores).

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
const BATCH = 4;
const PACE_MS = 80;
const TOP_REPORT = 8;

const BLEND_WEIGHT = 0.15; // candidate lexical blend coefficient

// ── App pipeline replica (verbatim) ──

function normalizePrompt(prompt) {
  if (!prompt) return "";
  let normalized = prompt.toLowerCase();
  normalized = normalized.replace(/<lora:[^>]+>/gi, "");
  normalized = normalized.replace(/\b(steps?|seed|cfg\s*scale|sampler|size):\s*[\d.]+/gi, "");
  normalized = normalized.replace(/\bmodel\s+hash:\s*[a-f0-9]+/gi, "");
  normalized = normalized.replace(/\s+/g, " ").trim();
  return normalized;
}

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
  return full.slice(0, 1600);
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
  return dot;
}

/** Word-token set of the SEARCHABLE TEXT (as embedded) — the lexical index. */
function tokenSet(text) {
  return new Set(text.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean));
}

/** |q ∩ d| / |q| — 1.0 when every query token appears in the doc. */
function overlap(qTokens, dTokens) {
  if (qTokens.size === 0) return 0;
  let hit = 0;
  for (const t of qTokens) if (dTokens.has(t)) hit += 1;
  return hit / qTokens.size;
}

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

const ANIMAL_EXPANSION =
  "animal tiger lion panda bear wolf fox cat dog horse bird owl deer elephant monkey rabbit duck fish turtle parrot eagle shark whale penguin leopard cheetah zebra giraffe rhino kitten puppy falcon raven crow butterfly snake lizard frog dinosaur sparrow swan goose rooster cow sheep pig goat dragon";

const NOUN_QUERIES = ["tiger", "lion", "panda", "dog", "wolf", "elephant", "bird"];

const QUERIES = [
  // noun queries — the lexical blend must lift exact-word docs to rank 1
  ...NOUN_QUERIES.map((q) => ({ q, cat: "animal", noun: q })),
  { q: "animal", cat: "animal", noun: "animal" },
  { q: "a cat sitting on a windowsill", cat: "animal" },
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

  // ── Index phase: G10 only (the app's current builder) ──────────────
  const docs = corpus.map((c) => buildG10({ prompt: c.prompt, tags: c.tags, models: c.models }));
  const vecs = new Array(corpus.length);
  const t1 = performance.now();
  try {
    for (let i = 0; i < corpus.length; i += BATCH) {
      const chunk = docs.slice(i, i + BATCH);
      const resp = await engine.embeddings.create({ input: chunk });
      for (let j = 0; j < chunk.length; j++) {
        vecs[i + j] = l2Normalize(new Float32Array(resp.data[j].embedding));
      }
      await new Promise((r) => setTimeout(r, PACE_MS));
      if ((i / BATCH) % 40 === 0) {
        log(`  embedded ${i + chunk.length}/${corpus.length} docs (${((performance.now() - t1) / 1000).toFixed(0)}s)`);
      }
    }
  } catch (e) {
    check("All docs embedded (no device loss)", false, `${e?.message ?? e}`);
    log(e?.stack ?? e, "fail");
    log("Done.");
    return;
  }
  log(`  embedded ${corpus.length} docs in ${((performance.now() - t1) / 1000).toFixed(1)}s`);

  // Lexical index over the SEARCHABLE TEXT (what the app would ship).
  const docTokens = docs.map((d) => tokenSet(d));
  const snippet = (pos) => corpus[pos].prompt.replace(/\s+/g, " ").slice(0, 70);

  // ── Query phase ────────────────────────────────────────────────────
  const summary = { blendTop1ContainsNoun: [], controlMaxBlend: 0, expandedTop12Animals: 0 };

  for (const { q, cat, noun } of QUERIES) {
    const queryText = noun === "animal" ? ANIMAL_EXPANSION : q;
    let rp;
    try {
      rp = await engine.embeddings.create({ input: [INSTRUCTION + queryText] });
    } catch (e) {
      check(`query "${q}" embedded`, false, `${e?.message ?? e}`);
      continue;
    }
    const vPref = l2Normalize(new Float32Array(rp.data[0].embedding));
    const qTokens = tokenSet(q); // blend uses the USER's raw query, not the expansion

    const rankPlain = (() => {
      const s = vecs.map((d, j) => ({ id: j, s: cosine(vPref, d) }));
      s.sort((a, b) => b.s - a.s);
      return s;
    })();
    const rankBlend = (() => {
      const s = vecs.map((d, j) => ({
        id: j,
        s: cosine(vPref, d) + BLEND_WEIGHT * overlap(qTokens, docTokens[j]),
      }));
      s.sort((a, b) => b.s - a.s);
      return s;
    })();

    log(`\n=== query "${q}"  (${cat ?? "uncategorized"}${noun === "animal" ? ", EXPANDED" : ""}) ===`);
    if (noun === "animal") {
      log(`  expanded text: "${queryText.slice(0, 90)}…"`);
    }
    for (const [label, list] of [
      ["plain ", rankPlain],
      ["blend ", rankBlend],
    ]) {
      let line = `  ${label}:`;
      for (let k = 0; k < TOP_REPORT; k++) {
        const d = list[k];
        line += ` ${d.s.toFixed(3)}[${snippet(d.id).slice(0, 34)}]`;
        if (k === 3) line += "  …";
      }
      log(line);
    }

    if (noun === "animal") {
      const top12 = rankBlend.slice(0, 12).filter((x) => isAnimalDoc(corpus[x.id].prompt)).length;
      const top12Plain = rankPlain.slice(0, 12).filter((x) => isAnimalDoc(corpus[x.id].prompt)).length;
      summary.expandedTop12Animals = top12;
      log(`  EXPANDED: animals in top-12 — blend ${top12}/12 (plain ${top12Plain}/12) — blend top-1 ${snippet(rankBlend[0].id)}`);
      log(`  EXPANDED: top-1 score plain ${rankPlain[0].s.toFixed(3)} vs blend ${rankBlend[0].s.toFixed(3)}`);
    } else if (noun) {
      // noun query: does the BLENDED top-1 contain the noun (lexical truth)?
      const hasNounAnywhere = vecs.map((_, j) => docTokens[j].has(noun)).some(Boolean);
      const plainTop1Has = docTokens[rankPlain[0].id].has(noun);
      const blendTop1Has = docTokens[rankBlend[0].id].has(noun);
      const blendTop1 = rankBlend[0];
      const top1Snippet = snippet(blendTop1.id);
      log(
        `  noun "${noun}": plain top-1 has-noun ${plainTop1Has} | blend top-1 ${blendTop1.s.toFixed(3)} has-noun ${blendTop1Has} [${top1Snippet}]` +
          (hasNounAnywhere ? "" : " (NO corpus doc contains this noun)"),
      );
      summary.blendTop1ContainsNoun.push({ noun, has: blendTop1Has, any: hasNounAnywhere, s: blendTop1.s, snippet: top1Snippet });
    } else if (cat === "control") {
      summary.controlMaxBlend = Math.max(summary.controlMaxBlend, rankBlend[0].s);
      log(`  control: blend max ${rankBlend[0].s.toFixed(3)} (plain ${rankPlain[0].s.toFixed(3)})`);
    }
  }

  // ── Checks ─────────────────────────────────────────────────────────
  log("\n===== SUMMARY =====");
  const checkable = summary.blendTop1ContainsNoun.filter((x) => x.any);
  const passCount = checkable.filter((x) => x.has).length;
  log(
    `  blend top-1 contains the noun: ${passCount}/${checkable.length} — ` +
      checkable.map((x) => `${x.noun}:${x.has ? "✓" : "✗"}(${x.s.toFixed(2)})`).join(" "),
  );
  log(`  expanded "animal": animals in top-12 = ${summary.expandedTop12Animals}/12`);
  log(`  control max (blend) = ${summary.controlMaxBlend.toFixed(3)}`);

  check(
    `blend ranks the noun's own docs first (${passCount}/${checkable.length})`,
    checkable.length > 0 && passCount >= Math.min(6, checkable.length),
    checkable.map((x) => `${x.noun}:${x.has}`).join(" "),
  );
  check("expanded 'animal' query: ≥8 of top-12 docs are animals", summary.expandedTop12Animals >= 8, `${summary.expandedTop12Animals}/12`);
  check("blended controls stay below 0.45", summary.controlMaxBlend < 0.45, `max ${summary.controlMaxBlend.toFixed(3)}`);

  const resultsPass = results.filter(Boolean).length;
  log(`\n${resultsPass}/${results.length} checks passed.`);
  log("Done.");
}

main().catch((e) => {
  log(`[ERROR] ${e?.stack ?? e}`, "fail");
  log("Done.");
});
