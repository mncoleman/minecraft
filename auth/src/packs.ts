// ── Custom Packs tab (26 only) ───────────────────────────────────────────────
// Browse the content plugins on the 26 server and give yourself their items.
//
//   QualityArmory  guns, ammo, grenades/misc, armor. Read straight from the
//                  plugin's yml files on the shared game-data mount (read-only:
//                  this page never writes into the game data directory).
//   BlockShips / Windfarer  vehicles built from blocks; no items to give, so
//                  they get a short how-to card.
//   Mythos         Mistborn Allomancy vials and Lord of the Rings artefacts
//                  (`mythos give <id> <player> <n>`), plus a "Become Mistborn"
//                  button (`allomancy grant <player> mistborn`, owner's call
//                  2026-12-11: everyone may have the powers).
//
// Give: any logged-in player (owner's call, 2026-11-20) who is online on 26 can
// give THEMSELVES an item. The player name always comes from the session, the
// item must exactly match a name scanned from disk, and the amount is clamped.
// Everything goes through RCON (`qa give <item> <player> [amount]`).

import type { Hono, Context } from "hono";
import { readdir, readFile } from "node:fs/promises";
import { currentSession, rateLimited } from "./session.ts";
import { shell, esc, pageHead, panel, tiles, subtabs } from "./layout.ts";
import { rcon, stripColor } from "./rcon.ts";
import { SERVERS, isEnabled, multiServer, theServer } from "./servers.ts";
import { serverOfPlayer } from "./presence.ts";
import { config } from "./config.ts";

const QA_DIR = () => `${SERVERS["26"].gamedataDir}/plugins/QualityArmory`;
const PACK_URL = () => `${config.publicBaseUrl}/26/packs/qualityarmory.zip`;
const SAFE_NAME = /^[A-Za-z0-9_.-]{1,48}$/;

type Kind = "gun" | "ammo" | "misc" | "armor" | "mythos";
interface Item {
  name: string;        // QualityArmory item id (what `qa give` takes)
  label: string;       // display name, colour codes stripped
  kind: Kind;
  group: string;       // section heading
  tags: string[];      // e.g. "Full-auto", "Suppressed", "9mm"
  stat: string;        // one-line stats
}

// weapontype → section, in display order.
const GUN_GROUPS: Array<[string, string]> = [
  ["PISTOL", "Hand guns"],
  ["SMG", "SMGs"],
  ["RIFLE", "Rifles"],
  ["SNIPER", "Snipers"],
  ["SHOTGUN", "Shotguns"],
  ["BIG_GUN", "Heavy"],
  ["RPG", "Launchers"],
  ["FLAMER", "Flamethrower"],
  ["LAZER", "Energy weapons"],
];
const OTHER_GROUPS = ["Ammo", "Grenades & gear", "Armor"];

/** Top-level `key: value` scalars from a QualityArmory yml (enough for listing). */
function scalars(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const m = /^([A-Za-z_][\w-]*):\s*(.*?)\s*$/.exec(line);
    if (!m || m[2] === "") continue;
    out[m[1]] = m[2].replace(/^'(.*)'$/, "$1").replace(/^"(.*)"$/, "$1");
  }
  return out;
}
const cleanLabel = (s: string) => s.replace(/[&§][0-9a-fk-orx]/gi, "").trim();

