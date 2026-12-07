// Per-player game stats, read from the vanilla stats files each server writes.
//   1.8 (Paper 1.12.2): <gamedata>/world/stats/<uuid>.json, flat legacy keys ("stat.walkOneCm").
//   26  (Paper 26.x):   <gamedata26>/world/players/stats/<uuid>.json, nested {"stats":{"minecraft:custom":{...}}}.
// The 26 folder also holds legacy-format copies made at the 2026-11-17 migration.
// Those are stale duplicates of the 1.8 numbers, so on 26 only native files count.
// A 26 player's native file includes their 1.8 history up to the migration
// (the game converted it on first join), which is why the servers are shown
// separately, never summed.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import { db } from "./db.ts";
import { SERVERS, type ServerId } from "./servers.ts";

export interface PlayerStats {
  uuid: string;
  name: string;
  playSec: number;      // time on the server
  distanceCm: number;   // every way of moving except falling
  mined: number;        // blocks broken
  placed: number;       // block items used (vanilla has no direct "placed" stat)
  mobKills: number;
  deaths: number;
  jumps: number;
  updated: number;      // file mtime, unix seconds
}

// Items that get "used" but aren't placed as blocks (tools, food, entities, throwables...).
const NOT_A_BLOCK = /(_spawn_egg|_sword|_pickaxe|_axe|_shovel|_hoe|^bow$|crossbow|trident|bucket|flint_and_steel|shears|fishing_rod|carrot_on_a_stick|warped_fungus_on_a_stick|ender_pearl|ender_eye|^egg$|^blue_egg$|^brown_egg$|snowball|firework|fire_charge|bone_meal|potion|apple|bread|beef|porkchop|chicken|mutton|cod|salmon|potato|carrot$|melon_slice|cookie|stew|soup|pie$|berries|dried_kelp|rabbit|_boat|_raft|minecart|elytra|totem|^map$|^filled_map$|^book$|^writable_book$|^written_book$|^enchanted_book$|^knowledge_book$|item_frame|armor_stand|painting|lead$|name_tag|saddle|_helmet|_chestplate|_leggings|_boots|shield|spyglass|brush|mace|wind_charge|experience_bottle|honey_bottle|compass|clock$|goat_horn|_dye$|chorus_fruit|spider_eye|rotten_flesh|tropical_fish|pufferfish|beetroot$|golden_carrot|bowl|bottle|_horn|bundle|_harness)/;

const offlineUuid = (name: string): string => {
  const h = createHash("md5").update("OfflinePlayer:" + name).digest();
  h[6] = (h[6]! & 0x0f) | 0x30; h[8] = (h[8]! & 0x3f) | 0x80;
  const x = h.toString("hex");
  return `${x.slice(0, 8)}-${x.slice(8, 12)}-${x.slice(12, 16)}-${x.slice(16, 20)}-${x.slice(20)}`;
};

/** uuid → display name, from both servers' usercache plus panel usernames (offline-mode UUIDs). */
function nameMap(): Map<string, string> {
  const m = new Map<string, string>();
  for (const u of db.query("SELECT username FROM users").all() as Array<{ username: string }>) m.set(offlineUuid(u.username), u.username);
  for (const srv of Object.keys(SERVERS) as ServerId[]) {
    try {
      const arr = JSON.parse(readFileSync(`${SERVERS[srv].gamedataDir}/usercache.json`, "utf8")) as Array<{ uuid: string; name: string }>;
      for (const e of arr) if (!m.has(e.uuid)) m.set(e.uuid, e.name);
    } catch { /* server not mounted */ }
  }
  return m;
}

const sum = (o: Record<string, number> | undefined, keep: (k: string) => boolean = () => true) =>
  Object.entries(o || {}).reduce((a, [k, v]) => a + (keep(k) && typeof v === "number" ? v : 0), 0);

function fromNative(s: Record<string, Record<string, number>>): Omit<PlayerStats, "uuid" | "name" | "updated"> {
  const c = s["minecraft:custom"] || {};
  return {
    playSec: Math.round((c["minecraft:play_time"] ?? c["minecraft:play_one_minute"] ?? 0) / 20),
    distanceCm: sum(c, (k) => k.endsWith("_one_cm") && k !== "minecraft:fall_one_cm"),
    mined: sum(s["minecraft:mined"]),
    placed: sum(s["minecraft:used"], (k) => !NOT_A_BLOCK.test(k.replace(/^minecraft:/, ""))),
    mobKills: c["minecraft:mob_kills"] ?? 0,
    deaths: c["minecraft:deaths"] ?? 0,
    jumps: c["minecraft:jump"] ?? 0,
  };
}

function fromLegacy(s: Record<string, unknown>): Omit<PlayerStats, "uuid" | "name" | "updated"> {
  const n = (k: string) => (typeof s[k] === "number" ? (s[k] as number) : 0);
  let distanceCm = 0, mined = 0, placed = 0;
  for (const [k, v] of Object.entries(s)) {
    if (typeof v !== "number") continue;
    if (/^stat\.\w+OneCm$/.test(k) && k !== "stat.fallOneCm") distanceCm += v;
    else if (k.startsWith("stat.mineBlock.")) mined += v;
    else if (k.startsWith("stat.useItem.") && !NOT_A_BLOCK.test(k.replace(/^stat\.useItem\.minecraft\./, ""))) placed += v;
  }
  return { playSec: Math.round(n("stat.playOneMinute") / 20), distanceCm, mined, placed, mobKills: n("stat.mobKills"), deaths: n("stat.deaths"), jumps: n("stat.jump") };
}

const cache = new Map<ServerId, { at: number; rows: PlayerStats[] }>();

