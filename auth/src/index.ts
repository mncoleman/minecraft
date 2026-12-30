import { Hono } from "hono";
import type { Context, Next } from "hono";
import { stat } from "node:fs/promises";
import { readFileSync, statSync } from "node:fs";
import { config, providersEnabled } from "./config.ts";
import { currentSession, clearSessionCookie, postLoginPath, refreshSessionCookieDomain } from "./session.ts";
import { bootstrapAllowlist, getUserById, pendingFriendRequestCount } from "./db.ts";
import { mountTelegram } from "./providers/telegram.ts";
import { mountGoogle } from "./providers/google.ts";
import { mountEmail } from "./providers/email.ts";
import { mountAdmin } from "./admin.ts";
import { mountHelp } from "./help.ts";
import { mountDayLog, startDayLog } from "./daylog.ts";
import { mountWorlds } from "./worlds_admin.ts";
import { mountInvites } from "./invites.ts";
import { mountProfile } from "./profile.ts";
import { mountGameLink } from "./gamelink.ts";
import { mountVoice } from "./voice.ts";
import { websocket } from "hono/bun";
import { mountAccount } from "./account.ts";
import { mountFriends } from "./friends.ts";
import { mountChangelog } from "./changelog.ts";
import { mountFeedback } from "./feedback.ts";
import { mountPacks } from "./packs.ts";
import { mountPlugins } from "./plugins.ts";
import { mountSkins } from "./skins.ts";
import { mountMcp } from "./mcp.ts";
import { mountMap, startMapRenderer, warmGlobes, setBlueMapProbe, setBlueMapStatusProbe } from "./map.ts";
import { mountBlueMap, startBlueMapSync, blueMapMaps, blueMapStatus } from "./bluemap.ts";
import { reconcile, bootstrapWorlds } from "./worlds.ts";
import { startHopAutoRoute, startLocationLogger } from "./presence.ts";
import { startClaudeJournalSweep } from "./stats.ts";
import { startTelegramNotifications } from "./telegram_notify.ts";
import { PANEL_CSS, PANEL_CSS_PATH } from "./layout.ts";

bootstrapAllowlist();

import { enabledServers, isEnabled } from "./servers.ts";

const app = new Hono();

// Panel pages are per-user: tell every cache (Cloudflare, browsers) never to store them. Static files that set
// their own Cache-Control (the game client, packs, voice.js) are left alone.
// Their links to our pictures and scripts get the file's version (?v=), so a changed file shows at once and an
// unchanged one is never fetched again.
app.use("*", async (c, next) => {
  await next();
  const ct = c.res.headers.get("content-type") || "";
  if (ct.startsWith("text/html") && (c.res.headers.get("cache-control") ?? "no-store").includes("no-store")) {
    const headers = new Headers(c.res.headers);
    headers.set("Cache-Control", "private, no-store");
    headers.delete("content-length");
    const status = c.res.status, page = await c.res.text();
    c.res = undefined;
    c.res = new Response(versionLinks(page), { status, headers });
  } else if (c.res.status === 200) {
    const v = c.req.query("v");
    if (v && v === fileVersion(c.req.path)) c.res.headers.set("Cache-Control", `${c.req.path.startsWith("/items/") ? "private" : "public"}, max-age=31536000, immutable`);
  }
  // Anything that says nothing about caching (JSON, errors, plain text) may be about one player: Cloudflare must not keep it.
  if (!c.res.headers.has("cache-control")) c.res.headers.set("Cache-Control", "private, no-store");
});

