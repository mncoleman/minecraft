import type { Hono, Context } from "hono";
import { getCookie, setCookie } from "hono/cookie";
import { $ } from "bun";
import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, rmSync, statSync, statfsSync } from "node:fs";
import { tmpdir } from "node:os";
import { currentSession } from "./session.ts";
import { db, type User } from "./db.ts";
import {
  type World, type WorldNote,
  listAllWorlds, listWorldsOwnedBy, listWorldsSharedWith, sharesForWorld,
  getWorld, getWorldByMv, insertWorld, sanitizeWorldName,
  isLobby, provisionWorld, shareWorld, unshareWorld, reassignWorldOwner, deleteWorld, isProtectedWorld, teleportTo, setPendingDestination,
  getNote, saveNote, getLocation, fetchWorldSeed, readMvWorld, liveWorldExists, worldDir,
  recordTeleport, recentTeleports, listSavedLocations, saveLocation, updateSavedLocation, deleteSavedLocation,
  createWorldCommand, difficultyCommand, tpCoordsCommand, newWorldKey, worldLabel, setWorldAlias, dimensionKey,
} from "./worlds.ts";
import { getPresence, serverOfPlayer, type OnlinePlayer } from "./presence.ts";
import { SERVERS, enabledServers, isEnabled, parseServer, serverLabel, multiServer, WORLD_EXPLAINER, DEFAULT_SERVER, type ServerId } from "./servers.ts";
import { ownedWorldCount } from "./db.ts";
import { serverStats, claudeStats, type PlayerStats } from "./stats.ts";
import { visibleOnlineUsernames, listFriends, areFriends } from "./friends.ts";

function canAccess(w: World, m: { sub: string; admin: boolean }): boolean {
  // Private friends-only server: every logged-in player has full access to every
  // world (entry, build, command pages). Ownership still gates rename/delete/share.
  return true;
}
import { rcon, stripColor } from "./rcon.ts";
import { config } from "./config.ts";
import { shell, icon, edBadge, pageHead, tiles, subtabs, type Tile } from "./layout.ts";

// Names currently mid-upload. A retried upload attempt (see the client's
// auto-retry on connection drop) reuses the same name; without this, an
// earlier attempt that's still importing server-side wouldn't be caught by
// the getWorldByMv/level.dat-exists checks and a second attempt could race it
// into the same destination folder.
const uploadsInProgress = new Set<string>();
// New worlds get a random folder id, so a double-submitted Create would make two
// worlds: hold the owner+name while one is being made, and keep names unique per owner.
const createsInProgress = new Set<string>();
// World exports, by world id: anyone asking for the same world shares one file.
interface ExportJob { state: "working" | "ready" | "error"; file: string; at: number; error?: string }
const exportJobs = new Map<string, ExportJob>();
const EXPORT_SCRIPT = new URL("../export/world_export.py", import.meta.url).pathname;
const EXPORT_DIR = `${tmpdir()}/mc-exports`;
const EXPORT_FRESH = 10 * 60_000, EXPORT_KEEP = 20 * 60_000, EXPORT_LIMIT = 10 * 60_000;
const EXPORT_MIN_FREE = 15e9;   // bytes: never pack a world onto a disk that's getting full
let lastSaveAll = 0;
function ownerHasWorldNamed(ownerId: string, name: string, exceptId?: string): boolean {
  const q = name.trim().toLowerCase();
  return listAllWorlds().some((w) => w.owner_user_id === ownerId && w.status === "active" && w.id !== exceptId && w.name.trim().toLowerCase() === q);
}
// How many worlds a non-admin may own. Admins are bound only by the global cap.
const PER_USER_WORLD_CAP = Number(process.env.PER_USER_WORLD_CAP || 10);
// Bukkit's default world folders. The shared lobby is the world named "world" and
// is intentionally NOT in our DB, so getWorldByMv() would not catch it. Block these
// explicitly from create/register: claiming one would hand the caller WorldGuard
// ownership + world-scoped op commands in the shared lobby.
// On 26, extra worlds live in world/dimensions/minecraft/<name>, next to the
// lobby's own overworld/the_nether/the_end folders: those names are reserved too.
const RESERVED_MV_WORLDS = new Set(["world", "world_nether", "world_the_end", "overworld", "the_nether", "the_end"]);
const OWNER_EMAIL = (config.adminEmails[0] || "").toLowerCase();

