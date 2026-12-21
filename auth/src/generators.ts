// Generators as open plans (the plan_rail / build_rail pattern for everything else):
// plan_X reads the terrain once and returns a short summary + plan_id; plan_detail
// reads any part of the plan; plan_patch edits cells or params; build_plan builds it
// (split into jobs, each verified, each undoable). Plans are per caller and expire.
import { Cells, type Ctx, type Ground, ground, gAt, known, countsText, buildCells, mergeVerify } from "./buildtools.ts";
import type { ServerId } from "./servers.ts";

export type Pt = number[]; // [x,z] or [x,y,z]
export type Plan = {
  id: string; kind: string; userId: string; world: string; srv: ServerId; created: number;
  params: any; cells: Cells; patches: Map<string, string>; summary: any; line?: Array<{ x: number; z: number; y: number }>; built?: string[];
};
const PLANS = new Map<string, Plan>();
// Memory: about 130 bytes per planned cell in a 512 MB process.
const PLAN_MAX = 500_000, ALL_PLANS_MAX = 1_000_000;
let generating = false;   // one plan is generated at a time, server-wide (bounds peak memory)
let capNow = PLAN_MAX;
function newCells(ox: number, oz: number): Cells { const c = new Cells(ox, oz); c.limit = capNow; return c; }
function setCap(except?: Plan): void {
  let used = 0; for (const p of PLANS.values()) if (p !== except) used += p.cells.size;
  capNow = Math.min(PLAN_MAX, ALL_PLANS_MAX - used);
  if (capNow < 10_000) throw new Error("The server is holding too many open plans right now; build or wait for some to expire, then try again.");
}
const TTL = 60 * 60_000;
let seq = 0;
function prune(): void { const cut = Date.now() - TTL; for (const [k, p] of PLANS) if (p.created < cut) PLANS.delete(k); }
export function getPlan(id: string, userId: string): Plan {
  prune();
  const p = PLANS.get(String(id));
  if (!p || p.userId !== userId) throw new Error("Unknown or expired plan (plans last 60 minutes and belong to whoever made them). Plan it again.");
  return p;
}

// ── small helpers ──────────────────────────────────────────────────────────
const hash = (x: number, y: number, z: number) => { let h = (x * 374761393 + y * 668265263 + z * 2147483647) | 0; h = (h ^ (h >>> 13)) * 1274126177; return ((h ^ (h >>> 16)) >>> 0) / 4294967296; };
const int = (v: any, d: number, lo: number, hi: number, name: string) => {
  if (v === undefined || v === null) return d;
  if (!Number.isInteger(v) || v < lo || v > hi) throw new Error(`${name} must be a whole number ${lo}..${hi}.`);
  return v;
};
const blockArg = (v: any, d: string) => {
  if (v === undefined || v === null || v === "") return d;
  const s = String(v).trim().toLowerCase();
  if (!/^(minecraft:)?[a-z0-9_]{2,60}(\[[a-z0-9_=,]{1,200}\])?$/.test(s)) throw new Error(`'${v}' isn't a block id (e.g. 'stone_bricks' or 'oak_stairs[facing=east]').`);
  return s;
};
const withState = (b: string, st: string) => (b.includes("[") ? b.replace("]", "," + st + "]") : `${b}[${st}]`);
const DIRS: Record<string, [number, number]> = { north: [0, -1], south: [0, 1], east: [1, 0], west: [-1, 0] };
const facingOf = (dx: number, dz: number) => (Math.abs(dx) >= Math.abs(dz) ? (dx > 0 ? "east" : "west") : (dz > 0 ? "south" : "north"));

