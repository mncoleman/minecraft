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
import { readdir, readFile, writeFile, rename } from "node:fs/promises";
import { currentSession, rateLimited } from "./session.ts";
import { shell, esc, pageHead, panel } from "./layout.ts";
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
// The Star Wars tab takes these from QualityArmory: the sabers, the laser guns and their ammo.
const SW = { outfits: "Outfits", ships: "Starfighters", sabers: "Lightsabers", blasters: "Blasters", cells: "Blaster ammo" } as const;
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
      const group = /^(blaster|lazerrifle)$/i.test(name) ? SW.blasters : GUN_GROUPS.find(([t]) => t === type)?.[1] ?? "Other guns";
      const tags: string[] = [];
      if (y.isAutomatic === "true") tags.push("Full-auto");
      if (/silenc|suppress/i.test(y.weaponsounds || "") || /silenc|suppress/i.test(name) || /(^|[^a-z])m4a1s$/i.test(name)) tags.push("Suppressed");
      if (y.ammotype) tags.push(y.ammotype);
      const stat = [y.damage && `${y.damage} dmg`, y.maxbullets && `${y.maxbullets} rounds`].filter(Boolean).join(" · ");
      items.push({ name, label, kind, group, tags, stat });
    } else if (kind === "ammo") {
      // Fusion cells also feed energy guns on the Guns tab, so they are listed with the ammo too.
      if (name === "fusion_cell") items.push({ name, label, kind, group: SW.cells, tags: [], stat: "" });
      items.push({ name, label, kind, group: "Ammo", tags: [], stat: y.maxItemStack ? `stack ${y.maxItemStack}` : "" });
    } else if (kind === "misc") {
      items.push({ name, label, kind, group: /^lightsaber/i.test(name) ? SW.sabers : "Grenades & gear", tags: y.MiscType ? [cleanLabel(y.MiscType).toLowerCase().replace(/_/g, " ")] : [], stat: "" });
    } else {
      items.push({ name, label, kind, group: "Armor", tags: [], stat: "" });
    }
  }
  return items;
}