function esc(s: string): string {
  return (s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
}
// Sanitize a user-supplied world seed before it goes into an `mv create ... -s`
// RCON command. Keep only letters, digits, dash and underscore so it stays a
// single token (no spaces / flag injection), allowing negative numeric seeds
// and text seeds. Capped in length; empty string means "no seed given".
function sanitizeSeed(s: string): string {
  return (s ?? "").trim().replace(/[^A-Za-z0-9_-]/g, "").slice(0, 64);
}
function userById(id: string): User | null {
  return db.query("SELECT * FROM users WHERE id = ?").get(id) as User | null;
}
function userByUsername(name: string): User | null {
  return db.query("SELECT * FROM users WHERE username = ? COLLATE NOCASE").get(name) as User | null;
}
// Chunkbase seed map. 1.8 server worlds are Java 1.12 (pre-set); 26 worlds use
// Chunkbase's default (latest) version. The seed is what makes the map correct;
// the user just confirms the version dropdown.
function mapUrl(seed: string, srv: ServerId): string {
  const platform = srv === "18" ? "&platform=java_1_12" : "";
  return `https://www.chunkbase.com/apps/seed-map#seed=${encodeURIComponent(seed)}${platform}&dimension=overworld`;
}
// ── page ─────────────────────────────────────────────────────────────────────
// ── People view: who's online now, then every player with where/when they were last seen.
function agoText(sec: number | null | undefined): string {
  if (!sec) return "never";
  const d = Math.max(0, Math.floor(Date.now() / 1000) - sec);
  if (d < 90) return "just now";
  if (d < 3600) return `${Math.round(d / 60)}m ago`;
  if (d < 86400) return `${Math.round(d / 3600)}h ago`;
  if (d < 86400 * 60) return `${Math.round(d / 86400)}d ago`;
  return new Date(sec * 1000).toISOString().slice(0, 10);
}
function peopleView(
  me: { sub: string; username: string; admin: boolean },
  onlineAll: OnlinePlayer[],
  online: OnlinePlayer[],
  onlineRow: (p: OnlinePlayer) => string,
): string {
  const on = new Set(enabledServers());
  const users = db.query("SELECT id, username, created_at, last_login_at FROM users ORDER BY username COLLATE NOCASE").all() as Array<{ id: string; username: string; created_at: number; last_login_at: number | null }>;
  // Most recent in-game spot per player across both servers.
  const locs = db.query("SELECT username, server, world, x, y, z, updated_at FROM player_locations ORDER BY updated_at DESC").all() as Array<{ username: string; server: ServerId; world: string; x: number; y: number; z: number; updated_at: number }>;
  const lastLoc = new Map<string, (typeof locs)[number]>();
  for (const l of locs) if (!lastLoc.has(l.username.toLowerCase())) lastLoc.set(l.username.toLowerCase(), l);
  const worldsByOwner = new Map<string, World[]>();
  for (const w of listAllWorlds()) {
    if (w.status !== "active" || !on.has(w.server) || isLobby(w.mv_world_name)) continue;
    const arr = worldsByOwner.get(w.owner_user_id) || [];
    arr.push(w); worldsByOwner.set(w.owner_user_id, arr);
  }
  const liveBy = new Map(onlineAll.map((p) => [p.name.toLowerCase(), p]));
  // Time played per player (the larger of the two servers; 26 already carries 1.8 history),
  // and the stats file's save time as a fallback "last seen".
  const played = new Map<string, { sec: number; at: number }>();
  for (const srv of on) for (const st of serverStats(srv)) {
    const k = st.name.toLowerCase(), cur = played.get(k);
    played.set(k, { sec: Math.max(cur?.sec ?? 0, st.playSec), at: Math.max(cur?.at ?? 0, st.updated) });
  }
  const rows = users.map((u) => {
    const k = u.username.toLowerCase();
    const live = liveBy.get(k);
    const loc = lastLoc.get(k);
    const pl = played.get(k);
    return { u, live, loc, pl, worlds: worldsByOwner.get(u.id) || [], sort: live ? Infinity : Math.max(loc?.updated_at ?? 0, pl?.at ?? 0) };
  }).sort((a, b) => b.sort - a.sort || a.u.username.localeCompare(b.u.username));

  const goForm = (r: (typeof rows)[number], isMe: boolean) => {
    // Live spot if they're online, otherwise their last-known one.
    const srv = r.live?.server ?? r.loc?.server;
    if (!srv || (isMe && r.live) || !on.has(srv)) return "";
    const label = r.live ? `Teleport to ${r.u.username}'s current location` : isMe ? "Back to your last location" : `Teleport to ${r.u.username}'s last known location`;
    const where = r.live ? `in ${worldLabel(r.live.world, srv)}` : `${worldLabel(r.loc!.world, srv)} (${r.loc!.x}, ${r.loc!.y}, ${r.loc!.z})`;
    return `<form method="post" action="/worlds/goto-player" style="margin:0"><input type="hidden" name="target" value="${esc(r.u.username)}"/><input type="hidden" name="server" value="${srv}"/><button class="btn-ghost ppl-go" title="${esc(label + ": " + where)}">${r.live ? "Join" : "Go"} →</button></form>`;
  };
  const row = (r: (typeof rows)[number]) => {
    const isMe = r.u.id === me.sub;
    const seenAt = Math.max(r.loc?.updated_at ?? 0, r.pl?.at ?? 0);
    const status = r.live
      ? `<div class="ppl-st"><span class="dot on"></span><b style="color:var(--text)">Online</b></div><div class="ppl-sub">${edBadge(r.live.server)} ${esc(worldLabel(r.live.world, r.live.server))}</div>`
      : seenAt
        ? `<div class="ppl-st">Seen ${agoText(seenAt)}</div>${r.loc ? `<div class="ppl-sub" title="${esc(`${worldLabel(r.loc.world, r.loc.server)} (${r.loc.x}, ${r.loc.y}, ${r.loc.z})`)}">${edBadge(r.loc.server)} ${esc(worldLabel(r.loc.world, r.loc.server))}</div>` : ""}`
        : `<div class="ppl-st hint">Hasn't played yet</div>`;
    const worlds = r.worlds.length
      ? `<div class="ppl-chips">${r.worlds.map((w) => `<a class="pill" href="/worlds/${w.id}/console" title="${esc(w.mv_world_name)}">${esc(w.name)}</a>`).join("")}</div><button type="button" class="ppl-more" hidden>+more</button>`
      : '<span class="hint">No worlds</span>';
    const joined = r.u.created_at ? new Date(r.u.created_at * 1000) : null;
    return `<div class="ppl-row${isMe ? " me" : ""}" data-q="${esc(`${r.u.username} ${r.worlds.map((w) => w.name).join(" ")}`.toLowerCase())}">
      <div class="ppl-name" title="See ${esc(r.u.username)}'s daily log"><a href="/players/${encodeURIComponent(r.u.username)}"><b>${esc(r.u.username)}</b></a>${isMe ? '<span class="ppl-you">you</span>' : ""}</div>
      <div class="ppl-status">${status}</div>
      <div class="ppl-worlds">${worlds}</div>
      <div class="ppl-num" title="Time played"><a href="/worlds?view=stats">${r.pl ? fmtDuration(r.pl.sec) : "—"}</a></div>
      <div class="ppl-num hint" title="${joined ? `Joined ${joined.toISOString().slice(0, 10)}` : ""}">${joined ? joined.toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" }) : "—"}</div>
      <div class="ppl-act">${goForm(r, isMe)}</div>
    </div>`;
  };
  return `
    <h2>${icon("activity")} Online now (${online.length})</h2>
    ${online.length
      ? `<div class="card">${online.map(onlineRow).join("")}</div>`
      : '<div class="empty">No one is online right now. Hit <b>Play</b> to jump on.</div>'}
    <h2 style="margin-top:1.4rem">${icon("users")} Everyone (${users.length})</h2>
    <div class="filterbar"><input type="search" id="people-filter" placeholder="Filter by player or world…" autocomplete="off" aria-label="Filter players"/></div>
    <div class="ppl" id="people-list">
      <div class="ppl-head"><div>Player</div><div>Status</div><div>Worlds they own</div><div class="ppl-num">Played</div><div class="ppl-num">Joined</div><div></div></div>
      ${rows.map(row).join("")}
    </div>
    <style>
      .ppl{background:var(--panel);border:1px solid var(--line);border-radius:14px;overflow:hidden}
      .ppl-head,.ppl-row{display:grid;grid-template-columns:minmax(120px,1.1fr) minmax(140px,1.2fr) minmax(0,2.8fr) 5.5rem 5.5rem 6.5rem;gap:1rem;align-items:center;padding:.7rem 1.1rem}
      .ppl-head{font:700 .62rem var(--mono);letter-spacing:.13em;text-transform:uppercase;color:var(--dim);border-bottom:1px solid var(--line);padding-top:.8rem;padding-bottom:.6rem}
      .ppl-row{border-bottom:1px solid var(--line);min-height:3.6rem}
      .ppl-row:last-child{border-bottom:0}
      .ppl-row:hover{background:var(--panel2)}
      .ppl-row.me{box-shadow:inset 3px 0 0 var(--accent)}
      .ppl-name{display:flex;align-items:center;gap:.45rem;min-width:0}
      .ppl-name a{color:var(--text);min-width:0;overflow:hidden;text-overflow:ellipsis}.ppl-name a:hover{color:var(--accent)}
      .ppl-name b{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0}
      .ppl-you{flex:none;font:700 .6rem var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--accent);border:1px solid #244a36;border-radius:999px;padding:.05rem .4rem}
      .ppl-status{min-width:0}
      .ppl-st{display:flex;align-items:center;gap:.4rem;font-size:.86rem;color:var(--muted);white-space:nowrap}
      .ppl-sub{font-size:.78rem;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:.15rem}
      .ppl-worlds{display:flex;align-items:center;gap:.4rem;min-width:0}
      .ppl-chips{display:flex;gap:.35rem;flex-wrap:nowrap;overflow:hidden;min-width:0;flex:1}
      .ppl-chips.clip{-webkit-mask-image:linear-gradient(90deg,#000 calc(100% - 3.5rem),transparent);mask-image:linear-gradient(90deg,#000 calc(100% - 3.5rem),transparent)}
      .ppl-chips.open{flex-wrap:wrap;-webkit-mask-image:none;mask-image:none}
      .ppl-chips .pill{flex:none}
      .ppl-more{flex:none;background:none;border:1px solid var(--line2);border-radius:999px;color:var(--muted);font:600 .74rem var(--mono);padding:.15rem .5rem;cursor:pointer;white-space:nowrap;align-self:flex-start;margin-top:.2rem}
      .ppl-more:hover{color:var(--text);border-color:var(--accent)}
      .ppl-num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-size:.88rem}
      .ppl-num a{color:var(--text)}
      .ppl-head .ppl-num{font-size:inherit}
      .ppl-act{display:flex;justify-content:flex-end}
      .ppl-go{white-space:nowrap}
      @media (max-width:820px){
        .ppl-head{display:none}
        .ppl-row{grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"n a" "s s" "w w" "p j";gap:.4rem .8rem}
        .ppl-name{grid-area:n}.ppl-status{grid-area:s}.ppl-worlds{grid-area:w}.ppl-act{grid-area:a}
        .ppl-row .ppl-num:nth-of-type(4){grid-area:p;text-align:left}.ppl-row .ppl-num:nth-of-type(5){grid-area:j}
      }
    </style>
    <script>(function(){
      // Worlds that don't fit on one line fade out behind a "+N more" button.
      function fit(){
        document.querySelectorAll("#people-list .ppl-chips").forEach(function(c){
          var btn = c.nextElementSibling; if (!btn || c.classList.contains("open")) return;
          var box = c.getBoundingClientRect(), hidden = 0;
          Array.prototype.forEach.call(c.children, function(p){ if (p.getBoundingClientRect().right > box.right - 40) hidden++; });
          var over = c.scrollWidth > c.clientWidth + 1;
          c.classList.toggle("clip", over);
          btn.hidden = !over; btn.textContent = "+" + Math.max(hidden, 1) + " more";
        });
      }
      document.querySelectorAll("#people-list .ppl-more").forEach(function(btn){
        btn.addEventListener("click", function(){
          var c = btn.previousElementSibling, open = c.classList.toggle("open");
          c.classList.remove("clip");
          if (open) btn.textContent = "Show less"; else fit();
        });
      });
      fit(); window.addEventListener("resize", fit);
      var f = document.getElementById("people-filter"); if (!f) return;
      f.addEventListener("input", function(){
        var q = f.value.trim().toLowerCase();
        document.querySelectorAll("#people-list .ppl-row").forEach(function(r){ r.style.display = !q || r.dataset.q.indexOf(q) !== -1 ? "" : "none"; });
        fit();
      });
    })();</script>`;
}

// ── Stats view: per-player game stats from each server's own stats files.
function fmtDuration(sec: number): string {
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60);
  return h ? `${h}h ${m}m` : `${m}m`;
}
type DistUnit = "mi" | "km";
function fmtDistance(cm: number, unit: DistUnit = "mi"): string {
  const mtr = cm / 100;
  if (unit === "km") return mtr >= 1000 ? `${(mtr / 1000).toFixed(mtr >= 100000 ? 0 : 1)} km` : `${Math.round(mtr)} m`;
  const mi = mtr / 1609.344, ft = mtr * 3.28084;
  return mi >= 0.5 ? `${mi.toFixed(mi >= 100 ? 0 : 1)} mi` : `${Math.round(ft).toLocaleString("en-US")} ft`;
}
function statsView(me: { username: string }, srv: ServerId, unit: DistUnit = "mi", withClaude = false): string {
  const servers = enabledServers();
  // Optionally fold in the blocks Claude placed/broke on each player's behalf.
  const cl = withClaude ? claudeStats(srv) : null;
  const rows = serverStats(srv).map((r) => {
    const c = cl?.get(r.name.toLowerCase());
    return c ? { ...r, placed: r.placed + c.placed, mined: r.mined + c.broken, claudeJobs: c.jobs } : { ...r, claudeJobs: 0 };
  }).sort((a, b) => b.playSec - a.playSec);
  const switcher = servers.length > 1
    ? `<div class="row" style="margin:0 0 .8rem;gap:.4rem">${servers.map((s) =>
        `<a class="pill"${s === srv ? ' style="border-color:var(--accent);color:var(--text)"' : ""} href="/worlds?view=stats&amp;server=${s}">${edBadge(s)} Minecraft ${serverLabel(s)}</a>`).join("")}</div>`
    : "";
  const tot = (f: (r: PlayerStats) => number) => rows.reduce((a, r) => a + f(r), 0);
  const unitLink = (u: DistUnit, label: string) =>
    `<a class="pill"${u === unit ? ' style="border-color:var(--accent);color:var(--text)" aria-current="true"' : ""} href="/worlds?view=stats&amp;server=${srv}&amp;units=${u}">${label}</a>`;
  const claudeToggle = srv === "26"
    ? `<a class="pill"${withClaude ? ' style="border-color:var(--accent);color:var(--text)" aria-pressed="true"' : ' aria-pressed="false"'} href="/worlds?view=stats&amp;server=${srv}&amp;claude=${withClaude ? 0 : 1}" title="Add the blocks Claude placed and broke in builds each player asked for">${icon("sparkles")} ${withClaude ? "Including" : "Include"} Claude's builds</a>`
    : "";
  const unitToggle = `<div class="row" style="margin:0 0 .8rem;gap:.4rem;justify-content:flex-end;align-items:center">${claudeToggle}<span class="hint" style="margin-left:.4rem">Distance in</span>${unitLink("mi", "Miles")}${unitLink("km", "Kilometres")}</div>`;
  const cols: Array<{ k: string; label: string; v: (r: PlayerStats) => number; fmt: (n: number) => string; tip?: string }> = [
    { k: "time", label: "Time played", v: (r) => r.playSec, fmt: fmtDuration },
    { k: "dist", label: "Distance", v: (r) => r.distanceCm, fmt: (n) => fmtDistance(n, unit), tip: "Walking, sprinting, swimming, flying, riding: everything except falling" },
    { k: "mined", label: "Blocks broken", v: (r) => r.mined, fmt: (n) => n.toLocaleString("en-US") },
    { k: "placed", label: "Blocks placed", v: (r) => r.placed, fmt: (n) => n.toLocaleString("en-US"), tip: "Counted from block items used (the game has no exact placed-blocks stat)" },
    { k: "kills", label: "Mob kills", v: (r) => r.mobKills, fmt: (n) => n.toLocaleString("en-US") },
    { k: "deaths", label: "Deaths", v: (r) => r.deaths, fmt: (n) => n.toLocaleString("en-US") },
    { k: "jumps", label: "Jumps", v: (r) => r.jumps, fmt: (n) => n.toLocaleString("en-US") },
  ];
  const isMe = (r: PlayerStats) => r.name.toLowerCase() === me.username.toLowerCase();
  const tr = (r: PlayerStats) => `<tr${isMe(r) ? ' style="background:rgba(70,209,127,.06)"' : ""}>
      <td data-label="Player" data-v="${esc(r.name.toLowerCase())}"><a href="/players/${encodeURIComponent(r.name)}" title="See their daily log"><b>${esc(r.name)}</b></a>${isMe(r) ? ' <span class="hint">(you)</span>' : ""}</td>
      ${cols.map((c) => `<td data-label="${c.label}" data-v="${c.v(r)}" style="text-align:right;font-variant-numeric:tabular-nums">${c.fmt(c.v(r))}</td>`).join("")}
    </tr>`;
  const mine = rows.find(isMe);
  return `
    <div class="row" style="justify-content:space-between;align-items:flex-start;margin:0;gap:.6rem;flex-wrap:wrap">${switcher || "<span></span>"}${unitToggle}</div>
    ${tiles([
      { k: "Players", v: rows.length, f: multiServer() ? `have played on ${serverLabel(srv)}` : "have played here", tone: srv, icon: "users", href: "/worlds?view=people" },
      { k: "Time played", v: fmtDuration(tot((r) => r.playSec)), f: "everyone together", icon: "activity" },
      { k: "Distance", v: fmtDistance(tot((r) => r.distanceCm), unit), f: "everyone together", icon: "map" },
      { k: "Blocks placed", v: tot((r) => r.placed).toLocaleString("en-US"), f: `${tot((r) => r.mined).toLocaleString("en-US")} broken`, tone: "acc", icon: "pickaxe" },
    ])}
    ${mine ? `<p class="hint" style="margin:.2rem 0 .8rem">You: ${fmtDuration(mine.playSec)} played, ${fmtDistance(mine.distanceCm, unit)} travelled, ${mine.mined.toLocaleString("en-US")} blocks broken, ${mine.placed.toLocaleString("en-US")} placed.</p>` : ""}
    ${rows.length ? `<div class="card"><table class="adm" id="stats-table">
      <thead><tr><th data-k="name" style="cursor:pointer">Player</th>${cols.map((c) => `<th data-k="${c.k}" style="cursor:pointer;text-align:right"${c.tip ? ` title="${esc(c.tip)}"` : ""}>${c.label}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(tr).join("")}</tbody>
    </table></div>
    <p class="hint">Click a column to sort. The game saves these about every 5 minutes and when a player leaves. Blocks broken only counts survival mode: the game doesn't count blocks broken in creative.${withClaude ? " Claude's builds are included in blocks placed and broken. Counts for builds before December 2026 are partial: only the most recent builds' records were still on disk." : ""}${srv === "26" ? ` Totals include each player's time on the old 1.8 server${multiServer() ? "" : " (before November 2026)"}.` : ""}</p>
    <script>(function(){
      var t = document.getElementById("stats-table"); if (!t) return;
      var dir = {};
      t.querySelectorAll("th[data-k]").forEach(function(th, i){
        th.addEventListener("click", function(){
          var k = th.dataset.k, d = dir[k] = dir[k] === "desc" ? "asc" : "desc", body = t.tBodies[0];
          var rows = Array.prototype.slice.call(body.rows);
          rows.sort(function(a, b){
            var x = a.cells[i].dataset.v, y = b.cells[i].dataset.v;
            var c = i === 0 ? x.localeCompare(y) : Number(x) - Number(y);
            return d === "desc" ? -c : c;
          });
          rows.forEach(function(r){ body.appendChild(r); });
        });
      });
    })();</script>`
    : `<div class="empty">No stats on ${serverLabel(srv)} yet. They appear once someone has played there.</div>`}`;
}

type WorldsView = "worlds" | "people" | "stats";
function worldsPage(me: { sub: string; username: string; admin: boolean; owner: boolean }, onlineAll: OnlinePlayer[], msg?: string, err?: string, view: WorldsView = "worlds", statsServer?: ServerId | null, unit: DistUnit = "mi", withClaude = false): string {
  const on = new Set(enabledServers());
  const owned = listWorldsOwnedBy(me.sub).filter((w) => on.has(w.server));
  const shared = listWorldsSharedWith(me.sub).filter((w) => on.has(w.server));
  // Admins also see every other active world (not owned by / shared with them).
  const mine = new Set([...owned, ...shared].map((w) => w.id));
  const lobbies = enabledServers().map((s) => getWorldByMv("world", s)).filter((w): w is World => !!w);
  // Which server am I in right now? (null = not in game). Drives the banner and
  // whether each world's Hop is one click or "open the other Play button".
  const meOnline = onlineAll.find((p) => p.name.toLowerCase() === me.username.toLowerCase()) ?? null;
  const here: ServerId | null = meOnline ? meOnline.server : null;
  // Everyone has access to every world, so every non-owned active world is listed.
  const others = listAllWorlds().filter((w) => w.status === "active" && on.has(w.server) && !mine.has(w.id) && !isLobby(w.mv_world_name));
  // Everyone sees everyone online (open server).
  const visible = me.admin ? null : visibleOnlineUsernames(me.sub);
  const online = visible ? onlineAll.filter((p) => visible.has(p.name.toLowerCase())) : onlineAll;
  const atUserCap = !me.admin && ownedWorldCount(me.sub) >= PER_USER_WORLD_CAP;

  const hopButton = (w: World) => {
    if (here && here !== w.server) {
      // In the other edition right now: Hop still works (it queues), but say how.
      return `<form method="post" action="/worlds/${w.id}/hop" style="margin:0" title="Go to ${esc(w.name)}'s spawn point. You're on ${serverLabel(here)}: this queues the trip, then open Play ${serverLabel(w.server)}."><button class="btn-ghost" style="opacity:.6">Hop in (${serverLabel(w.server)}) →</button></form>`;
    }
    return `<form method="post" action="/worlds/${w.id}/hop" style="margin:0" title="Go to ${esc(w.name)}'s spawn point"><button class="btn-ghost">Hop in →</button></form>`;
  };
  const cardLinks = (w: World) =>
    `<span class="row" style="margin:0;gap:.4rem">
      ${w.seed ? `<code class="hint" data-copy style="font-size:.74rem" title="World seed (${w.server === "18" ? "Java 1.12.2" : "Java 26"}) — click to copy">${esc(w.seed)}</code>` : ""}
      <a class="pill" href="/worlds/${w.id}/notes">${icon("note")} Notes</a>
      <a class="pill" href="/worlds/${w.id}/console">${icon("terminal")} Command</a>
      ${w.seed ? `<a class="pill" href="${mapUrl(w.seed, w.server)}" target="_blank" rel="noopener" title="Open the Chunkbase seed map${w.server === "18" ? " — set the version to Java 1.12" : ""}">${icon("map")} Map</a>` : ""}
      ${SERVERS[w.server].modern ? `<button type="button" class="pill mc-exp" data-id="${w.id}" title="Download ${esc(w.name)} as a .zip you can open in Minecraft Java">${icon("download")} <span>Export</span></button>` : ""}
      ${hopButton(w)}
    </span>`;

  // One world → a compact row card: name + edition, meta line, actions.
  const worldRow = (w: World, meta: string, title = esc(w.name)) => `<div class="world" data-q="${esc(`${w.name} ${w.mv_world_name} ${userById(w.owner_user_id)?.username || ""}`.toLowerCase())}">
    <div class="wname"><b>${title}</b></div>
    ${meta ? `<div class="wmeta">${meta}</div>` : ""}
    <div class="wacts">${cardLinks(w)}${canRenameWorld(w, me)
      ? `<button type="button" class="btn-ghost mc-ren" data-id="${w.id}" data-name="${esc(w.name)}" data-mv="${esc(w.mv_world_name)}">Rename</button>`
      : ""}${canDeleteWorld(w, me)
      ? `<button type="button" class="btn-danger mc-del" data-id="${w.id}" data-name="${esc(w.name)}" data-mv="${esc(w.mv_world_name)}">Delete</button>`
      : ""}</div>
  </div>`;
  const ownerName = (w: World) => esc(userById(w.owner_user_id)?.username || "?");

  // One online player → a row with a "Join →" button when the caller can build
  // in that player's current world (registered + shared/owned/admin, or the open
  // lobby which isn't a registered world). Clicking it teleports you to them.
  const onlineRow = (p: OnlinePlayer) => {
    const isSelf = p.name.toLowerCase() === me.username.toLowerCase();
    const target = getWorldByMv(p.world, p.server);
    const joinable = !isSelf && (!target || canAccess(target, me));
    const right = isSelf
      ? '<span class="hint">that\'s you</span>'
      : joinable
        ? `<form method="post" action="/worlds/goto-player" style="margin:0" title="Teleport to ${esc(p.name)}'s current location"><input type="hidden" name="target" value="${esc(p.name)}"/><input type="hidden" name="server" value="${p.server}"/><button class="btn-ghost">Join${here && here !== p.server ? ` (${serverLabel(p.server)})` : ""} →</button></form>`
        : '<span class="hint">no access</span>';
    return `<div class="row" style="justify-content:space-between;margin:.3rem 0"><span><span class="dot on"></span><b>${esc(p.name)}</b> ${edBadge(p.server)} <span class="hint">in ${esc(worldLabel(p.world, p.server))}</span></span>${right}</div>`;
  };

  // Everyone's worlds, sorted by owner then name, so one player's worlds sit together.
  const othersByOwner = (list: World[]) => [...list]
    .sort((a, b) => ownerName(a).localeCompare(ownerName(b)) || a.name.localeCompare(b.name))
    .map((w) => worldRow(w, `Owner: ${ownerName(w)}`)).join("");

  const servers = enabledServers();
  const onCount = (s: ServerId) => onlineAll.filter((p) => p.server === s).length;
  const allActive = listAllWorlds().filter((w) => w.status === "active" && on.has(w.server) && !isLobby(w.mv_world_name));
  const worldsOn = (s: ServerId) => allActive.filter((w) => w.server === s).length + (lobbies.some((l) => l.server === s) ? 1 : 0);
  const SRV_NOTE: Record<ServerId, string> = { "18": "Classic 1.8 client · Paper 1.12.2", "26": "Modern Minecraft 26 · Paper 26.3" };

  const serverPanel = (s: ServerId) => {
    const lobby = lobbies.find((l) => l.server === s);
    const mineHere = owned.filter((w) => w.server === s);
    const othersHere = others.filter((w) => w.server === s);
    const n = onCount(s);
    return `<section class="srv srv-${s}">
      <div class="srv-h"><div><div class="name">${icon("server")} ${multiServer() ? `Minecraft ${serverLabel(s)}` : "All worlds"}</div><div class="ver">${multiServer() ? SRV_NOTE[s] : "Hop in to any of them"}</div></div>
        <span class="chip${n ? " live" : ""}">${n ? '<span class="dot on"></span>' : ""}${n} online</span></div>
      <div class="srv-b">
        ${lobby ? `<div class="sect">Lobby</div>${worldRow(lobby, "The main world everyone shares. Anyone can build.", "Lobby")}` : ""}
        <details open data-k="mine-${s}"><summary class="sect">Your worlds (${mineHere.length})</summary>
        ${mineHere.length ? mineHere.map((w) => worldRow(w, "You own this world")).join("") : `<div class="empty">You don't own a ${multiServer() ? serverLabel(s) + " " : ""}world yet. <a href="#create">Create one →</a></div>`}
        </details>
        <details open data-k="others-${s}"><summary class="sect">Everyone's worlds (${othersHere.length})</summary>
        ${othersHere.length ? othersByOwner(othersHere) : '<div class="empty">No other worlds on this server.</div>'}
        </details>
      </div>
    </section>`;
  };

  const head = pageHead({
      eyebrow: "Command center",
      title: `${icon("globe")} Worlds`,
      sub: `${WORLD_EXPLAINER} Hit <b>Play</b> first (it connects you), then <b>Hop in</b> or <b>Join</b> to go there.`,
      actions: `<a class="pill" href="/">${icon("play")} Play</a><a class="pill" href="#create">${icon("plus")} New world</a>`,
    }) + subtabs([
      { id: "worlds", href: "/worlds", label: "Worlds", ic: "globe", count: allActive.length + lobbies.length },
      { id: "people", href: "/worlds?view=people", label: "People", ic: "users", count: (db.query("SELECT COUNT(*) AS n FROM users").get() as { n: number }).n },
      { id: "stats", href: "/worlds?view=stats", label: "Stats", ic: "activity" },
    ], view);

  const worldsBody = `
    ${tiles([
      ...servers.map((s): Tile => ({ k: multiServer() ? `Online · ${serverLabel(s)}` : "Online now", v: onCount(s), f: multiServer() ? `${worldsOn(s)} worlds on ${serverLabel(s)}` : "players in the game", tone: s, icon: "activity", href: "/worlds?view=people" })),
      { k: "Worlds", v: allActive.length + lobbies.length, f: multiServer() ? servers.map((s) => `${worldsOn(s)} on ${serverLabel(s)}`).join(" · ") : "including the shared Lobby", icon: "globe" },
      { k: "Your worlds", v: owned.length, f: me.admin ? "no limit for admins" : `limit ${PER_USER_WORLD_CAP}`, tone: "acc", icon: "user", href: "#create" },
    ])}
    ${servers.length > 1 ? `<div class="card" style="border-color:${here === "26" ? "var(--c26-line)" : here ? "var(--c18-line)" : "var(--line)"}">${here
      ? `${icon("activity")} You're playing on ${edBadge(here)} <b>${serverLabel(here)}</b> right now. Its worlds are one click away. ${here === "26" ? "1.8" : "26"} worlds stay on the ${here === "26" ? "1.8" : "26"} server: open <b>Play ${here === "26" ? "1.8" : "26"}</b> to visit them.`
      : `You're not in the game. Each world lives on one server, ${edBadge("18")} or ${edBadge("26")}. <b>Hop in</b> queues your trip, then the matching Play button drops you there.`}</div>` : ""}

    <div class="filterbar"><input type="search" id="world-filter" placeholder="Filter worlds by name or owner…" autocomplete="off" aria-label="Filter worlds"/>${online.length ? `<a class="pill" href="/worlds?view=people">${icon("users")} ${online.length} online →</a>` : ""}</div>
    <div class="empty" id="world-filter-none" style="display:none">No worlds match that filter.</div>
    <div class="split">${servers.map(serverPanel).join("")}</div>

    <div class="cols">
      <div class="card hint"><b style="color:var(--text)">What's a world?</b> A Minecraft map. <b style="color:var(--text)">Play</b> drops you in the <b style="color:var(--text)">Lobby</b>, which belongs to everyone. Create your own world for a space you own: it saves as you build, and everyone can visit and build there too.</div>
      <div class="card">
        <p class="hint" style="margin:.1rem 0 .7rem">Make a world of your own. It saves as you build, and everyone can visit and build in it.</p>
        <button type="button" class="btn-primary" data-open-create>${icon("plus")} New world</button>
      </div>
    </div>
    <script>(function(){
      // Collapsible sections remember open/closed per browser.
      document.querySelectorAll(".srv details[data-k]").forEach(function(d){
        var k = "mc-sect-" + d.dataset.k;
        try { if (localStorage.getItem(k) === "0") d.open = false; } catch (e) {}
        d.addEventListener("toggle", function(){ var fi = document.getElementById("world-filter"); if (fi && fi.value.trim()) return; try { localStorage.setItem(k, d.open ? "1" : "0"); } catch (e) {} });
      });
      // Filter world rows by name / folder / owner. Matching sections open while filtering.
      var f = document.getElementById("world-filter"), none = document.getElementById("world-filter-none");
      if (!f) return;
      f.addEventListener("input", function(){
        var q = f.value.trim().toLowerCase(), shown = 0;
        document.querySelectorAll(".srv .world[data-q]").forEach(function(r){
          var ok = !q || r.dataset.q.indexOf(q) !== -1; r.style.display = ok ? "" : "none"; if (ok) shown++;
        });
        // While filtering, open every section without saving that; on clear, put back the saved state.
        document.querySelectorAll(".srv details[data-k]").forEach(function(d){
          var saved = "1"; try { saved = localStorage.getItem("mc-sect-" + d.dataset.k) || "1"; } catch (e) {}
          d.open = q ? true : saved !== "0";
        });
        none.style.display = q && !shown ? "" : "none";
      });
    })();</script>
`;

  const peopleBody = view === "people" ? peopleView(me, onlineAll, online, onlineRow) : "";
  const statsBody = view === "stats" ? statsView(me, statsServer && on.has(statsServer) ? statsServer : (here ?? (on.has("26") ? "26" : servers[0]!)), unit, withClaude) : "";

  const body = `
    ${head}
    ${view === "people" ? peopleBody : view === "stats" ? statsBody : worldsBody}
    <dialog id="create" class="create-dlg" aria-labelledby="create-title">
      <div class="create-dlg-h"><h2 id="create-title" style="margin:0">${icon("plus")} Create a world</h2><button type="button" class="btn-ghost" data-close-create aria-label="Close">✕</button></div>
      <p class="hint" style="margin:.1rem 0 .7rem">Pick a short name (letters, numbers and dashes). You'll become its owner; everyone can visit and build in it.</p>
      ${atUserCap
        ? `<p class="hint" style="margin:0">You've reached your limit of ${PER_USER_WORLD_CAP} worlds. Ask an admin if you need more.</p>`
        : `<form id="create-form" method="post" action="/worlds/create" class="row" style="margin:0"><input name="name" placeholder="my world name" required/><input name="seed" placeholder="seed (optional)"/>${servers.length > 1
            ? `<select name="server" title="Which server the world lives on (it stays there)">${servers.map((sv) => `<option value="${sv}"${sv === (here ?? "26") ? " selected" : ""}>Minecraft ${serverLabel(sv)}</option>`).join("")}</select>`
            : ""}<button class="btn-primary">Create</button></form>
           <div class="progress-wrap" id="create-progress"><div class="progress-track"><div class="progress-fill" id="create-fill"></div></div><div class="progress-label" id="create-label"></div></div>
           <p class="hint" style="margin:.5rem 0 0">Leave the seed blank for a random world, or paste a seed (a number, or any word) to generate a specific one.${me.admin ? "" : ` You can create up to ${PER_USER_WORLD_CAP} worlds.`}</p>`}
      ${isEnabled("26") || isEnabled("18") ? `<div style="margin-top:.9rem;padding-top:.9rem;border-top:1px solid var(--line)">
        <div class="hint" style="margin-bottom:.4rem">${icon("upload")} <b style="color:var(--text)">Or upload a world you already have</b> (.zip, up to 1 GB)</div>
        <form id="upload-form" method="post" action="/worlds/upload/finish" class="row"><input type="file" name="world" accept=".zip" required/><input name="name" placeholder="world name"/><button class="btn-ghost">Upload</button></form>
        <div class="progress-wrap" id="upload-progress"><div class="progress-track"><div class="progress-fill" id="upload-fill"></div></div><div class="progress-label" id="upload-label"></div></div>
        <p class="hint" style="margin:.5rem 0 0">Works with any <b>Java Edition</b> world from 1.2 to the current version, and <b>Eaglercraft</b> singleplayer worlds (export them as a vanilla .zip, for example <i>Convert to Vanilla</i> in the world's Backup menu). Zip the world folder, the one with <code>level.dat</code> in it. Older worlds are upgraded automatically. Only the Overworld comes across, and Bedrock worlds (.mcworld) aren't supported.</p>
      </div>` : ""}
      ${me.admin ? `
      <div style="margin-top:.9rem;padding-top:.9rem;border-top:1px solid var(--line)">
        <div class="hint" style="margin-bottom:.4rem">${icon("shield")} Admin tools</div>
        <form method="post" action="/worlds/register" class="row"><input name="mv" placeholder="existing world folder (e.g. cliffbuild)" required/><input name="name" placeholder="display name"/><button class="btn-ghost">Register existing</button></form>
        <p class="hint" style="margin:.6rem 0 0">Register applies to the <b>1.8</b> server only. Manage users &amp; invites in the <a href="/admin">Admin</a> tab.</p>
      </div>` : ""}
    </dialog>
    <div class="modal-overlay" id="ren-modal">
      <div class="modal">
        <h3>Rename world</h3>
        <p class="hint" style="margin:0 0 .7rem">This changes the name everyone sees: in the panel, on the map, in the game and for AI assistants. Builds and saved places stay as they are.<span id="rn-mv" hidden></span></p>
        <form method="post" id="rn-form">
          <input id="rn-input" name="name" maxlength="40" autocomplete="off" required style="width:100%"/>
          <div class="row" style="justify-content:flex-end;margin-top:.85rem">
            <button class="btn-ghost" type="button" id="rn-cancel">Cancel</button>
            <button class="btn-primary" type="submit">Rename</button>
          </div>
        </form>
      </div>
    </div>
    <script>(function(){
      var modal=document.getElementById("ren-modal"),form=document.getElementById("rn-form"),inp=document.getElementById("rn-input"),mv=document.getElementById("rn-mv");
      function close(){modal.classList.remove("open");}
      document.getElementById("rn-cancel").onclick=close;
      modal.addEventListener("click",function(e){if(e.target===modal)close();});
      document.addEventListener("keydown",function(e){if(e.key==="Escape")close();});
      Array.prototype.forEach.call(document.querySelectorAll(".mc-ren"),function(b){
        b.onclick=function(){ form.action="/worlds/"+b.dataset.id+"/rename"; inp.value=b.dataset.name; mv.textContent=b.dataset.mv; modal.classList.add("open"); inp.focus(); inp.select(); };
      });
    })();</script>
    <div class="modal-overlay" id="del-modal">
      <div class="modal">
        <h3>Delete world <span id="dm-name"></span>?</h3>
        <p class="hint" style="margin:0 0 .7rem">This <b>permanently</b> deletes the world and <b>every build in it</b>, including everything other players built there. Anyone in it is sent to the lobby first. This cannot be undone.</p>
        <p style="margin:0 0 .35rem">Type <code id="dm-mv"></code> to confirm:</p>
        <form method="post" id="dm-form">
          <input id="dm-input" name="confirm" autocomplete="off" placeholder="world name" style="width:100%"/>
          <div class="row" style="justify-content:flex-end;margin-top:.85rem">
            <button class="btn-ghost" type="button" id="dm-cancel">Cancel</button>
            <button class="btn-danger" id="dm-confirm" type="submit" disabled>Delete world</button>
          </div>
        </form>
      </div>
    </div>
    <script>(function(){
      var modal=document.getElementById("del-modal"),nameEl=document.getElementById("dm-name"),mvEl=document.getElementById("dm-mv"),
          form=document.getElementById("dm-form"),inp=document.getElementById("dm-input"),confirmBtn=document.getElementById("dm-confirm");
      function close(){modal.classList.remove("open");}
      document.getElementById("dm-cancel").onclick=close;
      modal.addEventListener("click",function(e){if(e.target===modal)close();});
      inp.addEventListener("input",function(){confirmBtn.disabled=inp.value!==mvEl.textContent;});
      Array.prototype.forEach.call(document.querySelectorAll(".mc-del"),function(b){
        b.onclick=function(){
          nameEl.textContent=b.dataset.name;mvEl.textContent=b.dataset.name;
          form.action="/worlds/"+b.dataset.id+"/delete";inp.value="";confirmBtn.disabled=true;
          modal.classList.add("open");inp.focus();
        };
      });
    })();</script>
    <style>
      .create-dlg{width:min(620px,calc(100vw - 32px));max-height:calc(100vh - 48px);overflow:auto;background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:14px;padding:1.1rem 1.2rem;box-shadow:0 20px 60px rgba(0,0,0,.55)}
      .create-dlg::backdrop{background:rgba(5,7,10,.65);backdrop-filter:blur(2px)}
      .create-dlg-h{display:flex;align-items:center;justify-content:space-between;gap:.6rem;margin-bottom:.6rem}
      .create-dlg form.row{flex-wrap:wrap}
    </style>
    <script>
    (function(){
      // "New world" (and any #create link) opens the create form in a centred dialog.
      var dlg = document.getElementById('create'); if (!dlg || !dlg.showModal) return;
      function open(e){ if (e) e.preventDefault(); if (!dlg.open) dlg.showModal(); var f = dlg.querySelector('input[name="name"]'); if (f) f.focus(); }
      document.querySelectorAll('a[href="#create"],a[href="/worlds#create"],[data-open-create]').forEach(function(a){ a.addEventListener('click', open); });
      dlg.querySelectorAll('[data-close-create]').forEach(function(b){ b.addEventListener('click', function(){ dlg.close(); }); });
      dlg.addEventListener('click', function(e){ if (e.target !== dlg) return; var r = dlg.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) dlg.close(); });   // backdrop only
      if (location.hash === '#create') { history.replaceState(null, '', location.pathname + location.search); open(); }
      window.addEventListener('hashchange', function(){ if (location.hash === '#create') { history.replaceState(null, '', location.pathname + location.search); open(); } });
    })();
    </script>
    <script>
    (function(){
      function wireProgress(formId, progressId, fillId, labelId, opts){
        var form = document.getElementById(formId);
        if (!form) return;
        var wrap = document.getElementById(progressId);
        var fill = document.getElementById(fillId);
        var label = document.getElementById(labelId);

        // One HTTP attempt. Resolves {ok:true, url} on a completed response,
        // {ok:false} on a network-level failure (the connection dying mid-upload
        // is common enough on large, long-running uploads that this is retried,
        // not just reported).
        function attemptOnce(url, body){
          return new Promise(function(resolve){
            var xhr = new XMLHttpRequest();
            xhr.open('POST', url, true);
            if (opts.raw) xhr.setRequestHeader('Content-Type', 'application/octet-stream');
            if (opts.determinate) {
              xhr.upload.addEventListener('progress', function(ev){
                if (!ev.lengthComputable) return;
                var pct = Math.round((ev.loaded / ev.total) * 100);
                fill.style.width = pct + '%';
                label.textContent = pct < 100 ? ('Uploading… ' + pct + '%') : 'Upload complete — importing on the server, this can take a moment for large worlds…';
              });
            }
            xhr.addEventListener('load', function(){ resolve({ ok: true, url: xhr.responseURL || '/worlds' }); });
            xhr.addEventListener('error', function(){ resolve({ ok: false }); });
            xhr.addEventListener('abort', function(){ resolve({ ok: false }); });
            xhr.send(body);
          });
        }

        function sleep(ms){ return new Promise(function(r){ setTimeout(r, ms); }); }

        form.addEventListener('submit', function(e){
          var btn = form.querySelector('button');
          if (btn.disabled) return;
          e.preventDefault();
          btn.disabled = true;
          wrap.classList.add('active');
          label.classList.remove('err');
          if (opts.determinate) {
            fill.classList.remove('indeterminate');
            fill.style.width = '0%';
            label.textContent = 'Uploading… 0%';
          } else {
            fill.classList.add('indeterminate');
            fill.style.width = '';
            label.textContent = opts.busyLabel;
          }

          var url = form.action;
          var body;
          if (opts.raw) {
            // Raw-body upload: send the file's bytes directly (no multipart
            // wrapping — Bun's multipart parser drops large bodies intermittently).
            var fileInput = form.querySelector('input[type=file]');
            var file = fileInput.files[0];
            var nameInput = form.querySelector('input[name=name]');
            url += '?filename=' + encodeURIComponent(file.name) + '&name=' + encodeURIComponent(nameInput ? nameInput.value : '');
            body = file;
          } else {
            body = new FormData(form);
          }

          var maxAttempts = opts.retries || 1;
          (async function run(){
            for (var attempt = 1; attempt <= maxAttempts; attempt++) {
              var result = await attemptOnce(url, body);
              if (result.ok) {
                window.location.href = result.url;
                return;
              }
              if (attempt < maxAttempts) {
                label.textContent = 'Connection dropped — retrying (' + (attempt + 1) + '/' + maxAttempts + ')…';
                label.classList.add('err');
                await sleep(1500);
                label.classList.remove('err');
                if (opts.determinate) fill.style.width = '0%';
              } else {
                label.textContent = 'Connection kept dropping after ' + maxAttempts + ' tries — this looks like a network issue on this connection rather than the server. Try again, ideally on a more stable connection (e.g. wired instead of Wi-Fi).';
                label.classList.add('err');
                fill.classList.remove('indeterminate');
                fill.style.width = '0%';
                btn.disabled = false;
              }
            }
          })();
        });
      }
      wireProgress('create-form', 'create-progress', 'create-fill', 'create-label', {determinate:false, busyLabel:'Creating your world…'});
      // Export: the panel packs the world, then the download starts by itself.
      document.addEventListener('click', async function (e) {
        var b = e.target.closest && e.target.closest('.mc-exp'); if (!b || b.disabled) return;
        var t = b.querySelector('span'), url = '/worlds/' + b.dataset.id + '/export', nap = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
        b.disabled = true; t.textContent = 'Packing…';
        try {
          var j = await (await fetch(url, { method: 'POST' })).json(), miss = 0;
          while (j.state === 'working') {
            await nap(1500);
            try { j = await (await fetch(url, { cache: 'no-store' })).json(); miss = 0; } catch (x) { if (++miss > 5) throw x; }
            if (j.state === 'working' && j.mb) t.textContent = 'Packing… ' + j.mb + ' MB';
          }
          if (j.state !== 'ready') throw new Error(j.error || 'Export failed.');
          t.textContent = 'Downloading'; location.href = url + '/file'; await nap(4000); t.textContent = 'Export';
        } catch (x) { t.textContent = x.message; }
        b.disabled = false;
      });
      // World upload: 50 MB pieces (Cloudflare caps one request at 100 MB), each
      // retried on its own, then one finish call that imports the world.
      (function(){
        var form = document.getElementById('upload-form'); if (!form) return;
        var wrap = document.getElementById('upload-progress'), fill = document.getElementById('upload-fill'), label = document.getElementById('upload-label');
        var CH = 50 * 1024 * 1024, MAX = 1024 * 1024 * 1024;
        function say(t, bad){ label.textContent = t; label.classList.toggle('err', !!bad); }
        function send(url, blob, onProg){
          return new Promise(function(resolve){
            var x = new XMLHttpRequest(); x.open('POST', url, true);
            x.setRequestHeader('Content-Type', 'application/octet-stream');
            if (onProg) x.upload.addEventListener('progress', function(ev){ if (ev.lengthComputable) onProg(ev.loaded); });
            x.addEventListener('load', function(){ var j = null; try { j = JSON.parse(x.responseText); } catch (e) { /* not json */ } resolve({ status: x.status, json: j }); });
            x.addEventListener('error', function(){ resolve({ status: 0 }); });
            x.addEventListener('abort', function(){ resolve({ status: 0 }); });
            x.send(blob);
          });
        }
        form.addEventListener('submit', async function(e){
          e.preventDefault();
          var btn = form.querySelector('button'); if (btn.disabled) return;
          var file = form.querySelector('input[type=file]').files[0]; if (!file) return;
          var name = form.querySelector('input[name=name]').value;
          if (file.size > MAX) { wrap.classList.add('active'); say('That file is over 1 GB.', true); return; }
          if (/\.mcworld$/i.test(file.name)) { wrap.classList.add('active'); say("That's a Bedrock world (.mcworld). Only Java Edition and Eaglercraft worlds can be uploaded.", true); return; }
          btn.disabled = true; wrap.classList.add('active'); fill.classList.remove('indeterminate'); fill.style.width = '0%';
          var id = Array.from(crypto.getRandomValues(new Uint8Array(8))).map(function(b){ return ('0' + b.toString(16)).slice(-2); }).join('');
          var n = Math.max(1, Math.ceil(file.size / CH)), done = 0;
          for (var i = 0; i < n; i++) {
            var blob = file.slice(i * CH, Math.min(file.size, (i + 1) * CH)), ok = false;
            for (var attempt = 1; attempt <= 5 && !ok; attempt++) {
              if (attempt > 1) { say('Connection dropped, retrying piece ' + (i + 1) + ' (' + attempt + '/5)…', true); await new Promise(function(r){ setTimeout(r, 1500 * attempt); }); }
              var r = await send('/worlds/upload/chunk?id=' + id + '&i=' + i + '&n=' + n, blob, function(l){
                var pct = Math.floor((done + l) / file.size * 100); fill.style.width = pct + '%'; say('Uploading… ' + pct + '%');
              });
              if (r.status === 200 && r.json && r.json.ok) ok = true;
              else if (r.status >= 400 && r.status < 500) { say((r.json && r.json.error) || 'Upload refused.', true); btn.disabled = false; return; }
            }
            if (!ok) { say('The connection kept dropping. Try again, ideally on a steadier connection.', true); btn.disabled = false; return; }
            done += blob.size;
          }
          fill.style.width = ''; fill.classList.add('indeterminate'); say('Uploaded. Unpacking, checking and importing the world, this can take a minute…');
          var f = await send('/worlds/upload/finish?id=' + id + '&n=' + n + '&name=' + encodeURIComponent(name) + '&filename=' + encodeURIComponent(file.name), null);
          if (!(f.json && f.json.ok)) { fill.classList.remove('indeterminate'); fill.style.width = '0%'; say((f.json && f.json.error) || 'Import failed (HTTP ' + f.status + ').', true); btn.disabled = false; return; }
          for (var t = 0; t < 400; t++) {   // up to ~20 minutes
            await new Promise(function(r){ setTimeout(r, 3000); });
            var st = null; try { st = await (await fetch('/worlds/upload/status?id=' + id, { cache: 'no-store' })).json(); } catch (e2) { continue; }
            if (st.state === 'working') { say(st.step || 'Importing…'); continue; }
            fill.classList.remove('indeterminate');
            if (st.state === 'done') { fill.style.width = '100%'; say('Done!'); location.href = st.redirect; return; }
            fill.style.width = '0%'; say(st.error || 'Import failed.', true); btn.disabled = false; return;
          }
          fill.classList.remove('indeterminate'); say('Still importing after 20 minutes. Check the Worlds list in a while.', true);
        });
      })();
    })();
    </script>
  `;
  return shell({ title: "Worlds", active: "worlds", username: me.username, admin: me.admin, body, msg, err });
}

// ── helpers ──────────────────────────────────────────────────────────────────
async function me(c: Context) {
  const s = await currentSession(c);
  if (!s) return null;
  const u = db.query("SELECT email FROM users WHERE id = ?").get(s.sub) as { email: string | null } | null;
  const owner = !!u?.email && u.email.toLowerCase() === OWNER_EMAIL;
  return { sub: s.sub, username: s.username, admin: !!s.admin, owner };
}
// Renaming changes only the display name; the folder (mv_world_name) stays, since
// maps, saved places, Claude's tools and BlueMap all key off it.
function canRenameWorld(w: World, m: { sub: string; admin: boolean }): boolean {
  return (w.owner_user_id === m.sub || m.admin) && !isLobby(w.mv_world_name);
}
function cleanWorldDisplayName(raw: unknown): string {
  return String(raw ?? "").replace(/[\u0000-\u001f\u007f<>]/g, "").replace(/\s+/g, " ").trim().slice(0, 40);
}
/** Creator-only world deletion; never the lobby or a protected world. */
function canDeleteWorld(w: World, m: { sub: string }): boolean {
  return w.owner_user_id === m.sub && !isLobby(w.mv_world_name) && !isProtectedWorld(w.mv_world_name);
}

function redirect(c: Context, q = ""): Response {
  // Stay on the sub-tab the form was posted from (e.g. Join on People).
  const view = /[?&]view=(people|stats)\b/.exec(c.req.header("referer") || "")?.[1];
  if (view) q = q ? `?view=${view}&${q.slice(1)}` : `?view=${view}`;
  return c.redirect("/worlds" + q);
}

// ── command-center input validation (every value reaching RCON passes here) ───
function intArg(v: unknown, min = -30_000_000, max = 30_000_000): string {
  const n = Number(String(v ?? "").trim());
  if (!Number.isInteger(n)) throw new Error("Must be a whole number.");
  if (n < min || n > max) throw new Error(`Number must be between ${min} and ${max}.`);
  return String(n);
}
function pickEnum(v: unknown, allowed: string[]): string {
  const s = String(v ?? "");
  if (!allowed.includes(s)) throw new Error("Invalid option.");
  return s;
}
function itemArg(v: unknown): string {
  const s = String(v ?? "").trim().toLowerCase();
  if (!/^[a-z0-9_]+(:[a-z0-9_]+)?$/.test(s) || s.length > 50) throw new Error("Invalid item id.");
  return s;
}
function worldMembers(w: World): Array<{ username: string; isOwner: boolean }> {
  const out: Array<{ username: string; isOwner: boolean }> = [];
  if (isLobby(w.mv_world_name)) { // everyone belongs to the lobby
    for (const u of db.query("SELECT username FROM users ORDER BY username COLLATE NOCASE").all() as Array<{ username: string }>) out.push({ username: u.username, isOwner: false });
    return out;
  }
  const o = userById(w.owner_user_id);
  if (o) out.push({ username: o.username, isOwner: true });
  for (const s of sharesForWorld(w.id)) out.push({ username: s.username, isOwner: false });
  return out;
}
function playerArg(v: unknown, w: World): string {
  const s = String(v ?? "").trim().toLowerCase();
  const match = worldMembers(w).find((m) => m.username.toLowerCase() === s);
  if (!match) throw new Error("Unknown player for this world.");
  return match.username; // canonical, already charset-safe from signup
}

// ── Notes page ───────────────────────────────────────────────────────────────
function notesPage(w: World, meCtx: { username: string; admin: boolean }, note: WorldNote | null, msg?: string, err?: string): string {
  const editor = note?.updated_by ? userById(note.updated_by)?.username : null;
  const when = note?.updated_at ? new Date(note.updated_at * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC" : null;
  const body = `
    ${pageHead({
      eyebrow: `Notes · Minecraft ${serverLabel(w.server)}`,
      title: `${icon("note")} ${esc(isLobby(w.mv_world_name) ? "Lobby" : w.name)} ${edBadge(w.server)}`,
      sub: `<a href="/worlds">← All worlds</a> · Shared notepad for this world: everyone can read and edit. ${when ? `Last saved ${when}${editor ? " by " + esc(editor) : ""}.` : "No notes yet."}`,
      actions: `<a class="pill" href="/worlds/${w.id}/console">${icon("terminal")} Command</a>`,
    })}
    <div class="card">
      <form method="post" action="/worlds/${w.id}/notes">
        <textarea name="body" placeholder="Build plans, coordinates, to-dos…">${esc(note?.body || "")}</textarea>
        <button class="btn-primary" style="margin-top:.6rem">Save notes</button>
      </form>
    </div>`;
  return shell({ title: "Notes", active: "worlds", username: meCtx.username, admin: meCtx.admin, body, msg, err });
}

// ── Command Center page ──────────────────────────────────────────────────────
function consolePage(w: World, meCtx: { sub: string; username: string; admin: boolean; owner: boolean }, onlineAll: OnlinePlayer[], curDiff: string, msg?: string, err?: string, global = false): string {
  // Only this world's server matters here (same names on the other server are a
  // different session).
  const online = onlineAll.filter((p) => p.server === w.server);
  const elsewhere = onlineAll.find((p) => p.server !== w.server && p.name.toLowerCase() === meCtx.username.toLowerCase());
  const byName = new Map(online.map((p) => [p.name.toLowerCase(), p]));
  const meOn = byName.get(meCtx.username.toLowerCase());
  const inWorld = !!meOn && meOn.world === w.mv_world_name;
  const meHere = !!(inWorld && meOn && typeof meOn.x === "number");
  const recent = recentTeleports(meCtx.sub, w.server, w.mv_world_name); // per-world only
  const saved = listSavedLocations(meCtx.sub, w.server, w.mv_world_name); // per-world only
  const isModern = SERVERS[w.server].modern;

  const status = !meOn
    ? (elsewhere
      ? `<span class="badge" style="background:#5a4a22;color:#ffe0a3">you're on the ${serverLabel(elsewhere.server)} server — this is a ${serverLabel(w.server)} world, open Play ${serverLabel(w.server)}</span>`
      : `<span class="badge" style="background:#5a2230;color:#ffb3c0">offline — hit Play ${serverLabel(w.server)} to run commands</span>`)
    : inWorld
      ? `<span class="badge badge-ok">in this world${typeof meOn.x === "number" ? ` @ ${meOn.x}, ${meOn.y}, ${meOn.z}` : ""}</span>`
      : `<span class="badge" style="background:#5a4a22;color:#ffe0a3">online in ${esc(worldLabel(meOn.world, meOn.server))}: coordinates, time and weather need you inside ${esc(w.name)}</span>`;

  // Privacy: non-admins only see (and can jump to) players they could see online.
  const seeable = meCtx.admin ? null : visibleOnlineUsernames(meCtx.sub);
  // One row per player (name, where they are, Go): wraps on a phone, unlike a
  // native <select> whose long labels get clipped.
  const playerRows = worldMembers(w).filter((mem) => !seeable || seeable.has(mem.username.toLowerCase())).map((mem) => {
    const on = byName.get(mem.username.toLowerCase());
    const live = on && typeof on.x === "number" ? { world: on.world, x: on.x, y: on.y as number, z: on.z as number } : null;
    const loc = live || getLocation(mem.username, w.server);
    const where = on
      ? (live ? `online · ${esc(worldLabel(live.world, w.server))} (${live.x}, ${live.y}, ${live.z})` : "online")
      : loc ? `last seen · ${esc(worldLabel(loc.world, w.server))} (${loc.x}, ${loc.y}, ${loc.z})`
      : "never seen";
    return `<div class="row" style="justify-content:space-between;margin:0;padding:.35rem 0;border-top:1px solid var(--line);flex-wrap:nowrap">
      <span style="min-width:0"><span class="dot${on ? " on" : ""}"></span><b>${esc(mem.username)}</b><div class="hint" style="font-size:.8rem">${where}</div></span>
      <form method="post" action="/worlds/${w.id}/run" style="margin:0;flex:none"><input type="hidden" name="cmd" value="tp_player"/><input type="hidden" name="target" value="${esc(mem.username)}"/><button class="btn-primary"${!on && !loc ? " disabled" : ""}>Go</button></form>
    </div>`;
  }).join("");

  const card = (title: string, inner: string, note?: string) => `
    <div class="card">
      <div class="cc-t">${title}</div>
      <form method="post" action="/worlds/${w.id}/run" class="row" style="align-items:flex-end;margin:0">${inner}<button class="btn-primary">Run</button></form>
      ${note ? `<p class="hint" style="margin:.45rem 0 0">${note}</p>` : ""}
    </div>`;

  // Dashboard card of one-click buttons (one form per button group; the clicked
  // button's name/value is submitted alongside the hidden cmd).
  const cc = (title: string, cmd: string, field: string, opts: string[], current?: string, note?: string) => `
    <div class="card">
      <div class="cc-t">${title}</div>
      <form method="post" action="/worlds/${w.id}/run" style="margin:0">
        <input type="hidden" name="cmd" value="${cmd}"/>
        <div class="cc-btns">${opts.map((o) => `<button name="${field}" value="${o}" class="${o === current ? "btn-primary" : "btn-ghost"}">${o}</button>`).join("")}</div>
      </form>
      ${note ? `<p class="hint" style="margin:0">${note}</p>` : ""}
    </div>`;

  // hidden world+x+y+z+label fields for a "go to this exact spot" tp_loc form
  const locFields = (world: string, x: number, y: number, z: number, label: string) =>
    `<input type="hidden" name="cmd" value="tp_loc"><input type="hidden" name="world" value="${esc(world)}"><input type="hidden" name="x" value="${x}"><input type="hidden" name="y" value="${y}"><input type="hidden" name="z" value="${z}"><input type="hidden" name="label" value="${esc(label)}">`;

  const recentBlock = `
    <div class="card">
      <div style="font-weight:600;margin-bottom:.5rem">Recently teleported <span class="hint" style="font-weight:400">· ${esc(w.name)}</span></div>
      ${recent.length ? recent.map((r) => {
        // Player teleports store target_user_id, so resolve the CURRENT name now
        // (stays correct after a rename); coord/custom teleports use the label.
        const disp = r.target_user_id ? "→ " + (userById(r.target_user_id)?.username ?? "unknown") : (r.label || "");
        return `
        <div class="row" style="justify-content:space-between;margin:.3rem 0">
          <span>${disp ? "<b>" + esc(disp) + "</b> " : ""}<span class="hint">${esc(worldLabel(r.world, w.server))} (${r.x}, ${r.y}, ${r.z})</span></span>
          <form method="post" action="/worlds/${w.id}/run" style="margin:0">${locFields(r.world, r.x, r.y, r.z, disp)}<button class="btn-ghost">Go again →</button></form>
        </div>`; }).join("") : '<p class="hint">No teleports yet — use the controls above.</p>'}
    </div>`;

  const savedRow = (s: { id: string; world: string; x: number; y: number; z: number; name: string }) => `
    <div class="world" style="padding:.55rem .75rem">
      <form method="post" action="/worlds/${w.id}/saveloc/${s.id}" class="row" style="margin:0">
        <input name="name" value="${esc(s.name)}" required style="flex:1;min-width:110px">
        <input type="hidden" name="world" value="${esc(s.world)}">
        <span>X<input name="x" type="number" value="${s.x}" style="width:72px"></span>
        <span>Y<input name="y" type="number" value="${s.y}" style="width:72px"></span>
        <span>Z<input name="z" type="number" value="${s.z}" style="width:72px"></span>
        <span class="hint">${esc(worldLabel(s.world, w.server))}</span>
        <button class="btn-ghost" type="submit">Update</button>
      </form>
      <div class="row" style="margin:.4rem 0 0;gap:.4rem">
        <form method="post" action="/worlds/${w.id}/run" style="margin:0">${locFields(s.world, s.x, s.y, s.z, s.name)}<button class="btn-primary">Go →</button></form>
        <form method="post" action="/worlds/${w.id}/saveloc/${s.id}/delete" style="margin:0"><button class="btn-danger">Delete</button></form>
      </div>
    </div>`;

  const savedBlock = `
    <div class="card">
      <div style="font-weight:600;margin-bottom:.5rem">Saved locations <span class="hint" style="font-weight:400">· ${esc(w.name)}</span></div>
      <form method="post" action="/worlds/${w.id}/saveloc" class="row" style="margin:0 0 .6rem">
        <input name="name" placeholder="name (e.g. base, farm)" required style="flex:1;min-width:130px">
        <span>X<input name="x" type="number" ${meHere ? `value="${meOn!.x}"` : ""} required style="width:74px"></span>
        <span>Y<input name="y" type="number" ${meHere ? `value="${meOn!.y}"` : ""} required style="width:74px"></span>
        <span>Z<input name="z" type="number" ${meHere ? `value="${meOn!.z}"` : ""} required style="width:74px"></span>
        <button class="btn-primary">Save</button>
      </form>
      ${meHere ? '<p class="hint" style="margin:0 0 .6rem">Coords are prefilled with your current spot — just name it and Save.</p>' : '<p class="hint" style="margin:0 0 .6rem">Enter coordinates to save (or join the world to auto-fill your current spot).</p>'}
      ${saved.length ? saved.map(savedRow).join("") : '<p class="hint">No saved locations yet.</p>'}
    </div>`;

  const body = `
    <style>
      .cc-head{display:flex;align-items:center;justify-content:space-between;gap:.8rem;flex-wrap:wrap;margin:.2rem 0 .4rem}
      .cc-head h1{margin:0}
      .cc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:.8rem;margin:.8rem 0}
      .cc-grid .card{margin:0;display:flex;flex-direction:column;gap:.55rem}
      .cc-wide{grid-column:1/-1}
      .cc-t{font-weight:600;display:flex;align-items:center;gap:.45rem}
      .cc-t .hint{font-weight:400}
      .cc-btns{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:.4rem}
      .cc-btns button{min-width:0;padding:.5rem .45rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .cc-sec{margin:1.6rem 0 0;font:700 .72rem var(--mono);letter-spacing:.14em;text-transform:uppercase;color:var(--muted);display:flex;align-items:center;gap:.5rem}
      .cc-sec::after{content:"";flex:1;height:1px;background:var(--line)}
      #cc-toast{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);max-width:92vw;padding:.6rem .9rem;border-radius:10px;font-size:.9rem;z-index:50;display:none;box-shadow:0 6px 24px #0008}
      #cc-toast.ok{background:#234e36;color:#d6f5e1;display:block}
      #cc-toast.err{background:#5a2230;color:#ffd0da;display:block}
      #cc-toast.busy{background:#222a35;color:#cdd6e2;display:block}
      .cc-busy{opacity:.55;pointer-events:none}
    </style>
    ${pageHead(global ? {
      eyebrow: "Command center · follows you",
      title: `${icon("terminal")} Command Center`,
      sub: `Commands go to the world you're in right now: <b>${esc(isLobby(w.mv_world_name) ? "Lobby" : w.name)}</b> ${edBadge(w.server)} on the ${serverLabel(w.server)} server. Move to another world and this page follows.`,
      actions: `<a class="pill" href="/worlds/${w.id}/console">${icon("globe")} This world's page</a><a class="pill" href="/worlds/${w.id}/notes">${icon("note")} Notes</a>${status}`,
    } : {
      eyebrow: `Command center · Minecraft ${serverLabel(w.server)}`,
      title: `${icon("terminal")} ${esc(isLobby(w.mv_world_name) ? "Lobby" : w.name)} ${edBadge(w.server)}`,
      sub: `<a href="/worlds">← All worlds</a> · <a href="/command">Command Center for wherever you are →</a>`,
      actions: `<a class="pill" href="/worlds/${w.id}/notes">${icon("note")} Notes</a>${status}`,
    })}
    ${tiles([
      { k: "You", v: inWorld ? "In this world" : meOn ? "Elsewhere" : elsewhere ? "Other server" : "Offline", sm: true, f: meHere && meOn ? `${meOn.x}, ${meOn.y}, ${meOn.z}` : meOn ? `in ${esc(worldLabel(meOn.world, meOn.server))}` : `hit Play ${serverLabel(w.server)}`, tone: inWorld ? "18" : "acc", icon: "user" },
      { k: "Here now", v: online.filter((p) => p.world === w.mv_world_name).length, f: "players in this world", tone: w.server, icon: "activity" },
      { k: "Saved places", v: saved.length, f: "yours, in this world", icon: "map" },
      { k: "Difficulty", v: curDiff || "unknown", sm: true, icon: "shield" },
    ])}

    <div class="cc-sec">World controls</div>
    <div class="cc-grid">
      ${cc("Game mode (you)", "gamemode", "mode", ["creative", "survival", "adventure", "spectator"])}
      ${cc("Time", "time", "val", ["day", "noon", "night", "midnight"])}
      ${cc("Weather", "weather", "val", ["clear", "rain", "thunder"])}
      ${cc("Difficulty", "difficulty", "val", ["peaceful", "easy", "normal", "hard"], curDiff, `Now <b>${esc(curDiff || "unknown")}</b>, saved for this world.`)}
    </div>

    <div class="cc-sec">Travel</div>
    <div class="cc-grid">
      ${card("Teleport to coordinates", `<input type="hidden" name="cmd" value="tp_coords"/>
        <span>X<br><input name="x" type="number" required style="width:84px"></span>
        <span>Y<br><input name="y" type="number" required style="width:84px"></span>
        <span>Z<br><input name="z" type="number" required style="width:84px"></span>`,
        "Teleports you to these coordinates in this world.")}
      <div class="card">
        <div class="cc-t">Teleport to a player</div>
        <div>${playerRows || '<p class="hint" style="margin:0">No one here you can jump to yet (other players show up here when online).</p>'}</div>
        <p class="hint" style="margin:.2rem 0 0">Live if they're online, otherwise their last-known spot.</p>
      </div>
      ${card("Give item (to you)", `<input type="hidden" name="cmd" value="give"/>
        <input name="item" placeholder="e.g. diamond_pickaxe" required style="flex:1;min-width:150px">
        <span>×<input name="count" type="number" value="1" min="1" max="64" style="width:64px"></span>`,
        isModern ? "Modern ids like <code>diamond</code>, <code>cherry_planks</code>." : "1.12.2 ids like <code>diamond</code>, <code>oak_log</code>.")}
      ${meCtx.owner ? card("Raw command (owner)", `<input type="hidden" name="cmd" value="raw"/>
        <input name="raw" placeholder="no slash, e.g. difficulty peaceful" required style="flex:1;min-width:200px">`,
        icon("alert") + " Runs verbatim on the server console.") : ""}
    </div>

    <div class="cc-sec">Places</div>
    <div class="cc-grid">
      <div class="cc-wide">${savedBlock}</div>
      <div class="cc-wide">${recentBlock}</div>
    </div>
    <div id="cc-toast" role="status"></div>
    <script>
    (function(){
      var toast=document.getElementById('cc-toast'),tm;
      function show(cls,txt,ms){clearTimeout(tm);toast.className=cls;toast.textContent=txt;if(ms)tm=setTimeout(function(){toast.className='';},ms);}
      document.addEventListener('submit',function(e){
        var f=e.target;
        if(!f.action||!/\\/worlds\\/[^/]+\\/run$/.test(f.action))return;
        if(!window.fetch||!window.FormData)return;
        e.preventDefault();
        var body;
        try{body=new URLSearchParams(new FormData(f,e.submitter));}catch(_){body=new URLSearchParams(new FormData(f));}
        var cmd=body.get('cmd')||'';
        f.classList.add('cc-busy');show('busy','Running…');
        fetch(f.action,{method:'POST',body:body,credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded'}})
          .then(function(r){var u=new URL(r.url);var err=u.searchParams.get('err'),msg=u.searchParams.get('msg');
            f.classList.remove('cc-busy');
            if(err)show('err',err,6000);else show('ok',msg||'Done.',3500);
            if(!err&&/^tp_/.test(cmd))setTimeout(function(){location.reload();},900);})
          .catch(function(){f.classList.remove('cc-busy');show('err','Request failed — try again.',6000);});
      });
    })();
    </script>
  `;
  // On the global page every form says so, and the handlers send you back here.
  const out = global ? body.replace(/(<form method="post" action="\/worlds\/[^"]+\/(?:run|saveloc)[^"]*"[^>]*>)/g, '$1<input type="hidden" name="from" value="command">') : body;
  return shell({ title: "Command Center", active: global ? "command" : "worlds", username: meCtx.username, admin: meCtx.admin, body: out, msg, err });
}

/** Where a Command Center form goes back to: the global page or the world's. */
function ccBack(w: World, form: Record<string, unknown>): string {
  if (form.from === "map") return "/map/api/ack"; // the Map tab calls these routes over fetch and reads the JSON ack
  return form.from === "command" ? "/command" : `/worlds/${w.id}/console`;
}

// ── Global Command Center: the world you're in right now ─────────────────────
function commandIdlePage(me: { username: string; admin: boolean }, title: string, text: string, msg?: string, err?: string): string {
  const body = `
    ${pageHead({ eyebrow: "Command center · follows you", title: `${icon("terminal")} Command Center`, sub: "Runs commands in whichever world you're standing in, on whichever server you're on." })}
    <div class="card" style="border-color:var(--c26-line)">
      <h3>${title}</h3>
      <p class="hint" style="margin:0 0 .8rem">${text}</p>
      <div class="row" style="margin:0"><a class="pill" href="/">${icon("play")} Play</a><a class="pill" href="/worlds">${icon("globe")} Worlds</a><a class="pill" href="/command">Check again</a></div>
    </div>`;
  return shell({ title: "Command Center", active: "command", username: me.username, admin: me.admin, body, msg, err });
}

/**
 * Send a player to a world on a given server, or queue it. If they're online on
 * THAT server, teleport now; otherwise (offline, or in the other edition) queue a
 * pending hop that fires when they join that server. Returns the redirect query.
 */
async function hopOrQueue(username: string, mv: string, srv: ServerId): Promise<string> {
  const on = await serverOfPlayer(username);
  const nm = worldLabel(mv, srv);
  if (on && on.server === srv) {
    const resp = stripColor(await teleportTo(username, mv, srv));
    if (!/cannot be found|not online|no player|couldn't be found|not found/i.test(resp)) {
      return "?msg=" + encodeURIComponent(`Sent you to ${nm}'s spawn point. Switch to your game tab.`);
    }
  }
  setPendingDestination(username, mv, srv);
  const label = serverLabel(srv);
  if (on && on.server !== srv) {
    return "?msg=" + encodeURIComponent(`${nm} is on the ${label} server and you're on ${serverLabel(on.server)}. Queued: open Play ${label} and you'll land in ${nm} automatically.`);
  }
  return "?msg=" + encodeURIComponent(`Queued: click Play ${label} and you'll land in ${nm} automatically.`);
}

