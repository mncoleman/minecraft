// ── Plugins tab ──────────────────────────────────────────────────────────────
// What each game server runs and what players and Claude can do with it. The
// catalogue below is hand-written; which plugins are actually running comes
// from RCON `plugins` (cached 60s), and the lift list from Mythos `lift json`.
// The MCP `plugins` tool returns the same data, so every player's Claude knows
// what is available to build with.

import { worldLabel } from "./worlds.ts";
import type { Hono, Context } from "hono";
import { currentSession } from "./session.ts";
import { shell, esc, pageHead, panel, tiles } from "./layout.ts";
import { withItemNames } from "./packs.ts";
import { rcon, stripColor } from "./rcon.ts";
import { enabledServers, serverLabel, type ServerId } from "./servers.ts";

export interface PluginInfo {
  name: string;            // as RCON `plugins` lists it
  title: string;
  kind: "gameplay" | "building" | "vehicles" | "world" | "admin" | "plumbing";
  summary: string;
  players?: string[];      // how a player uses it in game
  claude?: string[];       // what Claude can do with it over MCP
  commands?: string[];
  features?: Array<{ title: string; text: string }>;  // shown as cards on the page
}

const CATALOG: Record<ServerId, PluginInfo[]> = {
  "26": [
    {
      name: "Mythos", title: "Mythos", kind: "gameplay",
      summary: "Our own plugin: Mistborn Allomancy, Lord of the Rings artefacts, the Auto-Drill, powered lifts, dragons, and hero gear with a jet you can fly.",
      players: [
        "Allomancy: press Become Mistborn on the Packs page, drink metal vials, then /burn to pick a metal. Steel pushes and iron pulls on nearby metal.",
        "Lord of the Rings items (Packs page): Sting glows near monsters and names them, the Phial of Galadriel toggles a light that follows you, the Palantir shows another player, the One Ring hides you but corrupts, the Elven Cloak hides you while sneaking.",
        "Auto-Drill: a dispenser that mines generator stone on a redstone pulse into a chest behind it (craft it; /mythos help).",
        "Lifts: right-click either iron door at a landing to call the car. Standing in the car, right-click for the floor panel, jump to go up a floor, sneak to go down one.",
        "Marvel (Items, Marvel): the {kestrel} carries a pilot and eight friends; the {stormmaul} and {comet_shield} can be thrown and come back; seven suits have their own powers.",
      ],
      claude: [
        "`portal` tool: turn an opening into a portal to anywhere in the same world or another world.",
        "`lift` tool: list lifts, call a car, or turn a shaft you built into a working lift (create / remove).",
        "`pet` tool with type `shadewing` or `emberwing`: a tamed, saddled dragon for the player, ready to ride.",
        "Players give themselves Mythos items on the Packs page.",
      ],
      commands: ["/burn", "/allomancy help", "/lotr list", "/lift", "/jet", "/hammer"],
      features: [
        { title: "Allomancy", text: "Become Mistborn on the Packs page, drink metal vials, then /burn a metal. Steel pushes and iron pulls on nearby metal." },
        { title: "Lord of the Rings", text: "Sting, the Phial (a light that follows you), the Palantir, the One Ring, the Elven Cloak and more, on the Packs page." },
        { title: "Auto-Drill", text: "A dispenser that mines generator stone on a redstone pulse into a chest behind it. Craft it; /mythos help." },
        { title: "Portals", text: "Ask Claude to build a doorway and make it a portal. Walk in and you come out at the place you chose, in this world or another one." },
        { title: "Lifts", text: "Right-click a landing's iron door to call the car. In the car: right-click for the floor panel, jump up one, sneak down one." },
        { title: "{kestrel}", text: "Right-click open ground with the kit to unpack it, then right-click the jet to fly. Friends can fly it too: right-click near the nose for the pilot's seat, further back for the bay. W flies where you look, jump climbs, sneak descends, sprint is full speed. Left-click guns, F homing missile. Sneak on the ground to get out, double-tap sneak to bail out. C or /jet cloak hides it from everyone else until it fires. /jet hover parks it in the air. Open the ramp in flight (/jet ramp) and double-tap sneak to jump out of the back; a chute opens near the ground. /jet pack packs it up." },
        { title: "Hero gear", text: "{stormmaul}: right-click throws, sneak + left-click lightning, sneak + right-click a blast that kills every mob within 10 blocks (not pets), F launches you (hold F or jump to fly), sneak + F puts it down where only its owner can lift it, F with empty hands (or /hammer) calls it back. {comet_shield}: right-click blocks, left-click the air throws it, off walls too. {grapple}: swing to walls. Suit cases: right-click to wear the whole suit." },
        { title: "Dragons", text: "Get a Shadewing or Emberwing Egg on the Packs page and right-click the ground to hatch your own dragon. Right-click it to ride; jump climbs, look to steer, left-click attacks (Shadewing fireballs, Emberwing fire breath), sneak on the ground to get off. Sneak + right-click to make it sit and stay; blow a goat horn (or /dragon beckon) to call it to you. Put a harness on it to carry a friend behind you. When you fight on foot it joins in with its fireballs or breath. Accept the server pack when you join so you can see it." },
      ],
    },
    {
      name: "ClaudeBuild", title: "Claude Build", kind: "building",
      summary: "The loopback API Claude builds through: scan, batched block placement with undo, rail planning, and Claude's in-game avatar.",
      claude: ["`scan`, `build`, `undo`, `job_status`, `plan_rail`, `build_rail`, `avatar`, `container`, `sign`, `portal`."],
    },
    {
      name: "QualityArmory", title: "QualityArmory", kind: "gameplay",
      summary: "Guns, ammo, grenades and armor with a resource pack.",
      players: ["Give yourself items on the Packs page. Left-click shoots, right-click or F reloads, sneak aims. /qa craft opens the list in game."],
    },
    {
      name: "Windfarer", title: "Windfarer", kind: "vehicles",
      summary: "Movecraft-style crafts built from blocks: airships, airskiffs, sea ships, vehicles, turrets and block elevators.",
      players: ["Build the craft, put a sign on it with the craft type on the first line (Airskiff, Airship, Seaship, Vehicle, Turret, Elevator), right-click the sign to pilot with a stick. /release lets go."],
      claude: ["Claude can build the craft's hull and the sign with `build` and `sign`; a player pilots it."],
    },
    {
      name: "BlockShips", title: "BlockShips", kind: "vehicles",
      summary: "Rideable display-entity ships with collision that stay where you park them.",
      players: ["Ships come as kits: /blockships help in game."],
    },
    {
      name: "mech", title: "Mechanism", kind: "building",
      summary: "Rotating mechanisms, glue and mechanical minecarts (content lives in DefCoreLib).",
    },
    { name: "DefCoreLib", title: "DefCoreLib", kind: "plumbing", summary: "Shared library for Mechanism and BlockShips." },
    { name: "Multiverse-Core", title: "Multiverse", kind: "world", summary: "Every world on the server (create, hop, per-world rules).", claude: ["`list_worlds`, `create_world`, `hop`."] },
    { name: "Multiverse-NetherPortals", title: "Multiverse Nether Portals", kind: "world", summary: "Nether and End portals linked per world." },
    { name: "BlueMap", title: "BlueMap", kind: "world", summary: "3D web map of the worlds; it renders the panel's Map tab terrain.", claude: ["`map` keeps the Map tab's features current."] },
    { name: "Chunky", title: "Chunky", kind: "admin", summary: "Pre-generates world chunks (owner only)." },
    { name: "WorldEdit", title: "WorldEdit", kind: "admin", summary: "Large edits (owner only). Claude uses `build` instead, which keeps an undo journal." },
    { name: "WorldGuard", title: "WorldGuard", kind: "admin", summary: "Protected regions (owner only)." },
    { name: "LuckPerms", title: "LuckPerms", kind: "admin", summary: "Permissions." },
    { name: "EaglercraftXServer", title: "EaglercraftX", kind: "plumbing", summary: "Lets the browser client connect." },
    { name: "EaglerJwtAuth", title: "Eagler login", kind: "plumbing", summary: "Signs you in from the panel and locks your in-game name." },
    { name: "ViaVersion", title: "ViaVersion", kind: "plumbing", summary: "Lets other client versions connect." },
    { name: "ViaBackwards", title: "ViaBackwards", kind: "plumbing", summary: "Lets older clients connect." },
    { name: "packetevents", title: "packetevents", kind: "plumbing", summary: "Packet library used by other plugins." },
  ],
  "18": [
    { name: "ClaudeBuild", title: "Claude Build", kind: "building", summary: "Claude's build API on the 1.8 server.", claude: ["`scan`, `build`, `undo`, rails, `avatar`."] },
    { name: "Multiverse-Core", title: "Multiverse", kind: "world", summary: "Every world on the server." },
  ],
};

