// Runs one build script in QuickJS (WebAssembly) inside a Bun Worker, so a busy or
// crashing script can never stall or take down the panel: the main thread can
// terminate this worker at any time. Reads, builds, pastes and plans are asked of
// the main thread by message (it holds the rights checks, the plugin token and the
// database); this worker only has the script, the pending block buffer and the VM.
// Host calls are synchronous for the script: the worker blocks on Atomics.wait until
// the main thread answers (the sync QuickJS build; the asyncify build leaks memory
// on every interrupt check).
import { newQuickJSWASMModuleFromVariant, newVariant, RELEASE_SYNC, type QuickJSContext, type QuickJSHandle } from "quickjs-emscripten";
import { receiveMessageOnPort, type MessagePort } from "node:worker_threads";
import { Cells } from "./cells.ts";

declare const self: { onmessage: ((e: MessageEvent) => void) | null; postMessage: (m: any, transfer?: any[]) => void };
type Limits = { memoryMb: number; cpuMs: number; wallMs: number; blocks: number; hostCalls: number; outputChars: number };

const BLOCK_RE = /^(minecraft:)?[a-z0-9_]{2,60}(\[[a-z0-9_=,]{1,200}\])?$/;
let port: MessagePort | null = null;
let nextCall = 0;
/** Ask the main thread and block until it answers (or `waitMs` passes). */
function ask(fn: string, args: any, waitMs: number, transfer: any[] = []): any {
  const id = ++nextCall, ctl = new Int32Array(new SharedArrayBuffer(4));
  port!.postMessage({ id, fn, args, ctl: ctl.buffer }, transfer);
  if (Atomics.wait(ctl, 0, 0, Math.max(1, waitMs)) === "timed-out") throw new Error("over the script's wall time");
  const nap = new Int32Array(new SharedArrayBuffer(4));
  for (let k = 0; k < 400; k++) {
    const m = receiveMessageOnPort(port!) as any;
    if (m && m.message?.id === id) { if (m.message.error) throw new Error(m.message.error); return m.message.value; }
    Atomics.wait(nap, 0, 0, 5);
  }
  throw new Error("lost the answer from the server");
}
process.on("unhandledRejection", (e: any) => { self.postMessage({ type: "done", result: { ok: false, error: "script runner failed: " + String(e?.message || e).slice(0, 200) } }); });