// Mythos items (ids from mythos-plugin-26 Items.java; keep in sync when items are added).
// Sections, by genre; each genre is its own tab on the page (GENRES).
const G = { vials: "Metal vials", mistborn: "Mistborn gear", lotr: "Lord of the Rings", dragons: "Dragons", suits: "Suits", gadgets: "Weapons & gadgets", aircraft: "Aircraft" } as const;
const GENRES = {
  marvel: [G.suits, G.gadgets, G.aircraft],
  mistborn: [G.vials, G.mistborn],
  middleearth: [G.lotr],
  dragons: [G.dragons],
};
const METALS: Array<[string, string]> = [
  ["iron", "Pull on nearby metal"], ["steel", "Push on nearby metal"], ["tin", "Night vision, senses mobs"],
  ["pewter", "Strength, speed, jump, resistance"], ["zinc", "Riot: mobs turn on each other"], ["brass", "Soothe: mobs calm and slow"],
  ["copper", "Hides your allomancy"], ["bronze", "Senses other allomancers"], ["gold", "See where you last died"],
  ["atium", "Resistance V and shadows of the future"],
];
const MYTHOS: Item[] = [
  ...METALS.map(([m, d]) => ({ name: `mythos:vial_${m}`, label: `${m[0].toUpperCase()}${m.slice(1)} vial`, kind: "mythos" as Kind, group: G.vials, tags: m === "atium" ? ["Rare"] : [], stat: d })),
  ...([
    ["metal_vial_case", "Metal Vial Case", "`Right-click` to open the burn menu"],
    ["coin", "Coin", "Throw it, then steelpush it"],
    ["lerasium_bead", "Lerasium Bead", "Eat it to become Mistborn"],
  ] as const).map(([id, l, d]) => ({ name: `mythos:${id}`, label: l, kind: "mythos" as Kind, group: G.mistborn, tags: [], stat: d })),
  ...([
    ["sting", "Sting", "Glows blue when orcs are near"], ["anduril", "Andúril", "Flame of the West"], ["glamdring", "Glamdring", "Gandalf's sword"],
    ["mithril_shirt", "Mithril Shirt", "Light, unbreakable, strong as diamond"], ["elven_cloak", "Elven Cloak", "`Sneak` while wearing it to vanish"],
    ["phial", "Phial of Galadriel", "`Right-click` to toggle a light that follows you"], ["palantir", "Palantír", "`Right-click` to see where a player is"],
    ["one_ring", "The One Ring", "Offhand: invisible, ignored by monsters. It corrupts."], ["lembas", "Lembas", "One bite fills you"],
    ["miruvor", "Miruvor", "Regeneration"], ["dwarven_pickaxe", "Dwarven Pickaxe", "Haste while held"],
    ["elven_bow", "Elven Bow", "Power III, Infinity, unbreakable"], ["athelas", "Athelas", "Heals and cleanses"],
  ] as const).map(([id, l, d]) => ({ name: `mythos:${id}`, label: l, kind: "mythos" as Kind, group: G.lotr, tags: [], stat: d })),
  { name: "mythos:shadewing_egg", label: "Shadewing Egg", kind: "mythos" as Kind, group: G.dragons, tags: ["Rideable"],
    stat: "Your own night dragon.\n- `Right-click` the ground: hatch it\n- `Right-click` the dragon: ride\n- Look around: steer\n- `Jump`: climb\n- `Left-click`: shoot fireballs\n- `Sneak` on the ground: get off" },
  { name: "mythos:emberwing_egg", label: "Emberwing Egg", kind: "mythos" as Kind, group: G.dragons, tags: ["Rideable", "Fire"],
    stat: "Your own red fire dragon.\n- `Right-click` the ground: hatch it\n- `Right-click` the dragon: ride\n- Look around: steer\n- `Jump`: climb\n- `Left-click`: breathe fire\n- `Sneak` on the ground: get off" },
  ...([
    ["kestrel", "Quinjet", "Your own jet, with room for eight friends in the bay.\n- `Right-click` open ground: unpack it\n- `Right-click` the nose: fly it (friends can too)\n- `Right-click` the back: ride in the bay\n- Hold `jump`: take off and climb\n- `W`: fly where you look\n- `Sprint`: full speed\n- `S`: slow down, then back up\n- `Sneak`: descend; on the ground, get out\n- Double-tap `sneak`: bail out in the air\n- `Left-click`: guns\n- `F`: homing missile\n- `C`: cloak (or `/jet cloak`)\n- `/jet hover`: hold still in the air\n- `/jet pack`: pack it up", ["Rideable", "Flies"]],
    ["jet_remover", "Quinjet Remover", "Destroys a parked Quinjet permanently.\n- Point at it and `click`, from up to 100 blocks away\n- Works through walls, so stuck jets are no problem\n- Won't work while someone is aboard\n- To keep your jet, use `/jet pack` instead", []],
    ["stormmaul", "Mjolnir", "- `Right-click`: throw it; it flies back to your hand\n- `Sneak` + `left-click`: lightning where you look\n- `Sneak` + `right-click`: blast that kills every mob within 10 blocks\n- `F`: launch yourself; hold `F` or `jump` to keep flying\n- `Sneak` + `F`: put it down where only you can lift it\n- `F` with empty hands: call it back from anywhere", []],
    ["comet_shield", "Captain America's Shield", "- `Right-click`: block\n- `Left-click` the air: throw it, from either hand\n- It bounces off walls and between foes, then returns", []],
    ["grapple", "Web Shooter", "- `Right-click` a wall up to 100 blocks away: it pulls you there and flings you past\n- `Sneak`: let go early\n- `Right-click` a mob: reel it in", []],
    ["suit_skywright", "Iron Man Suit", "- Double-tap `jump`: fly\n- `Left-click` with an empty hand: pulse bolt\n- Fireproof", ["Flies"]],
    ["suit_vanguard", "Captain America Suit", "- Faster and tougher\n- Jumps higher\n- Pairs with the shield", []],
    ["suit_tempest", "Thor Suit", "With an empty hand or Mjolnir:\n- `Sneak` + `left-click`: lightning where you look\n- `Sneak` + `right-click`: blast that kills every mob within 10 blocks\n- Stronger and tougher\n- Lightning never hurts you", []],
    ["suit_gecko", "Spider-Man Suit", "- Walk into a wall: climb it\n- Jumps high\n- No fall damage", []],
    ["suit_duskfox", "Black Panther Suit", "- `Sneak` + `right-click` with an empty hand or a sword: energy burst that throws every mob within 10 blocks back and hurts it\n- Very fast and strong\n- Sees in the dark\n- No fall damage", []],
    ["suit_falcon", "Falcon Suit", "- Hold `jump`: jetpack\n- Tap `jump` in the air: open the wings\n- Hold `jump` while gliding: speed up\n- `F`: take out two uzis, or put them away\n- Hold `right-click`: rapid fire, unlimited ammo\n- No fall damage", ["Flies"]],
    ["suit_antman", "Ant-Man Suit", "Use an empty hand:\n- `Left-click`: shrink to the size of a coin\n- `Right-click`: grow 20 blocks tall\n- Same click again: normal size\n- `F`: put the size control away, or take it out\n- No fall damage", []],
  ] as Array<[string, string, string, string[]]>).map(([id, l, d, tags]) => ({ name: `mythos:${id}`, label: l, kind: "mythos" as Kind, group: id.startsWith("suit_") ? G.suits : id === "kestrel" || id === "jet_remover" ? G.aircraft : G.gadgets, tags, stat: d })),
  ...([
    ["suit_vader", "Darth Vader Suit", "With an empty hand or a lightsaber:\n- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- `Sneak` + `F`: lightning\n- Very strong and tough\n- No fall damage", ["The Force"], SW.outfits],
    ["suit_palpatine", "Emperor Palpatine Suit", "With an empty hand or a lightsaber:\n- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- `Sneak` + `F`: lightning\n- Tougher\n- No fall damage", ["The Force"], SW.outfits],
    ["suit_jedi", "Jedi Suit", "With an empty hand or a lightsaber:\n- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Fast, and jumps high\n- No fall damage", ["The Force"], SW.outfits],
    ["suit_stormtrooper", "Stormtrooper Suit", "- Much tougher\n- Pairs with the E-11", [], SW.outfits],
    ["suit_hansolo", "Han Solo Suit", "- Quick on your feet\n- Pairs with his blaster", [], SW.outfits],
    ["suit_chewbacca", "Chewbacca Suit", "- Very strong and tough\n- Fires the bowcaster twice as fast", [], SW.outfits],
    ["suit_xwing_pilot", "X-Wing Pilot Suit", "- Tougher\n- No fall damage", [], SW.outfits],
    ["suit_tie_pilot", "TIE Pilot Suit", "- Tougher\n- No fall damage", [], SW.outfits],
    ["ship_xwing", "X-Wing", "- `Right-click` open ground: unpack it\n- `Right-click` it: climb in\n- Hold `jump`: take off and climb\n- `W`: fly where you look\n- `Sprint`: full speed\n- `S`: slow down\n- `Sneak`: descend; on the ground, get out\n- Double-tap `sneak`: eject in the air\n- `Left-click`: lasers\n- `F`: open or close the wings\n- `Sneak` + punch: pack it up, which also repairs it", ["Rideable", "Flies"], SW.ships],
    ["ship_tie", "TIE Fighter", "- `Right-click` open ground: unpack it\n- `Right-click` it: climb in\n- Hold `jump`: take off and climb\n- `W`: fly where you look\n- `Sprint`: full speed\n- `S`: slow down\n- `Sneak`: descend; on the ground, get out\n- Double-tap `sneak`: eject in the air\n- `Left-click`: lasers\n- `Sneak` + punch: pack it up, which also repairs it", ["Rideable", "Flies"], SW.ships],
    ["ship_tie_interceptor", "TIE Interceptor", "The fastest, and the easiest to shoot down.\n- `Right-click` open ground: unpack it\n- `Right-click` it: climb in\n- Hold `jump`: take off and climb\n- `W`: fly where you look\n- `Sprint`: full speed\n- `S`: slow down\n- `Sneak`: descend; on the ground, get out\n- Double-tap `sneak`: eject in the air\n- `Left-click`: lasers\n- `Sneak` + punch: pack it up, which also repairs it", ["Rideable", "Flies"], SW.ships],
    ["sw_saber_vader", "Darth Vader's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- `Sneak` + `F`: lightning\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_luke", "Luke's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_kenobi", "Obi-Wan's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_skywalker", "Anakin's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_windu", "Mace Windu's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_yoda", "Yoda's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_maul", "Darth Maul's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- `Sneak` + `F`: lightning\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_dooku", "Count Dooku's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- `Sneak` + `F`: lightning\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_ren", "Kylo Ren's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- `Sneak` + `F`: lightning\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_ahsoka", "Ahsoka's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_quigon", "Qui-Gon's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_rey", "Rey's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_saber_sidious", "Darth Sidious's Lightsaber", "- `Sneak` + `left-click`: push\n- `Sneak` + `right-click`: pull\n- `F`: pick up what you look at\n- `F` again: throw it\n- `Sneak` + `F`: lightning\n- Hold `sneak`: send laser bolts back", ["The Force"], SW.sabers],
    ["sw_e11", "E-11 Blaster", "The Stormtrooper rifle.\n- Hold `right-click`: rapid fire\n- Unlimited ammo", [], SW.blasters],
    ["sw_a280", "A280 Blaster Rifle", "The Rebel rifle.\n- Hold `right-click`: fire\n- Unlimited ammo", [], SW.blasters],
    ["sw_pistol", "Han Solo's Blaster", "A heavy pistol.\n- `Right-click`: fire\n- Unlimited ammo", [], SW.blasters],
    ["sw_bowcaster", "Chewbacca's Bowcaster", "The strongest of them. Its bolts explode, but never break blocks.\n- Hold `right-click`: fire\n- `Sneak` + `right-click`: three bolts at once\n- In the Chewbacca suit: twice as fast\n- Unlimited ammo", ["Explosive"], SW.blasters],
  ] as Array<[string, string, string, string[], string]>).map(([id, l, d, tags, group]) => ({ name: `mythos:${id}`, label: l, kind: "mythos" as Kind, group, tags, stat: d })),
];
// ── item names ───────────────────────────────────────────────────────────────
// Declared in one file, plugins/Mythos/names.yml on the 26 server (`id: "Name"`).
// The plugin writes it with every item it has; Admin > Item names edits it.
const NAMES_FILE = () => `${SERVERS["26"].gamedataDir}/plugins/Mythos/names.yml`;
const SUIT_PIECE = /^(skywright|vanguard|tempest|gecko|duskfox|falcon|antman|vader|palpatine|jedi|stormtrooper|hansolo|chewbacca|xwing_pilot|tie_pilot)_(helmet|chestplate|leggings|boots)$/;
const NAME_MAX = 40;

