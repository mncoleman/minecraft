// ── Proximity voice for the 26 browser client ────────────────────────────────
// The Eaglercraft 26 client has no voice chat, so the game page loads
// /voice/voice.js (injected by clients/stage-client-26.sh): a small overlay that
// joins this WebSocket, sets up peer-to-peer WebRTC audio with every other player
// in voice, and turns each voice up or down by in-game distance. This socket only
// relays WebRTC signalling and streams positions (from the game server's presence
// endpoint, ~4 times a second). Audio never passes through the server.

import type { Hono } from "hono";
import { upgradeWebSocket } from "hono/bun";
import { currentSession } from "./session.ts";
import { presenceFresh } from "./presence.ts";

type Peer = { id: string; name: string; muted: boolean; send: (o: unknown) => void; close: () => void };
const peers = new Map<string, Peer>(); // connection id -> peer
let posTimer: ReturnType<typeof setInterval> | null = null;

const ICE = [{ urls: ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302", "stun:stun.cloudflare.com:3478"] }];

function roster() {
  const list = [...peers.values()].map((p) => ({ id: p.id, name: p.name, muted: p.muted }));
  for (const p of peers.values()) p.send({ t: "peers", list });
}

function startPositions() {
  if (posTimer) return;
  posTimer = setInterval(async () => {
    if (!peers.size) { clearInterval(posTimer!); posTimer = null; return; }
    const players = (await presenceFresh("26")).map((p) => ({ name: p.name, world: p.world, x: p.x, y: p.y, z: p.z }));
    for (const p of peers.values()) p.send({ t: "pos", players });
  }, 250);
}

export function mountVoice(app: Hono): void {
  app.get("/voice/voice.js", async (c) => {
    const f = Bun.file(new URL("../public/voice.js", import.meta.url).pathname);
    return new Response(f, { headers: { "content-type": "text/javascript; charset=utf-8", "cache-control": "no-cache" } });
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
    const id = crypto.randomUUID();
    let peer: Peer | null = null;
    let budget = 0, windowStart = Date.now();
    return {
      onOpen(_e, ws) {
        // One voice connection per player: a new tab replaces the old one.
        for (const p of peers.values()) if (p.name === name) { p.send({ t: "replaced" }); p.close(); peers.delete(p.id); }
        peer = { id, name, muted: false, send: (o) => { try { ws.send(JSON.stringify(o)); } catch {} }, close: () => { try { ws.close(); } catch {} } };
        peers.set(id, peer);
        peer.send({ t: "hello", id, name, ice: ICE });
        roster();
        startPositions();
      },
      onMessage(e, ws) {
        if (!peer) return;
        const now = Date.now();
        if (now - windowStart > 1000) { windowStart = now; budget = 0; }
        if (++budget > 60 || typeof e.data !== "string" || e.data.length > 20000) return;
        let m: any; try { m = JSON.parse(e.data); } catch { return; }
        if (m?.t === "signal" && typeof m.to === "string") {
          peers.get(m.to)?.send({ t: "signal", from: id, data: m.data });
        } else if (m?.t === "mute") {
          peer.muted = !!m.muted; roster();
        }
      },
      onClose() {
        if (peer && peers.get(id) === peer) { peers.delete(id); roster(); }
      },
    };
  }));
}