type Family = { body: string[]; trim: string; stairs: string; slab: string; wall: string; floor: string };
const FAMILIES: Record<string, Family> = {
  stone: { body: ["stone_bricks", "stone_bricks", "stone_bricks", "stone_bricks", "stone_bricks", "stone_bricks", "mossy_stone_bricks", "cracked_stone_bricks"], trim: "chiseled_stone_bricks", stairs: "stone_brick_stairs", slab: "stone_brick_slab", wall: "stone_brick_wall", floor: "stone_bricks" },
  cobble: { body: ["cobblestone", "cobblestone", "cobblestone", "mossy_cobblestone"], trim: "stone_bricks", stairs: "cobblestone_stairs", slab: "cobblestone_slab", wall: "cobblestone_wall", floor: "cobblestone" },
  deepslate: { body: ["deepslate_bricks", "deepslate_bricks", "deepslate_bricks", "cracked_deepslate_bricks", "deepslate_tiles"], trim: "polished_deepslate", stairs: "deepslate_brick_stairs", slab: "deepslate_brick_slab", wall: "deepslate_brick_wall", floor: "deepslate_tiles" },
  sandstone: { body: ["cut_sandstone", "cut_sandstone", "sandstone", "smooth_sandstone"], trim: "chiseled_sandstone", stairs: "sandstone_stairs", slab: "sandstone_slab", wall: "sandstone_wall", floor: "smooth_sandstone" },
  blackstone: { body: ["polished_blackstone_bricks", "polished_blackstone_bricks", "polished_blackstone_bricks", "cracked_polished_blackstone_bricks"], trim: "chiseled_polished_blackstone", stairs: "polished_blackstone_brick_stairs", slab: "polished_blackstone_brick_slab", wall: "polished_blackstone_brick_wall", floor: "polished_blackstone" },
  brick: { body: ["bricks"], trim: "stone_bricks", stairs: "brick_stairs", slab: "brick_slab", wall: "brick_wall", floor: "bricks" },
  tuff: { body: ["tuff_bricks", "tuff_bricks", "tuff_bricks", "polished_tuff"], trim: "chiseled_tuff_bricks", stairs: "tuff_brick_stairs", slab: "tuff_brick_slab", wall: "tuff_brick_wall", floor: "polished_tuff" },
  mud: { body: ["mud_bricks"], trim: "packed_mud", stairs: "mud_brick_stairs", slab: "mud_brick_slab", wall: "mud_brick_wall", floor: "packed_mud" },
  prismarine: { body: ["prismarine_bricks", "prismarine_bricks", "prismarine"], trim: "dark_prismarine", stairs: "prismarine_brick_stairs", slab: "prismarine_brick_slab", wall: "prismarine_wall", floor: "dark_prismarine" },
  wood: { body: ["spruce_planks"], trim: "stripped_spruce_log", stairs: "spruce_stairs", slab: "spruce_slab", wall: "spruce_fence", floor: "spruce_planks" },
  oak: { body: ["oak_planks"], trim: "stripped_oak_log", stairs: "oak_stairs", slab: "oak_slab", wall: "oak_fence", floor: "oak_planks" },
};
export const STYLES = Object.keys(FAMILIES);
function family(a: any): Family {
  const s = String(a?.style ?? "stone").toLowerCase();
  const f = FAMILIES[s];
  if (!f) throw new Error(`style: ${STYLES.join(" | ")} (or give block/stairs/slab/wall yourself)`);
  const o: Family = { ...f, body: [...f.body] };
  if (a?.block) o.body = [blockArg(a.block, "")];
  for (const k of ["trim", "stairs", "slab", "wall", "floor"] as const) if (a?.[k]) o[k] = blockArg(a[k], o[k]);
  return o;
}
const pick = (f: Family, x: number, y: number, z: number) => f.body[Math.floor(hash(x, y, z) * f.body.length)];
const SLAB_OF: Record<string, string> = {
  stone_bricks: "stone_brick_slab", cobblestone: "cobblestone_slab", smooth_stone: "smooth_stone_slab", stone: "stone_slab", polished_andesite: "polished_andesite_slab",
  andesite: "andesite_slab", bricks: "brick_slab", mud_bricks: "mud_brick_slab", packed_mud: "mud_brick_slab", deepslate_bricks: "deepslate_brick_slab", deepslate_tiles: "deepslate_tile_slab",
  polished_deepslate: "polished_deepslate_slab", cobbled_deepslate: "cobbled_deepslate_slab", sandstone: "sandstone_slab", smooth_sandstone: "smooth_sandstone_slab",
  cut_sandstone: "cut_sandstone_slab", polished_blackstone_bricks: "polished_blackstone_brick_slab", polished_blackstone: "polished_blackstone_slab", tuff_bricks: "tuff_brick_slab",
  polished_tuff: "polished_tuff_slab", prismarine_bricks: "prismarine_brick_slab", dark_prismarine: "dark_prismarine_slab", dirt_path: "mud_brick_slab", gravel: "cobblestone_slab",
  quartz_block: "quartz_slab", smooth_quartz: "smooth_quartz_slab", red_sandstone: "red_sandstone_slab", granite: "granite_slab", polished_granite: "polished_granite_slab",
  diorite: "diorite_slab", polished_diorite: "polished_diorite_slab", mossy_cobblestone: "mossy_cobblestone_slab", mossy_stone_bricks: "mossy_stone_brick_slab",
};
function slabFor(block: string): string {
  const b = block.replace(/^minecraft:/, "").replace(/\[.*$/, "");
  if (SLAB_OF[b]) return SLAB_OF[b];
  const m = b.match(/^([a-z_]+)_planks$/); if (m) return `${m[1]}_slab`;
  return "smooth_stone_slab";
}

/** 4-connected centerline through the points (closed: back to the first). */
function rasterize(pts: Pt[], closed: boolean): Array<{ x: number; z: number; dx: number; dz: number; seg: number }> {
  const P = pts.map((p) => [p[0], p[p.length - 1]]);
  if (closed) P.push(P[0]);
  const out: Array<{ x: number; z: number; dx: number; dz: number; seg: number }> = [];
  for (let s = 0; s + 1 < P.length; s++) {
    let [x, z] = P[s]; const [x2, z2] = P[s + 1];
    const dx = Math.abs(x2 - x), dz = Math.abs(z2 - z), sx = x < x2 ? 1 : -1, sz = z < z2 ? 1 : -1;
    const ux = (x2 - x) / Math.max(1, Math.hypot(x2 - x, z2 - z)), uz = (z2 - z) / Math.max(1, Math.hypot(x2 - x, z2 - z));
    let err = dx - dz;
    if (s === 0) out.push({ x, z, dx: ux, dz: uz, seg: s });
    while (x !== x2 || z !== z2) {
      const e2 = 2 * err;
      if (e2 > -dz && (e2 < dx ? Math.abs(err - dz) <= Math.abs(err + dx) : true)) { err -= dz; x += sx; }
      else { err += dx; z += sz; }
      out.push({ x, z, dx: ux, dz: uz, seg: s });
    }
  }
  if (closed && out.length > 1) out.pop();
  return out;
}
/** Float profile with |slope| ≤ s hugging the target, rounded (s=0.5 never gives two rises in a row). */
function profile(target: number[], s: number, fixed?: Map<number, number>): number[] {
  const n = target.length, y = target.slice();
  if (fixed) for (const [i, v] of fixed) y[i] = v;
  for (let pass = 0; pass < 3; pass++) {
    for (let i = 1; i < n; i++) { if (fixed?.has(i)) continue; y[i] = Math.min(Math.max(y[i], y[i - 1] - s), y[i - 1] + s); }
    for (let i = n - 2; i >= 0; i--) { if (fixed?.has(i)) continue; y[i] = Math.min(Math.max(y[i], y[i + 1] - s), y[i + 1] + s); }
  }
  return y.map((v) => Math.floor(v + 0.5));
}
function smooth(v: number[], win: number, closed = false): number[] {
  const n = v.length, out = new Array(n);
  for (let i = 0; i < n; i++) {
    const w: number[] = [];
    for (let k = -win; k <= win; k++) { let j = i + k; if (closed) j = (j + n) % n; if (j >= 0 && j < n) w.push(v[j]); }
    w.sort((a, b) => a - b); out[i] = w[w.length >> 1];   // running median: ignores single spikes (trees missed, holes)
  }
  return out;
}
function groundAt(g: Ground, x: number, z: number, fallback: number): number { const i = gAt(g, x, z); return known(g, i) ? g.h[i] : fallback; }
function bboxOf(pts: Pt[], pad: number): [number, number, number, number] {
  const xs = pts.map((p) => p[0]), zs = pts.map((p) => p[p.length - 1]);
  return [Math.min(...xs) - pad, Math.min(...zs) - pad, Math.max(...xs) + pad, Math.max(...zs) + pad];
}
function ptsArg(a: any, min: number, max: number): Pt[] {
  const p = a?.points;
  if (!Array.isArray(p) || p.length < min || p.length > max) throw new Error(`points: ${min}-${max} of [x,z] or [x,y,z].`);
  for (const q of p) if (!Array.isArray(q) || (q.length !== 2 && q.length !== 3) || !q.every((n: any) => Number.isInteger(n)) || Math.abs(q[0]) > 29_999_000 || Math.abs(q[q.length - 1]) > 29_999_000) throw new Error("Each point is [x,z] or [x,y,z] (integers).");
  return p;
}
function lengthOf(pts: Pt[], closed: boolean): number {
  let L = 0; const P = closed ? [...pts, pts[0]] : pts;
  for (let i = 1; i < P.length; i++) L += Math.hypot(P[i][0] - P[i - 1][0], P[i][P[i].length - 1] - P[i - 1][P[i - 1].length - 1]);
  return L;
}
/** Perpendicular offsets for a width-w band: -(w-1)/2 .. w/2 */
const band = (w: number) => { const o: number[] = []; for (let k = -Math.floor((w - 1) / 2); k <= Math.floor(w / 2); k++) o.push(k); return o; };

/** Standing height when you walk along a line of cells: full block top = y+1, bottom slab = y+0.5, stairs count as half steps. */
function maxStep(surfaces: number[]): number { let m = 0; for (let i = 1; i < surfaces.length; i++) m = Math.max(m, Math.abs(surfaces[i] - surfaces[i - 1])); return m; }

// ── wall ───────────────────────────────────────────────────────────────────
async function genWall(ctx: Ctx, a: any): Promise<{ cells: Cells; summary: any; line: Plan["line"] }> {
  const pts = ptsArg(a, 2, 64), closed = !!a.closed;
  const H = int(a.height, 6, 2, 48, "height"), W = int(a.width, 3, 1, 9, "width");
  const prof = String(a.profile ?? "follow"); if (!/^(follow|level)$/.test(prof)) throw new Error("profile: follow | level");
  const cren = a.crenellation !== false, lampEvery = a.lamps === false ? 0 : int(a.lamp_every, 12, 4, 64, "lamp_every");
  const lamp = blockArg(a.lamp, "lantern");
  const f = family(a);
  const [x1, z1, x2, z2] = bboxOf(pts, W + 2);
  const g = await ground(ctx, x1, z1, x2, z2);
  const line = rasterize(pts, closed);
  const off = band(W);
  // ground under each centerline cell = the lowest ground across the wall's width (no floating edges)
  const base = line.map((c) => {
    let m = Infinity; for (const k of off) for (const q of off) { const i = gAt(g, c.x + k, c.z + q); if (known(g, i)) m = Math.min(m, g.h[i]); }
    return m === Infinity ? groundAt(g, c.x, c.z, 64) : m;
  });
  const fixedTop = Number.isInteger(a.top_y) ? a.top_y : null;
  let top: number[];
  if (prof === "level" || fixedTop !== null) { const t = fixedTop ?? Math.max(...base) + H; top = line.map(() => t); }
  else top = profile(smooth(base, 3, closed).map((v) => v + H), 0.5);
  // stamp the band; owner = first centerline index that reaches the cell
  const owner = new Map<string, number>();
  line.forEach((c, i) => {   // a W x W square at every centerline cell: solid on bends and diagonals
    for (const k of off) for (const q of off) { const key = `${c.x + k},${c.z + q}`; if (!owner.has(key)) owner.set(key, i); }
  });
  const cells = newCells(Math.round((x1 + x2) / 2), Math.round((z1 + z2) / 2));
  let crossesBuilt = 0, deepest = 0, lamps = 0;
  const isWall = (x: number, z: number) => owner.has(`${x},${z}`);
  for (const [key, i] of owner) {
    const [x, z] = key.split(",").map(Number);
    const gi = gAt(g, x, z);
    const gy = known(g, gi) ? g.h[gi] : base[i];
    const floorY = known(g, gi) ? (g.water[gi] ? g.floor[gi] : gy - 2) : gy - 2;
    if (known(g, gi) && g.built[gi]) crossesBuilt++;
    deepest = Math.max(deepest, gy - floorY);
    const t = top[i];
    for (let y = Math.max(floorY, t - 80); y < t; y++) cells.set(x, y, z, pick(f, x, y, z));
    const edge = !isWall(x + 1, z) || !isWall(x - 1, z) || !isWall(x, z + 1) || !isWall(x, z - 1);
    cells.set(x, t, z, edge ? f.trim : f.floor);
    // clear trees/bumps above the walkway
    for (let y = t + 1; y <= t + 3; y++) cells.add(x, y, z, "air");
    if (cren && (edge || W <= 2) && (i % 2 === 0)) {
      cells.set(x, t + 1, z, pick(f, x, t + 1, z));
      if (lampEvery && i % lampEvery === 0 && edge) { cells.set(x, t + 2, z, lamp); lamps++; }
    }
    // half-step where the walkway rises, on walkway cells only
    if (!edge || W <= 2) {
      const up = (i + 1 < top.length && top[i + 1] > t) || (i > 0 && top[i - 1] > t);
      if (up && !(cren && (edge || W <= 2) && i % 2 === 0)) cells.set(x, t + 1, z, withState(f.slab, "type=bottom"));
    }
  }
  if (lampEvery && !cren) line.forEach((c, i) => { if (i % lampEvery === 0) { cells.set(c.x, top[i] + 1, c.z, lamp); lamps++; } });
  const L = Math.round(lengthOf(pts, closed));
  return {
    cells, line: line.map((c, i) => ({ x: c.x, z: c.z, y: top[i] })),
    summary: {
      what: `${closed ? "closed " : ""}wall ${L} blocks long, ${W} wide, ${prof === "level" || fixedTop !== null ? `level top at y ${top[0]}` : `${H} above ground, top y ${Math.min(...top)}..${Math.max(...top)}`}`,
      details: `${cren ? "crenellated, " : ""}${lamps} lamps, foundation down to ${deepest} below the surface (to the bed under water)`,
      warnings: crossesBuilt ? [`crosses ${crossesBuilt} columns of existing builds — check with plan_detail view:'top' or move the line`] : undefined,
    },
  };
}

// ── road ───────────────────────────────────────────────────────────────────
async function genRoad(ctx: Ctx, a: any): Promise<{ cells: Cells; summary: any; line: Plan["line"] }> {
  const pts = ptsArg(a, 2, 64);
  const W = int(a.width, 3, 1, 15, "width"), clear = int(a.clearance, 4, 2, 8, "clearance");
  const surface = blockArg(a.surface, "stone_bricks"), kerb = a.kerbs === false ? null : blockArg(typeof a.kerbs === "string" ? a.kerbs : a.kerb, W >= 3 ? "polished_andesite" : "");
  const fill = blockArg(a.fill, "cobblestone"), slab = blockArg(a.slab, slabFor(surface));
  const lightEvery = a.lights === false ? 0 : int(a.light_every, 14, 4, 64, "light_every");
  const post = blockArg(a.post, "spruce_fence"), lamp = blockArg(a.lamp, "lantern");
  const [x1, z1, x2, z2] = bboxOf(pts, Math.ceil(W / 2) + 3);
  const g = await ground(ctx, x1, z1, x2, z2);
  const line = rasterize(pts, false);
  const pinned = new Map<number, number>();
  // ends (and any [x,y,z] point) pin the road surface
  pts.forEach((p, k) => { if (p.length === 3) { const idx = k === 0 ? 0 : k === pts.length - 1 ? line.length - 1 : line.findIndex((c) => c.x === p[0] && c.z === p[2]); if (idx >= 0) pinned.set(idx, p[1]); } });
  const gl = line.map((c) => { const i = gAt(g, c.x, c.z); return known(g, i) ? (g.water[i] ? g.h[i] : g.h[i]) : 64; });
  const y = profile(smooth(gl, 4), 0.5, pinned);
  const off = band(W + (kerb ? 2 : 0));
  const owner = new Map<string, { i: number; k: number }>();
  line.forEach((c, i) => {
    const px = Math.abs(c.dx) >= Math.abs(c.dz) ? 0 : 1, pz = 1 - px;
    for (const k of off) { const key = `${c.x + px * k},${c.z + pz * k}`; if (!owner.has(key)) owner.set(key, { i, k }); }
  });
  const cells = newCells(Math.round((x1 + x2) / 2), Math.round((z1 + z2) / 2));
  let cut = 0, filled = 0, crossesBuilt = 0, lights = 0, water = 0;
  const kMin = off[0], kMax = off[off.length - 1];
  for (const [key, { i, k }] of owner) {
    const [x, z] = key.split(",").map(Number);
    const ry = y[i], gi = gAt(g, x, z);
    const gy = known(g, gi) ? g.h[gi] : ry;
    if (known(g, gi) && g.built[gi]) crossesBuilt++;
    if (known(g, gi) && g.water[gi]) water++;
    const isKerb = !!kerb && (k === kMin || k === kMax);
    cells.set(x, ry, z, isKerb ? kerb! : surface);
    const bottom = known(g, gi) && g.water[gi] ? g.floor[gi] + 1 : gy + 1;
    for (let yy = Math.max(bottom, ry - 24); yy < ry; yy++) { cells.set(x, yy, z, fill); filled++; }
    const above = known(g, gi) ? Math.max(gy, g.top[gi]) : ry;
    for (let yy = ry + 1; yy <= Math.max(ry + clear, Math.min(above, ry + clear + 12)); yy++) { cells.set(x, yy, z, "air"); if (yy <= gy) cut++; }
    if (!isKerb) { const up = (i + 1 < y.length && y[i + 1] > ry) || (i > 0 && y[i - 1] > ry); if (up) cells.set(x, ry + 1, z, withState(slab, "type=bottom")); }
  }
  if (lightEvery) line.forEach((c, i) => {
    if (i % lightEvery !== Math.floor(lightEvery / 2)) return;
    const px = Math.abs(c.dx) >= Math.abs(c.dz) ? 0 : 1, pz = 1 - px, side = (Math.floor(i / lightEvery) % 2) ? kMax + 1 : kMin - 1;
    const x = c.x + px * side, z = c.z + pz * side, ry = y[i];
    const gi = gAt(g, x, z), gy = known(g, gi) ? g.h[gi] : ry;
    for (let yy = Math.max(gy + 1, ry - 24); yy <= ry; yy++) cells.set(x, yy, z, fill);
    cells.set(x, ry + 1, z, post); cells.set(x, ry + 2, z, post); cells.set(x, ry + 3, z, lamp); lights++;
  });
  const surf = y.map((v, i) => v + 1 + ((i + 1 < y.length && y[i + 1] > v) || (i > 0 && y[i - 1] > v) ? 0.5 : 0));
  return {
    cells, line: line.map((c, i) => ({ x: c.x, z: c.z, y: y[i] })),
    summary: {
      what: `road ${Math.round(lengthOf(pts, false))} blocks, ${W} wide${kerb ? " + kerbs" : ""}, ${surface.replace(/\[.*/, "")}, surface y ${Math.min(...y)}..${Math.max(...y)}`,
      details: `${lights} lights; cuts ${cut} blocks, fills ${filled}; ${water ? water + " cells over water (filled up from the bed); " : ""}max step ${maxStep(surf)} (slab half-steps on every rise)`,
      warnings: crossesBuilt ? [`crosses ${crossesBuilt} columns of existing builds`] : undefined,
    },
  };
}

// ── stairs ─────────────────────────────────────────────────────────────────
async function genStairs(ctx: Ctx, a: any): Promise<{ cells: Cells; summary: any; line: Plan["line"] }> {
  const A = a.from, B = a.to;
  for (const p of [A, B]) if (!Array.isArray(p) || p.length !== 3 || !p.every((n: any) => Number.isInteger(n))) throw new Error("from/to: [x,y,z] of the floor block you stand on at each end.");
  const W = int(a.width, 3, 1, 9, "width"), clear = int(a.clearance, 3, 2, 6, "clearance");
  const f = family(a);
  const rails = String(a.rails ?? "none"); if (!/^(none|wall|fence)$/.test(rails)) throw new Error("rails: none | wall | fence");
  const support = String(a.support ?? "solid"); if (!/^(solid|none)$/.test(support)) throw new Error("support: solid | none");
  const [lo, hi] = A[1] <= B[1] ? [A, B] : [B, A];
  const H = hi[1] - lo[1];
  // path: along the longer axis first, then the other (L-shape with a landing)
  const dx = hi[0] - lo[0], dz = hi[2] - lo[2];
  const path: Array<{ x: number; z: number; dir: string; landing: boolean }> = [];
  const xFirst = Math.abs(dx) >= Math.abs(dz);
  let x = lo[0], z = lo[2];
  const legs: Array<[string, number]> = xFirst ? [["x", dx], ["z", dz]] : [["z", dz], ["x", dx]];
  for (let L = 0; L < 2; L++) {
    const [ax, d] = legs[L]; const s = Math.sign(d);
    for (let k = 0; k < Math.abs(d); k++) {
      if (ax === "x") x += s; else z += s;
      path.push({ x, z, dir: ax === "x" ? (s > 0 ? "east" : "west") : (s > 0 ? "south" : "north"), landing: false });
    }
    if (L === 0 && Math.abs(legs[1][1]) > 0 && path.length) path[path.length - 1].landing = true;
  }
  path.pop(); // the last cell is the upper floor itself: leave it as it is
  const eligible = path.map((c, i) => (c.landing ? -1 : i)).filter((i) => i >= 0);
  if (H > eligible.length) throw new Error(`A rise of ${H} needs at least ${H + 1 + (eligible.length < path.length ? 1 : 0)} blocks of run between the ends; these are ${path.length + 1} apart. Move an end further away (or add a turn with a second plan_stairs).`);
  const rise = new Set<number>();
  for (let j = 0; j < H; j++) rise.add(eligible[Math.min(eligible.length - 1, Math.floor((j + 0.5) * eligible.length / H))]);
  const g = await ground(ctx, Math.min(lo[0], hi[0]) - W - 2, Math.min(lo[2], hi[2]) - W - 2, Math.max(lo[0], hi[0]) + W + 2, Math.max(lo[2], hi[2]) + W + 2);
  const cells = newCells(Math.round((lo[0] + hi[0]) / 2), Math.round((lo[2] + hi[2]) / 2));
  let level = lo[1];
  const surf: number[] = [lo[1] + 1];
  const off = band(W);
  const line: Plan["line"] = [];
  path.forEach((c, i) => {
    const isRise = rise.has(i);
    if (isRise) level++;
    const [ux, uz] = DIRS[c.dir];
    const px = uz !== 0 ? 1 : 0, pz = ux !== 0 ? 1 : 0;
    const spots: Array<[number, number, boolean]> = [];
    if (c.landing) { for (const k of off) for (const m of off) spots.push([c.x + k, c.z + m, false]); }
    else for (const k of off) spots.push([c.x + px * k, c.z + pz * k, false]);
    if (rails !== "none" && !c.landing) { spots.push([c.x + px * (off[0] - 1), c.z + pz * (off[0] - 1), true]); spots.push([c.x + px * (off[off.length - 1] + 1), c.z + pz * (off[off.length - 1] + 1), true]); }
    for (const [sx, sz, rail] of spots) {
      if (rail) {
        cells.set(sx, level, sz, pick(f, sx, level, sz));
        cells.set(sx, level + 1, sz, rails === "wall" ? f.wall : "spruce_fence");
      } else {
        cells.set(sx, level, sz, isRise ? withState(f.stairs, `facing=${c.dir},half=bottom`) : f.floor);
        for (let yy = level + 1; yy <= level + clear; yy++) cells.add(sx, yy, sz, "air");
      }
      if (support === "solid") {
        const gi = gAt(g, sx, sz), gy = known(g, gi) ? (g.water[gi] ? g.floor[gi] : g.h[gi]) : level - 1;
        for (let yy = Math.max(gy + 1, level - 32); yy < level; yy++) cells.add(sx, yy, sz, pick(f, sx, yy, sz));
      }
    }
    surf.push(isRise ? level + 0.5 : level + 1);
    if (isRise) surf.push(level + 1);
    line.push({ x: c.x, z: c.z, y: level });
  });
  surf.push(hi[1] + 1);
  const step = maxStep(surf);
  return {
    cells, line,
    summary: {
      what: `stairs ${lo.join(" ")} → ${hi.join(" ")}: rise ${H} over ${path.length + 1} blocks, ${W} wide${eligible.length < path.length ? ", one landing at the turn" : ""}`,
      details: `${f.stairs} steps, ${rails === "none" ? "no rails" : rails + " rails"}, ${support === "solid" ? "solid support down to the ground" : "no support"}; walk check: max step ${step} ${step <= 0.5 ? "(no jumps)" : "(TOO STEEP)"}`,
    },
  };
}

// ── tower ──────────────────────────────────────────────────────────────────
async function genTower(ctx: Ctx, a: any): Promise<{ cells: Cells; summary: any }> {
  const c = a.center;
  if (!Array.isArray(c) || (c.length !== 2 && c.length !== 3) || !c.every((n: any) => Number.isInteger(n))) throw new Error("center: [x,z] (base on the ground) or [x,y,z] (floor at y).");
  const R = int(a.radius, 4, 2, 16, "radius"), H = int(a.height, 16, 5, 120, "height");
  const shape = String(a.shape ?? "round"); if (!/^(round|square)$/.test(shape)) throw new Error("shape: round | square");
  const roof = String(a.roof ?? "cone"); if (!/^(cone|flat|crenellated|none)$/.test(roof)) throw new Error("roof: cone | flat | crenellated | none");
  const floorEvery = int(a.floor_every, 5, 3, 12, "floor_every");
  const windows = String(a.windows ?? "glass"); if (!/^(glass|slit|none)$/.test(windows)) throw new Error("windows: glass | slit | none");
  const door = a.door === false || a.door === "none" ? null : String(a.door ?? "south"); if (door && !DIRS[door]) throw new Error("door: north | south | east | west | none");
  const f = family(a);
  const roofBlock = blockArg(a.roof_block, "deepslate_tiles"), roofStairs = blockArg(a.roof_stairs, a.roof_block ? slabFor(roofBlock).replace(/_slab$/, "_stairs") : "deepslate_tile_stairs");
  const cx = c[0], cz = c[c.length - 1];
  const g = await ground(ctx, cx - R - 2, cz - R - 2, cx + R + 2, cz + R + 2);
  const inside = (dx: number, dz: number, r: number) => shape === "square" ? Math.max(Math.abs(dx), Math.abs(dz)) <= r : dx * dx + dz * dz <= (r + 0.5) * (r + 0.5);
  const fp: Array<[number, number]> = [];
  for (let dx = -R; dx <= R; dx++) for (let dz = -R; dz <= R; dz++) if (inside(dx, dz, R)) fp.push([dx, dz]);
  const gys = fp.map(([dx, dz]) => groundAt(g, cx + dx, cz + dz, 64)).sort((p, q) => p - q);
  const base = c.length === 3 ? c[1] : gys[gys.length >> 1];
  const isWall = (dx: number, dz: number) => inside(dx, dz, R) && !inside(dx, dz, R - 1);
  const cells = newCells(cx, cz);
  const top = base + H;
  const ladder: [number, number] = [R - 1, 0];   // inside the east wall, facing west
  for (const [dx, dz] of fp) {
    const x = cx + dx, z = cz + dz, gi = gAt(g, x, z);
    const gy = known(g, gi) ? (g.water[gi] ? g.floor[gi] : g.h[gi]) : base - 1;
    for (let y = Math.max(gy - 1, base - 40); y <= base; y++) cells.set(x, y, z, pick(f, x, y, z));     // foundation + ground floor
    for (let y = base + 1; y <= top; y++) {
      if (isWall(dx, dz)) cells.set(x, y, z, pick(f, x, y, z));
      else if ((y - base) % floorEvery === 0 && y < top) cells.set(x, y, z, dx === ladder[0] && dz === ladder[1] ? "air" : f.floor);
      else if (y === top) cells.set(x, y, z, dx === ladder[0] && dz === ladder[1] && roof !== "cone" ? "air" : f.floor);
      else cells.set(x, y, z, "air");
    }
  }
  for (let y = base + 1; y <= top; y++) cells.set(cx + ladder[0], y, cz + ladder[1], "ladder[facing=west]");
  // windows on each storey, on the four sides (not where the ladder is)
  if (windows !== "none") for (let y = base + 3; y < top - 1; y += floorEvery) for (const [n, [ux, uz]] of Object.entries(DIRS)) {
    if (n === "east") continue;
    let r = R; while (r > 0 && !isWall(ux * r, uz * r)) r--;
    const x = cx + ux * r, z = cz + uz * r;
    for (const yy of windows === "slit" ? [y, y + 1] : [y]) cells.set(x, yy, z, windows === "glass" ? "glass_pane" : "air");
  }
  if (door) {
    const [ux, uz] = DIRS[door]; let r = R; while (r > 0 && !isWall(ux * r, uz * r)) r--;
    const x = cx + ux * r, z = cz + uz * r;
    cells.set(x, base + 1, z, `spruce_door[facing=${door},half=lower,hinge=left]`); cells.set(x, base + 2, z, `spruce_door[facing=${door},half=upper,hinge=left]`);
    cells.set(x + ux, base, z + uz, f.floor); cells.add(x + ux, base + 1, z + uz, "air"); cells.add(x + ux, base + 2, z + uz, "air");
  }
  for (let y = base; y < top; y += floorEvery) cells.set(cx, y + 1, cz, "lantern");
  if (roof === "crenellated" || roof === "flat") {
    for (const [dx, dz] of fp) if (isWall(dx, dz)) {
      const x = cx + dx, z = cz + dz;
      if (roof === "crenellated") { if ((dx + dz) % 2 === 0) cells.set(x, top + 1, z, pick(f, x, top + 1, z)); else cells.set(x, top + 1, z, withState(f.slab, "type=bottom")); }
    }
  } else if (roof === "cone") {
    const rr = R + 1;
    for (let l = 0; l <= rr * 2; l++) {
      const r = rr - l / 2; if (r < 0) break;
      const y = top + 1 + l;
      for (let dx = -rr; dx <= rr; dx++) for (let dz = -rr; dz <= rr; dz++) {
        const inR = shape === "square" ? Math.max(Math.abs(dx), Math.abs(dz)) <= r : dx * dx + dz * dz <= (r + 0.5) * (r + 0.5);
        const inNext = shape === "square" ? Math.max(Math.abs(dx), Math.abs(dz)) <= r - 1 : dx * dx + dz * dz <= (r - 0.5) * (r - 0.5);
        if (!inR) continue;
        const x = cx + dx, z = cz + dz;
        if (!inNext) cells.set(x, y, z, withState(roofStairs, `facing=${facingOf(-dx, -dz)},half=bottom`));
        else if (!(shape === "square" ? Math.max(Math.abs(dx), Math.abs(dz)) <= r - 2 : dx * dx + dz * dz <= (r - 1.5) * (r - 1.5))) cells.set(x, y, z, roofBlock);
        else cells.add(x, y, z, "air");
      }
      if (r <= 0.5) { cells.set(cx, y + 1, cz, "lightning_rod"); break; }
    }
  }
  return {
    cells,
    summary: {
      what: `${shape} tower r${R} at ${cx} ${cz}, floor y ${base}, ${H} tall (top y ${top}), ${roof} roof`,
      details: `${Math.floor((H - 1) / floorEvery)} upper floors every ${floorEvery}, ladder inside the east wall, ${windows} windows${door ? ", " + door + " door" : ""}`,
    },
  };
}

// ── bridge ─────────────────────────────────────────────────────────────────
async function genBridge(ctx: Ctx, a: any): Promise<{ cells: Cells; summary: any; line: Plan["line"] }> {
  const A = a.from, B = a.to;
  for (const p of [A, B]) if (!Array.isArray(p) || (p.length !== 2 && p.length !== 3) || !p.every((n: any) => Number.isInteger(n))) throw new Error("from/to: [x,z] (deck at ground level there) or [x,y,z] (deck block y).");
  const W = int(a.width, 3, 1, 9, "width"), span = int(a.span, 10, 4, 40, "span"), clear = int(a.water_clearance, 3, 1, 20, "water_clearance");
  const supports = String(a.supports ?? "arches"); if (!/^(arches|pillars|none)$/.test(supports)) throw new Error("supports: arches | pillars | none");
  const railing = String(a.railing ?? "wall"); if (!/^(wall|fence|none)$/.test(railing)) throw new Error("railing: wall | fence | none");
  const f = family(a);
  const deck = blockArg(a.deck, f.floor), slab = blockArg(a.slab, slabFor(deck));
  const lampEvery = a.lamps === false ? 0 : int(a.lamp_every, 10, 4, 40, "lamp_every");
  const pts: Pt[] = [A, B];
  const [x1, z1, x2, z2] = bboxOf(pts, W + 3);
  const g = await ground(ctx, x1, z1, x2, z2);
  const line = rasterize(pts, false);
  const n = line.length;
  const endY = (p: number[]) => (p.length === 3 ? p[1] : groundAt(g, p[0], p[1], 64));
  const y0 = endY(A), y1 = endY(B);
  // deck must clear water by `clear` and never rise faster than 1 per 2 blocks
  const need = line.map((c, i) => { const gi = gAt(g, c.x, c.z); const lin = y0 + (y1 - y0) * (n > 1 ? i / (n - 1) : 0); return known(g, gi) && g.water[gi] ? Math.max(lin, g.h[gi] + clear) : lin; });
  const env = need.map((v, i) => { let m = v; for (let j = 0; j < n; j++) m = Math.max(m, need[j] - 0.5 * Math.abs(i - j)); return m; });
  const fixed = new Map<number, number>([[0, y0], [n - 1, y1]]);
  const y = profile(env, 0.5, fixed);
  const off = band(W), rOff = railing === "none" ? [] : [off[0] - 1, off[off.length - 1] + 1];
  const cells = newCells(Math.round((x1 + x2) / 2), Math.round((z1 + z2) / 2));
  const lowAt = (x: number, z: number) => { const gi = gAt(g, x, z); return known(g, gi) ? (g.water[gi] ? g.floor[gi] : g.h[gi]) : -64; };
  let pillars = 0, lamps = 0;
  const pillarAt = (i: number) => supports !== "none" && i > 0 && i < n - 1 && i % span === 0;
  line.forEach((c, i) => {
    const px = Math.abs(c.dx) >= Math.abs(c.dz) ? 0 : 1, pz = 1 - px, ry = y[i];
    const up = (i + 1 < n && y[i + 1] > ry) || (i > 0 && y[i - 1] > ry);
    for (const k of [...off, ...rOff]) {
      const x = c.x + px * k, z = c.z + pz * k, rail = !off.includes(k);
      cells.set(x, ry, z, rail ? pick(f, x, ry, z) : deck);
      if (rail) { cells.set(x, ry + 1, z, railing === "wall" ? f.wall : "spruce_fence"); if (lampEvery && i % lampEvery === 0) { cells.set(x, ry + 2, z, "lantern"); lamps++; } }
      else { if (up) cells.set(x, ry + 1, z, withState(slab, "type=bottom")); for (let yy = ry + 1; yy <= ry + 3; yy++) cells.add(x, yy, z, "air"); }
      if (pillarAt(i)) { for (let yy = Math.max(lowAt(x, z), ry - 64); yy < ry; yy++) cells.set(x, yy, z, pick(f, x, yy, z)); }
      else if (supports === "arches" && i > 0 && i < n - 1) {
        const pa = Math.floor(i / span) * span, pb = Math.min(n - 1, pa + span), t = (i - pa) / Math.max(1, pb - pa);
        const depth = Math.min(Math.floor(span / 2), Math.max(0, ry - lowAt(x, z) - 2));
        const k2 = Math.round((1 - Math.sin(Math.PI * t)) * depth);
        for (let yy = ry - 1; yy >= ry - k2; yy--) cells.set(x, yy, z, pick(f, x, yy, z));
      }
    }
    if (pillarAt(i)) pillars++;
  });
  const surf = y.map((v, i) => v + 1 + ((i + 1 < n && y[i + 1] > v) || (i > 0 && y[i - 1] > v) ? 0.5 : 0));
  const endGap = [Math.abs(y[0] - y0), Math.abs(y[n - 1] - y1)];
  const low = line.filter((c, i) => { const gi = gAt(g, c.x, c.z); return known(g, gi) && g.water[gi] && y[i] < g.h[gi] + clear; }).length;
  return {
    cells, line: line.map((c, i) => ({ x: c.x, z: c.z, y: y[i] })),
    summary: {
      what: `bridge ${n} blocks long, ${W} wide, deck y ${Math.min(...y)}..${Math.max(...y)} (ends ${y0} and ${y1})`,
      details: `${supports}${pillars ? ", " + pillars + " pillars every " + span : ""}, ${railing} railing, ${lamps} lamps; max step ${maxStep(surf)} (slab half-steps)`,
      warnings: endGap.some((d) => d > 0) || low ? [`${low ? low + " deck cells over water are below water_clearance; " : ""}the deck can't climb more than 1 per 2 blocks from the ends: move the ends apart, give a higher end y, or lower water_clearance`] : undefined,
    },
  };
}

// ── terrain ────────────────────────────────────────────────────────────────
async function genTerrain(ctx: Ctx, a: any): Promise<{ cells: Cells; summary: any }> {
  const poly = ptsArg({ points: a.polygon }, 3, 64).map((p) => [p[0], p[p.length - 1]]);
  const mode = String(a.mode ?? "flatten"); if (!/^(flatten|raise|lower|carve)$/.test(mode)) throw new Error("mode: flatten | raise | lower | carve");
  const blend = int(a.blend, 4, 0, 16, "blend");
  const fillB = blockArg(a.fill, "dirt"), topB = a.top ? blockArg(a.top, "grass_block") : null;
  const [x1, z1, x2, z2] = bboxOf(poly, 0);
  if ((x2 - x1 + 1) * (z2 - z1 + 1) > 65_536) throw new Error("Keep the polygon within 256x256 blocks (split bigger areas into several plans).");
  const g = await ground(ctx, x1, z1, x2, z2);
  const inPoly = (x: number, z: number) => { let c = false; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const [xi, zi] = poly[i], [xj, zj] = poly[j]; if ((zi > z) !== (zj > z) && x < ((xj - xi) * (z - zi)) / (zj - zi) + xi) c = !c; } return c; };
  const edgeDist = (x: number, z: number) => { let m = Infinity; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const [ax, az] = poly[j], [bx, bz] = poly[i]; const dx = bx - ax, dz = bz - az, L = dx * dx + dz * dz; const t = L ? Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / L)) : 0; m = Math.min(m, Math.hypot(x - (ax + t * dx), z - (az + t * dz))); } return m; };
  const cols: Array<{ x: number; z: number; i: number; w: number }> = [];
  const land: number[] = [];
  for (let z = z1; z <= z2; z++) for (let x = x1; x <= x2; x++) {
    const cx = x + 0.5, cz = z + 0.5;
    if (!inPoly(cx, cz)) continue;
    const i = gAt(g, x, z);
    if (!known(g, i)) continue;
    cols.push({ x, z, i, w: blend ? Math.min(1, edgeDist(cx, cz) / blend) : 1 });
    if (!g.water[i]) land.push(g.h[i]);
  }
  if (!cols.length) throw new Error("The polygon covers no generated ground.");
  land.sort((p, q) => p - q);
  const med = land.length ? land[land.length >> 1] : g.h[cols[0].i];
  const minY = int(a.min_y, Math.max(-60, (land[0] ?? med) - 16), -64, 300, "min_y");
  let T: (gy: number) => number;
  let waterY: number | null = null;
  if (mode === "flatten") { const t = int(a.y, med, -60, 310, "y"); T = () => t; }
  else if (mode === "raise") { const amt = int(a.amount, 2, 1, 64, "amount"); T = Number.isInteger(a.y) ? () => a.y : (gy) => gy + amt; }
  else if (mode === "lower") { const amt = int(a.amount, 2, 1, 64, "amount"); T = Number.isInteger(a.y) ? () => a.y : (gy) => gy - amt; }
  else {
    const edgeLow = Math.min(...cols.filter((c) => c.w < 0.34).map((c) => g.h[c.i]).concat([med]));
    const wy = int(a.water_y, edgeLow - 1, -60, 310, "water_y");
    waterY = wy;
    const bottom = int(a.y, wy - 3, -60, wy, "y");
    T = () => bottom;
  }
  const cells = newCells(Math.round((x1 + x2) / 2), Math.round((z1 + z2) / 2));
  let removed = 0, added = 0, skippedBuilt = 0, skippedWater = 0, water = 0, clampedFloor = 0;
  for (const c of cols) {
    const gy = g.h[c.i];
    if (g.built[c.i]) { skippedBuilt++; continue; }
    let t = Math.round(gy + (T(gy) - gy) * c.w);
    if (t < minY) { t = minY; clampedFloor++; }
    const top = Math.max(gy, g.top[c.i]);
    const surf = topB ?? (g.water[c.i] ? "grass_block" : (g.surface[c.i] || "minecraft:grass_block").replace(/\[.*$/, ""));
    const natTop = /grass_block|dirt|sand|gravel|podzol|mycelium|moss_block|snow_block|mud|clay|coarse_dirt|red_sand|terracotta/.test(surf) ? surf : (topB ?? "grass_block");
    if (g.water[c.i]) {
      if (mode === "carve") { // already wet: deepen to t, keep the water
        for (let y = Math.max(t + 1, minY); y <= g.floor[c.i]; y++) { cells.set(c.x, y, c.z, y <= (waterY as number) ? "water" : "air"); removed++; }
        continue;
      }
      if (t <= gy) { skippedWater++; continue; }
      for (let y = g.floor[c.i] + 1; y < t; y++) { cells.set(c.x, y, c.z, fillB); added++; }
      cells.set(c.x, t, c.z, natTop); added++;
      continue;
    }
    if (mode === "carve" && waterY !== null) {
      for (let y = Math.max(t + 1, minY); y <= top; y++) { cells.set(c.x, y, c.z, y <= waterY ? "water" : "air"); if (y <= waterY) water++; else removed++; }
      if (t >= waterY) cells.set(c.x, t, c.z, natTop);
      continue;
    }
    if (t < gy) {
      for (let y = Math.max(t + 1, minY); y <= top; y++) { cells.set(c.x, y, c.z, "air"); removed++; }
      if (t >= minY) cells.set(c.x, t, c.z, natTop);
    } else if (t > gy) {
      for (let y = gy; y < t; y++) { cells.set(c.x, y, c.z, fillB); added++; }
      cells.set(c.x, t, c.z, natTop); added++;
      for (let y = t + 1; y <= top; y++) cells.set(c.x, y, c.z, "air");    // plants/trees that would be buried
    } else if (top > gy) for (let y = gy + 1; y <= top; y++) cells.set(c.x, y, c.z, "air");
  }
  const warnings: string[] = [];
  if (skippedBuilt) warnings.push(`left ${skippedBuilt} columns of existing builds alone`);
  if (skippedWater) warnings.push(`left ${skippedWater} water columns alone (lowering water lets it flow back; use mode 'carve')`);
  if (clampedFloor) warnings.push(`${clampedFloor} columns stopped at min_y ${minY}`);
  return {
    cells,
    summary: {
      what: `${mode} ${cols.length} columns inside the polygon (x ${x1}..${x2}, z ${z1}..${z2}), ground was y ${land[0] ?? "?"}..${land[land.length - 1] ?? "?"} (median ${med})`,
      details: `${mode === "carve" ? `basin floor y ${T(0)}, water up to y ${waterY} (${water} water blocks), ` : mode === "flatten" ? `to y ${T(0)}, ` : ""}removes ${removed}, adds ${added}; edge blend ${blend}; never below y ${minY}`,
      warnings: warnings.length ? warnings : undefined,
    },
  };
}

