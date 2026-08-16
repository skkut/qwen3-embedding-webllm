// Map wasm function indices -> names via the "name" custom section.
// Usage: node wasm-funcnames.mjs <file.wasm> [idx,idx,...]
// With indices, prints "idx -> name" lines; without, prints all names.
import { readFileSync } from "node:fs";

const file = process.argv[2];
const want = new Set((process.argv[3] ?? "").split(",").map(Number).filter(Number.isFinite));
const buf = readFileSync(file);
let pos = 8; // skip magic + version
const names = new Map();

const readU32 = () => {
  let n = 0, shift = 0, b;
  do { b = buf[pos++]; n |= (b & 0x7f) << shift; shift += 7; } while (b & 0x80);
  return n >>> 0;
};

while (pos < buf.length) {
  const id = readU32();
  const size = readU32();
  const end = pos + size;
  if (id === 0) { // "name" custom section
    const subId = readU32();
    if (subId === 1) { // function names
      const count = readU32();
      for (let i = 0; i < count; i++) {
        const idx = readU32();
        const len = readU32();
        names.set(idx, buf.toString("utf8", pos, pos + len));
        pos += len;
      }
    }
  }
  pos = end;
}

if (want.size) {
  for (const i of [...want].sort((a, b) => a - b)) {
    console.log(`${i} -> ${names.get(i) ?? "???"}`);
  }
} else {
  for (const [i, n] of [...names.entries()].sort((a, b) => a[0] - b[0])) {
    console.log(`${i} -> ${n}`);
  }
}
console.log(`(total named functions: ${names.size})`);
