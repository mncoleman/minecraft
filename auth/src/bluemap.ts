// BlueMap: the Map tab's 3D world view on the 26 server.
//
//   * BlueMap runs inside mc-eagler26. Its web server (port 8100) is not published;
//     mc-auth proxies it at /map/3d/ for signed-in players only (GET, allowlisted
//     paths, private caching, bytes passed through still compressed).
//   * mc-auth writes BlueMap's per-world map config (maps/<world>.conf) for every
//     26 world the Map tab has turned on. If secrets are made private again
//     (map.ts SECRETS_PRIVATE), secret boxes are cut out of the 3D render with
//     subtract render-masks; today the whole world renders.
//   * Features (map_features, the source of truth) are pushed as BlueMap markers
//     through ClaudeBuild's /bluemap_markers (secret ones only while secrets are public).
import type { Hono, Context } from "hono";
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync, renameSync } from "node:fs";
import { currentSession } from "./session.ts";
import { db } from "./db.ts";
import { SERVERS, isEnabled, type ServerId } from "./servers.ts";
import { getWorldByMv, dimensionKey, offlineUuid } from "./worlds.ts";
import { getPresenceFor } from "./presence.ts";
import { rcon } from "./rcon.ts";
import { plugin } from "./buildapi.ts";
import { listFeatures, secretMasks, setFeatureListener, KINDS, SECRETS_PRIVATE, type Feature } from "./map.ts";

const SRV: ServerId = "26";
const MV_RE = /^[A-Za-z0-9_-]{1,32}$/;
const upstream = () => `http://${SERVERS[SRV].host}:${Number(process.env.BLUEMAP26_PORT || 8100)}`;
const bmDir = () => `${SERVERS[SRV].gamedataDir}/plugins/BlueMap`;

/** 26 worlds whose map is on (map_worlds.enabled). */
function mappedWorlds(): string[] {
  return (db.query("SELECT world FROM map_worlds WHERE server = '26' AND enabled = 1").all() as Array<{ world: string }>)
    .map((r) => r.world).filter((w) => MV_RE.test(w) && w !== "world" && !!getWorldByMv(w, SRV));
}

// ── map configs (with secret masks) ──────────────────────────────────────────
function hstr(s: string): string { return JSON.stringify(s); }
function mapConf(mv: string): string {
  const w = getWorldByMv(mv, SRV);
  const fs = listFeatures(SRV, mv, true);
  const anchor = fs.find((f) => f.kind === "area" && f.x !== null) || fs.find((f) => f.x !== null);
  const masks = (SECRETS_PRIVATE ? secretMasks(SRV, mv) : []).map((m) =>
    `  { subtract: true, min-x: ${m.from[0] - 1}, max-x: ${m.to[0] + 1}, min-y: ${m.from[1] - 1}, max-y: ${m.to[1] + 1}, min-z: ${m.from[2] - 1}, max-z: ${m.to[2] + 1} }`);
  return `## Written by mc-auth (auth/src/bluemap.ts). Edits here are overwritten.
## Secret passages are subtracted only while the panel keeps secrets private.
world: "world"
dimension: ${hstr(dimensionKey(mv))}
name: ${hstr(w?.name || mv)}
sorting: 0
start-pos: { x: ${anchor?.x ?? 0}, z: ${anchor?.z ?? 0} }
sky-color: "#7dabff"
void-color: "#000000"
sky-light: 1
ambient-light: 0.1
remove-caves-below-y: 55
cave-detection-ocean-floor: -5
cave-detection-uses-block-light: false
min-inhabited-time: 0
render-mask: [
  {}
${masks.join("\n")}
]
render-edges: false
edge-light-strength: 8
enable-perspective-view: true
enable-flat-view: true
enable-free-flight-view: true
enable-hires: true
storage: "file"
ignore-missing-light-data: false
marker-sets: {}
`;
}
/** Write maps/<world>.conf for each mapped 26 world. Returns true if anything changed. */
export function syncBlueMapConfigs(): boolean {
  const dir = bmDir();
  if (!existsSync(dir)) return false; // BlueMap not installed
  mkdirSync(`${dir}/maps`, { recursive: true });
  let changed = false;
  for (const mv of mappedWorlds()) {
    const p = `${dir}/maps/${mv}.conf`;
    const want = mapConf(mv);
    let have = "";
    try { have = readFileSync(p, "utf8"); } catch { /* new */ }
    if (have !== want) { writeFileSync(p + ".tmp", want); renameSync(p + ".tmp", p); changed = true; }
  }
  return changed;
}
async function reloadBlueMap(): Promise<void> {
  try { await rcon("bluemap reload light", 30000, SRV); } catch (e: any) { console.error("bluemap reload failed:", e?.message || e); }
}