export function mountWorlds(app: Hono): void {
  app.get("/worlds", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    const online = await getPresence({ stale: true });
    const v = c.req.query("view");
    const view = v === "people" || v === "stats" ? v : "worlds";
    // Distance units: ?units=mi|km switches and is remembered in a cookie; miles by default.
    const qu = c.req.query("units");
    if (qu === "mi" || qu === "km") setCookie(c, "mc_units", qu, { path: "/", maxAge: 60 * 60 * 24 * 365, sameSite: "Lax" });
    const unit: DistUnit = qu === "km" || qu === "mi" ? qu : getCookie(c, "mc_units") === "km" ? "km" : "mi";
    const qc = c.req.query("claude");
    if (qc === "0" || qc === "1") setCookie(c, "mc_claude", qc, { path: "/", maxAge: 60 * 60 * 24 * 365, sameSite: "Lax" });
    const withClaude = (qc ?? getCookie(c, "mc_claude")) === "1";
    return c.html(worldsPage(m, online, c.req.query("msg"), c.req.query("err"), view, parseServer(c.req.query("server") ?? ""), unit, withClaude));
  });

  // Create a brand-new world (admin). Caller becomes owner.
  app.post("/worlds/create", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    // Anyone may create a world. Non-admins are bound by a per-user cap; there is
    // no server-wide cap (removed 2026-12-02).
    if (!m.admin && ownedWorldCount(m.sub) >= PER_USER_WORLD_CAP) {
      return redirect(c, "?err=" + encodeURIComponent(`You've reached your limit of ${PER_USER_WORLD_CAP} worlds.`));
    }
    const form = await c.req.parseBody();
    const name = cleanWorldDisplayName(form.name);
    if (!name) return redirect(c, "?err=" + encodeURIComponent("Give the world a name."));
    // The folder name is a permanent id; the display name can change any time.
    const newId = randomUUID();
    const mv = newWorldKey(newId);
    // Which server the world lives on (it stays there). Default: 1.8 when only
    // one server is configured; the form always sends it when there are two.
    const srv: ServerId = parseServer(form.server) ?? DEFAULT_SERVER;
    if (!isEnabled(srv)) return redirect(c, "?err=" + encodeURIComponent("That server isn't available."));
    if (mv.length < 1) return redirect(c, "?err=" + encodeURIComponent("Invalid world name."));
    if (RESERVED_MV_WORLDS.has(mv)) return redirect(c, "?err=" + encodeURIComponent("That world name is reserved."));
    if (getWorldByMv(mv, srv)) return redirect(c, "?err=" + encodeURIComponent("A world with that name already exists."));
    const createKey = `${m.sub}:${name.toLowerCase()}`;
    if (ownerHasWorldNamed(m.sub, name) || createsInProgress.has(createKey)) return redirect(c, "?err=" + encodeURIComponent(`You already have a world called '${name}'.`));
    createsInProgress.add(createKey);
    // Optional custom seed. Restrict to a safe charset so it can't inject extra
    // RCON args/flags (no spaces). Minecraft accepts numeric or text seeds; a
    // leading "-" allows negative numeric seeds. Blank → Multiverse picks random.
    const seedInput = sanitizeSeed(String(form.seed ?? ""));
    try {
      // World generation can take longer than the default RCON window, so give
      // this call a generous timeout; the response carries "Complete!" on success.
      let out = "";
      try {
        out = stripColor(await rcon(createWorldCommand(mv, seedInput, srv), 30000, srv));
      } catch { /* may have timed out while still generating — detect below */ }
      // Success if Multiverse confirmed, OR the world actually exists now. A slow
      // create whose RCON response timed out still finishes server-side: adopt it
      // rather than orphan it (issue #31). Poll briefly for it to appear.
      let exists = /complete|created!/i.test(out) || await liveWorldExists(mv, srv);
      for (let i = 0; !exists && i < 6; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        exists = await liveWorldExists(mv, srv);
      }
      if (!exists) {
        // Truly didn't get created (and not a pre-existing folder we should adopt
        // — Register is for that). Surface a clear, non-scary error.
        return redirect(c, "?err=" + encodeURIComponent("Could not create that world right now — the name may be in use, or it's taking too long. Try a different name or try again shortly."));
      }
      await provisionWorld(mv, m.username, srv);
      insertWorld({ id: newId, name, mv_world_name: mv, owner_user_id: m.sub, world_type: "normal", seed: await fetchWorldSeed(mv, srv), source: "created", status: "active", server: srv });
      await setWorldAlias(mv, name, srv).catch(() => {});
      return redirect(c, "?msg=" + encodeURIComponent(`World '${name}' created on the ${serverLabel(srv)} server.`));
    } catch (e: any) {
      const msg = e?.message || String(e);
      // A UNIQUE violation here almost always means the Create button was
      // double-submitted: the first request already made the world, and the
      // second raced past the getWorldByMv check before that insert committed.
      // The world the user asked for exists, so report success, not an error.
      if (/UNIQUE constraint/i.test(msg)) {
        return redirect(c, "?msg=" + encodeURIComponent(`World '${name}' is ready.`));
      }
      return redirect(c, "?err=" + encodeURIComponent("Create failed: " + msg));
    } finally {
      createsInProgress.delete(createKey);
    }
  });

  // Register an already-existing Multiverse world (e.g. cliffbuild) into the DB + provision it.
  app.post("/worlds/register", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    if (!m.admin) return redirect(c, "?err=" + encodeURIComponent("Only admins can register worlds."));
    const form = await c.req.parseBody();
    const mv = sanitizeWorldName(String(form.mv ?? ""));
    const name = String(form.name ?? "").trim() || mv;
    if (!mv) return redirect(c, "?err=" + encodeURIComponent("Invalid world name."));
    if (RESERVED_MV_WORLDS.has(mv)) return redirect(c, "?err=" + encodeURIComponent("That world is reserved and can't be registered."));
    if (getWorldByMv(mv, "18")) return redirect(c, "?err=" + encodeURIComponent("Already registered."));
    try {
      // Register is a 1.8-server tool (adopts an existing 1.12 world folder).
      await provisionWorld(mv, m.username, "18");
      insertWorld({ id: randomUUID(), name, mv_world_name: mv, owner_user_id: m.sub, world_type: "normal", seed: await fetchWorldSeed(mv, "18"), source: "import", status: "active", server: "18" });
      return redirect(c, "?msg=" + encodeURIComponent(`World '${mv}' registered and locked to you as owner.`));
    } catch (e: any) {
      return redirect(c, "?err=" + encodeURIComponent("Register failed: " + (e?.message || e)));
    }
  });

  // Share (grant build) with an existing user.
  app.post("/worlds/:id/share", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (isLobby(w.mv_world_name)) return redirect(c, "?err=" + encodeURIComponent("The lobby is open to everyone; it can't be shared or reassigned."));
    if (w.owner_user_id !== m.sub && !m.admin) return redirect(c, "?err=" + encodeURIComponent("You can only share worlds you own."));
    const form = await c.req.parseBody();
    const grantee = userByUsername(String(form.username ?? "").trim());
    if (!grantee) return redirect(c, "?err=" + encodeURIComponent("No such user (they must already be in the system)."));
    if (grantee.id === w.owner_user_id) return redirect(c, "?msg=" + encodeURIComponent("Owner already has access."));
    // Never trust the dropdown alone: a non-admin may only grant to their friends.
    if (!m.admin && !areFriends(m.sub, grantee.id)) {
      return redirect(c, "?err=" + encodeURIComponent("You can only share with your friends. Add them on the Friends tab first."));
    }
    try {
      await shareWorld(w, grantee, m.sub);
      return redirect(c, "?msg=" + encodeURIComponent(`Granted ${grantee.username} build access to ${w.name}.`));
    } catch (e: any) {
      return redirect(c, "?err=" + encodeURIComponent("Grant failed: " + (e?.message || e)));
    }
  });

  // Unshare (revoke).
  app.post("/worlds/:id/unshare", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (isLobby(w.mv_world_name)) return redirect(c, "?err=" + encodeURIComponent("The lobby is open to everyone; it can't be shared or reassigned."));
    if (w.owner_user_id !== m.sub && !m.admin) return redirect(c, "?err=" + encodeURIComponent("You can only manage worlds you own."));
    const form = await c.req.parseBody();
    const grantee = userById(String(form.grantee ?? ""));
    if (!grantee) return redirect(c, "?err=" + encodeURIComponent("User not found."));
    try {
      await unshareWorld(w, grantee);
      return redirect(c, "?msg=" + encodeURIComponent(`Revoked ${grantee.username}.`));
    } catch (e: any) {
      return redirect(c, "?err=" + encodeURIComponent("Revoke failed: " + (e?.message || e)));
    }
  });

  // Reassign a world's owner (admin only). Bypasses the per-user world cap (it's an
  // administrative transfer). The previous owner is kept as a shared build member.
  app.post("/worlds/:id/reassign", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    if (!m.admin) return c.redirect("/admin?err=" + encodeURIComponent("Admins only."));
    const w = getWorld(c.req.param("id"));
    if (!w) return c.redirect("/admin?err=" + encodeURIComponent("World not found."));
    if (isLobby(w.mv_world_name)) return c.redirect("/admin?err=" + encodeURIComponent("The lobby is open to everyone; it can't be shared or reassigned."));
    const form = await c.req.parseBody();
    const newOwner = userByUsername(String(form.username ?? "").trim());
    if (!newOwner) return c.redirect("/admin?err=" + encodeURIComponent("Pick an existing user to reassign to."));
    if (newOwner.id === w.owner_user_id) return c.redirect("/admin?msg=" + encodeURIComponent("That user already owns this world."));
    try {
      await reassignWorldOwner(w, newOwner, m.sub);
      return c.redirect("/admin?msg=" + encodeURIComponent(`'${w.name}' reassigned to ${newOwner.username}. The previous owner keeps build access as a shared member.`));
    } catch (e: any) {
      const msg = /UNIQUE/i.test(e?.message || "")
        ? `${newOwner.username} already has a world named '${w.name}'. Rename one first.`
        : (e?.message || String(e));
      return c.redirect("/admin?err=" + encodeURIComponent("Reassign failed: " + msg));
    }
  });

  // Permanently delete a world. Only the world's creator (owner_user_id) may do
  // this; admins get no override (owner's call, 2026-12-05). Type-to-confirm is
  // enforced again server-side. Evacuates occupants to the lobby, then tears down.
  // People → "Go": teleport to a player's live spot, or their last-known one.
  app.post("/worlds/goto-player", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const form = await c.req.parseBody();
    // The Map tab posts this over fetch and reads the answer as JSON.
    const out = (q: string) => (form.from === "map" ? c.redirect("/map/api/ack" + q) : redirect(c, q));
    const target = userByUsername(String(form.target ?? "").trim());
    const srv = parseServer(String(form.server ?? ""));
    if (!target || !srv || !isEnabled(srv)) return out("?err=" + encodeURIComponent("Unknown player."));
    const name = target.username;
    const all = await getPresence();
    const meOn = all.find((p) => p.server === srv && p.name.toLowerCase() === m.username.toLowerCase());
    const tOn = all.find((p) => p.server === srv && p.name.toLowerCase() === name.toLowerCase());
    const loc = tOn && typeof tOn.x === "number"
      ? { world: tOn.world, x: tOn.x, y: tOn.y as number, z: tOn.z as number }
      : getLocation(name, srv);
    const world = tOn?.world ?? loc?.world;
    if (!world) return out("?err=" + encodeURIComponent(`No known location for ${name} on ${serverLabel(srv)} yet.`));
    const tw = getWorldByMv(world, srv);
    if (tw && !canAccess(tw, m)) return out("?err=" + encodeURIComponent(`You don't have access to ${worldLabel(world, srv)}.`));
    if (!meOn) {
      // Not in the game: queue the world; coordinates need you online.
      setPendingDestination(m.username, world, srv);
      return out("?msg=" + encodeURIComponent(`Queued: hit Play${multiServer() ? " " + serverLabel(srv) : ""} and you'll land in ${worldLabel(world, srv)}. Press Go again once you're in to jump to ${name}${tOn ? "" : "'s last spot"}.`));
    }
    try {
      if (tOn) {
        await rcon(`tp ${m.username} ${name}`, 5000, srv);
      } else {
        if (meOn.world !== world) await teleportTo(m.username, world, srv);
        await rcon(tpCoordsCommand(m.username, world, loc!.x, loc!.y, loc!.z, srv), 5000, srv);
      }
      if (loc) recordTeleport(m.sub, srv, world, loc.x, loc.y, loc.z, "→ " + name, target.id);
      return out("?msg=" + encodeURIComponent(tOn ? `Sent you to ${name}. Switch to your game tab.` : `Sent you to ${name}'s last spot in ${worldLabel(world, srv)} (${loc!.x}, ${loc!.y}, ${loc!.z}). Switch to your game tab.`));
    } catch (e: any) {
      return out("?err=" + encodeURIComponent("Teleport failed: " + (e?.message || e)));
    }
  });

  app.post("/worlds/:id/rename", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (!canRenameWorld(w, m)) return redirect(c, "?err=" + encodeURIComponent("Only the player who created a world (or an admin) can rename it."));
    const name = cleanWorldDisplayName((await c.req.parseBody()).name);
    if (!name) return redirect(c, "?err=" + encodeURIComponent("Give the world a name."));
    if (name === w.name) return redirect(c);
    if (ownerHasWorldNamed(w.owner_user_id, name, w.id)) return redirect(c, "?err=" + encodeURIComponent(`The owner already has a world called '${name}'.`));
    try {
      db.run("UPDATE worlds SET name = ? WHERE id = ?", [name, w.id]);
      await setWorldAlias(w.mv_world_name, name, w.server).catch(() => {});
    } catch (e: any) {
      if (/UNIQUE/i.test(String(e?.message))) return redirect(c, "?err=" + encodeURIComponent(`The owner already has a world called '${name}'.`));
      throw e;
    }
    return redirect(c, "?msg=" + encodeURIComponent(`Renamed '${w.name}' to '${name}'.`));
  });

  app.post("/worlds/:id/delete", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (w.owner_user_id !== m.sub) return redirect(c, "?err=" + encodeURIComponent("Only the player who created a world can delete it."));
    if (!canDeleteWorld(w, m)) return redirect(c, "?err=" + encodeURIComponent("That world is protected and can't be deleted."));
    const form = await c.req.parseBody();
    if (String(form.confirm ?? "").trim() !== w.name.trim()) {
      return redirect(c, "?err=" + encodeURIComponent("Type the exact world name to confirm deletion."));
    }
    // Evacuate anyone currently in the world to the lobby first (can't delete a
    // world players are standing in).
    try {
      for (const p of await getPresence()) {
        if (p.server === w.server && p.world === w.mv_world_name) await teleportTo(p.name, "world", w.server).catch(() => {});
      }
    } catch { /* best-effort */ }
    const res = await deleteWorld(w);
    if (!res.ok) return redirect(c, "?err=" + encodeURIComponent("Delete failed: " + res.error));
    return redirect(c, "?msg=" + encodeURIComponent(`Deleted world '${w.name}'.`));
  });

  // One-click hop: teleport the caller into a world they can access (must be online in-game).
  app.post("/worlds/:id/hop", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (!canAccess(w, m)) return redirect(c, "?err=" + encodeURIComponent("You don't have access to that world."));
    try {
      return redirect(c, await hopOrQueue(m.username, w.mv_world_name, w.server));
    } catch (e: any) {
      return redirect(c, "?err=" + encodeURIComponent("Hop failed: " + (e?.message || e)));
    }
  });

  // "Join →": hop to another online player's current world by Multiverse name.
  // Same access rule as /hop (registered world must be shared/owned/admin; the
  // unregistered lobby is open). If you're not in-game yet, it queues + auto-routes.
  app.post("/worlds/hop-to", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    const form = await c.req.parseBody();
    // Home posts this over fetch and reads the answer as JSON.
    const out = (q: string) => (form.from === "map" ? c.redirect("/map/api/ack" + q) : redirect(c, q));
    const mv = sanitizeWorldName(String(form.mv ?? ""));
    const srv: ServerId = parseServer(form.server) ?? DEFAULT_SERVER;
    if (!mv) return out("?err=" + encodeURIComponent("No destination."));
    if (!isEnabled(srv)) return out("?err=" + encodeURIComponent("That server isn't available."));
    const w = getWorldByMv(mv, srv);
    if (w && !canAccess(w, m)) return out("?err=" + encodeURIComponent("You don't have access to that world."));
    try {
      return out(await hopOrQueue(m.username, mv, srv));
    } catch (e: any) {
      return out("?err=" + encodeURIComponent("Join failed: " + (e?.message || e)));
    }
  });

  // ── Export: any player can download any world as a singleplayer save ──
  // Packed to a temp file first, then sent from disk: Cloudflare ends a request that
  // is silent for 100 s, and Bun buffers a piped body in memory without limit when
  // the downloader is slow. The page starts it, polls, then opens /export/file.
  rmSync(EXPORT_DIR, { recursive: true, force: true });   // files from before a restart
  app.post("/worlds/:id/export", async (c) => {
    const m = await me(c); if (!m) return c.json({ state: "error", error: "Sign in first." }, 401);
    const w = getWorld(c.req.param("id")), fail = (error: string) => c.json({ state: "error", error }, 400);
    if (!w || w.status !== "active" || !canAccess(w, m)) return fail("World not found.");
    if (!isEnabled(w.server) || !SERVERS[w.server].modern) return fail("Worlds on that server can't be exported.");
    const had = exportJobs.get(w.id);
    if (had && (had.state === "working" || (had.state === "ready" && Date.now() - had.at < EXPORT_FRESH && existsSync(had.file)))) return c.json({ state: had.state });
    // One at a time: packing uses a good part of this container's memory and CPU.
    if ([...exportJobs.values()].some((j) => j.state === "working")) return fail("Another world is being packed. Try again in a minute.");
    const save = `${SERVERS[w.server].gamedataDir}/world`, key = (mv: string) => dimensionKey(mv).replace("minecraft:", "");
    const side = (mv: string) => existsSync(`${save}/dimensions/minecraft/${key(mv)}/region`) ? key(mv) : "";
    if (!side(w.mv_world_name)) return fail("That world has nothing saved yet.");
    mkdirSync(EXPORT_DIR, { recursive: true });
    const disk = statfsSync(EXPORT_DIR);
    if (disk.bavail * disk.bsize < EXPORT_MIN_FREE) return fail("The server is low on disk space. Try again later.");
    if (had) rmSync(had.file, { force: true });
    const job: ExportJob = { state: "working", file: `${EXPORT_DIR}/${randomUUID()}.zip`, at: Date.now() };
    exportJobs.set(w.id, job);
    void (async () => {
      try {
        // Put what's in memory on disk first; if the server is down, the last save is used.
        if (Date.now() - lastSaveAll > 120_000) { lastSaveAll = Date.now(); try { await rcon("save-all", 8000, w.server); await Bun.sleep(2500); } catch { /* last autosave */ } }
        const proc = Bun.spawn(["nice", "-n", "15", "python3", "-I", EXPORT_SCRIPT, job.file, save, side(w.mv_world_name), w.name, side(w.mv_world_name + "_nether"), side(w.mv_world_name + "_the_end")], { stdout: "ignore", stderr: "pipe", timeout: EXPORT_LIMIT, killSignal: "SIGKILL" });
        const said = await new Response(proc.stderr).text();
        if ((await proc.exited) !== 0) throw new Error(said.slice(-500) || "stopped");
        job.state = "ready";
      } catch (e: any) {
        console.error("[export]", w.mv_world_name, e?.message || e);
        rmSync(job.file, { force: true });
        job.state = "error"; job.error = "Packing that world failed. Try again in a minute.";
      }
      job.at = Date.now();
      // Kept a while so the next person gets it straight away; a download already running finishes either way.
      setTimeout(() => { rmSync(job.file, { force: true }); if (exportJobs.get(w.id) === job) exportJobs.delete(w.id); }, EXPORT_KEEP);
    })();
    return c.json({ state: "working" });
  });
  app.get("/worlds/:id/export", async (c) => {
    const m = await me(c); if (!m) return c.json({ state: "error", error: "Sign in first." }, 401);
    const j = exportJobs.get(c.req.param("id"));
    if (!j) return c.json({ state: "error", error: "That export isn't running any more. Try again." });
    return c.json({ state: j.state, error: j.error, mb: existsSync(j.file) ? Math.round(statSync(j.file).size / 1e6) : 0 }, 200, { "Cache-Control": "no-store" });
  });
  app.get("/worlds/:id/export/file", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id")), j = w && exportJobs.get(w.id);
    if (!w || w.status !== "active" || !canAccess(w, m) || !j || j.state !== "ready" || !existsSync(j.file)) return redirect(c, "?err=" + encodeURIComponent("That export has expired. Hit Export again."));
    const file = `${w.name.replace(/[^A-Za-z0-9_ .()'-]+/g, "").trim() || "World"}.zip`;
    return new Response(Bun.file(j.file), { headers: {
      "Content-Type": "application/zip", "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
      "Content-Disposition": `attachment; filename="${file}"; filename*=UTF-8''${encodeURIComponent(w.name + ".zip").replace(/['()*]/g, (x) => "%" + x.charCodeAt(0).toString(16))}`,
    } });
  });

  // ── Notes (shared per-world; anyone with access can read/edit) ──
  app.get("/worlds/:id/notes", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (!canAccess(w, m)) return redirect(c, "?err=" + encodeURIComponent("You don't have access to that world."));
    return c.html(notesPage(w, m, getNote(w.id), c.req.query("msg"), c.req.query("err")));
  });
  app.post("/worlds/:id/notes", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (!canAccess(w, m)) return redirect(c, "?err=" + encodeURIComponent("You don't have access to that world."));
    const form = await c.req.parseBody();
    saveNote(w.id, String(form.body ?? "").slice(0, 20000), m.sub);
    return c.redirect(`/worlds/${w.id}/notes?msg=` + encodeURIComponent("Notes saved."));
  });

  // ── Command Center (anyone with access; raw command is owner-only) ──
  app.get("/worlds/:id/console", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (!canAccess(w, m)) return redirect(c, "?err=" + encodeURIComponent("You don't have access to that world."));
    const curDiff = ((await readMvWorld(w.mv_world_name, w.server)).difficulty || "").toLowerCase(); // live
    return c.html(consolePage(w, m, await getPresence(), curDiff, c.req.query("msg"), c.req.query("err")));
  });
  // Global Command Center: resolves your current server + world from presence
  // (the same source get_status / resolveServer use) and shows that world's controls.
  app.get("/command", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const msg = c.req.query("msg"), err = c.req.query("err");
    const all = await getPresence();
    const here = all.find((p) => p.name.toLowerCase() === m.username.toLowerCase());
    if (!here) return c.html(commandIdlePage(m, "You're not in the game right now", "Hit <b>Play</b> and join, then come back. This page picks up the world you're in automatically.", msg, err));
    const w = getWorldByMv(here.world, here.server);
    if (!w || w.status !== "active") return c.html(commandIdlePage(m, `You're in <code>${esc(here.world)}</code> on ${serverLabel(here.server)}`, "That place isn't one of the panel's worlds (for example the Nether or the End), so there are no controls for it. Head back to a world, or use the <a href=\"/worlds\">Worlds</a> page.", msg, err));
    const curDiff = ((await readMvWorld(w.mv_world_name, w.server)).difficulty || "").toLowerCase();
    c.header("Cache-Control", "no-store");
    return c.html(consolePage(w, m, all, curDiff, msg, err, true));
  });

  app.post("/worlds/:id/run", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (!canAccess(w, m)) return redirect(c, "?err=" + encodeURIComponent("You don't have access to that world."));
    const form = await c.req.parseBody();
    const back = (q: string) => c.redirect(`${ccBack(w, form)}?${q}`);
    const cmd = String(form.cmd ?? "");

    // Raw passthrough — owner only (equivalent to being op in-game).
    if (cmd === "raw") {
      if (!m.owner) return back("err=" + encodeURIComponent("Raw command is owner-only."));
      const raw = String(form.raw ?? "").trim().replace(/^\//, "");
      if (!raw) return back("err=" + encodeURIComponent("Empty command."));
      try { const out = stripColor(await rcon(raw, 5000, w.server)); return back("msg=" + encodeURIComponent(out.trim() || ("Ran: " + raw))); }
      catch (e: any) { return back("err=" + encodeURIComponent("Failed: " + (e?.message || e))); }
    }

    // Everything else acts on YOU and needs you in-game.
    const srv = w.server;
    const modern = SERVERS[srv].modern;
    const online = (await getPresence()).filter((p) => p.server === srv);
    const meOn = online.find((p) => p.name.toLowerCase() === m.username.toLowerCase());
    if (!meOn) return back("err=" + encodeURIComponent(`You must be in the game on the ${serverLabel(srv)} server to run commands — hit Play ${serverLabel(srv)} first.`));
    const inWorld = meOn.world === w.mv_world_name;
    // A teleport may only land you in a world you could enter yourself (registered
    // worlds via canAccess; unregistered ones like world_nether stay open).
    const mayEnter = (mv: string) => { const t = getWorldByMv(mv, srv); return !t || canAccess(t, m); };
    const noEntry = (mv: string) => back("err=" + encodeURIComponent(`You don't have access to ${worldLabel(mv, srv)}.`));

    let command = "";
    let dest: { world: string; x: number; y: number; z: number; label: string; targetUserId?: string | null } | null = null;
    try {
      switch (cmd) {
        case "tp_coords": {
          if (!inWorld) return back("err=" + encodeURIComponent(`Stand in ${w.name} first (you're in ${worldLabel(meOn.world, meOn.server)}).`));
          const x = intArg(form.x), y = intArg(form.y), z = intArg(form.z);
          command = tpCoordsCommand(m.username, meOn.world, x, y, z, srv);
          dest = { world: meOn.world, x: +x, y: +y, z: +z, label: "" };
          break;
        }
        case "tp_player": {
          const target = playerArg(form.target, w);
          if (!m.admin && !visibleOnlineUsernames(m.sub).has(target.toLowerCase())) return back("err=" + encodeURIComponent("That player isn't online."));
          const tuid = userByUsername(target)?.id ?? null; // stable id → name resolves live later
          const tOn = online.find((p) => p.name.toLowerCase() === target.toLowerCase());
          if (tOn) {
            if (!mayEnter(tOn.world)) return noEntry(tOn.world);
            command = `tp ${m.username} ${target}`;
            if (typeof tOn.x === "number") dest = { world: tOn.world, x: tOn.x, y: tOn.y as number, z: tOn.z as number, label: "→ " + target, targetUserId: tuid };
          } else {
            const loc = getLocation(target, srv);
            if (!loc) return back("err=" + encodeURIComponent(`No known location for ${target} on this server yet.`));
            if (!mayEnter(loc.world)) return noEntry(loc.world);
            if (loc.world !== meOn.world) await teleportTo(m.username, loc.world, srv);
            command = tpCoordsCommand(m.username, loc.world, loc.x, loc.y, loc.z, srv);
            dest = { world: loc.world, x: loc.x, y: loc.y, z: loc.z, label: "→ " + target, targetUserId: tuid };
          }
          break;
        }
        case "tp_loc": {
          const world = sanitizeWorldName(String(form.world ?? ""));
          if (!world) return back("err=" + encodeURIComponent("Bad destination."));
          if (!mayEnter(world)) return noEntry(world);
          const x = intArg(form.x), y = intArg(form.y), z = intArg(form.z);
          if (meOn.world !== world) await teleportTo(m.username, world, srv);
          command = tpCoordsCommand(m.username, world, x, y, z, srv);
          dest = { world, x: +x, y: +y, z: +z, label: String(form.label ?? "").slice(0, 40) };
          break;
        }
        case "gamemode":
          if (!inWorld) return back("err=" + encodeURIComponent(`Stand in ${w.name} first.`));
          command = `gamemode ${pickEnum(form.mode, ["survival", "creative", "adventure", "spectator"])} ${m.username}`;
          break;
        case "difficulty":
          command = difficultyCommand(w.mv_world_name, pickEnum(form.val, ["peaceful", "easy", "normal", "hard"]), srv);
          break;
        case "time":
          if (!inWorld) return back("err=" + encodeURIComponent(`Stand in ${w.name} first.`));
          command = modern
            ? `execute as ${m.username} at @s run time set ${pickEnum(form.val, ["day", "noon", "night", "midnight"])}`
            : `execute ${m.username} ~ ~ ~ time set ${pickEnum(form.val, ["day", "noon", "night", "midnight"])}`;
          break;
        case "weather":
          if (!inWorld) return back("err=" + encodeURIComponent(`Stand in ${w.name} first.`));
          command = modern
            ? `execute as ${m.username} at @s run weather ${pickEnum(form.val, ["clear", "rain", "thunder"])}`
            : `execute ${m.username} ~ ~ ~ weather ${pickEnum(form.val, ["clear", "rain", "thunder"])}`;
          break;
        case "give":
          if (!inWorld) return back("err=" + encodeURIComponent(`Stand in ${w.name} first.`));
          command = `give ${m.username} ${itemArg(form.item)} ${intArg(form.count, 1, 64)}`;
          break;
        default:
          return back("err=" + encodeURIComponent("Unknown command."));
      }
    } catch (e: any) {
      return back("err=" + encodeURIComponent(e?.message || "Invalid input."));
    }
    try {
      const out = stripColor(await rcon(command, 5000, srv));
      if (dest) recordTeleport(m.sub, srv, dest.world, dest.x, dest.y, dest.z, dest.label, dest.targetUserId ?? null);
      return back("msg=" + encodeURIComponent(out.trim() || ("Ran: " + command)));
    } catch (e: any) {
      return back("err=" + encodeURIComponent("Command failed: " + (e?.message || e)));
    }
  });

  // ── Saved locations (per-user; created/edited from a world's command center) ──
  app.post("/worlds/:id/saveloc", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    if (!canAccess(w, m)) return redirect(c, "?err=" + encodeURIComponent("You don't have access to that world."));
    const form = await c.req.parseBody();
    const back = ccBack(w, form);
    const name = String(form.name ?? "").trim().slice(0, 40);
    if (!name) return c.redirect(`${back}?err=` + encodeURIComponent("Give the location a name."));
    try {
      saveLocation(m.sub, w.server, name, w.mv_world_name, +intArg(form.x), +intArg(form.y), +intArg(form.z));
      return c.redirect(`${back}?msg=` + encodeURIComponent(`Saved "${name}".`));
    } catch (e: any) {
      return c.redirect(`${back}?err=` + encodeURIComponent(e?.message || "Invalid coordinates."));
    }
  });
  app.post("/worlds/:id/saveloc/:locId/delete", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    deleteSavedLocation(m.sub, c.req.param("locId"));
    return c.redirect(`${ccBack(w, await c.req.parseBody())}?msg=` + encodeURIComponent("Deleted."));
  });
  app.post("/worlds/:id/saveloc/:locId", async (c) => {
    const m = await me(c); if (!m) return c.redirect("/login");
    const w = getWorld(c.req.param("id"));
    if (!w) return redirect(c, "?err=" + encodeURIComponent("World not found."));
    const form = await c.req.parseBody();
    const back = ccBack(w, form);
    const name = String(form.name ?? "").trim().slice(0, 40);
    const world = sanitizeWorldName(String(form.world ?? "")) || w.mv_world_name;
    if (!name) return c.redirect(`${back}?err=` + encodeURIComponent("Name can't be empty."));
    try {
      updateSavedLocation(m.sub, w.server, c.req.param("locId"), name, world, +intArg(form.x), +intArg(form.y), +intArg(form.z));
      return c.redirect(`${back}?msg=` + encodeURIComponent("Updated."));
    } catch (e: any) {
      return c.redirect(`${back}?err=` + encodeURIComponent(e?.message || "Invalid coordinates."));
    }
  });

  // Upload a vanilla world .zip (admin). Streams to disk, unzips, validates,
  // places it in the game data dir (owned by uid 1001), and mv-imports it.
  app.post("/worlds/upload", async (c) => {
    // Grab the body stream up front so every bail-out path below can drain it.
    // Caddy is already relaying client bytes to us as they arrive regardless of
    // what we do with them; sending a response while a large body is still mid-
    // flight and unread is the classic "upstream responds before the request
    // finishes" pattern that makes reverse proxies kill the connection with a
    // 5xx instead of just passing our response through. Confirmed reproducible
    // server-side (loopback, no client network involved): any early return here
    // with a large body still arriving unread 5xx'd 10/10 times.
    const body = c.req.raw.body;
    const drain = async () => {
      if (!body) return;
      try {
        const reader = body.getReader();
        for (;;) {
          const { done } = await reader.read();
          if (done) break;
        }
      } catch { /* client gave up mid-drain — nothing left to do */ }
    };
    const bail = async (q: string) => { await drain(); return redirect(c, q); };

    const m = await me(c);
    if (!m) { await drain(); return c.redirect("/login"); }
    // Any logged-in player may upload (private friends-only server).
    if (!isEnabled("18")) return bail("err=" + encodeURIComponent("World uploads go to the 1.8 server, which is retired."));
    const GAMEDATA = SERVERS["18"].gamedataDir;
    const MAX_UPLOAD = 400 * 1024 * 1024;
    // Raw-body upload, not multipart/form-data: Bun's FormData/multipart parser
    // is unreliable on large bodies — it drops the connection intermittently at
    // arbitrary points well under any configured size cap (matches known upstream
    // issues in oven-sh/bun's multipart handling). The client streams the file
    // directly as the request body instead; name/filename ride as query params.
    const nameRaw = String(c.req.query("name") ?? "").trim();
    const origFilename = String(c.req.query("filename") ?? "world.zip");
    const mv = sanitizeWorldName(nameRaw || origFilename.replace(/\.zip$/i, ""));
    if (!mv) return bail("?err=" + encodeURIComponent("Invalid world name."));
    if (RESERVED_MV_WORLDS.has(mv)) return bail("?err=" + encodeURIComponent("That name is reserved."));
    if (getWorldByMv(mv, "18")) return bail("?err=" + encodeURIComponent("A world with that name already exists."));
    const declaredSize = Number(c.req.header("content-length") ?? "0");
    if (declaredSize > MAX_UPLOAD) return bail("?err=" + encodeURIComponent("World too large (max 400MB)."));
    if (!body) return redirect(c, "?err=" + encodeURIComponent("No file uploaded."));
    // The client auto-retries the same name on a dropped connection; without this
    // gate a retry firing while the first attempt is still importing could race
    // it into the same destination folder (see uploadsInProgress above).
    if (uploadsInProgress.has(mv)) return bail("?err=" + encodeURIComponent("An upload for that name is already in progress — give it a minute."));
    uploadsInProgress.add(mv);

    const tmp = `/tmp/up-${Date.now()}-${Math.floor(Math.random() * 1e9)}`;
    try {
      await $`mkdir -p ${tmp}/x`.quiet();
      // Stream straight to disk (constant memory) instead of buffering the
      // whole body as a Blob/FormData field first.
      const writer = Bun.file(`${tmp}/w.zip`).writer();
      const reader = body.getReader();
      let received = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        received += value.byteLength;
        if (received > MAX_UPLOAD) {
          await reader.cancel().catch(() => {});
          await writer.end();
          await $`rm -rf ${tmp}`.quiet().nothrow();
          return redirect(c, "?err=" + encodeURIComponent("World too large (max 400MB)."));
        }
        writer.write(value);
      }
      await writer.end();
      const un = await $`unzip -qq -o ${tmp}/w.zip -d ${tmp}/x`.quiet().nothrow();
      if (un.exitCode !== 0) { await $`rm -rf ${tmp}`.quiet().nothrow(); return redirect(c, "?err=" + encodeURIComponent("Not a valid .zip archive.")); }
      const found = (await $`find ${tmp}/x -maxdepth 4 -name level.dat -printf ${"%h\\n"}`.quiet().nothrow().text()).trim().split("\n").filter(Boolean);
      if (!found.length) { await $`rm -rf ${tmp}`.quiet().nothrow(); return redirect(c, "?err=" + encodeURIComponent("No level.dat found — is this a Minecraft world .zip?")); }
      const root = found[0];
      const dest = `${GAMEDATA}/${mv}`;
      if (await Bun.file(`${dest}/level.dat`).exists()) { await $`rm -rf ${tmp}`.quiet().nothrow(); return redirect(c, "?err=" + encodeURIComponent("That world folder already exists on disk.")); }
      await $`mkdir -p ${dest}`.quiet();
      await $`cp -a ${root}/. ${dest}/`.quiet();
      await $`chown -R 1001:1001 ${dest}`.quiet().nothrow();
      await $`rm -rf ${tmp}`.quiet().nothrow();
      // Upload is a 1.8-server tool (1.12 world folder layout).
      await rcon(`mv import ${mv} normal`, 5000, "18");
      await provisionWorld(mv, m.username, "18");
      insertWorld({ id: randomUUID(), name: nameRaw || mv, mv_world_name: mv, owner_user_id: m.sub, world_type: "normal", seed: await fetchWorldSeed(mv, "18"), source: "upload-zip", status: "active", server: "18" });
      return redirect(c, "?msg=" + encodeURIComponent(`Uploaded & imported '${mv}'. (Overworld only; nether/end aren't auto-split.)`));
    } catch (e: any) {
      await $`rm -rf ${tmp}`.quiet().nothrow();
      return redirect(c, "?err=" + encodeURIComponent("Upload failed: " + (e?.message || e)));
    } finally {
      uploadsInProgress.delete(mv);
    }
  });

  // ── Chunked world upload (2026-11-30) ─────────────────────────────────────
  // The panel sits behind Cloudflare, which caps one request at 100 MB, so the
  // browser sends the .zip in 50 MB pieces (/worlds/upload/chunk) and then asks
  // for the import (/worlds/upload/finish). Java Edition worlds 1.2..current and
  // Eaglercraft vanilla exports; Paper upgrades them as Multiverse imports them.
  const UP_MAX = 1024 * 1024 * 1024;           // whole world .zip
  const UP_CHUNK_MAX = 52 * 1024 * 1024;       // one piece (client sends 50 MB)
  const UP_UNZIPPED_MAX = 4 * 1024 * 1024 * 1024;
  const upDir = (sub: string, id: string) => `/tmp/upc-${sub.replace(/[^A-Za-z0-9-]/g, "")}-${id}`;
  const okId = (id: string) => /^[a-f0-9]{16}$/.test(id);
  type UpJob = { state: "working"; step: string; at: number } | { state: "done"; redirect: string; at: number } | { state: "error"; error: string; at: number } | { ok: boolean; [k: string]: unknown };
  const upJobs = new Map<string, any>();
  setInterval(() => { const cut = Date.now() - 6 * 3600_000; for (const [k, j] of upJobs) if (j.at < cut) upJobs.delete(k); }, 3600_000);
  // Clear pieces of uploads abandoned more than two hours ago.
  setInterval(() => { void $`find /tmp -maxdepth 1 -name ${"upc-*"} -mmin +120 -exec rm -rf {} +`.quiet().nothrow(); }, 30 * 60 * 1000);

  app.post("/worlds/upload/chunk", async (c) => {
    const body = c.req.raw.body;
    const drain = async () => { if (!body) return; try { const r = body.getReader(); for (;;) { const { done } = await r.read(); if (done) break; } } catch { /* gone */ } };
    const fail = async (msg: string, code: 400 | 401 | 413 = 400) => { await drain(); return c.json({ ok: false, error: msg }, code); };
    const m = await me(c);
    if (!m) return fail("Sign in first.", 401);
    const id = String(c.req.query("id") ?? ""), i = Number(c.req.query("i")), n = Number(c.req.query("n"));
    if (!okId(id) || !Number.isInteger(i) || !Number.isInteger(n) || n < 1 || n > Math.ceil(UP_MAX / (50 * 1024 * 1024)) || i < 0 || i >= n) return fail("Bad upload piece.");
    if (!body) return fail("Empty piece.");
    const dir = upDir(m.sub, id);
    await $`mkdir -p ${dir}`.quiet();
    const part = `${dir}/part.${String(i).padStart(3, "0")}`;
    const writer = Bun.file(part + ".tmp").writer();
    const reader = body.getReader();
    let got = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      got += value.byteLength;
      if (got > UP_CHUNK_MAX) { await reader.cancel().catch(() => {}); await writer.end(); await $`rm -f ${part}.tmp`.quiet().nothrow(); return c.json({ ok: false, error: "Piece too large." }, 413); }
      writer.write(value);
    }
    await writer.end();
    await $`mv -f ${part}.tmp ${part}`.quiet();
    return c.json({ ok: true, got });
  });

  app.post("/worlds/upload/finish", async (c) => {
    const m = await me(c);
    if (!m) return c.json({ ok: false, error: "Sign in first." }, 401);
    const srv: ServerId = isEnabled("26") ? "26" : "18";
    const id = String(c.req.query("id") ?? ""), n = Number(c.req.query("n"));
    const nameRaw = String(c.req.query("name") ?? "").trim();
    const origFilename = String(c.req.query("filename") ?? "world.zip");
    const err = (msg: string) => c.json({ ok: false, error: msg }, 400);
    const fail = (msg: string) => ({ ok: false as const, error: msg });
    if (!okId(id) || !Number.isInteger(n) || n < 1) return err("Bad upload.");
    const dir = upDir(m.sub, id);
    const cleanup = () => $`rm -rf ${dir}`.quiet().nothrow();
    const displayName = cleanWorldDisplayName(nameRaw || origFilename.replace(/\.(zip|mcworld)$/i, ""));
    if (!displayName) { await cleanup(); return err("Pick a world name."); }
    if (ownerHasWorldNamed(m.sub, displayName)) { await cleanup(); return err(`You already have a world called '${displayName}'.`); }
    const newId = randomUUID();
    const mv = newWorldKey(newId); // permanent folder id; the display name can change later
    if (/\.mcworld$/i.test(origFilename)) { await cleanup(); return err("That's a Bedrock world (.mcworld). Only Java Edition and Eaglercraft worlds can be uploaded."); }
    if (RESERVED_MV_WORLDS.has(mv)) { await cleanup(); return err("That name is reserved."); }
    if (getWorldByMv(mv, srv)) { await cleanup(); return err("A world with that name already exists."); }
    if (!m.admin && ownedWorldCount(m.sub) >= PER_USER_WORLD_CAP) { await cleanup(); return err(`You've reached your limit of ${PER_USER_WORLD_CAP} worlds.`); }
    if (uploadsInProgress.has(mv)) return err("An upload for that name is already being imported. Give it a minute.");
    uploadsInProgress.add(mv);
    const key = `${m.sub}:${id}`;
    upJobs.set(key, { state: "working", step: "Joining the pieces…", at: Date.now() });
    const step = (t: string) => { const j = upJobs.get(key); if (j) j.step = t; };
    // Runs in the background: Cloudflare ends any request after 100 s, and a
    // big world can take longer to unpack and import. The page polls /status.
    const work = async (): Promise<{ ok: true; redirect: string } | { ok: false; error: string }> => {
    try {
      const parts: string[] = [];
      for (let i = 0; i < n; i++) {
        const p = `${dir}/part.${String(i).padStart(3, "0")}`;
        if (!(await Bun.file(p).exists())) return fail(`Piece ${i + 1} of ${n} is missing. Try the upload again.`);
        parts.push(p);
      }
      let total = 0;
      for (const p of parts) total += Bun.file(p).size;
      if (total > UP_MAX) { await cleanup(); return fail("World too large (max 1 GB)."); }
      step("Unpacking the world…");
      await $`cat ${parts} > ${dir}/w.zip`.quiet();
      await $`rm -f ${parts}`.quiet().nothrow();
      // Zip-bomb guard: total uncompressed size from the central directory.
      const info = (await $`unzip -Z -t ${dir}/w.zip`.quiet().nothrow().text()).trim();
      const unz = Number(/(\d+) bytes uncompressed/.exec(info)?.[1] ?? NaN);
      if (!Number.isFinite(unz)) { await cleanup(); return fail("Not a valid .zip archive."); }
      if (unz > UP_UNZIPPED_MAX) { await cleanup(); return fail("That world unpacks to more than 4 GB."); }
      await $`mkdir -p ${dir}/x`.quiet();
      const un = await $`unzip -qq -o ${dir}/w.zip -d ${dir}/x`.quiet().nothrow();
      await $`rm -f ${dir}/w.zip`.quiet().nothrow();
      if (un.exitCode !== 0) { await cleanup(); return fail("Not a valid .zip archive."); }
      const roots = (await $`find ${dir}/x -maxdepth 4 -name level.dat -printf ${"%h\\n"}`.quiet().nothrow().text()).trim().split("\n").filter(Boolean);
      if (!roots.length) {
        const bedrock = (await $`find ${dir}/x -maxdepth 3 -name levelname.txt`.quiet().nothrow().text()).trim()
          || (await $`find ${dir}/x -maxdepth 3 -type d -name db`.quiet().nothrow().text()).trim();
        await cleanup();
        return fail(bedrock ? "That looks like a Bedrock world. Only Java Edition and Eaglercraft worlds can be uploaded." : "No level.dat found. Is this a Minecraft world .zip?");
      }
      roots.sort((a, b) => a.length - b.length);
      const root = roots[0];
      // 26.x singleplayer saves keep the overworld under dimensions/minecraft/overworld/.
      const modern = `${root}/dimensions/minecraft/overworld`;
      if (!(await Bun.file(`${root}/region`).exists()) && (await $`test -d ${modern}/region`.quiet().nothrow()).exitCode === 0) {
        for (const sub of ["region", "entities", "poi", "data"]) await $`test -d ${modern}/${sub} && mv ${modern}/${sub} ${root}/${sub}`.quiet().nothrow();
      }
      const mca = (await $`find ${root}/region -maxdepth 1 -name ${"*.mca"}`.quiet().nothrow().text()).trim();
      if (!mca) {
        const mcr = (await $`find ${root}/region -maxdepth 1 -name ${"*.mcr"}`.quiet().nothrow().text()).trim();
        await cleanup();
        return fail(mcr ? "That world is from before Java 1.2 (old McRegion format), which can't be upgraded. Open it once in Java 1.2 or newer, then upload it again." : "That world has no terrain (no region files).");
      }
      // Refuse worlds saved by a newer Minecraft than the server runs.
      const dataVersion = async (f: string): Promise<number | null> => {
        try {
          const raw = Bun.gunzipSync(new Uint8Array(await Bun.file(f).arrayBuffer()));
          const key = new TextEncoder().encode("DataVersion");
          outer: for (let k = 3; k + key.length + 4 <= raw.length; k++) {
            if (raw[k - 3] !== 3 || raw[k - 2] !== 0 || raw[k - 1] !== key.length) continue;
            for (let q = 0; q < key.length; q++) if (raw[k + q] !== key[q]) continue outer;
            const o = k + key.length;
            return ((raw[o] << 24) | (raw[o + 1] << 16) | (raw[o + 2] << 8) | raw[o + 3]) >> 0;
          }
        } catch { /* unreadable */ }
        return null;
      };
      if (srv === "26") {
        const theirs = await dataVersion(`${root}/level.dat`);
        const ours = await dataVersion(`${SERVERS["26"].gamedataDir}/world/level.dat`);
        if (theirs !== null && ours !== null && theirs > ours) { await cleanup(); return fail("That world was saved by a newer Minecraft than this server runs, so it can't be loaded."); }
      }
      await $`rm -rf ${root}/playerdata ${root}/stats ${root}/advancements ${root}/session.lock ${root}/uid.dat`.quiet().nothrow();
      const dest = `${SERVERS[srv].gamedataDir}/${mv}`;
      if ((await $`test -e ${dest}`.quiet().nothrow()).exitCode === 0 || (await $`test -e ${worldDir(mv, srv)}`.quiet().nothrow()).exitCode === 0) {
        await cleanup(); return fail("A world folder with that name already exists on the server. Pick another name.");
      }
      step("Copying it onto the server…");
      await $`mkdir -p ${dest}`.quiet();
      await $`cp -a ${root}/. ${dest}/`.quiet();
      await $`chown -R 1001:1001 ${dest}`.quiet().nothrow();
      await cleanup();
      // Paper moves the folder into the save's dimension layout and upgrades it.
      step("Importing and upgrading it…");
      await rcon(`mv import ${mv} normal`, 120_000, srv).catch(() => "");
      let live = await liveWorldExists(mv, srv);
      for (let t = 0; !live && t < 12; t++) { await Bun.sleep(5000); live = await liveWorldExists(mv, srv); }
      if (!live) return fail("The server couldn't load that world. It may be damaged or from an unsupported version.");
      await provisionWorld(mv, m.username, srv);
      insertWorld({ id: newId, name: displayName, mv_world_name: mv, owner_user_id: m.sub, world_type: "normal", seed: await fetchWorldSeed(mv, srv), source: "upload-zip", status: "active", server: srv });
      await setWorldAlias(mv, displayName, srv).catch(() => {});
      return { ok: true as const, redirect: "/worlds?msg=" + encodeURIComponent(`Uploaded '${displayName}'. Its Overworld is ready; older worlds finish upgrading as you explore them.`) };
    } catch (e: any) {
      await cleanup();
      return fail("Upload failed: " + (e?.message || e));
    } finally {
      uploadsInProgress.delete(mv);
    }
    };
    void work().then((r) => upJobs.set(key, r.ok ? { state: "done", redirect: r.redirect, at: Date.now() } : { state: "error", error: r.error, at: Date.now() }));
    return c.json({ ok: true, pending: true });
  });

  app.get("/worlds/upload/status", async (c) => {
    const m = await me(c);
    if (!m) return c.json({ ok: false, error: "Sign in first." }, 401);
    const id = String(c.req.query("id") ?? "");
    const j = okId(id) ? upJobs.get(`${m.sub}:${id}`) : undefined;
    if (!j) return c.json({ state: "error", error: "That upload isn't known (the panel may have restarted). Try again." });
    return c.json(j);
  });
}