const GEN: Record<string, (ctx: Ctx, a: any) => Promise<{ cells: Cells; summary: any; line?: Plan["line"] }>> = {
  wall: genWall, road: genRoad, stairs: genStairs, tower: genTower, bridge: genBridge, terrain: genTerrain,
};
export const PLAN_KINDS = Object.keys(GEN);
const PARAM_KEYS = ["points", "closed", "height", "width", "profile", "top_y", "crenellation", "lamps", "lamp_every", "lamp", "style", "block", "trim", "stairs", "slab", "wall", "floor",
  "surface", "kerbs", "kerb", "fill", "lights", "light_every", "post", "clearance", "from", "to", "rails", "support", "center", "radius", "shape", "roof", "roof_block", "roof_stairs",
  "floor_every", "windows", "door", "span", "supports", "railing", "deck", "water_clearance", "polygon", "mode", "blend", "top", "y", "amount", "water_y", "min_y"];

function finish(p: Plan, r: { cells: Cells; summary: any; line?: Plan["line"] }): void {
  p.cells = r.cells; p.line = r.line;
  for (const [k, b] of p.patches) { const [x, y, z] = k.split(",").map(Number); if (b === "keep") p.cells.delete(x, y, z); else p.cells.set(x, y, z, b); }
  p.summary = r.summary;
}
export function planSummary(p: Plan): any {
  if (p.built?.length) return { plan_id: p.id, ...p.summary, built: `as job${p.built.length > 1 ? "s" : ""} ${p.built.join(", ")} (undo each to revert)` };
  const bb = p.cells.bbox();
  const air = p.cells.counts().find(([b]) => b === "air")?.[1] ?? 0;
  return {
    plan_id: p.id, ...p.summary,
    blocks: `${(p.cells.size - air).toLocaleString("en-US")} placed + ${air.toLocaleString("en-US")} cleared to air: ${countsText(p.cells.counts().filter(([b]) => b !== "air"))}`,
    bbox: bb ? `${bb.from.join(" ")} .. ${bb.to.join(" ")}` : undefined,
    patches: p.patches.size || undefined,
  };
}

