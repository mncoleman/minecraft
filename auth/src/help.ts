import type { Hono } from "hono";
import { currentSession } from "./session.ts";
import { shell, icon, pageHead } from "./layout.ts";
import { multiServer, WORLD_EXPLAINER } from "./servers.ts";

// ── Editable content ─────────────────────────────────────────────────────────
// Add/adjust entries here; the page re-renders from these arrays.

type Cmd = { cmd: string; desc: string; op?: boolean };

const BASICS: Cmd[] = [
  { cmd: "Click the screen", desc: "Capture the mouse to look around (Esc releases it)." },
  { cmd: "W A S D / Space", desc: "Move / jump. Double-tap W to sprint; Space x2 to fly in creative." },
  { cmd: "E", desc: "Open your inventory. In creative, search and grab any item." },
  { cmd: "Left / Right click", desc: "Break blocks / place blocks (or use items)." },
  { cmd: "T  or  /", desc: "Open chat. Type messages, or commands starting with /." },
  { cmd: "F5", desc: "Switch camera (first-person / third-person)." },
  { cmd: "/seed", desc: "Show the world seed." },
  { cmd: "/help", desc: "List the commands available to you in-game." },
];

const OP_CMDS: Cmd[] = [
  { cmd: "/gamemode creative", desc: "Switch yourself to creative (also survival, spectator, adventure).", op: true },
  { cmd: "/gamemode survival <name>", desc: "Switch another player's mode.", op: true },
  { cmd: "/defaultgamemode creative", desc: "Set what everyone spawns in.", op: true },
  { cmd: "/time set day", desc: "Set time (day / night / noon / midnight).", op: true },
  { cmd: "/weather clear", desc: "Set weather (clear / rain / thunder).", op: true },
  { cmd: "/difficulty peaceful", desc: "No hostile mobs (also easy / normal / hard).", op: true },
  { cmd: "/gamerule keepInventory true", desc: "Keep your items when you die.", op: true },
  { cmd: "/gamerule doDaylightCycle false", desc: "Freeze the time of day.", op: true },
  { cmd: "/give <name> <item> [n]", desc: "Give items, e.g. /give Matthew minecraft:diamond_block 64.", op: true },
  { cmd: "/tp <x> <y> <z>", desc: "Teleport to coordinates (or /tp <player>).", op: true },
  { cmd: "/setworldspawn", desc: "Set the world's spawn point to where you stand.", op: true },
];

const TIPS: string[] = [
  "Your builds are saved on the server — they persist even when you log off, and other allowed players can keep building while you're away.",
  "The game opens right in your browser. If it won't load, make sure your browser's graphics acceleration is turned on.",
  "Your in-game username must match your account name — if you get kicked asking you to rename, set it in Main Menu → Edit Profile → Username.",
  "Press Esc → Options → Video Settings and lower Render Distance if the game feels laggy.",
  "In creative, press E and use the search box to find any block instantly. Middle-click a block in the world to copy it to your hand.",
];

// What this version (Minecraft 1.8) does and does not include. Plain language,
// no emojis, no em-dashes (per issue #7). Sets expectations for modern players.
const VERSION_NOTES: string[] = [
  "This server runs Minecraft 1.8. Anything added in later versions is not here.",
  "There are no crossbows. The crossbow was added in a later version. For ranged attacks, craft a bow (three sticks and three string) and arrows (flint, a stick, and a feather). The bow is the only ranged weapon in this version.",
  "There are no shields and no off-hand slot. You hold one item at a time.",
  "There is no elytra, the glider that arrived in a later version.",
  "Combat is the classic 1.8 style. There is no attack cooldown and no sweep attack, so clicking quickly works the way you expect. If you are used to newer Minecraft combat, this will feel different.",
  "Many newer blocks, items, and mobs do not exist here. If you saw something in a recent version and cannot find it, it was almost certainly added after 1.8.",
];

const FAQS: { q: string; a: string }[] = [
  { q: "I got kicked and told to rename. What do I do?", a: "Set your in-game name to exactly your account name, matching capital and lowercase letters, under Edit Profile on the title screen. This keeps your worlds and builds tied to your account." },
  { q: "What is a world?", a: "A world is its own separate map with its own builds, like a separate save file. Everyone starts in the Lobby. You can visit any world from the Worlds tab." },
  { q: "How do I get my own world instead of the Lobby?", a: "Open the Worlds tab and create a world. Your builds there save automatically." },
  { q: "Can I download a world?", a: "Yes, any world. Open the Worlds tab and hit Export to get a .zip. Unzip it into your Minecraft Java saves folder and open it in singleplayer. Player inventories aren't included." },
  { q: "Can I see what everyone did today?", a: "Yes. Open Worlds, then People, and click a name for their daily log: a calendar, what their AI wrote about its work, every build with its block counts, where they were and what they did by hand." },
  { q: "Is there a map of my world?", a: "Yes: the Map tab draws each world from its save in Minecraft map colours, with walls, buildings and places on top. Areas like the fortress open floor by floor, with every lever, wire and lamp. Hit Render now on a world that has no map yet." },
  { q: "Can other people build in my world?", a: "Yes. Every world is open: anyone on the server can visit and build in it, the same way you can in theirs." },
  { q: "Why can I not craft a crossbow, a shield, or some other newer item?", a: "Because this is the 1.8 version of Minecraft, and those were added later. See the version section above for what is and is not in this version." },
  { q: "The game feels slow. What can I do?", a: "Lower Render Distance under Options, then Video Settings, and play in a desktop browser for the best speed." },
];