// ── markers ──────────────────────────────────────────────────────────────────
const COLORS: Record<string, string> = {
  wall: "#46d17f", tower: "#e6e9ee", gate: "#46d17f", building: "#ffb454", area: "#ffb454",
  passage: "#c08cff", rail: "#c08cff", place: "#5aa9ff", planned: "#ffd166", keepclear: "#ff6b6b", control: "#e3b34a", road: "#d9c9a3",
};
// [id, label, which features, hidden until switched on in BlueMap's menu]
// Matches the 2D defaults: gates, buildings and places show; the rest wait.
const SETS: Array<[string, string, (f: Feature) => boolean, boolean]> = [
  ["walls", "Gates and walls", (f) => ["wall", "gate"].includes(f.kind) && !f.underground, false],
  ["buildings", "Buildings and areas", (f) => ["building", "area"].includes(f.kind) && !f.underground, false],
  ["roads", "Roads", (f) => f.kind === "road", false],
  ["places", "Places", (f) => f.kind === "place" && !f.underground, false],
  ["towers", "Towers", (f) => f.kind === "tower" && !f.underground, false],
  ["controls", "Controls (levers and buttons)", (f) => f.kind === "control", false],
  ["underground", "Underground and rails", (f) => f.kind !== "control" && (f.underground || f.kind === "passage" || f.kind === "rail"), true],
  ["planned", "Planned", (f) => f.kind === "planned", true],
  ["keepclear", "Keep clear", (f) => f.kind === "keepclear", true],
];
/** How far away (blocks) a POI still shows in 3D: the minor ones only up close. */
const MAX_DIST: Record<string, number> = { road: 3000, gate: 4000, area: 4000, building: 2500, place: 1200, tower: 450, control: 90, passage: 300, rail: 300, planned: 900, keepclear: 1500, wall: 2500 };
function esc(s: string): string { return (s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!)); }
function detailHtml(f: Feature, mv: string): string {
  const ci = f.kind === "control" ? f.labels?.control : null;
  const ctl = ci ? `${ci.reach ? `<div style="margin-top:4px"><b>Reach:</b> ${esc(ci.reach)}</div>` : ""}${ci.on ? `<div><b>ON:</b> ${esc(ci.on)}</div>` : ""}${ci.off ? `<div><b>OFF:</b> ${esc(ci.off)}</div>` : ""}${ci.drives ? `<div><b>Drives:</b> ${esc(ci.drives)}</div>` : ""}${ci.verified === false ? `<div style="opacity:.7">Unverified</div>` : ""}` : "";
  const drill = f.box && f.floors ? `<div style="margin-top:6px"><a href="/map/26/${mv}/area/${encodeURIComponent(f.slug)}" target="_top">Open floor plans and power</a></div>` : "";
  return `<div style="max-width:260px" data-mp-f="${esc(f.slug)}"><div style="font-weight:700">${esc(f.name)}</div><div style="opacity:.75;font-size:.85em">${esc(KINDS[f.kind]?.label || f.kind)}${f.status ? " · " + esc(f.status) : ""}</div>${f.detail ? `<div style="margin-top:4px">${esc(f.detail)}</div>` : ""}${ctl}${drill}</div>`;
}
function markersFor(mv: string) {
  const fs = listFeatures(SRV, mv, !SECRETS_PRIVATE); // secret ones only when secrets are public
  return SETS.map(([id, label, pick, hidden], i) => ({
    id, label, sorting: i, hidden,
    markers: fs.filter(pick).flatMap((f) => {
      const color = COLORS[f.kind] || "#46d17f";
      const out: any[] = [];
      const yDef = f.y ?? (f.box ? f.box.to[1] : 70);
      if (f.points && f.points.length > 1) {
        out.push({ id: f.slug + "-line", type: "line", label: esc(f.name), detail: detailHtml(f, mv), color, width: f.kind === "wall" ? 4 : 3, maxDistance: f.kind === "wall" ? 5000 : MAX_DIST[f.kind] ?? 1500,
          points: f.points.map((p) => p.length === 3 ? [p[0] + 0.5, p[1] + 1.5, p[2] + 0.5] : [p[0] + 0.5, yDef + 1.5, p[1] + 0.5]) });
      }
      if (f.box) {
        out.push({ id: f.slug + "-area", type: "area", label: esc(f.name), detail: detailHtml(f, mv), color, fill: f.kind === "keepclear" ? 0.08 : 0.1, width: 2, maxDistance: Math.min(MAX_DIST[f.kind] ?? 1500, 1500),
          rect: [f.box.from[0], f.box.from[2], f.box.to[0] + 1, f.box.to[2] + 1], y: (f.y ?? f.box.from[1]) + 0.5 });
      }
      const lineOnly = (f.kind === "wall" || f.kind === "rail" || f.kind === "passage" || f.kind === "road") && f.points && f.points.length > 1;
      if (f.x !== null && f.z !== null && !lineOnly) {
        out.push({ id: f.slug, type: "poi", label: esc(f.name), detail: detailHtml(f, mv), pos: [f.x + 0.5, (f.y ?? yDef) + 1, f.z + 0.5],
          icon: `/map/assets/poi/${f.kind}.svg`, maxDistance: MAX_DIST[f.kind] ?? 1500 });
      }
      return out;
    }),
  }));
}
export async function pushMarkers(mv: string): Promise<{ ok: boolean; applied?: number; error?: string }> {
  if (!isEnabled(SRV)) return { ok: false, error: "26 server off" };
  try {
    const r = await plugin("/bluemap_markers", { map: mv, sets: markersFor(mv) }, 15000, SRV);
    return { ok: true, applied: r.applied };
  } catch (e: any) { return { ok: false, error: e?.message || String(e) }; }
}