const PUBLIC = new URL("../public", import.meta.url).pathname;
const versions = new Map<string, { mtime: number; v: string }>();
/** A short hash of what a public/ file holds, or null if the path isn't one of ours. */
function fileVersion(path: string): string | null {
  if (!/^\/(?:(?:items|skins)\/)?[A-Za-z0-9_.-]+\.(?:png|svg)$/.test(path)) return null;
  try {
    const mtime = statSync(PUBLIC + path).mtimeMs, seen = versions.get(path);
    if (seen?.mtime === mtime) return seen.v;
    const v = Bun.hash(readFileSync(PUBLIC + path)).toString(36).slice(0, 10);
    versions.set(path, { mtime, v });
    return v;
  } catch { return null; }
}
const versionLinks = (page: string): string =>
  page.replace(/((?:src|href)=")(\/[^"?#]+\.(?:png|svg))"/g, (all, attr, path) => { const v = fileVersion(path); return v ? `${attr}${path}?v=${v}"` : all; });

app.get("/healthz", (c) => c.json({ ok: true }));

// ── forward_auth endpoint for Caddy ──────────────────────────────────────────
// 200 → Caddy serves the client (and passes X-Mc-User). 401 → Caddy redirects
// to /login. NOTE: this gate is UX only; the real boundary is the in-game JWT
// plugin, because the wss:// socket is reachable independently of this page.
app.get("/auth/verify", async (c) => {
  const s = await currentSession(c);
  if (!s) return c.text("unauthorized", 401);
  c.header("X-Mc-User", s.username);
  c.header("X-Mc-Admin", s.admin ? "1" : "0");
  // Lets the static Play page show the Friends-tab request dot (it doesn't use
  // the shared shell that computes this server-side). Piggybacks on this call.
  c.header("X-Mc-Friend-Requests", String(pendingFriendRequestCount(s.username)));
  // Which game servers exist (the Play page shows a "Play 26" button when 26 is on).
  c.header("X-Mc-Servers", enabledServers().join(","));
  return c.text("ok", 200);
});

// ── internal: account id (JWT sub) -> CURRENT username ───────────────────────
// Called by the in-game auth plugin so a username change takes effect in-game
// immediately and the OLD name stops working, regardless of which (possibly
// stale) session JWT the browser still presents. Reachable only with the shared
// presence-token bearer; the plugin reaches this over the internal Docker net.
app.get("/internal/username", (c) => {
  const token = process.env.MC_PRESENCE_TOKEN || "";
  if (!token || c.req.header("authorization") !== "Bearer " + token) return c.text("unauthorized", 401);
  const sub = c.req.query("sub") || "";
  const u = sub ? getUserById(sub) : null;
  if (!u) return c.json({ username: null }, 404);
  return c.json({ username: u.username });
});

// ── login page ───────────────────────────────────────────────────────────────
app.get("/login", async (c) => {
  if (await currentSession(c)) return c.redirect(postLoginPath(c));
  const file = Bun.file(new URL("../public/login.html", import.meta.url).pathname);
  let page = await file.text();
  const injected = `<script>window.MC_AUTH=${JSON.stringify({
    providers: providersEnabled(),
    telegramBot: config.telegram.botUsername,
    error: c.req.query("error") ?? null,
  })}</script>`;
  page = page.replace("</head>", `${injected}\n</head>`);
  return c.html(page);
});

// POST-only: a GET /logout could be triggered cross-site (e.g. <img src>) to
// force-log-out a user. The nav uses a POST form.
app.post("/logout", (c) => {
  clearSessionCookie(c);
  return c.redirect("/login");
});

mountTelegram(app);
mountGoogle(app);
mountEmail(app);
mountAdmin(app);
mountHelp(app);
mountWorlds(app);
mountDayLog(app);
mountInvites(app);
mountProfile(app);
mountGameLink(app);
mountVoice(app);
mountAccount(app);
mountFriends(app);
mountChangelog(app);
mountFeedback(app);
mountPacks(app);
mountPlugins(app);
mountSkins(app);
mountMcp(app);
mountBlueMap(app); // before mountMap: /map/:srv/:world would otherwise catch /map/3d/<file>
mountMap(app);
setBlueMapProbe(blueMapMaps);
setBlueMapStatusProbe(blueMapStatus);

// Public branding asset for transactional emails (email clients fetch it with no
// cookie, so it must be ungated). Served from the baked-in public/ dir.
app.get("/email-logo.png", async (c) => {
  const f = Bun.file(new URL("../public/email-logo.png", import.meta.url).pathname);
  if (!(await f.exists())) return c.text("not found", 404);
  return new Response(f, { headers: { "Content-Type": "image/png", "Cache-Control": "public, max-age=86400" } });
});

// Favicon — ungated (the browser fetches it before/around login, so the gate
// middleware must never block it). The apple-touch-icon reuses email-logo.png.
app.get("/favicon.svg", async (c) => {
  const f = Bun.file(new URL("../public/favicon.svg", import.meta.url).pathname);
  if (!(await f.exists())) return c.text("not found", 404);
  return new Response(f, { headers: { "Content-Type": "image/svg+xml", "Cache-Control": "public, max-age=86400" } });
});

// The panel stylesheet (layout.ts PANEL_CSS), ungated like the favicon: it holds
// nothing private. The current hashed name is immutable for a year. Any other
// panel.<hash>.css (a page rendered before a deploy) gets today's CSS, revalidated.
const PANEL_CSS_FILE = PANEL_CSS_PATH.slice("/assets/".length);
app.get("/assets/:file", (c) => {
  const file = c.req.param("file");
  if (!/^panel\.[a-z0-9]+\.css$/.test(file)) return c.text("not found", 404);
  const cacheCtl = file === PANEL_CSS_FILE ? "public, max-age=31536000, immutable" : "public, max-age=0, must-revalidate";
  return c.body(PANEL_CSS, 200, { "Content-Type": "text/css; charset=utf-8", "Cache-Control": cacheCtl });
});

// Boot reconciler: seed + re-push all world access grants so the live server
// self-heals. Retries a few times in case RCON isn't warm yet on cold boot.
(async () => {
  for (let attempt = 1; attempt <= 4; attempt++) {
    await new Promise((r) => setTimeout(r, attempt === 1 ? 12000 : 20000));
    try {
      bootstrapWorlds();
      const r = await reconcile();
      console.log(`reconcile ok (attempt ${attempt}): ${r.worlds} worlds, ${r.grants} grants`);
      return;
    } catch (e: any) {
      console.error(`reconcile attempt ${attempt} failed:`, e?.message || e);
    }
  }
})();

// Offline hop auto-route: drop queued players into their world when they join.
startHopAutoRoute();

// Location logger: record online players' positions for the command center.
startLocationLogger();

// Map tab: re-render mapped worlds' terrain + area floor plans every 10 minutes.
startMapRenderer();
warmGlobes();
// BlueMap (26): map configs with secret masks + Map-tab markers, every 10 minutes.
startBlueMapSync();
startClaudeJournalSweep();
startDayLog();

// Owner-only Telegram presence notifications (no-op unless the bot env is set).
startTelegramNotifications();

// Periodic reconcile (self-heal from any drift) every 15 minutes.
setInterval(() => {
  reconcile()
    .then((r) => console.log(`periodic reconcile: ${r.worlds} worlds, ${r.grants} grants`))
    .catch((e) => console.error("periodic reconcile failed:", e?.message || e));
}, 15 * 60 * 1000);

// ── static Eaglercraft client ────────────────────────────────────────────────
// Served from a mounted volume so Caddy never needs filesystem access (all Caddy
// routes stay reverse_proxy, like the other sites). CLIENTS_DIR is the mount.
const CLIENTS = (process.env.CLIENTS_DIR || "/clients").replace(/\/+$/, "");

// Gate the client behind a valid session: unauthenticated visitors get bounced
// to /login and can't even load the client. (The in-game plugin is still the
// hard boundary for the multiplayer socket — this is the front-door UX + DiD.)
const gate = async (c: Context, next: Next) => {
  if (!(await currentSession(c))) return c.redirect("/login");
  return next();
};

// Static client served with a weak ETag (size+mtime). The ~15MB WASM client
// otherwise re-downloads in full on every visit (serveStatic emitted no
// validators); with revalidation the browser gets a tiny 304 when unchanged,
// yet still picks up a fresh client immediately after a redeploy (max-age=0).
const serveClient = async (c: Context): Promise<Response> => {
  let rel = c.req.path;
  if (rel.endsWith("/")) rel += "index.html";
  rel = rel.replace(/\.\.+/g, ""); // defense-in-depth: no path traversal
  const full = CLIENTS + rel;
  const f = Bun.file(full);
  if (!(await f.exists())) return c.text("not found", 404);
  let etag: string;
  try {
    const s = await stat(full);
    etag = `W/"${s.size}-${Math.trunc(s.mtimeMs)}"`;
  } catch {
    return c.text("not found", 404);
  }
  const cacheCtl = "public, max-age=0, must-revalidate";
  if (c.req.header("if-none-match") === etag) {
    return new Response(null, { status: 304, headers: { ETag: etag, "Cache-Control": cacheCtl, Vary: "Accept-Encoding" } });
  }
  // Precompressed sidecars (<file>.br / <file>.gz, made offline at max level by
  // the stage scripts). Caddy's on-the-fly encode runs at a fast level and saves
  // ~1% on the 78MB 26 client; brotli -9 saves ~25%. Caddy leaves a response that
  // already has Content-Encoding alone. A stale sidecar (older than the file) is
  // ignored, so a re-staged client can never be served from an old .br.
  const accept = (c.req.header("accept-encoding") || "").toLowerCase();
  for (const [enc, ext] of [["br", ".br"], ["gzip", ".gz"]] as const) {
    if (!new RegExp(`(^|[\\s,])${enc}(;q=(?!0(\\.0*)?(\\s|,|$))[\\d.]+)?(\\s*(,|$))`).test(accept)) continue;
    try {
      const ss = await stat(full + ext);
      const so = await stat(full);
      if (ss.mtimeMs < so.mtimeMs) continue;
    } catch { continue; }
    return new Response(Bun.file(full + ext), {
      headers: {
        "Content-Type": f.type || "application/octet-stream", "Content-Encoding": enc,
        ETag: etag, "Cache-Control": cacheCtl, Vary: "Accept-Encoding",
      },
    });
  }
  return new Response(f, {
    headers: { "Content-Type": f.type || "application/octet-stream", ETag: etag, "Cache-Control": cacheCtl, Vary: "Accept-Encoding" },
  });
};

// "/" is the server-rendered Home page (mountChangelog); the old static
// launcher at /index.html now just points there.
app.get("/index.html", (c) => c.redirect("/"));
app.get("/wasm/*", gate, serveClient);
app.get("/js/*", gate, serveClient);
// The 26 client (a single ~78MB HTML, staged by clients/stage-client-26.sh with
// joinServer = wss://<host>/26). Only served once the 26 server is configured.
// The page must be opened as a startup link (?server=<wss>&transport=eaglerx):
// given only joinServer, the client treats a wss URL with a path as a TCP relay.
// PLAY26_WS_URL points the socket at a DNS-only host so it skips Cloudflare,
// which was dropping long-lived game sockets; the page itself stays proxied.
const ws26 = () => config.play26WsUrl || config.publicBaseUrl.replace(/^http/, "ws") + "/26";
const play26 = () => `/26/?server=${encodeURIComponent(ws26())}&transport=eaglerx`;
app.get("/26", gate, (c) => { refreshSessionCookieDomain(c); return c.redirect(play26()); });
app.get("/26/*", gate, async (c) => {
  if (!isEnabled("26")) return c.text("The 26 server isn't set up yet.", 404);
  if (c.req.path === "/26/" || c.req.path === "/26/index.html") {
    // Old bookmarks carry the previous socket URL: send them to the current one.
    if (c.req.query("server") !== ws26()) return c.redirect(play26());
    refreshSessionCookieDomain(c);
  }
  return serveClient(c);
});

console.log(`mc-auth listening on :${config.port} (base ${config.publicBaseUrl})`);
console.log("providers:", providersEnabled());

// Bun's default maxRequestBodySize (128MiB) is smaller than the world upload
// cap below (400MB) — raise it to match, or large world .zip uploads get a
// bare 413 before the request even reaches the /worlds/upload handler.
// idleTimeout (seconds): the /chat/stream live feed sends a keepalive at least every ~25s.
export default { port: config.port, fetch: app.fetch, websocket, maxRequestBodySize: 400 * 1024 * 1024, idleTimeout: 120 };