/** Every player's stats on one server, cached for a minute. */
export function serverStats(srv: ServerId): PlayerStats[] {
  const hit = cache.get(srv);
  if (hit && Date.now() - hit.at < 60_000) return hit.rows;
  const dir = srv === "26" ? `${SERVERS[srv].gamedataDir}/world/players/stats` : `${SERVERS[srv].gamedataDir}/world/stats`;
  const names = nameMap();
  const rows: PlayerStats[] = [];
  let files: string[] = [];
  try { files = readdirSync(dir).filter((f) => f.endsWith(".json")); } catch { /* not mounted */ }
  for (const f of files) {
    try {
      const raw = JSON.parse(readFileSync(`${dir}/${f}`, "utf8"));
      const native = raw && typeof raw.stats === "object";
      if (srv === "26" && !native) continue; // stale 1.8 copy
      const uuid = f.replace(/\.json$/, "");
      const name = names.get(uuid);
      if (!name) continue;
      const base = native ? fromNative(raw.stats) : fromLegacy(raw);
      rows.push({ uuid, name, ...base, updated: Math.floor(statSync(`${dir}/${f}`).mtimeMs / 1000) });
    } catch { /* unreadable file: skip */ }
  }
  cache.set(srv, { at: Date.now(), rows });
  return rows;
}

// ── Claude's builds ──────────────────────────────────────────────────────────
// The 26 build plugin writes an undo journal per build job
// (plugins/ClaudeBuild/undo/<job>.gz, format "CB26" v1, see JobManager.writeJournal).
// It keeps only the newest 100, so each finished job's block counts are copied into
// claude_job_blocks the first time we see it; mcp_jobs says which player asked for it.
db.run(`CREATE TABLE IF NOT EXISTS claude_job_blocks (
  job_id      TEXT PRIMARY KEY,
  server      TEXT NOT NULL,
  placed      INTEGER NOT NULL,
  broken      INTEGER NOT NULL,
  recorded_at INTEGER NOT NULL
)`);

const AIR = /^minecraft:(cave_|void_)?air(\[|$)/;

/** Blocks a finished build job set (non-air) and cleared (to air over something). */
export function readJournal(buf: Uint8Array): { state: string; placed: number; broken: number } | null {
  const b = Bun.gunzipSync(buf as Uint8Array<ArrayBuffer>);
  const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
  let o = 0;
  const utf = () => { const n = v.getUint16(o); o += 2; const s = new TextDecoder().decode(b.subarray(o, o + n)); o += n; return s; };
  if (v.getInt32(o) !== 0x43423236) return null; o += 4;
  if (v.getInt8(o) !== 1) return null; o += 1;
  utf(); utf(); utf(); // world, actor, label
  const state = utf();
  const np = v.getInt32(o); o += 4;
  const air: boolean[] = [];
  for (let k = 0; k < np; k++) air.push(AIR.test(utf()));
  const n = v.getInt32(o); o += 4;
  let placed = 0, broken = 0;
  for (let i = 0; i < n; i++) {
    o += 4 + 2 + 4; // x, y, z
    const cur = v.getInt32(o), prev = v.getInt32(o + 4); o += 8;
    const applied = v.getInt8(o) !== 0; o += 1;
    if (!applied || cur === prev || cur < 0) continue;
    if (!air[cur]) placed++;
    else if (prev >= 0 && !air[prev]) broken++;
  }
  return { state, placed, broken };
}

/** Copy counts for any finished job journal we haven't recorded yet. */
export function sweepClaudeJournals(): number {
  const dir = `${SERVERS["26"].gamedataDir}/plugins/ClaudeBuild/undo`;
  let files: string[] = [];
  try { files = readdirSync(dir).filter((f) => /^b\d+\.gz$/.test(f)); } catch { return 0; }
  const have = new Set((db.query("SELECT job_id FROM claude_job_blocks").all() as Array<{ job_id: string }>).map((r) => r.job_id));
  let added = 0;
  for (const f of files) {
    const id = f.replace(/\.gz$/, "") + "@26";
    if (have.has(id)) continue;
    try {
      const j = readJournal(readFileSync(`${dir}/${f}`));
      if (!j || !["done", "cancelled", "failed"].includes(j.state)) continue;
      db.run("INSERT OR IGNORE INTO claude_job_blocks (job_id, server, placed, broken, recorded_at) VALUES (?,?,?,?,?)",
        [id, "26", j.placed, j.broken, Math.floor(Date.now() / 1000)]);
      added++;
    } catch { /* unreadable journal: skip */ }
  }
  return added;
}

/** Per player (lowercased username): blocks Claude placed/broke and builds it ran for them. */
export function claudeStats(srv: ServerId): Map<string, { placed: number; broken: number; jobs: number }> {
  if (srv === "26") sweepClaudeJournals();
  const rows = db.query(`SELECT u.username AS name, COUNT(j.job_id) AS jobs, COALESCE(SUM(c.placed),0) AS placed, COALESCE(SUM(c.broken),0) AS broken
    FROM mcp_jobs j JOIN users u ON u.id = j.user_id LEFT JOIN claude_job_blocks c ON c.job_id = j.job_id
    WHERE j.server = ? AND j.label NOT LIKE 'undo %' GROUP BY u.id`).all(srv) as Array<{ name: string; jobs: number; placed: number; broken: number }>;
  return new Map(rows.map((r) => [r.name.toLowerCase(), { placed: r.placed, broken: r.broken, jobs: r.jobs }]));
}

/** Background: record journals every few minutes so none rotate out unseen. */
export function startClaudeJournalSweep(): void {
  setTimeout(() => sweepClaudeJournals(), 30_000);
  setInterval(() => sweepClaudeJournals(), 3 * 60_000);
}