// Feature changes: re-push markers (debounced); a secret change also rewrites the
// render mask and reloads BlueMap so the passage is cut out of the 3D view.
const pending = new Map<string, ReturnType<typeof setTimeout>>();
const pendingSecret = new Set<string>();
setFeatureListener((srv, mv, secretChanged) => {
  if (srv !== SRV) return;
  if (secretChanged) pendingSecret.add(mv);  // sticky: a later plain change in the window keeps it
  clearTimeout(pending.get(mv));
  pending.set(mv, setTimeout(async () => {
    pending.delete(mv);
    const secret = pendingSecret.delete(mv);
    if ((secret || !existsSync(`${bmDir()}/maps/${mv}.conf`)) && syncBlueMapConfigs()) await reloadBlueMap();
    await pushMarkers(mv);
  }, 2000));
});
/** Boot + every 10 minutes: configs in place, markers current. */
export function startBlueMapSync(): void {
  const tick = async () => {
    if (!isEnabled(SRV)) return;
    if (syncBlueMapConfigs()) await reloadBlueMap();
    for (const mv of mappedWorlds()) await pushMarkers(mv);
  };
  setTimeout(tick, 60_000);
  setInterval(tick, 10 * 60 * 1000);
}

// ── 3D render status (parsed from BlueMap's own /bluemap and /bluemap maps) ──
export interface Bm3dStatus {
  /** ready: fully rendered · rendering · queued (waiting behind another map) ·
   *  stopped/paused: BlueMap's render threads aren't running · frozen ·
   *  missing: not loaded on BlueMap yet · unknown: couldn't ask */
  state: "ready" | "rendering" | "queued" | "stopped" | "paused" | "frozen" | "missing" | "unknown";
  progress?: number; eta?: string; region?: string; tasks?: number; behind?: string; thread?: string; checked_at: number;
}
let bmRawCache: { at: number; status: string; maps: string } | null = null;
const clean = (s: string) => s.replace(/\x1b\[[0-9;]*m/g, "").replace(/§[0-9a-fk-orx]/gi, "");
// The Map page asks for the full API and the status poll at the same time on
// load: both share one pair of RCON calls instead of queueing four.
let bmRawInflight: Promise<{ status: string; maps: string } | null> | null = null;
async function bmRaw(): Promise<{ status: string; maps: string } | null> {
  if (bmRawCache && Date.now() - bmRawCache.at < 8000) return bmRawCache;
  return bmRawInflight ??= (async () => {
    try {
      const [status, maps] = [clean(await rcon("bluemap", 6000, SRV)), clean(await rcon("bluemap maps", 6000, SRV))];
      bmRawCache = { at: Date.now(), status, maps };
      return bmRawCache;
    } catch { return null; }
  })().finally(() => { bmRawInflight = null; });
}
/** Where a world's 3D map is: done, rendering (with % and time left), queued, or why not. */
export async function blueMapStatus(mv: string): Promise<Bm3dStatus> {
  const at = Date.now();
  const raw = await bmRaw();
  if (!raw) return { state: "unknown", checked_at: at };
  const thread = /render-threads? (?:is|are) (running|paused|stopped)/.exec(raw.status)?.[1];
  const cur = /map (\S+) is currently being (?:updated|purged)/.exec(raw.status)?.[1];
  // "bluemap maps": a header line per map ("⛏ name" / "✔ name"), then ├/└ detail lines.
  const blocks = new Map<string, string>();
  let name: string | null = null;
  for (const line of raw.maps.split("\n")) {
    const h = /^\s*\S+\s+([A-Za-z0-9_-]+)\s*$/.exec(line);
    if (h && !/^\s*[├└]/.test(line)) { name = h[1]; blocks.set(name, ""); continue; }
    if (name) blocks.set(name, blocks.get(name) + " " + line.trim());
  }
  if (!blocks.has(mv)) return { state: "missing", thread, checked_at: at };
  const d = blocks.get(mv) || "";
  const out: Bm3dStatus = { state: "ready", thread, checked_at: at };
  const tasks = /has (\d+) pending tasks?/.exec(d);
  if (tasks) out.tasks = Number(tasks[1]);
  const pct = /being updated: ([\d.]+)%/.exec(d);
  if (pct) {
    out.state = "rendering"; out.progress = Number(pct[1]);
    if (cur === mv) {
      out.eta = /remaining time: ([^\n]+)/.exec(raw.status)?.[1]?.trim();
      out.region = /updating region \(([^)]+)\)/.exec(raw.status)?.[1];
    }
  } else if (/frozen/.test(d)) out.state = "frozen";
  else if (/pending/.test(d) || (out.tasks ?? 0) > 0) { out.state = "queued"; if (cur && cur !== mv) out.behind = cur; }
  if (out.state !== "ready" && (thread === "stopped" || thread === "paused")) out.state = thread;
  return out;
}

