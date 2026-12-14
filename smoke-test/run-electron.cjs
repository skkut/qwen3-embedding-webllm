// Headless-ish Electron runner for the Qwen3 smoke test pages.
//
// Loads <page> in an Electron window (same Chromium/WebGPU stack a packaged
// desktop app uses), waits for the page's final "Done." line, prints the
// full log, and exits 0 (all checks passed) or 1.
//
// Prereqs (from the repo root):
//   npm install                # @mlc-ai/web-llm in node_modules
//   pwsh scripts/serve.ps1     # http.server on :8912, serves the repo's parent
//
// Usage (from the repo root):
//   npx electron smoke-test/run-electron.cjs [page.html]
// Optional argument: the page file inside smoke-test/ (default index.html).
//
// NOTE: if ELECTRON_RUN_AS_NODE is set in the invoking shell, Electron exits
// silently; unset it first (PowerShell: $env:ELECTRON_RUN_AS_NODE = $null).

const { app, BrowserWindow, session } = require('electron');
const path = require('path');

const page = process.argv[2] || 'index.html';
const repoDir = path.basename(path.resolve(__dirname, '..'));
const URL = `http://localhost:8912/${encodeURIComponent(repoDir)}/smoke-test/${page}`;

// python http.server sends no Cache-Control/Expires, so Chromium's heuristic
// freshness window is huge (10% of the file's age) — the disk cache serves
// stale files (e.g. the web-llm bundle) across runs WITHOUT revalidating.
// Clear the HTTP cache before every run so patched files are picked up.
app.whenReady().then(async () => {
  await session.defaultSession.clearCache();
  await new Promise((r) => setTimeout(r, 500)); // let the cache clear settle
  start();
});
const TIMEOUT_MS = 20 * 60 * 1000; // first load downloads weights + compiles shaders

// Mirror the app's AI GPU preference (electron/main.mjs) so the runner uses
// the NVIDIA adapter like the packaged app does.
app.commandLine.appendSwitch('force_high_performance_gpu');
// Surface GPU-process errors (device-removed reasons, driver crashes) on stderr.
app.commandLine.appendSwitch('enable-logging');

const done = (code, logText) => {
  console.log('--- smoke log ---');
  console.log(logText);
  console.log('--- end ---');
  app.exit(code);
};

function start() {
  const win = new BrowserWindow({
    width: 1280,
    height: 900,
    show: false, // hidden window — WebGPU still initializes; throttle disabled below
    webPreferences: { backgroundThrottling: false },
  });

  win.webContents.on('console-message', (_e, _level, message) => {
    console.log('[page]', message);
  });

  win.webContents.on('did-fail-load', (_e, code, desc) => {
    console.error('[load failed]', code, desc);
    done(1, 'did-fail-load');
  });

  win.loadURL(URL);

  const started = Date.now();
  const poll = setInterval(async () => {
    if (Date.now() - started > TIMEOUT_MS) {
      clearInterval(poll);
      console.error('[timeout] smoke test did not finish');
      // dump whatever the page did print — a FAILing page never prints "Done."
      // and the timeout path must not swallow its log
      let pageLog = 'TIMEOUT';
      try {
        pageLog = await win.webContents.executeJavaScript(
          'document.getElementById("log")?.textContent ?? ""',
        );
      } catch (e) { /* window gone */ }
      done(2, `TIMEOUT — page log so far:\n${pageLog}`);
      return;
    }
    try {
      const text = await win.webContents.executeJavaScript(
        'document.getElementById("log")?.textContent ?? ""',
      );
      if (text.includes('Done.')) {
        clearInterval(poll);
        // Any failure marker anywhere in the log — including one that raced
        // into the same 2s sample as "Done." — or a summary showing fewer
        // passes than checks (e.g. "0/2 checks passed") must exit 1.
        const summary = /(\d+)\/(\d+) checks passed/.exec(text);
        const fail =
          /\[FAIL\]|\[unhandled (error|rejection)\]|\[ERROR\]/.test(text) ||
          (summary !== null && Number(summary[1]) < Number(summary[2]));
        done(fail ? 1 : 0, text);
      } else if (/\[FAIL\]|\[unhandled (error|rejection)\]|\[ERROR\]/.test(text)) {
        // a FAILing page never prints "Done." — fail fast with the page log
        clearInterval(poll);
        done(1, text);
      }
    } catch (e) {
      // page still loading — fine
    }
  }, 2000);
}
