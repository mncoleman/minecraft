// ── Java & Bedrock account links ─────────────────────────────────────────────
// Java Edition and Bedrock players join through the mc-proxy gateway (Velocity +
// Geyser/Floodgate, see docs/java-bedrock.md). The gateway has already verified
// the Mojang or Xbox account; it asks /internal/link/resolve which panel account
// that is. Linked: it lets the player in under the panel username (same offline
// UUID as their browser play, so same inventory and rights). Not linked: it kicks
// with a short code the player types on their Profile page here.

import type { Hono, Context } from "hono";
import { randomInt, timingSafeEqual } from "node:crypto";
import { db } from "./db.ts";
import { currentSession, clientIp, rateLimited } from "./session.ts";
import { esc, icon } from "./layout.ts";

db.exec(`
CREATE TABLE IF NOT EXISTS game_links (
  kind          TEXT NOT NULL,            -- 'java' (Mojang UUID) | 'bedrock' (Xbox XUID)
  external_id   TEXT NOT NULL,
  external_name TEXT NOT NULL,            -- Java name / Gamertag, as last seen
  user_id       TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at    INTEGER NOT NULL,
  last_seen_at  INTEGER,
  PRIMARY KEY (kind, external_id),
  UNIQUE (user_id, kind)
);
CREATE TABLE IF NOT EXISTS game_link_codes (
  code          TEXT PRIMARY KEY,
  kind          TEXT NOT NULL,
  external_id   TEXT NOT NULL,
  external_name TEXT NOT NULL,
  expires_at    INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_glc_ext ON game_link_codes(kind, external_id);
`);

const now = () => Math.floor(Date.now() / 1000);
const CODE_TTL = 600;
const ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"; // no 0/O, 1/I/L
const LINK_SECRET = process.env.LINK_SECRET ?? "";
export const JAVA_HOST = process.env.JAVA_HOST ?? "play.minecraft.mncoleman.com";

type Kind = "java" | "bedrock";
const isKind = (k: unknown): k is Kind => k === "java" || k === "bedrock";
const KIND_LABEL: Record<Kind, string> = { java: "Java Edition", bedrock: "Bedrock" };

function secretOk(c: Context): boolean {
  if (LINK_SECRET.length < 24) return false; // gateway disabled until a real secret is set
  const got = Buffer.from(c.req.header("x-link-secret") ?? "");
  const want = Buffer.from(LINK_SECRET);
  return got.length === want.length && timingSafeEqual(got, want);
}

function codeFor(kind: Kind, id: string, name: string): string {
  const t = now();
  db.run("DELETE FROM game_link_codes WHERE expires_at < ?", [t]);
  const live = db.query("SELECT code FROM game_link_codes WHERE kind = ? AND external_id = ?").get(kind, id) as { code: string } | null;
  if (live) {
    db.run("UPDATE game_link_codes SET external_name = ?, expires_at = ? WHERE code = ?", [name, t + CODE_TTL, live.code]);
    return live.code;
  }
  for (;;) {
    const code = Array.from({ length: 6 }, () => ALPHABET[randomInt(ALPHABET.length)]).join("");
    try {
      db.run("INSERT INTO game_link_codes (code, kind, external_id, external_name, expires_at) VALUES (?,?,?,?,?)", [code, kind, id, name, t + CODE_TTL]);
      return code;
    } catch { /* collision: try again */ }
  }
}

export type GameLink = { kind: Kind; external_name: string; created_at: number; last_seen_at: number | null };
export function linksFor(userId: string): GameLink[] {
  return db.query("SELECT kind, external_name, created_at, last_seen_at FROM game_links WHERE user_id = ? ORDER BY kind").all(userId) as GameLink[];
}

/** The Profile page card: how to join on Java/Bedrock, the link code box, linked accounts. */
export function gameLinksCard(userId: string): string {
  // Shown only once the gateway is reachable (ports open in Oracle Cloud): JAVA_PUBLIC=true.
  if (LINK_SECRET.length < 24 || process.env.JAVA_PUBLIC !== "true") return "";
  const links = linksFor(userId);
  const ymd = (t: number | null) => (t ? new Date(t * 1000).toISOString().slice(0, 10) : "never");
  const rows = links.map((l) => `<div class="row" style="justify-content:space-between;margin:.3rem 0">
      <span><b>${esc(l.external_name)}</b> <span class="badge">${KIND_LABEL[l.kind]}</span> <span class="hint">linked ${ymd(l.created_at)} · last played ${ymd(l.last_seen_at)}</span></span>
      <form method="post" action="/profile/game-link/${l.kind}/unlink" style="margin:0"
            onsubmit="return confirm('Unlink this ${KIND_LABEL[l.kind]} account? It won\\'t be able to join until it is linked again.')"><button class="btn-danger">Unlink</button></form>
    </div>`).join("");
  return `
    <h2 id="java" style="scroll-margin-top:1rem">${icon("globe")} Play on Java or Bedrock</h2>
    <div class="card">
      <p style="margin:0 0 .5rem">Own Minecraft Java Edition or Bedrock? Play the same worlds as you, with your inventory and builds, alongside everyone in the browser.</p>
      <table>
        <tr><td>Java Edition</td><td>Server address <code>${esc(JAVA_HOST)}</code>, game version 26.3</td></tr>
        <tr><td>Java mod pack</td><td><a href="/java/mncoleman-26.3.mrpack" download>Download the mod pack</a> <span class="hint">Sodium (speed), Iris shaders and Distant Horizons (far views), with the server already added. Open it with the <a href="https://modrinth.com/app" target="_blank" rel="noopener">Modrinth App</a> or Prism Launcher.</span></td></tr>
        <tr><td>Bedrock</td><td>Server <code>${esc(JAVA_HOST)}</code>, port <code>19132</code></td></tr>
      </table>
      <p class="hint" style="margin:.6rem 0">The first time you join, the game shows a 6-letter code. Type it here to link that account to yours:</p>
      <form method="post" action="/profile/game-link" class="row" style="margin:0">
        <input name="code" placeholder="e.g. K7Q2XM" maxlength="8" autocomplete="off" style="text-transform:uppercase;max-width:12rem" required/>
        <button class="btn-primary">Link account</button>
      </form>
      ${rows ? `<div style="margin-top:.8rem">${rows}</div>` : '<p class="hint" style="margin:.6rem 0 0">No Java or Bedrock account linked yet.</p>'}
    </div>`;
}

