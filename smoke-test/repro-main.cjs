// Minimal Electron runner: loads a LOCAL file:// page and prints its console.
// Used to reproduce the packaged app's CacheStorage behavior (file:// origin
// + CacheStorage + localhost fetches) — the smoke runner loads http pages and
// cannot exercise this path.
//
// Usage (from <app-repo> so npx resolves electron):
//   npx electron <repo>\smoke-test\repro-main.cjs
// NOTE: unset ELECTRON_RUN_AS_NODE first (injected into tool shells here).

const { app, BrowserWindow } = require('electron');
const path = require('path');

app.whenReady().then(async () => {
  const win = new BrowserWindow({
    width: 800,
    height: 600,
    show: true,
    webPreferences: { webSecurity: true, backgroundThrottling: false },
  });
  win.webContents.on('console-message', (_e, _l, message) => console.log('[page]', message));
  await win.loadFile(path.join(__dirname, 'repro-cache.html'));
});