async function readKind(sub: string, kind: Kind): Promise<Item[]> {
  let files: string[] = [];
  try { files = (await readdir(`${QA_DIR()}/${sub}`)).filter((f) => f.endsWith(".yml")); } catch { return []; }
  const items: Item[] = [];
  for (const f of files) {
    let y: Record<string, string>;
    try { y = scalars(await readFile(`${QA_DIR()}/${sub}/${f}`, "utf8")); } catch { continue; }
    const name = y.name;
    if (!name || !SAFE_NAME.test(name) || y.invalid === "true" || /debug/i.test(name)) continue;
    const label = cleanLabel(y.displayname || name) || name;
    if (kind === "gun") {
      const type = (y.weapontype || "").toUpperCase();
      const group = GUN_GROUPS.find(([t]) => t === type)?.[1] ?? "Other guns";
      const tags: string[] = [];
      if (y.isAutomatic === "true") tags.push("Full-auto");
      if (/silenc|suppress/i.test(y.weaponsounds || "") || /silenc|suppress/i.test(name) || /(^|[^a-z])m4a1s$/i.test(name)) tags.push("Suppressed");
      if (y.ammotype) tags.push(y.ammotype);
      const stat = [y.damage && `${y.damage} dmg`, y.maxbullets && `${y.maxbullets} rounds`].filter(Boolean).join(" · ");
      items.push({ name, label, kind, group, tags, stat });
    } else if (kind === "ammo") {
      items.push({ name, label, kind, group: "Ammo", tags: [], stat: y.maxItemStack ? `stack ${y.maxItemStack}` : "" });
    } else if (kind === "misc") {
      items.push({ name, label, kind, group: "Grenades & gear", tags: y.MiscType ? [cleanLabel(y.MiscType).toLowerCase().replace(/_/g, " ")] : [], stat: "" });
    } else {
      items.push({ name, label, kind, group: "Armor", tags: [], stat: "" });
    }
  }
  return items;
}

// Mythos items (ids from mythos-plugin-26 Items.java; keep in sync when items are added).
const MYTHOS_GROUPS = ["Mistborn: metal vials", "Mistborn: gear", "Lord of the Rings", "Creatures", "Heroes: jet, gear and suits"];
const METALS: Array<[string, string]> = [
  ["iron", "Pull on nearby metal"], ["steel", "Push on nearby metal"], ["tin", "Night vision, senses mobs"],
  ["pewter", "Strength, speed, jump, resistance"], ["zinc", "Riot: mobs turn on each other"], ["brass", "Soothe: mobs calm and slow"],
  ["copper", "Hides your allomancy"], ["bronze", "Senses other allomancers"], ["gold", "See where you last died"],
  ["atium", "Resistance V and shadows of the future"],
];
const MYTHOS: Item[] = [
  ...METALS.map(([m, d]) => ({ name: `mythos:vial_${m}`, label: `${m[0].toUpperCase()}${m.slice(1)} vial`, kind: "mythos" as Kind, group: MYTHOS_GROUPS[0], tags: m === "atium" ? ["Rare"] : [], stat: d })),
  ...([
    ["metal_vial_case", "Metal Vial Case", "Right-click to open the burn menu"],
    ["coin", "Coin", "Throw it, then steelpush it"],
    ["lerasium_bead", "Lerasium Bead", "Eat it to become Mistborn"],
  ] as const).map(([id, l, d]) => ({ name: `mythos:${id}`, label: l, kind: "mythos" as Kind, group: MYTHOS_GROUPS[1], tags: [], stat: d })),
  ...([
    ["sting", "Sting", "Glows blue when orcs are near"], ["anduril", "Andúril", "Flame of the West"], ["glamdring", "Glamdring", "Gandalf's sword"],
    ["mithril_shirt", "Mithril Shirt", "Light, unbreakable, strong as diamond"], ["elven_cloak", "Elven Cloak", "Sneak while wearing it to vanish"],
    ["phial", "Phial of Galadriel", "Right-click to toggle a light that follows you"], ["palantir", "Palantír", "Right-click to see where a player is"],
    ["one_ring", "The One Ring", "Offhand: invisible, ignored by monsters. It corrupts."], ["lembas", "Lembas", "One bite fills you"],
    ["miruvor", "Miruvor", "Regeneration"], ["dwarven_pickaxe", "Dwarven Pickaxe", "Haste while held"],
    ["elven_bow", "Elven Bow", "Power III, Infinity, unbreakable"], ["athelas", "Athelas", "Heals and cleanses"],
  ] as const).map(([id, l, d]) => ({ name: `mythos:${id}`, label: l, kind: "mythos" as Kind, group: MYTHOS_GROUPS[2], tags: [], stat: d })),
  { name: "mythos:shadewing_egg", label: "Shadewing Egg", kind: "mythos" as Kind, group: MYTHOS_GROUPS[3], tags: ["Rideable"],
    stat: "Hatch your own night dragon (right-click the ground). Right-click to ride, jump climbs, look steers, left-click shoots fireballs. Sneak on the ground to get off." },
  { name: "mythos:emberwing_egg", label: "Emberwing Egg", kind: "mythos" as Kind, group: MYTHOS_GROUPS[3], tags: ["Rideable", "Fire"],
    stat: "Hatch your own red fire dragon. Rides like the Shadewing; left-click breathes fire. Sneak on the ground to get off." },
  ...([
    ["kestrel", "Kestrel", "Your own stealth jet: right-click open ground to unpack it, right-click it to fly. Eight friends can sit in the bay. Left-click guns, F homing missile, /kestrel pack to pack it up.", ["Rideable", "Flies"]],
    ["stormmaul", "Stormmaul", "Right-click throws it and it comes back. Sneak + right-click calls lightning, F launches you, sneak + F puts it down, F with empty hands calls it back from anywhere.", []],
    ["comet_shield", "Comet Shield", "Right-click blocks. Left-click the air to throw it: it bounces between foes and returns.", []],
    ["grapple", "Grapple Launcher", "Right-click a wall to swing to it, or a mob to reel it in.", []],
    ["suit_skywright", "Skywright Suit", "Fly (double-tap jump), fireproof; empty-hand left-click fires a pulse bolt", ["Flies"]],
    ["suit_vanguard", "Vanguard Suit", "Faster, tougher, jumps higher", []],
    ["suit_tempest", "Tempest Suit", "Stronger and tougher; lightning never hurts you", []],
    ["suit_gecko", "Gecko Suit", "Climb walls, jump high, no fall damage", []],
    ["suit_duskfox", "Duskfox Suit", "Very fast, strong, sees in the dark, no fall damage", []],
  ] as Array<[string, string, string, string[]]>).map(([id, l, d, tags]) => ({ name: `mythos:${id}`, label: l, kind: "mythos" as Kind, group: MYTHOS_GROUPS[4], tags, stat: d })),
];
const mythosMax = (name: string) => (/vial_|coin/.test(name) && !/atium/.test(name) ? 16 : 1);