export async function makePlan(ctx: Ctx, kind: string, a: any): Promise<any> {
  const gen = GEN[kind]; if (!gen) throw new Error(`kind: ${PLAN_KINDS.join(" | ")}`);
  prune();
  if ([...PLANS.values()].filter((p) => p.userId === ctx.userId).length >= 20) throw new Error("You have 20 open plans; build or let some expire (60 minutes).");
  const params: any = {}; for (const k of PARAM_KEYS) if (a?.[k] !== undefined) params[k] = a[k];
  if (generating) throw new Error("Another plan is being generated right now; try again in a few seconds.");
  generating = true;
  let r: Awaited<ReturnType<typeof gen>>;
  try {
    setCap();
    r = await gen(ctx, params);
    setCap();   // others may have stored plans meanwhile
    if (r.cells.size > capNow) throw new Error("The server is holding too many open plans right now; build or wait for some to expire, then try again.");
  } finally { generating = false; }
  const id = `${kind[0]}${++seq}${ctx.srv === "26" ? "@26" : ""}`;
  const p: Plan = { id, kind, userId: ctx.userId, world: ctx.world, srv: ctx.srv, created: Date.now(), params, cells: r.cells, patches: new Map(), summary: r.summary };
  finish(p, r);
  PLANS.set(id, p);
  return { ...planSummary(p), next: "Describe it to the player; adjust with plan_patch (params or cells), inspect with plan_detail, then build_plan." };
}

