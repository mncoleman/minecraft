// ── Proximity voice for the 26 browser client ────────────────────────────────
// The Eaglercraft 26 client has no voice chat, so the game page loads
// /voice/voice.js (injected by clients/stage-client-26.sh): a small overlay that
// joins this WebSocket, sets up peer-to-peer WebRTC audio with every other player
// in voice, and turns each voice up or down by in-game distance. This socket only
// relays WebRTC signalling and streams the positions of the players in voice (from
// the game server's presence endpoint, ~4 times a second). Audio never passes
// through this server: it goes directly between players, or through Cloudflare's
// relay (TURN) when a player's network blocks direct connections.

import type { Hono } from "hono";
import { upgradeWebSocket } from "hono/bun";
import { currentSession } from "./session.ts";
import { presenceFresh } from "./presence.ts";
import { rcon } from "./rcon.ts";

type Peer = { id: string; name: string; muted: boolean; send: (o: unknown) => void; close: () => void };
const peers = new Map<string, Peer>(); // connection id -> peer
let posTimer: ReturnType<typeof setInterval> | null = null;

type IceServer = { urls: string | string[]; username?: string; credential?: string };
const STUN: IceServer[] = [{ urls: ["stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"] }];

// Relay (Cloudflare Realtime TURN). TURN_KEY_ID + TURN_KEY_API_TOKEN stay here; browsers
// only get a username and password that expire. Without them voice is direct-only, as before.
const TURN_ID = process.env.TURN_KEY_ID || "", TURN_TOKEN = process.env.TURN_KEY_API_TOKEN || "";
const TURN_TTL = 48 * 3600, TURN_REFRESH = 6 * 3600_000; // handed out with at least 42h left
let relay: { at: number; servers: IceServer[] } | null = null, relayTry = 0;
let relayBusy: Promise<void> | null = null;

async function fetchRelay(): Promise<void> {
  relayTry = Date.now();
  try {
    const r = await fetch(`https://rtc.live.cloudflare.com/v1/turn/keys/${encodeURIComponent(TURN_ID)}/credentials/generate-ice-servers`, {
      method: "POST", headers: { Authorization: "Bearer " + TURN_TOKEN, "Content-Type": "application/json" },
      body: JSON.stringify({ ttl: TURN_TTL }), signal: AbortSignal.timeout(3000),
    });
    if (!r.ok) throw new Error("http " + r.status);
    const list = ((await r.json()) as { iceServers?: IceServer[] }).iceServers ?? [];
    // UDP first, then the two ports strict networks leave open. More only slows connecting.
    const keep = /^turn:[^?]*:3478\?transport=udp$|^turn:[^?]*:80\?transport=tcp$|^turns:[^?]*:443\?transport=tcp$/;
    const servers = list.filter((x) => x.username && x.credential)
      .map((x) => ({ ...x, urls: [x.urls].flat().filter((u) => keep.test(u)) })).filter((x) => x.urls.length);
    if (!servers.length) throw new Error("no relay in the answer");
    relay = { at: Date.now(), servers };
  } catch (e) { console.warn("voice relay unavailable:", (e as Error).message); }
}

async function iceServers(): Promise<IceServer[]> {
  if (!TURN_ID || !TURN_TOKEN) return STUN;
  const age = relay ? Date.now() - relay.at : Infinity;
  if (age > TURN_REFRESH && (relayBusy || Date.now() - relayTry > 30_000)) {
    relayBusy ??= fetchRelay().finally(() => { relayBusy = null; });
    if (!relay) await relayBusy; // an older one still works: don't wait
  }
  return relay && Date.now() - relay.at < (TURN_TTL - 3600) * 1000 ? [...STUN, ...relay.servers] : STUN;
}

function roster() {
  const list = [...peers.values()].map((p) => ({ id: p.id, name: p.name, muted: p.muted }));
  for (const p of peers.values()) p.send({ t: "peers", list });
}