let cache: { at: number; items: Item[] } = { at: 0, items: [] };
async function allItems(): Promise<Item[]> {
  if (Date.now() - cache.at < 60_000) return cache.items;
  const lists = await Promise.all([
    readKind("newGuns", "gun"), readKind("ammo", "ammo"), readKind("misc", "misc"), readKind("armor", "armor"),
  ]);
  const items = lists.flat().sort((a, b) => a.label.localeCompare(b.label));
  cache = { at: Date.now(), items };
  return items;
}

// Non-ammo gives are one RCON call each, so keep those small.
const maxAmount = (k: Kind, name = "") => (k === "mythos" ? mythosMax(name) : k === "ammo" ? 256 : k === "gun" ? 3 : 8);

// ── page ─────────────────────────────────────────────────────────────────────
function itemCard(it: Item): string {
  const max = maxAmount(it.kind, it.name);
  const def = it.kind === "ammo" ? 64 : 1;
  const tags = it.tags.map((t) => `<span class="badge${t === "Full-auto" || t === "Suppressed" ? " badge-owner" : " badge-muted"}">${esc(t)}</span>`).join(" ");
  return `<div class="card pk-item" data-q="${esc((it.label + " " + it.name + " " + it.tags.join(" ") + " " + it.group + " " + (it.stat ?? "")).toLowerCase())}">
  ${it.kind === "mythos" ? "" : `<img class="pk-icon" src="/26/packs/icons/${encodeURIComponent(it.name)}.png" alt="" loading="lazy" width="96" height="96" onerror="this.style.visibility='hidden'" />`}
  <div class="pk-top"><b>${esc(it.label)}</b> <code>${esc(it.name.replace(/^mythos:/, ""))}</code></div>
  ${tags || it.stat ? `<div class="pk-meta">${tags}${it.stat ? ` <span class="hint">${esc(it.stat)}</span>` : ""}</div>` : ""}
  <form class="pk-give" data-item="${esc(it.name)}">
    <input type="number" name="amount" min="1" max="${max}" value="${def}" aria-label="Amount" />
    <button type="submit">Give</button>
  </form>
</div>`;
}