const KIND_ORDER: PluginInfo["kind"][] = ["gameplay", "building", "vehicles", "world", "admin", "plumbing"];
const KIND_LABEL: Record<PluginInfo["kind"], string> = {
  gameplay: "Gameplay", building: "Building", vehicles: "Vehicles", world: "Worlds & maps", admin: "Admin tools", plumbing: "Behind the scenes",
};

let liveCache: Partial<Record<ServerId, { at: number; names: string[] | null }>> = {};
async function livePlugins(srv: ServerId): Promise<string[] | null> {
  const c = liveCache[srv];
  if (c && Date.now() - c.at < 60_000) return c.names;
  let names: string[] | null = null;
  try {
    const out = stripColor(await rcon("plugins", 5000, srv));
    names = out.split("\n").filter((l) => /^\s*-|,/.test(l) && !/Plugins \(/.test(l))
      .flatMap((l) => l.replace(/^\s*-\s*/, "").split(",")).map((n) => n.replace(/[*\s]/g, "")).filter(Boolean);
  } catch { names = null; }
  liveCache[srv] = { at: Date.now(), names };
  return names;
}

export interface LiftInfo { id: string; name: string; world: string; custom: boolean; at: string; moving: boolean; stops: Array<{ y: number; name: string }> }
export async function listLifts(): Promise<LiftInfo[] | null> {
  try {
    const out = stripColor(await rcon("lift json", 5000, "26"));
    const i = out.indexOf("LIFTS ");
    return i >= 0 ? JSON.parse(out.slice(i + 6).trim()) : null;
  } catch { return null; }
}

/** Catalogue + live state for one server (used by the page and the MCP tool). */
export async function pluginsFor(srv: ServerId): Promise<{ server: string; running: boolean; plugins: Array<PluginInfo & { installed: boolean | null }>; other: string[] }> {
  const live = await livePlugins(srv);
  const known = await withItemNames(CATALOG[srv] ?? []);   // {item_id} becomes the item's current name
  const plugins = known.map((p) => ({ ...p, installed: live ? live.some((n) => n.toLowerCase() === p.name.toLowerCase()) : null }));
  const other = live ? live.filter((n) => !known.some((p) => p.name.toLowerCase() === n.toLowerCase())) : [];
  return { server: serverLabel(srv), running: live !== null, plugins, other };
}

const CSS = `<style>
.pl-feat{display:grid;grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:.75rem;margin:.2rem 0 .4rem}
.pl-feat .card p{margin:.35rem 0 0}
.pl-rows{display:flex;flex-direction:column}
.pl-row{display:grid;grid-template-columns:minmax(12rem,1.1fr) 1.4fr 1.1fr;gap:1.25rem;padding:.9rem 0;border-top:1px solid var(--line,#2a2f36)}
.pl-row:first-child{border-top:0}
.pl-row h4{margin:0 0 .25rem;font-size:1rem}
.pl-row p{margin:0}
.pl-row ul{margin:0;padding-left:1.1rem}
.pl-row .lbl{font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;opacity:.6;margin-bottom:.25rem}
.pl-kind{font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;opacity:.6}
.pl-chips{display:flex;flex-wrap:wrap;gap:.4rem}
.pl-chips span{border:1px solid var(--line,#2a2f36);border-radius:999px;padding:.15rem .6rem;font-size:.85rem}
@media (max-width:900px){.pl-row{grid-template-columns:1fr;gap:.5rem}}
</style>`;

const md = (x: string) => esc(x).replace(/`([^`]+)`/g, "<code>$1</code>");
const ul = (xs?: string[]) => xs?.length ? `<ul>${xs.map((x) => `<li>${md(x)}</li>`).join("")}</ul>` : `<p class="hint">-</p>`;

function row(p: PluginInfo & { installed: boolean | null }): string {
  const cmds = p.commands?.length ? `<p class="hint" style="margin-top:.4rem">${p.commands.map((c) => `<code>${esc(c)}</code>`).join(" ")}</p>` : "";
  return `<div class="pl-row">
  <div><div class="pl-kind">${KIND_LABEL[p.kind]}</div><h4>${esc(p.title)}</h4><p>${md(p.summary)}</p>${cmds}</div>
  <div><div class="lbl">In game</div>${p.features?.length ? `<p class="hint">See the features above.</p>` : ul(p.players)}</div>
  <div><div class="lbl">With Claude</div>${ul(p.claude)}</div>
