// Shared plumbing for the lean build tools (survey, templates, generators, scripts):
// a compact cell store, splitting big block sets into plugin-sized jobs, the
// ground grid that generators plan on, and per-owner templates. Who may build
// where is decided in mcp.ts (canBuild) before anything here runs; every block
// still goes through the plugin's /build or /paste, so the deny list, caps and
// undo journals apply exactly as for a hand-written build.
import { db } from "./db.ts";
import type { ServerId } from "./servers.ts";
import { Cells, short, countsText } from "./cells.ts";
export { Cells, short, countsText };

export type PluginFn = (path: string, body: any, timeoutMs?: number, srv?: ServerId) => Promise<any>;
/** Everything a tool needs to act for one caller in one world (rights already checked). */
export type Ctx = { userId: string; username: string; srv: ServerId; world: string; plugin: PluginFn };

const now = () => Math.floor(Date.now() / 1000);
export function publicJobId(id: string, srv: ServerId): string { return srv === "26" ? `${id}@26` : id; }
export function recordJob(ctx: Ctx, publicId: string, label: string): void {
  db.run("INSERT OR IGNORE INTO mcp_jobs (job_id, user_id, world, label, created_at, server) VALUES (?,?,?,?,?,?)", [publicId, ctx.userId, ctx.world, label.slice(0, 120), now(), ctx.srv]);
}