const LINKS: { label: string; url: string; note: string }[] = [
  { label: "Minecraft Wiki", url: "https://minecraft.wiki", note: "Blocks, items, mobs, mechanics — the definitive reference." },
  { label: multiServer() ? "Crafting recipes (1.8)" : "Crafting recipes", url: "https://minecraft.wiki/w/Crafting", note: "How to craft tools, blocks, and gear." },
  { label: "Eaglercraft", url: "https://eaglercraft.com", note: "About the browser-based game this server uses." },
  { label: "Beginner's guide", url: "https://minecraft.wiki/w/Tutorials/Beginner%27s_guide", note: "New to Minecraft? Start here." },
];

// ── Render ───────────────────────────────────────────────────────────────────

function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
}

function cmdRows(cmds: Cmd[]): string {
  return cmds
    .map(
      (c) => `<tr><td><code>${esc(c.cmd)}</code></td><td>${esc(c.desc)}</td></tr>`,
    )
    .join("");
}

function page(username: string, isAdmin: boolean): string {
  const body = `
    ${pageHead({
      eyebrow: "Help",
      title: `${icon("book")} Server Guide`,
      sub: multiServer()
        ? `Server address, only if the game ever asks: <code>wss://minecraft.mncoleman.com</code> for 1.8, <code>wss://play.minecraft.mncoleman.com/26</code> for 26.`
        : `Server address, only if the game ever asks: <code>wss://play.minecraft.mncoleman.com/26</code>. ${WORLD_EXPLAINER}`,
    })}
    <div class="stats">${[["Y", "Play", "/"], ["W", "Worlds", "/worlds"], ["A", "AI", "/ai"], ["B", "Feedback", "/feedback"], ["P", "Profile", "/profile"]]
      .map(([k, l, h]) => `<a class="tile" href="${h}" style="color:inherit"><div class="k">Shortcut</div><div class="v">${k}</div><div class="f">${l}</div></a>`).join("")}</div>

    <h2>Welcome: how this server works</h2>
    <div class="card">
      <p style="margin:.1rem 0 .8rem">This isn't a normal Minecraft server — it runs in your browser and ties the game to your account here. Two things are different from anywhere else you've played, and getting them right makes everything else just work:</p>
      <ul style="margin:0;padding-left:1.2rem">
        <li style="margin:.45rem 0"><b>Set your in-game name to <code>${esc(username)}</code>.</b> Your worlds, builds and permissions are all stored against your account name. The first time you play, open <b>Edit Profile</b> on the title screen and set your username to exactly <code>${esc(username)}</code> (it's case-sensitive). If it doesn't match, the server disconnects you with a reminder.</li>
        <li style="margin:.45rem 0"><b>Keep this panel open in a second tab.</b> The game runs in its own tab with no menus for hopping worlds, teleporting, or sharing. Those controls live <em>here</em> — on the <a href="/worlds">Worlds</a> tab (press <code>W</code>). So play in one tab, and switch to this tab whenever you want to jump to a world or to another player. Both tabs share the same login.</li>
        <li style="margin:.45rem 0"><b>Make your own world.</b> You start in the <b>Lobby</b>. Open the <a href="/worlds">Worlds</a> tab and <b>Create a world</b> for a space you own; your builds there save automatically. Every world is open: anyone can visit and build, and you can see who's online and jump to them from Worlds.</li>
      </ul>
      <p class="hint" style="margin:.8rem 0 0">New to Minecraft itself? The movement, commands and tips below cover the basics, and there are links to full references at the bottom.</p>
    </div>

    <div class="cols">
    <div><h2>Movement &amp; basics</h2>
    <div class="card"><table>${cmdRows(BASICS)}</table></div></div>

    <div><h2>Operator commands ${isAdmin ? "" : '<span class="hint">(need operator/admin, shown for reference)</span>'}</h2>
    <div class="card"><table>${cmdRows(OP_CMDS)}</table></div></div>
    </div>

    <div class="cols">
    <div><h2>Tips</h2>
    <div class="card"><ul style="margin:0;padding-left:1.2rem">${TIPS.map((t) => `<li style="margin:.35rem 0">${esc(t)}</li>`).join("")}</ul></div></div>

${multiServer() ? `    <div><h2>The 1.8 server: what it has and what it does not</h2>
    <div class="card">
      <p style="margin:.1rem 0 .7rem">There are two servers. <b>26</b> is modern Minecraft with everything you'd expect. <b>1.8</b> is the classic version. It plays great, but a few things from newer versions are not here. The most common surprise is crossbows, which do not exist on 1.8.</p>
      <ul style="margin:0;padding-left:1.2rem">${VERSION_NOTES.map((t) => `<li style="margin:.4rem 0">${esc(t)}</li>`).join("")}</ul>
      <p class="hint" style="margin:.8rem 0 0">The references at the bottom of this page cover newer versions too, so not everything shown there will exist on 1.8.</p>
    </div></div>` : ""}
    </div>

    <h2>Common questions</h2>
    <div class="grid">${FAQS.filter((f) => multiServer() || !f.q.includes("crossbow")).map((f) => `<div class="card"><div style="font-weight:700;margin-bottom:.3rem">${esc(f.q)}</div><div class="hint">${esc(f.a)}</div></div>`).join("")}</div>

    <h2>Resources</h2>
    <div class="grid">${LINKS.map(
      (l) => `<a class="card" href="${esc(l.url)}" target="_blank" rel="noopener" style="color:inherit"><div style="font-weight:700;color:var(--link)">${esc(l.label)} ↗</div><div class="hint" style="margin-top:.2rem">${esc(l.note)}</div></a>`,
    ).join("")}</div>
  `;
  return shell({ title: "Guide", active: "guide", username, admin: isAdmin, body });
}

export function mountHelp(app: Hono): void {
  app.get("/help", async (c) => {
    const s = await currentSession(c);
    if (!s) return c.redirect("/login");
    return c.html(page(s.username, !!s.admin));
  });
}
