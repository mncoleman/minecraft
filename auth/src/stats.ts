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