const PAGE_CSS = `<style>
.pk-item{display:flex;flex-direction:column;gap:.35rem;padding:.75rem .85rem}
.pk-icon{display:block;margin:0 auto;width:96px;height:96px;image-rendering:auto}
.pk-top code{font-size:.72rem;color:var(--dim)}
.pk-meta{display:flex;gap:.3rem;flex-wrap:wrap;align-items:center}
.pk-give{display:flex;gap:.4rem;margin-top:auto}
.pk-give input{width:4.5rem}
.pk-give button{flex:1}
.pk-grid{grid-template-columns:repeat(auto-fill,minmax(210px,1fr))}
.pk-nav{position:sticky;top:0;z-index:20;margin:.6rem 0 1rem;padding:.6rem .75rem;background:rgba(10,12,16,.94);backdrop-filter:blur(6px);border:1px solid var(--line);border-radius:12px}
.pk-nav input{width:100%;box-sizing:border-box;margin-bottom:.5rem}
.pk-rows{display:flex;flex-direction:column;gap:.3rem}
.pk-row{display:flex;flex-wrap:wrap;gap:.35rem;align-items:center}
.pk-area{flex:0 0 7.5rem;font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em;color:var(--dim);text-decoration:none}
.pk-chip{flex:0 0 auto;font-size:.8rem;padding:.2rem .6rem;border:1px solid var(--line2);border-radius:999px;color:var(--text);text-decoration:none;background:var(--panel2)}
.pk-chip span{color:var(--dim);font-size:.72rem;margin-left:.15rem}
.pk-chip:hover{border-color:var(--accent-b)}
.pk-chip.on{background:var(--accent-d);border-color:var(--accent);color:#fff}.pk-chip.on span{color:#d8f5e4}
.pk-chip.off{opacity:.35}
.pk-areablock{scroll-margin-top:13rem;margin-bottom:1.6rem}
.pk-areablock>h2{margin:1.4rem 0 .5rem;padding-bottom:.3rem;border-bottom:1px solid var(--line)}
.pk-help{padding:.6rem .85rem;margin-bottom:.6rem}.pk-help summary{cursor:pointer;font-weight:600}
.pk-sect{scroll-margin-top:13rem}
@media (max-width:700px){.pk-area{flex-basis:5.2rem}.pk-areablock,.pk-sect{scroll-margin-top:14rem}}
#pk-toast{position:fixed;right:1rem;bottom:1rem;z-index:50;max-width:min(26rem,90vw);display:none}
.pk-sect h3{margin:1rem 0 .3rem}
</style>`;

const PAGE_JS = `<script>(function(){
var q=document.getElementById("pk-q"),toast=document.getElementById("pk-toast"),t;
function show(msg,ok){toast.textContent=msg;toast.className="flash"+(ok?"":" flash-err");toast.style.display="block";clearTimeout(t);t=setTimeout(function(){toast.style.display="none"},4500);}
if(q)q.addEventListener("input",function(){var v=q.value.trim().toLowerCase();
  document.querySelectorAll(".pk-item").forEach(function(el){el.style.display=!v||el.dataset.q.indexOf(v)>=0?"":"none"});
  var shown=0;document.querySelectorAll(".pk-sect").forEach(function(s){var any=[].some.call(s.querySelectorAll(".pk-item"),function(el){return el.style.display!=="none"});s.style.display=any?"":"none";if(any)shown++;
    var c=document.querySelector('.pk-chip[data-sect="'+s.id+'"]');if(c)c.classList.toggle("off",!any);});
  document.querySelectorAll(".pk-areablock").forEach(function(a){if(a.id==="pk-area-vehicles"){a.style.display=v?"none":"";return}a.style.display=[].some.call(a.querySelectorAll(".pk-sect"),function(s){return s.style.display!=="none"})?"":"none"});
  var none=document.getElementById("pk-none");if(none)none.style.display=v&&!shown?"":"none";});
var navEl=document.querySelector(".pk-nav");
function jump(id,smooth){var el=document.getElementById(id);if(!el)return;var y=el.getBoundingClientRect().top+window.scrollY-(navEl?navEl.offsetHeight:0)-16;window.scrollTo({top:y,behavior:smooth?"smooth":"auto"});}
document.querySelectorAll(".pk-nav a").forEach(function(a){a.addEventListener("click",function(e){e.preventDefault();var id=a.getAttribute("href").slice(1);history.replaceState(null,"","#"+id);jump(id,true);});});
if(location.hash)window.addEventListener("load",function(){jump(location.hash.slice(1),false)});
var chips={};document.querySelectorAll(".pk-chip").forEach(function(c){chips[c.dataset.sect]=c});
if("IntersectionObserver" in window){var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){for(var k in chips)chips[k].classList.remove("on");var c=chips[e.target.id];if(c){c.classList.add("on");c.scrollIntoView({block:"nearest",inline:"nearest"})}}})},{rootMargin:"-40% 0px -55% 0px"});
  document.querySelectorAll(".pk-sect,#pk-area-vehicles").forEach(function(s){io.observe(s)});}
var mb=document.getElementById("pk-mistborn");if(mb)mb.addEventListener("click",function(){mb.disabled=true;
  fetch("/packs/mistborn",{method:"POST",credentials:"same-origin"}).then(function(r){return r.json()}).then(function(j){show(j.message||(j.ok?"Done":"Failed"),j.ok)})
  .catch(function(){show("Couldn't reach the panel. Try again.",false)}).finally(function(){mb.disabled=false});});
document.querySelectorAll(".pk-give").forEach(function(f){f.addEventListener("submit",function(e){e.preventDefault();
  var b=f.querySelector("button");b.disabled=true;
  var body=new URLSearchParams({item:f.dataset.item,amount:f.amount.value});
  fetch("/packs/give",{method:"POST",body:body,credentials:"same-origin"}).then(function(r){return r.json()}).then(function(j){show(j.message||(j.ok?"Done":"Failed"),j.ok)})
  .catch(function(){show("Couldn't reach the panel. Try again.",false)}).finally(function(){b.disabled=false});});});
})();</script>`;