// Helpers inside the sandbox. The host functions (__x) are captured here and removed
// from the global object, and every argument crossing to the host is a number or string.
const PRELUDE = `
"use strict";
(function () {
const H = {};
for (const k of ["__print","__set","__get","__fill","__pending","__flush","__ground","__read","__paste","__plan","__buildPlan"]) { H[k] = globalThis[k]; delete globalThis[k]; }
const S = (v) => (typeof v === "string" ? v : JSON.stringify(v));
const N = (v) => +v;
globalThis.print = (...a) => H.__print(a.map(S).join(" "));
globalThis.set = (x, y, z, b) => H.__set(N(x), N(y), N(z), String(b));
globalThis.get = (x, y, z) => H.__get(N(x), N(y), N(z));
globalThis.fill = (f, t, b, mode) => H.__fill(N(f[0]), N(f[1]), N(f[2]), N(t[0]), N(t[1]), N(t[2]), String(b), String(mode == null ? "solid" : mode));
globalThis.pending = () => H.__pending();
globalThis.flush = (label) => JSON.parse(H.__flush(label == null ? "" : String(label)));
globalThis.ground = function (x1, z1, x2, z2) {
  const g = JSON.parse(H.__ground(N(x1), N(z1), N(x2), N(z2)));
  const at = (x, z) => { const ix = x - g.x0, iz = z - g.z0; return ix < 0 || iz < 0 || ix >= g.nx || iz >= g.nz ? -1 : iz * g.nx + ix; };
  return { x0: g.x0, z0: g.z0, nx: g.nx, nz: g.nz,
    y: (x, z) => { const i = at(x, z); return i < 0 ? null : g.h[i]; },
    top: (x, z) => { const i = at(x, z); return i < 0 ? null : g.top[i]; },
    floor: (x, z) => { const i = at(x, z); return i < 0 ? null : g.floor[i]; },
    water: (x, z) => { const i = at(x, z); return i >= 0 && g.water[i] === 1; },
    built: (x, z) => { const i = at(x, z); return i >= 0 && g.built[i] === 1; },
    surface: (x, z) => { const i = at(x, z); return i < 0 ? null : g.surface[i]; } };
};
globalThis.survey = (x1, z1, x2, z2) => JSON.parse(H.__read("survey", JSON.stringify({ from: [N(x1), 0, N(z1)], to: [N(x2), 0, N(z2)] })));
globalThis.scan = (opts) => JSON.parse(H.__read("scan", JSON.stringify(opts || {})));
globalThis.paste = (name, at, o) => JSON.parse(H.__paste(String(name), JSON.stringify(at), JSON.stringify(o || {})));
globalThis.plan = (kind, params) => JSON.parse(H.__plan(String(kind), JSON.stringify(params || {})));
globalThis.buildPlan = (id) => JSON.parse(H.__buildPlan(String(id)));
})();
globalThis.blocksIn = function (from, to) {
  const r = scan({ mode: "blocks", from, to });
  const ax = Math.min(from[0], to[0]), az = Math.min(from[2], to[2]);
  const layers = {}; for (const L of r.layers) layers[L.y] = L.grid ? L.grid.split("\\n") : null;
  return (x, y, z) => { const g = layers[y]; if (g === undefined) return null; if (g === null) return "minecraft:air";
    const row = g[z - az]; if (row === undefined) return null; const c = row[x - ax]; if (c === undefined) return null;
    return r.palette[c] || null; };
};
globalThis.block = (x, y, z) => blocksIn([x, y, z], [x, y, z])(x, y, z);
globalThis.line = function (a, b, block) {
  const dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2], n = Math.max(Math.abs(dx), Math.abs(dy), Math.abs(dz));
  for (let i = 0; i <= n; i++) { const t = n ? i / n : 0; set(Math.round(a[0] + dx * t), Math.round(a[1] + dy * t), Math.round(a[2] + dz * t), block); }
};
globalThis.cylinder = function (c, r, h, block, hollow) {
  const rr = (r + 0.5) * (r + 0.5), inn = (r - 0.5) * (r - 0.5);
  for (let dx = -r; dx <= r; dx++) for (let dz = -r; dz <= r; dz++) { const d = dx * dx + dz * dz; if (d > rr || (hollow && d < inn)) continue;
    for (let y = 0; y < h; y++) set(c[0] + dx, c[1] + y, c[2] + dz, block); }
};
globalThis.sphere = function (c, r, block, hollow) {
  const rr = (r + 0.5) * (r + 0.5), inn = (r - 0.5) * (r - 0.5);
  for (let dx = -r; dx <= r; dx++) for (let dy = -r; dy <= r; dy++) for (let dz = -r; dz <= r; dz++) { const d = dx * dx + dy * dy + dz * dz;
    if (d > rr || (hollow && d < inn)) continue; set(c[0] + dx, c[1] + dy, c[2] + dz, block); }
};
globalThis.rand = function (seed) { let s = (seed >>> 0) || 1; return () => { s ^= s << 13; s >>>= 0; s ^= s >> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }; };
(function () {
  const P = new Uint8Array(512); const r = rand(1337); const p = [...Array(256).keys()];
  for (let i = 255; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [p[i], p[j]] = [p[j], p[i]]; }
  for (let i = 0; i < 512; i++) P[i] = p[i & 255];
  const fade = (t) => t * t * t * (t * (t * 6 - 15) + 10), lerp = (a, b, t) => a + t * (b - a);
  const g3 = (h, x, y, z) => { h &= 15; const u = h < 8 ? x : y, v = h < 4 ? y : (h === 12 || h === 14 ? x : z); return ((h & 1) ? -u : u) + ((h & 2) ? -v : v); };
  globalThis.noise3 = function (x, y, z, seed) {
    if (seed) { x += seed * 31.7; z -= seed * 17.3; }
    const X = Math.floor(x) & 255, Y = Math.floor(y) & 255, Z = Math.floor(z) & 255;
    x -= Math.floor(x); y -= Math.floor(y); z -= Math.floor(z);
    const u = fade(x), v = fade(y), w = fade(z);
    const A = P[X] + Y, AA = P[A] + Z, AB = P[A + 1] + Z, B = P[X + 1] + Y, BA = P[B] + Z, BB = P[B + 1] + Z;
    return lerp(lerp(lerp(g3(P[AA], x, y, z), g3(P[BA], x - 1, y, z), u), lerp(g3(P[AB], x, y - 1, z), g3(P[BB], x - 1, y - 1, z), u), v),
      lerp(lerp(g3(P[AA + 1], x, y, z - 1), g3(P[BA + 1], x - 1, y, z - 1), u), lerp(g3(P[AB + 1], x, y - 1, z - 1), g3(P[BB + 1], x - 1, y - 1, z - 1), u), v), w);
  };
  globalThis.noise2 = (x, z, seed) => noise3(x, 0.5, z, seed);
  globalThis.fbm2 = (x, z, octaves, seed) => { let s = 0, a = 1, f = 1, n = 0; for (let i = 0; i < (octaves || 4); i++) { s += a * noise2(x * f, z * f, seed); n += a; a *= 0.5; f *= 2; } return s / n; };
})();
`;