// Only players in voice, and only when someone moved. If the game server doesn't answer,
// nothing is sent and everyone keeps the last positions (or Nearby would go silent).
let lastPos = "", lastSent = 0;
function startPositions() {
  if (posTimer) return;
  posTimer = setInterval(async () => {
    if (!peers.size) { clearInterval(posTimer!); posTimer = null; lastPos = ""; return; }
    const all = await presenceFresh("26");
    if (all) {
      const inVoice = new Set([...peers.values()].map((p) => p.name.toLowerCase()));
      const players = all.filter((p) => inVoice.has(p.name.toLowerCase())).map((p) => ({ name: p.name, world: p.world, x: p.x, y: p.y, z: p.z }));
      const now = JSON.stringify(players);
      if (now !== lastPos) { lastPos = now; lastSent = Date.now(); for (const p of peers.values()) p.send({ t: "pos", players }); return; }
    }
    // Browsers treat 25 quiet seconds as a dead connection.
    if (Date.now() - lastSent > 8000) { lastSent = Date.now(); for (const p of peers.values()) p.send({ t: "ping" }); }
  }, 250);
}

const keyReady = new Map<string, number>();

export function mountVoice(app: Hono): void {
  app.get("/voice/voice.js", async (c) => {
    const f = Bun.file(new URL("../public/voice.js", import.meta.url).pathname);
    return new Response(f, { headers: { "content-type": "text/javascript; charset=utf-8", "cache-control": "no-cache" } });
  });

  // Keys the game never sends to the server (C cloaks the Quinjet). The plugin ignores it unless you're flying one.
  app.post("/voice/key", async (c) => {
    const s = await currentSession(c);
    if (!s) return c.text("unauthorized", 401);
    if (URL.parse(c.req.header("origin") || "")?.host !== c.req.header("host")) return c.text("bad origin", 403);
    if (!/^\w{3,16}$/.test(s.username)) return c.text("bad name", 400);
    const now = Date.now();
    if (now < (keyReady.get(s.username) || 0)) return c.body(null, 204);
    keyReady.set(s.username, now + 300);
    try { await rcon(`mythos key ${s.username} c`, 3000, "26"); } catch { return c.text("game offline", 503); }
    return c.body(null, 204);
  });

  app.get("/voice/ws", async (c, next) => {
    const s = await currentSession(c);
    if (!s) return c.text("unauthorized", 401);
    const origin = c.req.header("origin");
    if (origin && new URL(origin).host !== c.req.header("host")) return c.text("bad origin", 403);
    c.set("voiceUser" as never, s.username as never);
    return next();
  }, upgradeWebSocket((c) => {
    const name = c.get("voiceUser" as never) as unknown as string;
    // The page picks a tab id and keeps it across reconnects, so the others keep its audio.
    // Hashed with the player's name: nobody can take someone else's id.
    const tab = (c.req.query("tab") || crypto.randomUUID()).slice(0, 64);
    const id = new Bun.CryptoHasher("sha256").update(name + "\n" + tab).digest("hex").slice(0, 24);
    let peer: Peer | null = null, gone = false;
    let budget = 0, windowStart = Date.now();
    return {
      async onOpen(_e, ws) {
        const ice = await iceServers();
        if (gone) return;
        // One voice connection per player: a new tab replaces the old one. The same tab
        // reconnecting only replaces its own dead socket.
        for (const p of peers.values()) if (p.name === name) { if (p.id !== id) p.send({ t: "replaced" }); peers.delete(p.id); p.close(); }
        peer = { id, name, muted: c.req.query("muted") === "1", send: (o) => { try { ws.send(JSON.stringify(o)); } catch {} }, close: () => { try { ws.close(); } catch {} } };
        peers.set(id, peer);
        peer.send({ t: "hello", id, name, ice });
        roster();
        if (lastPos) peer.send({ t: "pos", players: JSON.parse(lastPos) });
        startPositions();
      },
      onMessage(e, ws) {
        if (!peer) return;
        const now = Date.now();
        if (now - windowStart > 1000) { windowStart = now; budget = 0; }
        if (++budget > 300 || typeof e.data !== "string" || e.data.length > 20000) return;
        let m: any; try { m = JSON.parse(e.data); } catch { return; }
        if (m?.t === "signal" && typeof m.to === "string") {
          peers.get(m.to)?.send({ t: "signal", from: id, data: m.data });
        } else if (m?.t === "mute") {
          peer.muted = !!m.muted; roster();
        } else if (m?.t === "leave" && peers.get(id) === peer) {
          peers.delete(id);
          for (const p of peers.values()) p.send({ t: "left", id });
          roster();
        }
      },
      onClose() {
        gone = true;
        if (peer && peers.get(id) === peer) { peers.delete(id); roster(); }
      },
    };
  }));
}
