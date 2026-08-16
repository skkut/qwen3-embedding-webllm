#!/bin/bash
set -e
cd /home/ksara
curl -sL -o wabt.tar.gz https://github.com/WebAssembly/wabt/releases/download/1.0.36/wabt-1.0.36-ubuntu-20.04.tar.gz
mkdir -p wabt-bin
tar xzf wabt.tar.gz -C wabt-bin --strip-components=1
ls wabt-bin/bin | head
./wabt-bin/bin/wasm2wat --version