async function itemNames(): Promise<Record<string, string>> {
  const out: Record<string, string> = {};
  let text = "";
  try { text = await readFile(NAMES_FILE(), "utf8"); } catch { return out; }
  for (const line of text.split("\n")) {
    const m = nameLine(line);
    if (m) out[m.id] = m.value;
  }
  return out;
}

/** One `id: "Name"  # note` line (the name may also be in single quotes or bare). */
function nameLine(line: string): { id: string; value: string; note: string } | null {
  const m = /^([a-z][a-z0-9_]*):\s+("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^"'#\s](?:(?!\s#).)*?)(\s+#.*)?\s*$/.exec(line);
  if (!m) return null;
  let value = m[2];
  if (value[0] === '"') { try { value = JSON.parse(value); } catch { return null; } }
  else if (value[0] === "'") value = value.slice(1, -1).replace(/''/g, "'");
  return value ? { id: m[1], value, note: m[3] ?? "" } : null;
}

/** Fills {item_id} in a text with that item's current name. */
export async function withItemNames<T>(value: T): Promise<T> {
  const names = await itemNames();
  const builtin = Object.fromEntries(MYTHOS.map((i) => [i.name.slice("mythos:".length), i.label]));
  return JSON.parse(JSON.stringify(value).replace(/\{([a-z][a-z0-9_]*)\}/g, (all, id) => {
    const n = names[id] ?? builtin[id];
    return n ? JSON.stringify(n).slice(1, -1) : all;
  }));
}

async function mythosItems(): Promise<Item[]> {
  const names = await itemNames();
  return MYTHOS.map((i) => ({ ...i, label: names[i.name.slice("mythos:".length)] ?? i.label }));
}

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
// Pictures: guns and gear come with the client; the rest are auth/public/items/<id>.png,
// drawn by scripts/make_item_images.py. RENDERED ones are 3D pictures, the others pixel art.
const ITEM_PICS = new URL("../public/items/", import.meta.url).pathname;
const RENDERED = /^(suit_\w+|sw_(?!bowcaster)\w+|ship_\w+|stormmaul|comet_shield|kestrel|\w+_egg)$/;
/** The id shown on a card: the item's name as `/mythos give` takes it (Items.slug in the plugin). */
const friendlyId = (it: Item) => it.kind === "mythos"
  ? it.label.normalize("NFD").replace(/[\p{M}'\u2019]/gu, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") : it.name;
function pic(name: string): string {
  const id = name.startsWith("mythos:") ? name.slice("mythos:".length) : "";
  return `<img${id && !RENDERED.test(id) ? ' class="px"' : ""} src="${id ? `/items/${id}.png` : `/26/packs/icons/${encodeURIComponent(name)}.png`}" alt="" loading="lazy" onerror="this.style.visibility='hidden'" />`;
}

// Each tab's look: its color, the picture on its tile, and the ones on its banner.
const LOOK: Record<string, { rgb: string; tile: string; art: string[] }> = {
  marvel: { rgb: "226,54,54", tile: "mythos:comet_shield", art: ["mythos:suit_skywright", "mythos:suit_vanguard", "mythos:suit_tempest", "mythos:suit_gecko", "mythos:suit_duskfox", "mythos:suit_antman", "mythos:suit_falcon"] },
  mistborn: { rgb: "150,170,196", tile: "mythos:vial_steel", art: ["mythos:vial_iron", "mythos:vial_copper", "mythos:vial_gold", "mythos:vial_atium", "mythos:metal_vial_case"] },
  "middle-earth": { rgb: "214,170,70", tile: "mythos:one_ring", art: ["mythos:sting", "mythos:mithril_shirt", "mythos:one_ring", "mythos:palantir", "mythos:elven_bow"] },
  "star-wars": { rgb: "86,150,255", tile: "mythos:suit_vader", art: ["mythos:ship_xwing", "mythos:suit_vader", "mythos:suit_jedi", "mythos:suit_stormtrooper", "mythos:suit_chewbacca", "mythos:ship_tie"] },
  dragons: { rgb: "232,104,42", tile: "mythos:emberwing_egg", art: ["mythos:shadewing_egg", "mythos:emberwing_egg"] },
  guns: { rgb: "122,162,92", tile: "ak47", art: ["deagle", "m16", "awp", "minigun"] },
  gear: { rgb: "72,160,190", tile: "medkit", art: ["grenade", "medkit", "assaulthelmet", "556"] },
  vehicles: { rgb: "92,132,232", tile: "mythos:blockships", art: ["mythos:blockships", "mythos:windfarer"] },
};

/** An item's text: lines starting with "- " become bullets, and `keys` inline code. */
function how(text: string): string {
  const line = (l: string) => esc(l).replace(/`([^`]+)`/g, "<code>$1</code>");
  const rows = text.split("\n"), bullets = rows.filter((l) => l.startsWith("- ")), plain = rows.filter((l) => !l.startsWith("- "));
  return `<div class="pk-how">${plain.map((l) => `<p>${line(l)}</p>`).join("")}${bullets.length ? `<ul>${bullets.map((l) => `<li>${line(l.slice(2))}</li>`).join("")}</ul>` : ""}</div>`;
}

function itemCard(it: Item): string {
  const max = maxAmount(it.kind, it.name);
  const def = it.kind === "ammo" ? 64 : 1;
  const tags = it.tags.map((t) => `<span class="badge${t === "Full-auto" || t === "Suppressed" ? " badge-owner" : " badge-muted"}">${esc(t)}</span>`).join(" ");
  return `<div class="card pk-item" data-q="${esc((it.label + " " + it.name + " " + it.tags.join(" ") + " " + it.group + " " + (it.stat ?? "").replace(/`|^- /gm, "")).toLowerCase())}">
  <div class="pk-pic">${pic(it.name)}</div>
  <div class="pk-top"><b>${esc(it.label)}</b> <code>${esc(friendlyId(it))}</code></div>
  ${tags ? `<div class="pk-meta">${tags}</div>` : ""}${it.stat ? how(it.stat) : ""}
  <form class="pk-give" data-item="${esc(it.name)}">
    <input type="number" name="amount" min="1" max="${max}" value="${def}" aria-label="Amount" />
    <button type="submit">Give</button>
  </form>
</div>`;
}

const PAGE_CSS = `<style>
.pk-item,.pk-veh{display:flex;flex-direction:column;gap:.35rem;padding:.75rem .85rem}
.pk{--g:var(--g-rgb)}
.pk-pic{display:grid;place-items:center;height:132px;margin:-.75rem -.85rem .2rem;border-radius:11px 11px 0 0;border-bottom:1px solid var(--line);background:radial-gradient(circle at 50% 45%,rgba(var(--g),.26),rgba(var(--g),.05) 70%)}
.pk-pic img{width:120px;height:120px;object-fit:contain}
.pk-pic img.px{width:80px;height:80px}
.pk img.px{image-rendering:pixelated}
.pk-tabs{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(70px,1fr);gap:.55rem;margin:0 -4px .8rem;padding:4px;overflow-x:auto;scrollbar-width:thin}
.pk-tab{position:relative;display:flex;flex-direction:column;align-items:center;gap:.15rem;padding:.6rem .3rem .55rem;border:2px solid var(--line);border-radius:14px;background:var(--panel2);color:#aeb6c2;text-decoration:none;font-weight:600;font-size:.88rem;text-align:center;transition:border-color .15s,background .15s}
.pk-tab img{width:56px;height:56px;object-fit:contain;opacity:.6;transition:opacity .15s}
.pk-tab img.px{width:44px;height:44px;margin:6px}
.pk-tab small{font-weight:500;font-size:.72rem;color:var(--dim)}
.pk-tab:hover{border-color:rgba(var(--t),.6);color:var(--text)}.pk-tab:hover img{opacity:1}
.pk-tab.active{border-color:rgb(var(--t));background:rgba(var(--t),.24);color:#fff;box-shadow:0 0 0 3px rgba(var(--t),.2)}
.pk-tab.active img{opacity:1}.pk-tab.active small{color:#fff}
.pk-hero{position:relative;overflow:hidden;display:flex;align-items:center;justify-content:space-between;gap:1rem;min-height:168px;margin-bottom:1rem;padding:1rem 1.4rem;border:1px solid rgba(var(--g),.55);border-radius:16px;background:linear-gradient(100deg,rgba(var(--g),.42),rgba(var(--g),.08) 75%),var(--panel)}
.pk-hero h2{margin:0;font-size:2.1rem;line-height:1.1;color:#fff}
.pk-hero h2::before,.pk-hero h2::after{display:none}
.pk-art{display:flex;align-items:center;justify-content:flex-end;gap:.2rem;flex:0 1 auto;min-width:0}
.pk-art img{width:138px;height:138px;object-fit:contain;flex:0 1 138px;min-width:0;filter:drop-shadow(0 6px 10px rgba(0,0,0,.45))}
.pk-art img.px{width:84px;height:84px;flex-basis:84px;margin:0 .35rem}
.pk-hero[data-v=marvel] .pk-art img{margin-left:-46px}
.pk-here{font-weight:700;color:#fff;margin-right:.3rem;padding:.2rem .6rem;border-radius:999px;background:rgba(var(--g),.5);font-size:.8rem}
@media (max-width:760px){.pk-tabs{grid-auto-columns:minmax(76px,1fr);gap:.4rem}.pk-tab{font-size:.76rem;padding:.4rem .15rem}.pk-tab img{width:42px;height:42px}.pk-tab img.px{width:34px;height:34px;margin:4px}
.pk-hero{flex-direction:column;align-items:flex-start;gap:.3rem;padding:.9rem 1rem}.pk-hero h2{font-size:1.7rem}.pk-art{align-self:center;max-width:100%}.pk-art img{width:96px;height:96px;flex-basis:96px}.pk-art img.px{width:52px;height:52px;flex-basis:52px}.pk-hero[data-v=marvel] .pk-art img{margin-left:-30px}}
.pk-top code{font-size:.72rem;color:var(--dim)}
.pk-meta{display:flex;gap:.3rem;flex-wrap:wrap;align-items:center}
.pk-how{color:#aeb6c2;font-size:.86rem;line-height:1.5}.pk-how p{margin:0 0 .25rem}
.pk-how ul,.pk-steps{margin:0;padding-left:1.05rem}.pk-how li{margin:.18rem 0}.pk-how li::marker,.pk-steps li::marker{color:rgb(var(--g))}
.pk-how code{font-size:.78rem;padding:.05rem .35rem;white-space:nowrap}
.pk-steps li{margin:.3rem 0}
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
  const mythos = await mythosItems();
  const all = [...items, ...mythos];
  const slug = (g: string) => "pk-" + g.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/-$/, "");
  const count = (g: string) => all.filter((i) => i.group === g).length;
  const section = (g: string) => {
    const list = all.filter((i) => i.group === g);
    if (!list.length) return "";
    return `<section class="pk-sect" id="${slug(g)}"><h3>${esc(g)} <span class="hint">${list.length}</span></h3><div class="grid pk-grid">${list.map(itemCard).join("")}</div></section>`;
  };
  const gunGroups = [...GUN_GROUPS.map(([, g]) => g), "Other guns"].filter(count);
  const gearGroups = OTHER_GROUPS.filter(count);
  // Areas: one sticky nav row each; chips jump to a section.
  const areas: Array<{ id: string; view: string; short: string; title: string; groups: string[]; help: string }> = [];

  const status = online26
    ? `<span class="badge">You're in the game: items go straight into your inventory</span>`
    : `<span class="badge badge-muted">Join ${theServer("26")} to give yourself items</span>`;

  const qaHelp = `<ul class="pk-steps">
<li>Press <b>Give</b> on a gun, and give yourself the ammo it takes (shown on its card).</li>
<li><code>Left-click</code>: shoot</li>
<li><code>Right-click</code> or <code>F</code>: reload</li>
<li><code>Sneak</code>: aim down the sights</li>
<li><code>/qa craft</code>: the same list as a menu in the game</li>
<li>Accept the server pack when you join for the gun models and sounds. If you said no, rejoin, or download <a href="${esc(PACK_URL())}">qualityarmory.zip</a>.</li></ul>`;

  const vehicles = `<div class="grid">
<div class="card pk-veh"><div class="pk-pic">${pic("mythos:blockships")}</div><div><b>BlockShips</b> <span class="hint">ships &amp; airships</span>
<p style="margin:.4rem 0 0">Rideable ships with collision that stay where you park them. </p><ul class="pk-steps" style="margin-top:.4rem"><li>They come as ship kits</li><li><code>/blockships help</code>: how to get and sail one</li></ul></div></div>
<div class="card pk-veh"><div class="pk-pic">${pic("mythos:windfarer")}</div><div><b>Windfarer</b> <span class="hint">planes &amp; airships you build</span>
<ul class="pk-steps"><li>Build your craft from blocks</li><li>Put a <b>sign</b> on it with the type on the first line, like <code>Airskiff</code> or <code>Airship</code></li><li><code>Right-click</code> the sign: pilot it</li><li><code>/release</code>: let go</li></ul></div></div>
</div>`;

  const mistbornHelp = `<ul class="pk-steps">
<li>Join the game, press <b>Become Mistborn</b>, then give yourself some metal vials below.</li>
<li>Drink a vial to fill up on that metal.</li>
<li><code>/burn</code> or <code>right-click</code> a <b>Metal Vial Case</b>: pick a metal to burn</li>
<li><code>/burn off</code>: stop</li>
<li>Look at metal while burning: steel pushes, iron pulls</li>
<li><code>/allomancy help</code>: what every metal does</li>
<li><code>/allomancy recipes</code>: how to craft vials</li></ul>
<button id="pk-mistborn" type="button" style="margin-top:.6rem">Become Mistborn</button>`;
  const lotrHelp = `<ul class="pk-steps">
<li>Give one to yourself and hover over it in the game to read what it does.</li>
<li><code>/lotr list</code>: list them all</li></ul>`;
  const marvelHelp = `<ul class="pk-steps">
<li>A <b>suit</b> is armor with powers. It comes in a case: <code>right-click</code> it to put the whole suit on.</li>
<li>The powers need all four pieces.</li>
<li>Take it off, or put on another suit, and it packs back into its case.</li>
<li>Only want the look? Use a <a href="/skins">skin</a> instead.</li>
<li>Accept the server pack when you join so you can see all of this.</li></ul>`;
  const starWarsHelp = `<ul class="pk-steps">
<li><b>The Force</b> works while you hold a named lightsaber, or wear a Jedi or dark lord suit with an empty hand. The dark side adds lightning.</li>
<li><b>Suits</b> come in a case: <code>right-click</code> it to put the whole suit on.</li>
<li><b>Starfighters</b> and Quinjets can be shot down, crashed and blown up.</li>
<li>The plain colored lightsabers only swing. The older <b>Blaster</b> and <b>Lazer Rifle</b> use <code>left-click</code> and need blaster ammo.</li>
<li>Accept the server pack when you join so you can see all of this.</li></ul>`;
  const dragonHelp = `<ul class="pk-steps">
<li><code>Right-click</code> the ground with an egg to hatch your dragon, then <code>right-click</code> it to ride.</li>
<li>Accept the server pack when you join so you can see it.</li></ul>`;

  areas.push(
    { id: "pk-area-marvel", view: "marvel", short: "Marvel", title: "Marvel", groups: GENRES.marvel.filter(count), help: marvelHelp },
    { id: "pk-area-starwars", view: "star-wars", short: "Star Wars", title: "Star Wars", groups: Object.values(SW).filter(count), help: starWarsHelp },
    { id: "pk-area-mistborn", view: "mistborn", short: "Mistborn", title: "Mistborn", groups: GENRES.mistborn.filter(count), help: mistbornHelp },
    { id: "pk-area-middleearth", view: "middle-earth", short: "LOTR", title: "LOTR", groups: GENRES.middleearth.filter(count), help: lotrHelp },
    { id: "pk-area-dragons", view: "dragons", short: "Dragons", title: "Dragons", groups: GENRES.dragons.filter(count), help: dragonHelp },
    { id: "pk-area-guns", view: "guns", short: "Guns", title: "Guns", groups: gunGroups, help: qaHelp },
    { id: "pk-area-gear", view: "gear", short: "Gear", title: "Ammo, gear &amp; armor", groups: gearGroups, help: "" },
  );
  const chip = (g: string) => `<a class="pk-chip" href="#${slug(g)}" data-sect="${slug(g)}">${esc(g)} <span>${count(g)}</span></a>`;
  // Sub-tabs: one view per area (bookmarkable ?view=), search and section chips inside the view.
  const views = [
    ...areas.filter((a) => a.groups.length).map((a) => ({ id: a.view, label: a.short, count: a.groups.reduce((n, g) => n + count(g), 0) })),
    { id: "vehicles", label: "Vehicles", count: 2 },
  ];
  const want = viewQ === "mythos" || viewQ === "magic" ? "mistborn" : viewQ;   // old links
  const view = views.some((v) => v.id === want) ? want! : views[0].id;
  const look = LOOK[view];
  const tabs = `<nav class="pk-tabs" aria-label="Item types">${views.map((v) =>
    `<a class="pk-tab${v.id === view ? " active" : ""}" style="--t:${LOOK[v.id].rgb}" href="/packs?view=${v.id}"${v.id === view ? ' aria-current="page"' : ""}>${pic(LOOK[v.id].tile)}<span>${v.label}</span><small>${v.count} item${v.count === 1 ? "" : "s"}</small></a>`).join("")}</nav>`;
  const cur = areas.find((a) => a.view === view);
  const title = cur?.title ?? "Vehicles";
  const hero = `<header class="pk-hero" data-v="${view}"><div><h2>${title}</h2></div><div class="pk-art" aria-hidden="true">${look.art.map(pic).join("")}</div></header>`;
  const nav = cur ? `<nav class="pk-nav" aria-label="${cur.short} sections">
<input id="pk-q" type="search" placeholder="Search ${(cur.short === "LOTR" ? cur.short : cur.short.toLowerCase())}…" autocomplete="off"/>
<div class="pk-rows"><div class="pk-row"><span class="pk-here">${cur.short}</span>${cur.groups.map(chip).join("")}</div></div>
</nav>` : "";
  const areaHtml = cur ? `<div class="pk-areablock" id="${cur.id}">
${cur.help ? `<details class="card pk-help"${cur.id === "pk-area-marvel" || cur.id === "pk-area-mistborn" ? " open" : ""}><summary>How it works</summary>${cur.help}</details>` : ""}
${cur.groups.map(section).join("")}</div>` : `<div class="pk-areablock" id="pk-area-vehicles">${vehicles}</div>`;

  const body = PAGE_CSS +
    pageHead({ eyebrow: multiServer() ? "26 server" : "Extras", title: "Items", sub: `Marvel, Star Wars, fantasy, guns, gear and vehicles added to ${theServer("26")}. Give yourself items here instead of typing commands.`, actions: status }) +
    `<div class="pk" style="--g-rgb:${look.rgb}">` + tabs + hero + nav + areaHtml + `</div>` +
    (items.length || cur?.groups.length || view === "vehicles" ? "" : `<div class="empty">Couldn't read the QualityArmory item list right now.</div>`) +
    `<p id="pk-none" class="empty" style="display:none">Nothing matches that search.</p>` +
    `<div id="pk-toast" role="status" aria-live="polite"></div>` + PAGE_JS;

  return shell({ title: `${title.replace("&amp;", "&")} · Items`, active: "packs", username: m.username, admin: m.admin, body, wide: true });
}

// ── routes ───────────────────────────────────────────────────────────────────
async function namesPage(username: string, msg?: string, err?: string): Promise<string> {
  const names = await itemNames();
  const groups = new Map<string, string[]>();
  for (const id of Object.keys(names)) {
    const g = MYTHOS.find((i) => i.name === `mythos:${id}`)?.group ?? (SUIT_PIECE.test(id) ? G.suits : "Other");
    groups.set(g, [...(groups.get(g) ?? []), id]);
  }
  const order = [...GENRES.marvel, ...[...groups.keys()].filter((g) => !(GENRES.marvel as string[]).includes(g))].filter((g) => groups.has(g));
  const body = pageHead({ eyebrow: "Admin", title: "Item names", sub: "What each item is called, in the game and on the Items page. Items players carry are renamed too; ones in chests when somebody picks them up and rejoins.", actions: `<a class="btn btn-ghost" href="/admin">Back to Admin</a>` }) +
    (order.length ? `<form method="post" action="/admin/names">
${order.map((g) => panel(esc(g), `<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(240px,1fr))">${groups.get(g)!.map((id) =>
      `<label style="display:block"><code class="hint">${esc(id)}</code><input name="${esc(id)}" value="${esc(names[id])}" maxlength="${NAME_MAX}" required autocomplete="off" style="width:100%;box-sizing:border-box;margin-top:.25rem"/></label>`).join("")}</div>`)).join("")}
<p class="hint">A suit's mask, chest, legs and boots follow the suit's name. The file is <code>server26/data/plugins/Mythos/names.yml</code>.</p>
<button class="btn-primary">Save names</button></form>` : `<div class="empty">Couldn't read the names file on the 26 server.</div>`);
  return shell({ title: "Item names", active: "admin", username, admin: true, body, msg, err, wide: true });
}

export function mountPacks(app: Hono): void {
  app.get("/admin/names", async (c: Context) => {
    const s = await currentSession(c);
    if (!s?.admin) return c.redirect("/worlds?err=" + encodeURIComponent("Admins only."));
    return c.html(await namesPage(s.username, c.req.query("msg"), c.req.query("err")));
  });

  app.post("/admin/names", async (c: Context) => {
    const s = await currentSession(c);
    if (!s?.admin) return c.redirect("/worlds?err=" + encodeURIComponent("Admins only."));
    const back = (k: "msg" | "err", t: string) => c.redirect(`/admin/names?${k}=` + encodeURIComponent(t));
    const names = await itemNames();
    if (!Object.keys(names).length) return back("err", "Couldn't read the names file, so nothing was saved.");
    const form = await c.req.parseBody();
    const edits: Record<string, string> = {};
    for (const id of Object.keys(names)) {            // only ids the server already lists
      if (typeof form[id] !== "string") continue;
      const v = (form[id] as string).replace(/[\p{Cc}\u00a7]/gu, "").trim().slice(0, NAME_MAX);
      if (!v || v === names[id]) continue;
      edits[id] = v;
    }
    const changed = Object.keys(edits).length;
    if (!changed) return back("msg", "Nothing changed.");
    try {
      // only the lines that change; comments and anything written by hand stay as they are
      const text = (await readFile(NAMES_FILE(), "utf8")).split("\n").map((l) => {
        const m = nameLine(l);
        return m && edits[m.id] ? `${m.id}: ${JSON.stringify(edits[m.id])}${m.note}` : l;
      }).join("\n");
      await writeFile(NAMES_FILE() + ".tmp", text);
      await rename(NAMES_FILE() + ".tmp", NAMES_FILE());
    } catch (e) { return back("err", "Couldn't save: " + (e as Error).message); }
    const count = `${changed} name${changed === 1 ? "" : "s"}`;
    try {
      const reply = stripColor(await rcon("mythos reload", 5000, "26"));
      if (/names\.yml/.test(reply)) return back("err", `Saved ${count}, but names.yml has a mistake from a hand edit, so the game keeps the old names: ${reply.replace(/\s+/g, " ").trim().slice(0, 200)}`);
      if (!/reloaded/i.test(reply)) throw new Error(reply.trim() || "no answer");
    } catch { return back("err", `Saved ${count}, but the game server didn't answer. They apply when it next starts.`); }
    return back("msg", `Saved ${count}. Live now.`);
  });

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

  app.get("/items/:file", async (c: Context) => {
    if (!(await currentSession(c))) return c.text("Please log in.", 401);
    const f = c.req.param("file") ?? "";
    const file = /^[a-z0-9_]+\.png$/.test(f) ? Bun.file(ITEM_PICS + f) : null;
    if (!file || !(await file.exists())) return c.text("Not found", 404);
    return new Response(file, { headers: { "Content-Type": "image/png", "Cache-Control": "private, max-age=86400" } });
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
    const item = [...(await allItems()), ...(await mythosItems())].find((i) => i.name === name);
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