</div>`;
}

async function pluginsPage(m: { username: string; admin: boolean }): Promise<string> {
  const parts: string[] = [];
  let running = 0;
  const lifts = enabledServers().includes("26") ? await listLifts() : null;
  for (const srv of enabledServers()) {
    const d = await pluginsFor(srv);
    const live = d.plugins.filter((p) => p.installed !== false);
    running += live.length + d.other.length;
    const featured = live.flatMap((p) => p.features ?? []);
    const main = live.filter((p) => p.kind !== "admin" && p.kind !== "plumbing");
    const quiet = [...live.filter((p) => p.kind === "admin" || p.kind === "plumbing").map((p) => `<span title="${esc(p.summary)}">${esc(p.title)}</span>`), ...d.other.map((n) => `<span>${esc(n)}</span>`)];
    let inner = d.running ? "" : `<p class="hint">The server didn't answer, so this is the catalogue, not a live list.</p>`;
    if (featured.length) inner += `<div class="pl-feat">${featured.map((f) => `<div class="card"><b>${esc(f.title)}</b><p>${md(f.text)}</p></div>`).join("")}</div>`;
    parts.push(panel(`${esc(d.server)} server`, inner + `<div class="pl-rows">${main.map(row).join("")}</div>`));
    if (quiet.length) parts.push(panel("Admin tools and behind the scenes", `<div class="pl-chips">${quiet.join("")}</div><p class="hint" style="margin-top:.5rem">Hover a name for what it does.</p>`));
  }
  if (lifts) {
    const rows = lifts.map((l) => `<tr><td><b>${esc(l.name)}</b></td><td>${esc(worldLabel(l.world, "26"))}</td><td>${l.stops.length}</td><td>${esc(l.at)}${l.moving ? " (moving)" : ""}</td></tr>`).join("");
    parts.splice(1, 0, panel("Lifts", rows
      ? `<table><thead><tr><th>Lift</th><th>World</th><th>Stops</th><th>Car is at</th></tr></thead><tbody>${rows}</tbody></table>
<p class="hint" style="margin-top:.6rem">Ask your Claude to add a lift to something you built: it builds the shaft and iron doors, then registers it with its <code>lift</code> tool.</p>`
      : `<p class="hint">No lifts yet. Ask your Claude to build one: it builds the shaft and doors, then registers it with its <code>lift</code> tool.</p>`));
  }
  const body = CSS + pageHead({ eyebrow: "Server", title: "Plugins", sub: "What each server runs and how to use it in game." })
    + tiles([{ k: "Plugins running", v: running }, { k: "Lifts", v: lifts?.length ?? 0 }])
    + parts.join("");
  return shell({ title: "Plugins", active: "plugins", username: m.username, admin: m.admin, body, wide: true });
}

export function mountPlugins(app: Hono): void {
  app.get("/plugins", async (c: Context) => {
    const s = await currentSession(c);
    if (!s) return c.redirect("/login");
    return c.html(await pluginsPage({ username: s.username, admin: !!s.admin }));
  });
}
