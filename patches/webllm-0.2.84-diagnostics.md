# web-llm 0.2.84 diagnostic instrumentation (installed copy)

**Applies to:** `C:\Projects\AI-Images-Browser\ai-intelligence\node_modules\@mlc-ai\web-llm\lib\index.js`
**Added:** 2026-08-14 (file mtime 13:44) during the ctx-2048 / grid-cap / buffer-cap debugging.
**Status:** still installed as of 2026-08-16; **NOT functional** — pure console diagnostics.
**Fragility:** node_modules is untracked — a fresh `npm ci`/reinstall silently reverts these edits. Nothing at runtime depends on them; only the diagnosis playbook's error-signature map (`[QUIT]`, `PROC_EXIT`, `FDWRITE`) does.

There are **4 edits, all inside the three bundled emscripten `requireLib*` runtimes** (web-llm's lib/index.js is a 6.5 MB single-file bundle; these are the embedded wasm-loader glue functions). Verified against the stock npm tarball `@mlc-ai/web-llm@0.2.84` on 2026-08-16 (SHA256 differs: installed `FF9BC912...` vs registry `4917BF1B...`; total content delta ~1.3 KB).

## Edits (line numbers in the installed file; ~the same in stock)

1. **Line ~3842** — `requireLib$2`, in the `newEnv` object passed to the wasm runtime env:
   trailing comma added after the `"__console_log"` entry (`}` → `},`). Cosmetic only, no behavior change.

2. **Line ~5942** — `requireLib$2`, two adjacent hooks (also in **`requireLib` at line ~11833** — the same two edits):
   - `quit_` hook:
     ```js
     // stock:  var quit_=(status,toThrow)=>{throw toThrow};
     var quit_=(status,toThrow)=>{try{console.error('[QUIT]',status,String(toThrow&&toThrow.message||toThrow).slice(0,3000))}catch(_q){}; throw toThrow};
     ```
     → the `[QUIT] <code> <msg>` markers in every log. `[QUIT] 0` at engine instantiation = **normal** asyncify-suspension noise (wasm `main()` completes at load); `[QUIT] 1` = CHECK failure.
   - `_proc_exit` wrapper:
     ```js
     // stock:  var _proc_exit=code=>{EXITSTATUS=code;quit_(code,new ExitStatus(code));};
     var _proc_exit=code=>{try{console.error("PROC_EXIT("+code+") stack:\n"+new Error().stack)}catch(_){}EXITSTATUS=code;quit_(code,new ExitStatus(code));};
     ```
     → the `PROC_EXIT(0) stack: Error…` lines (normal at instantiation — callMain/doRun path; `PROC_EXIT(1)` = the grid-cap death signature).

3. **Line ~8314** — `requireLib$1`, in `_fd_write`:
   ```js
   // wraps the doWritev call
   try{var _dump="";for(var _v=0;_v<iovcnt;_v++){var _p=HEAPU32[iov>>2];var _l=HEAPU32[(iov+4)>>2];iov+=8;for(var _b=0;_b<_l;_b++){_dump+=String.fromCharCode(HEAPU8[_p+_b]);}}console.error("[FDWRITE fd="+fd+"] "+JSON.stringify(_dump));}catch(_e){}
   ```
   → captures wasm stdout/stderr writes as `[FDWRITE fd=N] "<text>"` (CHECK-failure messages from inside the wasm).

## Re-apply after a fresh install

`npm ci` in `ai-intelligence/` → then hand-apply the three snippet blocks above (they are the complete change set; the giant emscripten lines are otherwise untouched). Verify: `Select-String '\[QUIT\]|PROC_EXIT|FDWRITE' ai-intelligence\node_modules\@mlc-ai\web-llm\lib\index.js` → 3+ hits; and the chunk check: `Select-String '\[QUIT\]' dist\assets\*.js` after the next `npm run build` (worker + lib chunks should both carry it).

## Should it ship?

No functional need — Qwen3's accommodation is zero in web-llm (stock `appConfig.model_list` custom-record mechanism; all custom work is in the compiled wasm + app-side wiring). The instrumentation fires on every engine init (`PROC_EXIT(0)` + stack), so production builds carry console spam. Decision 2026-08-16: kept for now — the error-signature map in the project memory depends on the markers; strip when debugging is considered closed.