async function packsPage(m: { username: string; admin: boolean }, online26: boolean, viewQ?: string): Promise<string> {
  const items = await allItems();
  const guns = items.filter((i) => i.kind === "gun");
  const all = [...items, ...MYTHOS];
  const slug = (g: string) => "pk-" + g.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/-$/, "");
  const count = (g: string) => all.filter((i) => i.group === g).length;
  const section = (g: string) => {
    const list = all.filter((i) => i.group === g);
    if (!list.length) return "";
    return `<section class="pk-sect" id="${slug(g)}"><h3>${esc(g)} <span class="hint">${list.length}</span></h3><div class="grid pk-grid">${list.map(itemCard).join("")}</div></section>`;
  };
  const gunGroups = [...GUN_GROUPS.map(([, g]) => g), "Other guns"].filter(count);
  const gearGroups = OTHER_GROUPS.filter(count);
  const mythGroups = MYTHOS_GROUPS.filter(count);
  // Areas: one sticky nav row each; chips jump to a section.
  const areas: Array<{ id: string; view: string; short: string; title: string; groups: string[]; help: string }> = [];

  const status = online26
    ? `<span class="badge">You're in the game: items go straight into your inventory</span>`
    : `<span class="badge badge-muted">Join ${theServer("26")} to give yourself items</span>`;

  const qaHelp = `<p style="margin:.2rem 0">Pick an item below and press <b>Give</b>; it lands in your inventory in the game.
In game: <b>left-click</b> to shoot, <b>right-click</b> or <b>F</b> to reload, and <b>sneak</b> to aim down the sights.
Guns need matching ammo in your inventory. In-game, <code>/qa craft</code> opens the same list as a menu.</p>
<p class="hint" style="margin:.4rem 0 0">Gun models and sounds come from a resource pack the server offers when you join: accept it.
If you said no, rejoin and accept, or download it: <a href="${esc(PACK_URL())}">qualityarmory.zip</a>.</p>`;

  const vehicles = `<div class="grid">
<div class="card"><b>BlockShips</b> <span class="hint">ships &amp; airships</span>
<p style="margin:.4rem 0 0">Rideable ships with collision that stay where you park them. They come as ship kits: run <code>/blockships help</code> in game.</p></div>
<div class="card"><b>Windfarer</b> <span class="hint">planes &amp; airships you build</span>
<p style="margin:.4rem 0 0">Build your craft from blocks, put a <b>sign</b> on it with the craft type on the first line (e.g. <code>Airskiff</code> or <code>Airship</code>), then right-click the sign to pilot it. <code>/release</code> lets go.</p></div>
</div>`;

  const mythosHelp = `<p style="margin:.2rem 0"><b>Mistborn powers.</b> Press <b>Become Mistborn</b> (you need to be in the game), then give yourself some metal vials below.
Drink a vial to fill that metal, then type <code>/burn</code> to pick a metal to burn (or right-click a <b>Metal Vial Case</b>). <code>/burn off</code> stops.
Steel pushes and iron pulls on nearby metal (look at it while burning); <code>/allomancy help</code> explains every metal and <code>/allomancy recipes</code> shows how to craft vials.</p>
<p style="margin:.4rem 0 .6rem"><b>Lord of the Rings.</b> Artefacts with their own powers: give one to yourself and hover it in game to read what it does. <code>/lotr list</code> lists them.</p>
<p style="margin:.4rem 0 .6rem"><b>Heroes.</b> The <b>Kestrel</b> is a jet you fly with up to eight friends in the bay. A <b>suit</b> comes in a case: right-click it to put the whole suit on; its powers need all four pieces. Accept the server pack when you join so you can see them.</p>
<button id="pk-mistborn" type="button">Become Mistborn</button>`;

  areas.push(
    { id: "pk-area-mythos", view: "magic", short: "Magic &amp; Legends", title: "Magic &amp; legends: Mistborn, Middle-earth, dragons &amp; heroes", groups: mythGroups, help: mythosHelp },
    { id: "pk-area-guns", view: "guns", short: "Guns", title: "Guns", groups: gunGroups, help: qaHelp },
    { id: "pk-area-gear", view: "gear", short: "Gear", title: "Ammo, gear &amp; armor", groups: gearGroups, help: "" },
  );
  const chip = (g: string) => `<a class="pk-chip" href="#${slug(g)}" data-sect="${slug(g)}">${esc(g)} <span>${count(g)}</span></a>`;
  // Sub-tabs: one view per area (bookmarkable ?view=), search and section chips inside the view.
  const views = [
    ...areas.filter((a) => a.groups.length).map((a) => ({ id: a.view, label: a.short, count: a.groups.reduce((n, g) => n + count(g), 0) })),
    { id: "vehicles", label: "Vehicles", count: 2 },
  ];
  const want = viewQ === "mythos" ? "magic" : viewQ;   // old links used ?view=mythos
  const view = views.some((v) => v.id === want) ? want! : views[0].id;
  const tabs = subtabs(views.map((v) => ({ id: v.id, href: `/packs?view=${v.id}`, label: v.label, count: v.count })), view);
  const cur = areas.find((a) => a.view === view);
  const nav = cur ? `<nav class="pk-nav" aria-label="${cur.short} sections">
<input id="pk-q" type="search" placeholder="Search ${cur.short.toLowerCase()}…" autocomplete="off"/>
<div class="pk-rows"><div class="pk-row">${cur.groups.map(chip).join("")}</div></div>
</nav>` : "";
  const areaHtml = cur ? `<div class="pk-areablock" id="${cur.id}">
${cur.help ? `<details class="card pk-help"${cur.id === "pk-area-mythos" ? " open" : ""}><summary>How it works</summary>${cur.help}</details>` : ""}
${cur.groups.map(section).join("")}</div>` : `<div class="pk-areablock" id="pk-area-vehicles">${vehicles}</div>`;

  const body = PAGE_CSS +
    pageHead({ eyebrow: multiServer() ? "26 server" : "Extras", title: "Custom Packs", sub: `Guns, gear and vehicles added to ${theServer("26")}. Give yourself items here instead of typing commands.`, actions: status }) +
    tiles([
      { k: "Magic & legends", v: MYTHOS.length, tone: "26" },
      { k: "Guns", v: guns.length },
      { k: "Ammo types", v: items.filter((i) => i.kind === "ammo").length },
      { k: "Full-auto", v: guns.filter((g) => g.tags.includes("Full-auto")).length },
      { k: "Suppressed", v: guns.filter((g) => g.tags.includes("Suppressed")).length },
    ]) +
    tabs +
    nav +
    areaHtml +
    (items.length || view === "vehicles" || view === "magic" ? "" : `<div class="empty">Couldn't read the QualityArmory item list right now.</div>`) +
    `<p id="pk-none" class="empty" style="display:none">Nothing matches that search.</p>` +
    `<div id="pk-toast" role="status" aria-live="polite"></div>` + PAGE_JS;

  return shell({ title: "Custom Packs", active: "packs", username: m.username, admin: m.admin, body, wide: true });
}