async function run(code: string, world: string, L: Limits): Promise<any> {
  const started = performance.now();
  let hostMs = 0, hostCalls = 0, blocks = 0, outLen = 0, truncated = false;
  const out: string[] = [];
  let cells: Cells | null = null;
  // The wasm memory itself is capped (the runtime's own limit isn't reliable in this build).
  const pages = Math.ceil((L.memoryMb + 32) * 1024 * 1024 / 65536);
  const mod = await newQuickJSWASMModuleFromVariant(newVariant(RELEASE_SYNC, { wasmMemory: new WebAssembly.Memory({ initial: 256, maximum: pages }) }));
  const vm: QuickJSContext = mod.newContext();
  const rt = vm.runtime;
  rt.setMemoryLimit(L.memoryMb * 1024 * 1024);
  rt.setMaxStackSize(256 * 1024);
  const overWall = () => performance.now() - started > L.wallMs;
  rt.setInterruptHandler(() => performance.now() - started - hostMs > L.cpuMs || overWall());
  // Host arguments must be numbers or strings: no objects (their toJSON/getters could re-enter the VM).
  const numArg = (h: QuickJSHandle, n: string) => { if (vm.typeof(h) !== "number") throw new Error(`${n} must be a number`); const v = vm.getNumber(h); if (!Number.isFinite(v)) throw new Error(`${n} must be a number`); return Math.floor(v); };
  const strArg = (h: QuickJSHandle, n: string) => { if (vm.typeof(h) !== "string") throw new Error(`${n} must be a string`); return vm.getString(h); };
  const blk = (s: string) => { const b = s.trim().toLowerCase(); if (!BLOCK_RE.test(b)) throw new Error(`'${s.slice(0, 80)}' isn't a block id`); return b; };
  const put = (x: number, y: number, z: number, b: string) => {
    if (++blocks > L.blocks) throw new Error(`more than ${L.blocks.toLocaleString("en-US")} blocks in one script`);
    if (Math.abs(x) > 29_999_000 || Math.abs(z) > 29_999_000 || y < -64 || y > 1023) throw new Error(`(${x}, ${y}, ${z}) is outside the world`);
    if (!cells) { cells = new Cells(x, z); cells.limit = L.blocks; }
    cells.set(x, y, z, b);
  };
  const def = (name: string, fn: (...a: QuickJSHandle[]) => QuickJSHandle | void) => { const h = vm.newFunction(name, fn); vm.setProp(vm.global, name, h); h.dispose(); };
  const defAsync = (name: string, fn: (...a: QuickJSHandle[]) => string) => {
    const h = vm.newFunction(name, (...hs) => {
      if (++hostCalls > L.hostCalls) throw new Error(`more than ${L.hostCalls} reads/builds in one script`);
      if (overWall()) throw new Error(`over ${L.wallMs / 1000} s wall time`);
      const t0 = performance.now();
      try { return vm.newString(fn(...hs)); }
      finally { hostMs += performance.now() - t0; }
    });
    vm.setProp(vm.global, name, h); h.dispose();
  };
  const left = () => Math.max(1, L.wallMs - (performance.now() - started));
  def("__print", (h) => {
    if (truncated) return;
    const s = strArg(h, "print");
    if (outLen + s.length + 1 > L.outputChars) { out.push(s.slice(0, Math.max(0, L.outputChars - outLen)) + " …(output cut)"); truncated = true; return; }
    out.push(s); outLen += s.length + 1;
  });
  def("__set", (x, y, z, b) => { put(numArg(x, "x"), numArg(y, "y"), numArg(z, "z"), blk(strArg(b, "block"))); });
  def("__get", (x, y, z) => { const b = cells?.get(numArg(x, "x"), numArg(y, "y"), numArg(z, "z")); return b === undefined ? vm.null : vm.newString(b); });
  def("__pending", () => vm.newNumber(cells ? cells.size : 0));
  def("__fill", (x1h, y1h, z1h, x2h, y2h, z2h, bh, mh) => {
    const p = [x1h, y1h, z1h, x2h, y2h, z2h].map((h, i) => numArg(h, "fill corner " + i));
    const b = blk(strArg(bh, "block")), mode = strArg(mh, "mode");
    if (!/^(solid|shell|walls|floor_walls)$/.test(mode)) throw new Error("fill mode: solid | shell | walls | floor_walls");
    const [x1, x2] = [Math.min(p[0], p[3]), Math.max(p[0], p[3])], [y1, y2] = [Math.min(p[1], p[4]), Math.max(p[1], p[4])], [z1, z2] = [Math.min(p[2], p[5]), Math.max(p[2], p[5])];
    if ((x2 - x1 + 1) * (y2 - y1 + 1) * (z2 - z1 + 1) > L.blocks) throw new Error("fill box is bigger than the script's block limit");
    for (let x = x1; x <= x2; x++) for (let y = y1; y <= y2; y++) for (let z = z1; z <= z2; z++) {
      const side = x === x1 || x === x2 || z === z1 || z === z2;
      if (mode === "shell" && !(side || y === y1 || y === y2)) continue;
      if (mode === "walls" && !side) continue;
      if (mode === "floor_walls" && !(side || y === y1)) continue;
      put(x, y, z, b);
    }
  });
  const flushNow = (label: string, waitMs: number) => {
    const c = cells as Cells | null;
    if (!c || !c.size) return { jobs: [], placed: 0 };
    const flat = c.toFlat();
    cells = null;
    return ask("flush", { label, palette: c.palette, flat, blocks }, waitMs, [flat.buffer]);
  };
  defAsync("__flush", (lab) => JSON.stringify(flushNow(strArg(lab, "label"), left())));
  defAsync("__ground", (a, b, c, d) => JSON.stringify(ask("ground", [numArg(a, "x1"), numArg(b, "z1"), numArg(c, "x2"), numArg(d, "z2")], left())));
  defAsync("__read", (k, j) => JSON.stringify(ask("read", { kind: strArg(k, "kind"), json: strArg(j, "options") }, left())));
  defAsync("__paste", (n, at, o) => JSON.stringify(ask("paste", { name: strArg(n, "name"), at: strArg(at, "at"), o: strArg(o, "options"), blocks }, left())));
  defAsync("__plan", (k, p) => JSON.stringify(ask("plan", { kind: strArg(k, "kind"), params: strArg(p, "params") }, left())));
  defAsync("__buildPlan", (id) => JSON.stringify(ask("buildPlan", { id: strArg(id, "plan id"), blocks }, left())));
  { const h = vm.newString(world); vm.setProp(vm.global, "WORLD", h); h.dispose(); }

  const pre = vm.evalCode(PRELUDE, "prelude.js");
  if (pre.error) { const e = vm.dump(pre.error); pre.error.dispose(); throw new Error("prelude failed: " + JSON.stringify(e)); }
  pre.value.dispose();
  const r = vm.evalCode(code, "script.js");
  let result: any, error: string | undefined;
  if (r.error) {
    let e: any; try { e = vm.dump(r.error); } catch { e = "error"; } r.error.dispose();
    const msg = e && typeof e === "object" ? `${e.name || "Error"}: ${e.message}` : String(e);
    error = /interrupted/.test(msg) ? `stopped: over ${overWall() ? L.wallMs / 1000 + " s wall time" : L.cpuMs / 1000 + " s of CPU"}` : msg.slice(0, 400);
    const at = e?.stack ? String(e.stack).split("\n").find((l: string) => /script\.js/.test(l)) : undefined;
    if (at) error += " @ " + at.trim().slice(0, 80);
  } else {
    try { const v = vm.dump(r.value); result = typeof v === "string" ? v.slice(0, 2000) : JSON.stringify(v)?.slice(0, 2000); } catch { result = "(unreadable)"; }
    r.value.dispose();
  }
  let notBuilt = 0;
  // pending blocks get built at the end (the build may take longer than the script's own time)
  if (!error) { try { flushNow("", 300_000); } catch (e: any) { error = e?.message || String(e); } }
  else notBuilt = (cells as Cells | null)?.size ?? 0;
  try { vm.dispose(); } catch { /* leaked handles: the worker is thrown away anyway */ }
  return { error, result, output: out.join("\n"), notBuilt, used: `${(performance.now() - started) / 1000 | 0}s, ${blocks.toLocaleString("en-US")} blocks, ${hostCalls} reads/builds` };
}

self.onmessage = (e: MessageEvent) => {
  const m = e.data;
  if (m?.type === "run") {
    port = m.port;
    run(String(m.code), String(m.world), m.limits)
      .then((result) => self.postMessage({ type: "done", result }))
      .catch((err) => self.postMessage({ type: "done", result: { error: String(err?.message || err).slice(0, 400) } }));
  }
};