// Falling blocks and fluids are capped at 2,000 per plugin job.
const HEAVY = /^(minecraft:)?(water|lava|bubble_column|sand|red_sand|gravel|suspicious_sand|suspicious_gravel|[a-z_]+_concrete_powder|anvil|chipped_anvil|damaged_anvil|dragon_egg|pointed_dripstone|scaffolding)(\[|$)|waterlogged=true/;

/**
 * Place a cell set: split into plugin jobs (≤150k blocks, ≤900 chunks, ≤1,900 fluids/falling
 * blocks each), run them one after another (the plugin queue holds 3), verify each.
 * Every job is recorded for undo under the caller.
 */
export async function buildCells(ctx: Ctx, cells: Cells, label: string, opts: { onlyAir?: boolean; verify?: boolean } = {}): Promise<{ jobs: string[]; placed: number; unchanged: number; skipped: Record<string, number>; verify: any[]; errors: string[] }> {
  // group by chunk, then pack chunks into jobs
  const byChunk = new Map<string, Array<[number, number, number, string]>>();
  for (const e of cells.entries()) {
    const ck = `${e[0] >> 4},${e[2] >> 4}`;
    let a = byChunk.get(ck); if (!a) byChunk.set(ck, a = []); a.push(e);
  }
  const jobs: Array<Array<[number, number, number, string]>> = [];
  let cur: Array<[number, number, number, string]> = [], chunks = 0, heavy = 0;
  const keys = [...byChunk.keys()].sort((p, q) => { const [a1, b1] = p.split(",").map(Number), [a2, b2] = q.split(",").map(Number); return a1 - a2 || b1 - b2; });
  for (const ck of keys) {
    const list = byChunk.get(ck)!;
    const h = list.filter((e) => HEAVY.test(e[3])).length;
    if (cur.length && (cur.length + list.length > 150_000 || chunks + 1 > 900 || heavy + h > 1_900)) { jobs.push(cur); cur = []; chunks = 0; heavy = 0; }
    if (h > 1_900) {   // one chunk with a lake in it: split the heavy blocks across jobs
      const light = list.filter((e) => !HEAVY.test(e[3])), wet = list.filter((e) => HEAVY.test(e[3]));
      for (let i = 0; i < wet.length; i += 1_900) jobs.push(wet.slice(i, i + 1_900));
      cur.push(...light); chunks++; continue;
    }
    cur.push(...list); chunks++; heavy += h;
  }
  if (cur.length) jobs.push(cur);
  const out = { jobs: [] as string[], placed: 0, unchanged: 0, skipped: {} as Record<string, number>, verify: [] as any[], errors: [] as string[] };
  for (let n = 0; n < jobs.length; n++) {
    const list = jobs[n].sort((p, q) => p[1] - q[1]);   // bottom up
    let ox = Infinity, oy = Infinity, oz = Infinity;
    for (const [x, y, z] of list) { ox = Math.min(ox, x); oy = Math.min(oy, y); oz = Math.min(oz, z); }
    const pal: string[] = [], pidx = new Map<string, number>(), flat: number[] = [];
    for (const [x, y, z, b] of list) {
      let i = pidx.get(b); if (i === undefined) { i = pal.length; pal.push(b); pidx.set(b, i); }
      flat.push(x - ox, y - oy, z - oz, i);
    }
    const lab = jobs.length > 1 ? `${label} (${n + 1}/${jobs.length})` : label;
    let st: any;
    try {
      st = await ctx.plugin("/build", { world: ctx.world, actor: ctx.username, label: lab, ops: [{ type: "cells", origin: [ox, oy, oz], palette: pal, list: flat }], only_air: !!opts.onlyAir, verify: opts.verify !== false, wait_ms: 25000 }, 70000, ctx.srv);
    } catch (e: any) { out.errors.push(`part ${n + 1}: ${e?.message || e}`); break; }
    const pub = publicJobId(st.id, ctx.srv);
    recordJob(ctx, pub, lab);
    out.jobs.push(pub);
    st = await waitDone(ctx, st);
    out.placed += st.placed || 0; out.unchanged += st.unchanged || 0;
    for (const k of ["skipped_protected_tile_entities", "skipped_ungenerated_chunks", "skipped_not_air"]) if (st[k]) out.skipped[k] = (out.skipped[k] || 0) + st[k];
    if (st.verify) out.verify.push(st.verify);
    else if (opts.verify !== false && st.state === "done") { try { out.verify.push(await ctx.plugin("/verify", { id: st.id }, 30000, ctx.srv)); } catch { /* verify is best effort */ } }
    if (st.state !== "done") { out.errors.push(`part ${n + 1} (${pub}) ended ${st.state}${st.error ? ": " + st.error : ""}`); break; }
  }
  return out;
}
/** Poll a plugin job until it's no longer queued/running (up to ~4 minutes). */
export async function waitDone(ctx: Ctx, st: any): Promise<any> {
  for (let i = 0; i < 10 && (st.state === "queued" || st.state === "running"); i++) st = await ctx.plugin("/job", { id: st.id, wait_ms: 25000 }, 40000, ctx.srv);
  return st;
}
/** Merge several plugin verify results into one short line-ish object. */
export function mergeVerify(vs: any[]): any {
  if (!vs.length) return undefined;
  const o: any = { ok: vs.every((v) => v.ok), checked: vs.reduce((s, v) => s + (v.checked || 0), 0) };
  const wrong = vs.reduce((s, v) => s + (v.wrong || 0), 0);
  if (wrong) { o.wrong = wrong; o.wrong_sample = vs.flatMap((v) => v.wrong_sample || []).slice(0, 12); }
  return o;
}

// ── ground grid (generators plan on it) ────────────────────────────────────
export type Ground = { x0: number; z0: number; nx: number; nz: number; h: Int32Array; top: Int32Array; floor: Int32Array; built: Uint8Array; water: Uint8Array; surface: string[] };
const NONE = -99999;
export async function ground(ctx: Ctx, x1: number, z1: number, x2: number, z2: number): Promise<Ground> {
  const ax = Math.min(x1, x2), bx = Math.max(x1, x2), az = Math.min(z1, z2), bz = Math.max(z1, z2);
  const nx = bx - ax + 1, nz = bz - az + 1;
  if (nx * nz > 262_144) throw new Error(`The area is ${nx}x${nz}; keep one plan within 512x512 blocks.`);
  const g: Ground = { x0: ax, z0: az, nx, nz, h: new Int32Array(nx * nz).fill(NONE), top: new Int32Array(nx * nz).fill(NONE), floor: new Int32Array(nx * nz).fill(NONE), built: new Uint8Array(nx * nz), water: new Uint8Array(nx * nz), surface: new Array(nx * nz) };
  const T = 256;  // tiles of 256x256 = 65,536 samples per plugin call
  for (let tz = az; tz <= bz; tz += T) for (let tx = ax; tx <= bx; tx += T) {
    const ex = Math.min(bx, tx + T - 1), ez = Math.min(bz, tz + T - 1);
    const r = await ctx.plugin("/scan", { world: ctx.world, mode: "heightmap", encoding: "array", from: [tx, 0, tz], to: [ex, 0, ez] }, 60000, ctx.srv);
    for (let iz = 0; iz < r.nz; iz++) for (let ix = 0; ix < r.nx; ix++) {
      const j = iz * r.nx + ix, i = (tz - az + iz) * nx + (tx - ax + ix);
      if (r.heights[j] === null) continue;
      g.h[i] = r.heights[j]; g.top[i] = r.tops[j]; g.floor[i] = r.floors?.[j] ?? r.heights[j];
      g.built[i] = r.built[j] === "1" ? 1 : 0;
      const s = r.palette[r.surface_idx[j]] || "";
      g.surface[i] = s;
      g.water[i] = /^minecraft:(water|ice|bubble_column|seagrass|tall_seagrass|kelp|kelp_plant)\b/.test(s) ? 1 : 0;
    }
  }
  return g;
}
export function gAt(g: Ground, x: number, z: number): number { const ix = x - g.x0, iz = z - g.z0; return ix < 0 || iz < 0 || ix >= g.nx || iz >= g.nz ? -1 : iz * g.nx + ix; }
export const known = (g: Ground, i: number) => i >= 0 && g.h[i] !== NONE;

// ── templates (per owner, server-side) ─────────────────────────────────────
db.run(`CREATE TABLE IF NOT EXISTS build_templates (
  user_id    TEXT NOT NULL,
  name       TEXT NOT NULL,
  server     TEXT NOT NULL,
  size       TEXT NOT NULL,
  palette    TEXT NOT NULL,
  data       TEXT NOT NULL,
  blocks     INTEGER NOT NULL,
  source     TEXT,
  created_at INTEGER NOT NULL,
  PRIMARY KEY (user_id, name, server)
)`);
export const TEMPLATE_NAME = /^[A-Za-z0-9 _.-]{1,40}$/;
const MAX_TEMPLATES = 50;
export type Template = { name: string; size: number[]; palette: string[]; data: string; blocks: number; source: string | null; created_at: number };
export function getTemplate(userId: string, srv: ServerId, name: string): Template | null {
  const r = db.query("SELECT * FROM build_templates WHERE user_id = ? AND server = ? AND name = ? COLLATE NOCASE").get(userId, srv, name) as any;
  return r ? { name: r.name, size: JSON.parse(r.size), palette: JSON.parse(r.palette), data: r.data, blocks: r.blocks, source: r.source, created_at: r.created_at } : null;
}
export function listTemplates(userId: string, srv: ServerId): Array<{ name: string; size: string; blocks: number; source: string | null }> {
  return (db.query("SELECT name, size, blocks, source FROM build_templates WHERE user_id = ? AND server = ? ORDER BY name").all(userId, srv) as any[])
    .map((r) => ({ name: r.name, size: (JSON.parse(r.size) as number[]).join("x"), blocks: r.blocks, source: r.source }));
}
export function deleteTemplate(userId: string, srv: ServerId, name: string): boolean {
  return db.run("DELETE FROM build_templates WHERE user_id = ? AND server = ? AND name = ? COLLATE NOCASE", [userId, srv, name]).changes > 0;
}
/** Copy a box into a named template (reads only). */
export async function copyToTemplate(ctx: Ctx, name: string, from: number[], to: number[], replace: boolean): Promise<any> {
  if (!TEMPLATE_NAME.test(name)) throw new Error("Template name: 1-40 letters, digits, spaces, _ . -");
  const have = getTemplate(ctx.userId, ctx.srv, name);
  if (have && !replace) throw new Error(`You already have a template called '${have.name}'. Pass replace:true to overwrite it, or pick another name.`);
  const n = (db.query("SELECT COUNT(*) AS n FROM build_templates WHERE user_id = ?").get(ctx.userId) as any).n;
  if (!have && n >= MAX_TEMPLATES) throw new Error(`You have ${n} templates (max ${MAX_TEMPLATES}); delete one first.`);
  const bytes = (db.query("SELECT COALESCE(SUM(LENGTH(data)), 0) AS b FROM build_templates WHERE user_id = ?").get(ctx.userId) as any).b - (have ? have.data.length : 0);
  if (bytes > 40_000_000) throw new Error("Your templates use over 40 MB; delete some first.");
  const r = await ctx.plugin("/copy", { world: ctx.world, from, to }, 60000, ctx.srv);
  if (!r.blocks) throw new Error("That box is all air; nothing to copy.");
  if (r.data.length > 6_000_000) throw new Error("That template is too detailed to store (over 6 MB); copy a smaller box.");
  const source = `${ctx.world} ${r.from.join(" ")}`;
  db.run("INSERT OR REPLACE INTO build_templates (user_id, name, server, size, palette, data, blocks, source, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
    [ctx.userId, have?.name ?? name, ctx.srv, JSON.stringify(r.size), JSON.stringify(r.palette), r.data, r.blocks, source, now()]);
  return { template: have?.name ?? name, size: r.size.join("x"), blocks: r.blocks, kinds: r.palette.length - 1, block_entities_not_copied: r.block_entities || undefined };
}
/** Paste a template; `at` is the minimum (north-west-bottom) corner of the pasted result. */
export async function pasteTemplate(ctx: Ctx, t: Template, at: number[], o: { rotate?: number; mirror?: string; skipAir?: boolean; onlyAir?: boolean; label?: string }): Promise<any> {
  const label = o.label || `paste ${t.name}`;
  let st = await ctx.plugin("/paste", { world: ctx.world, actor: ctx.username, label, at, size: t.size, palette: t.palette, data: t.data,
    rotate: o.rotate ?? 0, mirror: o.mirror ?? "none", skip_air: o.skipAir !== false, only_air: !!o.onlyAir, verify: true, wait_ms: 25000 }, 70000, ctx.srv);
  const pub = publicJobId(st.id, ctx.srv);
  recordJob(ctx, pub, label);
  st = await waitDone(ctx, st);
  if (!st.verify && st.state === "done") { try { st.verify = await ctx.plugin("/verify", { id: st.id }, 30000, ctx.srv); } catch { /* best effort */ } }
  const out: any = { id: pub, state: st.state, placed: st.placed, unchanged: st.unchanged, from: st.bbox_from, to: st.bbox_to, verify: st.verify };
  for (const k of ["skipped_not_air", "skipped_ungenerated_chunks", "skipped_not_allowed_block_types", "skipped_unknown_block_types", "error"]) if (st[k]) out[k] = st[k];
  return out;
}