const CLIENTS = (process.env.CLIENTS_DIR || "/clients").replace(/\/+$/, "");

export function mountGameLink(app: Hono): void {
  app.get("/java/mncoleman-26.3.mrpack", async (c) => {
    const f = Bun.file(`${CLIENTS}/java/mncoleman-26.3.mrpack`);
    if (!(await f.exists())) return c.notFound();
    return new Response(f, { headers: { "content-type": "application/x-modrinth-modpack+zip",
      "content-disposition": 'attachment; filename="mncoleman-26.3.mrpack"', "cache-control": "no-cache" } });
  });

  // Called only by mc-proxy over the docker network, with the shared secret.
  app.post("/internal/link/resolve", async (c) => {
    if (!secretOk(c)) return c.json({ error: "forbidden" }, 403);
    const b = await c.req.json().catch(() => null) as { kind?: unknown; id?: unknown; name?: unknown } | null;
    const kind = b?.kind, id = String(b?.id ?? "").trim().toLowerCase(), name = String(b?.name ?? "").trim().slice(0, 40);
    if (!isKind(kind) || !/^[0-9a-f-]{8,40}$/.test(id) || !name) return c.json({ error: "bad request" }, 400);
    const link = db.query(`SELECT u.username FROM game_links g JOIN users u ON u.id = g.user_id
      WHERE g.kind = ? AND g.external_id = ?`).get(kind, id) as { username: string } | null;
    if (link) {
      db.run("UPDATE game_links SET external_name = ?, last_seen_at = ? WHERE kind = ? AND external_id = ?", [name, now(), kind, id]);
      return c.json({ ok: true, username: link.username });
    }
    return c.json({ ok: false, code: codeFor(kind, id, name) });
  });

  app.post("/profile/game-link", async (c) => {
    const s = await currentSession(c);
    if (!s) return c.redirect("/login");
    const back = (k: "msg" | "err", t: string) => c.redirect(`/profile?${k}=${encodeURIComponent(t)}`);
    if (rateLimited("glink:" + clientIp(c), 10, 600) || rateLimited("glink-u:" + s.sub, 10, 600)) return back("err", "Too many tries. Wait a few minutes.");
    const form = await c.req.parseBody();
    const code = String(form.code ?? "").trim().toUpperCase().replace(/[^A-Z0-9]/g, "");
    const row = db.query("SELECT * FROM game_link_codes WHERE code = ? AND expires_at >= ?").get(code, now()) as
      { kind: Kind; external_id: string; external_name: string } | null;
    if (!row) return back("err", "That code isn't valid or has expired. Join the server again to get a new one.");
    const taken = db.query("SELECT user_id FROM game_links WHERE kind = ? AND external_id = ?").get(row.kind, row.external_id) as { user_id: string } | null;
    if (taken && taken.user_id !== s.sub) return back("err", `That ${KIND_LABEL[row.kind]} account is already linked to another player.`);
    db.run("DELETE FROM game_links WHERE user_id = ? AND kind = ?", [s.sub, row.kind]); // one per kind: replace
    db.run("INSERT INTO game_links (kind, external_id, external_name, user_id, created_at) VALUES (?,?,?,?,?)",
      [row.kind, row.external_id, row.external_name, s.sub, now()]);
    db.run("DELETE FROM game_link_codes WHERE code = ?", [code]);
    return back("msg", `Linked ${KIND_LABEL[row.kind]} account ${row.external_name}. Join again and you'll play as ${s.username}.`);
  });

  app.post("/profile/game-link/:kind/unlink", async (c) => {
    const s = await currentSession(c);
    if (!s) return c.redirect("/login");
    const kind = c.req.param("kind");
    if (!isKind(kind)) return c.redirect("/profile");
    db.run("DELETE FROM game_links WHERE user_id = ? AND kind = ?", [s.sub, kind]);
    return c.redirect("/profile?msg=" + encodeURIComponent(`${KIND_LABEL[kind]} account unlinked.`));
  });
}