/** Change params (regenerates, keeps cell patches) and/or cells. */
export async function patchPlan(ctx: Ctx, p: Plan, a: any): Promise<any> {
  if (p.built) throw new Error("This plan was already built; plan again for another copy.");
  if (a?.params && typeof a.params === "object") {
    for (const k of Object.keys(a.params)) if (!PARAM_KEYS.includes(k)) throw new Error(`Unknown param '${k}'.`);
    const params = { ...p.params, ...a.params };
    if (generating) throw new Error("Another plan is being generated right now; try again in a few seconds.");
    generating = true;
    try {
      setCap(p);
      const r = await GEN[p.kind](ctx, params);
      p.params = params; finish(p, r);
    } finally { generating = false; }
  }
  p.cells.limit = Math.max(p.cells.size, capNow) + 200_000;
  const set = Array.isArray(a?.set) ? a.set : [];
  if (set.length > 5000) throw new Error("set: at most 5,000 cells per patch.");
  for (const e of set) {
    if (!Array.isArray(e) || e.length !== 4 || ![0, 1, 2].every((i) => Number.isInteger(e[i]))) throw new Error("set entries: [x, y, z, 'block' | 'air' | 'keep'] ('keep' = leave the world as it is there).");
    const b = e[3] === "keep" ? "keep" : blockArg(e[3], "air");
    p.patches.set(`${e[0]},${e[1]},${e[2]}`, b);
    if (b === "keep") p.cells.delete(e[0], e[1], e[2]); else p.cells.set(e[0], e[1], e[2], b);
  }
  if (a?.fill) {
    const { from, to, block } = a.fill;
    if (!Array.isArray(from) || !Array.isArray(to)) throw new Error("fill: {from:[x,y,z], to:[x,y,z], block}");
    const b = block === "keep" ? "keep" : blockArg(block, "air");
    const vol = (Math.abs(to[0] - from[0]) + 1) * (Math.abs(to[1] - from[1]) + 1) * (Math.abs(to[2] - from[2]) + 1);
    if (vol > 200_000) throw new Error("fill: at most 200,000 cells.");
    for (let x = Math.min(from[0], to[0]); x <= Math.max(from[0], to[0]); x++) for (let y = Math.min(from[1], to[1]); y <= Math.max(from[1], to[1]); y++) for (let z = Math.min(from[2], to[2]); z <= Math.max(from[2], to[2]); z++) {
      p.patches.set(`${x},${y},${z}`, b);
      if (b === "keep") p.cells.delete(x, y, z); else p.cells.set(x, y, z, b);
    }
  }
  p.created = Date.now();
  return planSummary(p);
}