// ── routes ───────────────────────────────────────────────────────────────────
export function mountPacks(app: Hono): void {
  // Become Mistborn: grants the logged-in player every Allomancy metal (online on 26 only).
  app.post("/packs/mistborn", async (c: Context) => {
    const s = await currentSession(c);
    if (!s) return c.json({ ok: false, message: "Please log in again." }, 401);
    if (!isEnabled("26")) return c.json({ ok: false, message: "The 26 server isn't set up." }, 404);
    if (rateLimited("packs:" + s.sub, 12, 60)) return c.json({ ok: false, message: "Slow down a little, then try again." }, 429);
    const player = s.username;
    if (!SAFE_NAME.test(player)) return c.json({ ok: false, message: "Your username can't be used with this command." }, 400);
    const where = await serverOfPlayer(player);
    if (where?.server !== "26") return c.json({ ok: false, message: `Join ${theServer("26")} first, then press the button again.` }, 409);
    try {
      const reply = stripColor(await rcon(`allomancy grant ${player} mistborn`, 5000, "26"));
      const ok = /is now/i.test(reply);
      return c.json(ok ? { ok: true, message: "You are Mistborn. Drink a vial, then /burn." } : { ok: false, message: reply.trim() || "The server didn't confirm." }, ok ? 200 : 502);
    } catch (e) {
      return c.json({ ok: false, message: "Couldn't reach the 26 server: " + (e as Error).message }, 502);
    }
  });

  app.get("/packs", async (c: Context) => {
    const s = await currentSession(c);
    if (!s) return c.redirect("/login");
    if (!isEnabled("26")) return c.text("The 26 server isn't set up.", 404);
    const where = await serverOfPlayer(s.username, { stale: true });
    return c.html(await packsPage({ username: s.username, admin: !!s.admin }, where?.server === "26", c.req.query("view")));
  });

  app.post("/packs/give", async (c: Context) => {
    const s = await currentSession(c);
    if (!s) return c.json({ ok: false, message: "Please log in again." }, 401);
    if (!isEnabled("26")) return c.json({ ok: false, message: "The 26 server isn't set up." }, 404);
    if (rateLimited("packs:" + s.sub, 12, 60)) return c.json({ ok: false, message: "Slow down a little, then try again." }, 429);

    const form = await c.req.parseBody();
    const name = String(form.item ?? "");
    const item = [...(await allItems()), ...MYTHOS].find((i) => i.name === name);
    if (!item) return c.json({ ok: false, message: "Unknown item." }, 400);
    const player = s.username;
    if (!SAFE_NAME.test(player)) return c.json({ ok: false, message: "Your username can't be used with this command." }, 400);

    const where = await serverOfPlayer(player);
    if (where?.server !== "26") return c.json({ ok: false, message: `Join ${theServer("26")} first, then press Give again.` }, 409);

    const n = Math.max(1, Math.min(maxAmount(item.kind, item.name), Math.floor(Number(form.amount) || 1)));
    try {
      let reply = "";
      if (item.kind === "mythos") {
        const id = item.name.slice("mythos:".length);
        reply = stripColor(await rcon(`mythos give ${id} ${player} ${n}`, 5000, "26"));
        const ok = /gave \d/i.test(reply);
        return c.json(ok
          ? { ok: true, message: `Gave you ${n > 1 ? n + " × " : ""}${item.label}.` }
          : { ok: false, message: reply.trim() || "The server didn't confirm the give." }, ok ? 200 : 502);
      }
      if (item.kind === "ammo") {
        reply = stripColor(await rcon(`qa give ${item.name} ${player} ${n}`, 5000, "26"));
      } else {
        for (let i = 0; i < n; i++) reply = stripColor(await rcon(`qa give ${item.name} ${player}`, 5000, "26"));
      }
      const ok = /adding/i.test(reply);
      return c.json(ok
        ? { ok: true, message: `Gave you ${n > 1 ? n + " × " : ""}${item.label}.` }
        : { ok: false, message: reply.trim() || "The server didn't confirm the give." }, ok ? 200 : 502);
    } catch (e) {
      return c.json({ ok: false, message: "Couldn't reach the 26 server: " + (e as Error).message }, 502);
    }
  });
}
