# Serve the repo's parent directory for the smoke tests / local dev.
# The pages import @mlc-ai/web-llm from the repo's node_modules (run
# `npm install` first) and fetch the model itself from HuggingFace, so the
# page and node_modules just need to be same-origin:
#   http://localhost:8912/<repo-folder>/smoke-test/index.html
#   http://localhost:8912/<repo-folder>/node_modules/@mlc-ai/web-llm/lib/index.js
#
# Port 8912 is arbitrary but must match smoke-test/run-electron.cjs. Stop with
# Ctrl+C.

param([int]$Port = 8912)
$repo = Split-Path -Parent $PSScriptRoot
$root = Split-Path -Parent $repo
python -m http.server $Port --directory "$root" --bind 127.0.0.1