// ── is a world on BlueMap yet? (settings.json lists the loaded maps) ─────────
let settingsCache: { at: number; maps: string[] } | null = null;
export async function blueMapMaps(): Promise<string[]> {
  if (settingsCache && Date.now() - settingsCache.at < 30_000) return settingsCache.maps;
  let maps: string[] = [];
  try {
    const r = await fetch(`${upstream()}/settings.json`, { signal: AbortSignal.timeout(2500) });
    if (r.ok) { const j: any = await r.json(); maps = Array.isArray(j?.maps) ? j.maps.map((m: any) => (typeof m === "string" ? m : m?.id)).filter(Boolean) : []; }
  } catch { /* BlueMap down or not installed */ }
  settingsCache = { at: Date.now(), maps };
  return maps;
}

// ── relief: which of BlueMap's far-view tiles exist, for Home's flat maps ─────
// Each tile is a 501x1002 PNG: colours on top, ground heights below. Level 1 is one
// block per pixel, 2 is five, 3 is twenty-five.
const reliefMemo = new Map<string, { at: number; v: Record<string, Array<[number, number]>> }>();
function reliefTiles(mv: string): Record<string, Array<[number, number]>> {
  const hit = reliefMemo.get(mv);
  if (hit && Date.now() - hit.at < 60_000) return hit.v;
  const v: Record<string, Array<[number, number]>> = {};
  for (const lod of ["1", "2", "3"]) {
    v[lod] = [];
    try {
      for (const f of readdirSync(`${SERVERS[SRV].gamedataDir}/bluemap/web/maps/${mv}/tiles/${lod}`, { recursive: true }) as string[]) {
        const m = /^x(-?\d+)z(-?\d+)\.png$/.exec(String(f).replace(/\//g, ""));   // x-1/2/z3.png is tile -12, 3
        if (m) v[lod].push([Number(m[1]), Number(m[2])]);
      }
    } catch { /* not drawn yet */ }
  }
  reliefMemo.set(mv, { at: Date.now(), v });
  return v;
}

// ── proxy ────────────────────────────────────────────────────────────────────
const SAFE_STATIC = /^(?:index\.html|settings\.json|favicon\.(?:ico|png|svg)|manifest\.json|(?:assets|lang|js|css)\/[A-Za-z0-9._\/-]{1,200})$/;
const SAFE_MAP = /^maps\/([A-Za-z0-9_-]{1,32})\/[A-Za-z0-9._\/-]{1,200}$/;
const PASS_HEADERS = ["content-type", "content-encoding", "etag", "last-modified", "content-length"];
export function mountBlueMap(app: Hono): void {
  const handler = async (c: Context) => {
    if (!(await currentSession(c))) return c.text("unauthorized", 401);
    let rel = c.req.path.replace(/^\/map\/3d\/?/, "");
    if (rel === "") rel = "index.html";
    if (rel.includes("..") || rel.includes("//")) return c.text("bad request", 400);
    // Live player markers: BlueMap's web app polls this file and draws each player.
    // Answered from the panel's own presence (every player sees everyone since 2026-11-30).
    const lp = /^maps\/([A-Za-z0-9_-]{1,32})\/live\/players\.json$/.exec(rel);
    if (lp) {
      const players = (await getPresenceFor("26", { stale: true })).filter((p) => typeof p.x === "number")
        .map((p) => ({ uuid: offlineUuid(p.name), name: p.name, foreign: p.world !== lp[1], position: { x: p.x, y: p.y, z: p.z }, rotation: { pitch: 0, yaw: 0, roll: 0 } }));
      return c.json({ players }, 200, { "Cache-Control": "private, no-store" });
    }
    const rl = /^relief\/([A-Za-z0-9_-]{1,32})\.json$/.exec(rel);
    if (rl) return c.json(mappedWorlds().includes(rl[1]) ? reliefTiles(rl[1]) : {}, 200, { "Cache-Control": "private, max-age=60" });
    if (/\/live\/players/.test(rel)) return c.text("not found", 404);
    const mm = SAFE_MAP.exec(rel);
    if (!(SAFE_STATIC.test(rel) || (mm && mappedWorlds().includes(mm[1])))) return c.text("not found", 404);
    const headers: Record<string, string> = {};
    for (const h of ["accept-encoding", "if-none-match", "if-modified-since", "accept"]) { const v = c.req.header(h); if (v) headers[h] = v; }
    let r: Response;
    try {
      r = await fetch(`${upstream()}/${rel}${c.req.url.includes("?") ? "?" + c.req.url.split("?")[1] : ""}`, { headers, decompress: false, signal: AbortSignal.timeout(20000) } as any);
    } catch {
      return c.text("The 3D map isn't reachable right now.", 502);
    }
    const out = new Headers();
    for (const h of PASS_HEADERS) { const v = r.headers.get(h); if (v) out.set(h, v); }
    out.set("Cache-Control", rel.startsWith("maps/") || rel === "settings.json" || rel === "index.html" ? "private, max-age=30" : "private, max-age=3600");
    out.set("Vary", "Accept-Encoding");
    out.set("X-Content-Type-Options", "nosniff");
    return new Response(r.status === 304 ? null : r.body, { status: r.status, headers: out });
  };
  app.get("/map/3d", (c) => c.redirect("/map/3d/"));
  app.get("/map/3d/*", handler);
  // POI icons for BlueMap markers: a dot in each kind's colour.
  app.get("/map/assets/poi/:file", async (c) => {
    if (!(await currentSession(c))) return c.text("unauthorized", 401);
    const k = /^([a-z]{1,16})\.svg$/.exec(c.req.param("file"))?.[1];
    const col = k ? COLORS[k] : null;
    if (!col) return c.text("not found", 404);
    // Major kinds full size; the rest small and quiet (same 24px box, so the anchor stays centred).
    const big = k === "gate" || k === "area" || k === "building";
    const r = big ? 9 : 5.5;
    const shape = k === "control" ? `<path d="M12 ${12 - r} ${12 + r} 12 12 ${12 + r} ${12 - r} 12z"` : k === "tower" || k === "gate" || k === "planned" ? `<rect x="${12 - r}" y="${12 - r}" width="${2 * r}" height="${2 * r}" rx="${big ? 4 : 2}"` : `<circle cx="12" cy="12" r="${r}"`;
    return new Response(`<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">${shape} fill="${col}" stroke="#0a0c10" stroke-width="${big ? 3 : 2}"/></svg>`,
      { headers: { "Content-Type": "image/svg+xml", "Cache-Control": "private, max-age=86400" } });
  });
}