const VIEW_CHARS = "#abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ!$%&+=<>@^~";
const rle = (row: string) => row.replace(/(.)\1+/g, (m, c) => c + m.length);
/** Read part of a plan: top view, one layer, a list of cells, or the centerline profile. */
export function planDetail(p: Plan, a: any): any {
  const view = String(a?.view ?? "summary");
  const bb = p.cells.bbox();
  if (view === "summary" || (!bb && view !== "profile")) return { ...planSummary(p), params: p.params };
  const lo = Array.isArray(a?.from) ? a.from : bb?.from ?? [0, 0, 0], hi = Array.isArray(a?.to) ? a.to : bb?.to ?? [0, 0, 0];
  const [ax, az, bx, bz] = [Math.min(lo[0], hi[0]), Math.min(lo[2], hi[2]), Math.max(lo[0], hi[0]), Math.max(lo[2], hi[2])];
  const [ay, by] = [Math.min(lo[1], hi[1]), Math.max(lo[1], hi[1])];
  if (view === "profile") {
    if (!p.line) return { error: "This kind of plan has no centerline; use view 'top' or 'layer'." };
    const toks: string[] = []; let prev: number | null = null;
    for (const c of p.line) { toks.push(prev === null ? String(c.y) : (c.y - prev > 0 ? "+" : "") + (c.y - prev)); prev = c.y; }
    const out: string[] = []; for (let i = 0; i < toks.length;) { let j = i; while (j < toks.length && toks[j] === toks[i]) j++; out.push(j - i > 1 ? `${toks[i]}*${j - i}` : toks[i]); i = j; }
    return { view, from: [p.line[0].x, p.line[0].z], to: [p.line[p.line.length - 1].x, p.line[p.line.length - 1].z], cells: p.line.length, reading: "deck/top y along the line: first value absolute, then changes ('0*12' = 12 level cells)", y: out.join(" ") };
  }
  if (!bb) return { ...planSummary(p), params: p.params };
  if ((bx - ax + 1) * (bz - az + 1) > 16384) return { error: `That area is ${bx - ax + 1}x${bz - az + 1}; give from/to within 128x128 (plan bbox ${bb.from.join(" ")} .. ${bb.to.join(" ")}).` };
  if (view === "list") {
    const out: string[] = []; let n = 0;
    for (const [x, y, z, b] of p.cells.entries()) if (x >= ax && x <= bx && z >= az && z <= bz && y >= ay && y <= by) { n++; if (out.length < 300) out.push(`${x} ${y} ${z} ${b.replace(/^minecraft:/, "")}`); }
    return { view, total: n, cells: out, more: n > out.length ? n - out.length : undefined };
  }
  const pal = new Map<string, string>();
  const ch = (b: string) => { const k = b.replace(/^minecraft:/, ""); let c = pal.get(k); if (!c) { c = VIEW_CHARS[pal.size] ?? "?"; pal.set(k, c); } return c; };
  const cols = new Map<string, [number, string]>();
  const wantY = Number.isInteger(a?.y) ? a.y : null;
  if (view === "layer" && wantY === null) return { error: "view 'layer' needs y." };
  for (const [x, y, z, b] of p.cells.entries()) {
    if (x < ax || x > bx || z < az || z > bz) continue;
    if (view === "layer") { if (y === wantY) cols.set(`${x},${z}`, [y, b]); continue; }
    if (b === "air") continue;
    const k = `${x},${z}`, cur = cols.get(k); if (!cur || y > cur[0]) cols.set(k, [y, b]);
  }
  const rows: string[] = [], ys: number[] = [];
  for (let z = az; z <= bz; z++) { let r = ""; for (let x = ax; x <= bx; x++) { const c = cols.get(`${x},${z}`); r += c ? (c[1] === "air" ? " " : ch(c[1])) : "."; if (c) ys.push(c[0]); } rows.push(rle(r)); }
  return {
    view, x_range: `${ax}..${bx}`, z_range: `${az}..${bz}`, ...(view === "layer" ? { y: wantY } : { top_y_range: ys.length ? `${Math.min(...ys)}..${Math.max(...ys)}` : undefined }),
    reading: `rows north→south, chars west→east; '.' = not in plan${view === "layer" ? ", ' ' = cleared to air" : " (highest planned block per column)"}; 'a12' = 12 x a`,
    palette: Object.fromEntries([...pal].map(([b, c]) => [c, b])), grid: rows.join("\n"),
  };
}

export async function buildPlan(ctx: Ctx, p: Plan, onlyAir: boolean): Promise<any> {
  if (p.built) throw new Error(`This plan was already built (jobs ${p.built.join(", ")}). Undo those, or plan again.`);
  p.built = [];
  const r = await buildCells(ctx, p.cells, `${p.kind} ${p.id}`, { onlyAir, verify: true });
  p.built = r.jobs;
  if (!r.jobs.length) p.built = undefined;
  else { p.cells = new Cells(p.cells.ox, p.cells.oz); }   // built: free the memory (the summary stays)
  return { plan_id: p.id, jobs: r.jobs, placed: r.placed, unchanged: r.unchanged, ...r.skipped, verify: mergeVerify(r.verify), errors: r.errors.length ? r.errors : undefined,
    next: r.errors.length ? "Part of it didn't build; see errors. Undo the jobs or fix and re-plan." : "Built. Undo with undo(job id) for each job. Add it to the map with `map`." };
}
