import { db } from "./db.ts";
import { teleportTo, upsertLocation, worldLabel } from "./worlds.ts";
import { serverStats } from "./stats.ts";
import { SERVERS, enabledServers, type ServerId } from "./servers.ts";

const TOKEN = process.env.MC_PRESENCE_TOKEN || "";

/** An online player. `server` is which edition they're connected to. */
export interface OnlinePlayer { name: string; world: string; server: ServerId; x?: number; y?: number; z?: number }

const caches: Record<ServerId, { at: number; players: OnlinePlayer[]; failed?: boolean }> = {
  "18": { at: 0, players: [] },
  "26": { at: 0, players: [] },
};

// One fetch per server at a time: concurrent callers share it.
const inflight: Partial<Record<ServerId, Promise<OnlinePlayer[]>>> = {};

async function fetchPresence(srv: ServerId): Promise<OnlinePlayer[]> {
  const s = SERVERS[srv];
  try {
    const r = await fetch(`http://${s.host}:${s.presencePort}/presence`, {
      headers: { Authorization: "Bearer " + TOKEN },
      signal: AbortSignal.timeout(2500),
    });
    const j: { players?: Array<Omit<OnlinePlayer, "server">>; error?: string } = r.ok ? ((await r.json()) as any) : { error: "http " + r.status };
    const players = Array.isArray(j.players) ? j.players.map((p) => ({ ...p, server: srv })) : [];
    caches[srv] = { at: Date.now(), players, failed: !!j.error };
  } catch {
    caches[srv] = { at: Date.now(), players: [], failed: true };
  }
  return caches[srv].players;
}

/** Display-only page renders pass `{ stale: true }`: a list up to 15s old is
 *  returned at once and refreshed in the background (the location logger polls
 *  every 6s, so it is normally a few seconds old). Anything that acts on where a
 *  player is (teleports, gives, the Command page) leaves it off and waits. */
export interface PresenceOpts { stale?: boolean }

/** Online players on ONE server (cached ~3s). Empty if its endpoint is down. */
export async function getPresenceFor(srv: ServerId, opts: PresenceOpts = {}): Promise<OnlinePlayer[]> {
  const cache = caches[srv];
  const age = Date.now() - cache.at;
  if (age < 3000) return cache.players;
  if (!TOKEN) return [];
  const run = inflight[srv] ??= fetchPresence(srv).finally(() => { delete inflight[srv]; });
  if (opts.stale && cache.at && age < 15_000) return cache.players;
  return run;
}

/** Positions for proximity voice: at most ~250ms old (shares one in-flight fetch).
 *  null = the game server didn't answer (lag, restart), which is not "nobody is online". */
export async function presenceFresh(srv: ServerId): Promise<OnlinePlayer[] | null> {
  if (TOKEN && Date.now() - caches[srv].at >= 250)
    await (inflight[srv] ??= fetchPresence(srv).finally(() => { delete inflight[srv]; }));
  return caches[srv].failed ? null : caches[srv].players;
}

/** Online players across every enabled server (each tagged with its server). */
export async function getPresence(opts: PresenceOpts = {}): Promise<OnlinePlayer[]> {
  const lists = await Promise.all(enabledServers().map((s) => getPresenceFor(s, opts)));
  return lists.flat();
}

/** Which server a player is on right now (null if offline). */
export async function serverOfPlayer(username: string, opts: PresenceOpts = {}): Promise<OnlinePlayer | null> {
  const lc = username.toLowerCase();
  return (await getPresence(opts)).find((p) => p.name.toLowerCase() === lc) ?? null;
}

export interface Person { name: string; online: boolean; srv: ServerId | null; world: string | null; worldName: string | null; x: number | null; y: number | null; z: number | null; seen: number | null }
/** Every player: where they are now, or where and when they were last seen. Online first, then most recent. */
export async function peopleNow(): Promise<Person[]> {
  const on = new Set(enabledServers());
  const live = new Map((await getPresence({ stale: true })).map((p) => [p.name.toLowerCase(), p]));
  const last = new Map<string, any>();
  for (const l of db.query("SELECT * FROM player_locations ORDER BY updated_at DESC").all() as any[])
    if (on.has(l.server) && !last.has(l.username.toLowerCase())) last.set(l.username.toLowerCase(), l);
  const played = new Map<string, number>();
  for (const s of on) for (const st of serverStats(s)) played.set(st.name.toLowerCase(), Math.max(played.get(st.name.toLowerCase()) ?? 0, st.updated));
  const users = (db.query("SELECT username FROM users").all() as Array<{ username: string }>).map((u) => u.username);
  // Someone in the game without a panel account (Java or Bedrock) still shows while online.
  for (const p of live.values()) if (!users.some((u) => u.toLowerCase() === p.name.toLowerCase())) users.push(p.name);
  return users.map((name): Person => {
    const k = name.toLowerCase(), p = live.get(k), l = last.get(k);
    const at = p && typeof p.x === "number" ? { srv: p.server, world: p.world, x: p.x, y: p.y!, z: p.z! }
      : p ? { srv: p.server, world: p.world, x: null, y: null, z: null }
      : l ? { srv: l.server as ServerId, world: l.world as string, x: l.x as number, y: l.y as number, z: l.z as number } : null;
    const r = (n: number | null | undefined) => (n == null ? null : Math.floor(n));
    return { name, online: !!p, srv: at?.srv ?? null, world: at?.world ?? null, worldName: at ? worldLabel(at.world, at.srv) : null,
      x: r(at?.x), y: r(at?.y), z: r(at?.z), seen: p ? Math.floor(Date.now() / 1000) : Math.max(l?.updated_at ?? 0, played.get(k) ?? 0) || null };
  }).sort((a, b) => Number(b.online) - Number(a.online) || (b.seen ?? 0) - (a.seen ?? 0) || a.name.localeCompare(b.name));
}

/** Poll loop: record each online player's location so the command center can
 * show + teleport to last-known spots (even after they log off). */
export function startLocationLogger(): void {
  setInterval(async () => {
    try {
      for (const p of await getPresence()) {
        if (typeof p.x === "number" && typeof p.y === "number" && typeof p.z === "number") {
          upsertLocation(p.name, p.server, p.world, p.x, p.y, p.z);
        }
      }
    } catch {}
  }, 6000);
}

/** Poll loop: when a player with a pending hop destination comes online ON THAT
 *  destination's server, teleport them. (Joining the other edition doesn't count.) */
export function startHopAutoRoute(): void {
  setInterval(async () => {
    const nowSec = Math.floor(Date.now() / 1000);
    const pendings = db.query("SELECT * FROM pending_destination").all() as Array<{ username: string; target_world: string; server: ServerId; expires_at: number }>;
    if (!pendings.length) return;
    const online = await getPresence();
    for (const pd of pendings) {
      if (pd.expires_at < nowSec) { db.run("DELETE FROM pending_destination WHERE username = ?", [pd.username]); continue; }
      const me = online.find((p) => p.server === pd.server && p.name.toLowerCase() === pd.username.toLowerCase());
      if (!me) continue;                                // not on that server yet — wait
      if (me.world === pd.target_world) { db.run("DELETE FROM pending_destination WHERE username = ?", [pd.username]); continue; } // already there
      await teleportTo(pd.username, pd.target_world, pd.server).catch(() => {});
      db.run("DELETE FROM pending_destination WHERE username = ?", [pd.username]);
    }
  }, 5000);
}
