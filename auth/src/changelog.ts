import type { Hono } from "hono";
import { currentSession } from "./session.ts";
import { peopleNow } from "./presence.ts";
import { planets, mapAssetV } from "./map.ts";
import { enabledServers, multiServer, WORLD_EXPLAINER } from "./servers.ts";
import { db } from "./db.ts";
import { shell, esc, icon } from "./layout.ts";

// ── What's new feed ───────────────────────────────────────────────────────────
// One entry per release, newest first, in plain English for players. The Home
// page (/) renders these in a fixed-height scroll box; /whats-new serves the same
// list as JSON. To announce a release, add an entry at the TOP — nothing else.

export interface Release {
  date: string;   // YYYY-MM-DD (shown to players)
  title: string;  // short headline
  items: string[]; // bullet points, non-technical
}

export const CHANGELOG: Release[] = [
  {
    date: "2026-12-30",
    title: "See what everyone built today",
    items: [
      "Every player has a daily log. Open Worlds, then People, and click a name: pick a day on the calendar to see what they and their AI did.",
      "If you build with Claude or another AI, it now keeps your log for you: one short line for each thing it finishes. Every build is listed with its block counts, going back to November.",
      "From today it also shows what you placed and broke by hand, and how long you spent in each world.",
    ],
  },
  {
    date: "2026-12-30",
    title: "Spin the planets, or unroll them",
    items: [
      "On Home, drag a planet to spin it any way you like. Planets are sharper up close.",
      "Everywhere else on Home, drag to move and right-drag to turn (two fingers on a phone).",
      "Point at a planet and press Show as flat map. It unrolls into the world's real 3D terrain, with statues, towers and ships in real blocks, and you can zoom right down to it. Click the ground to open the map at that spot.",
      "Download any world: hit Export on the Worlds tab to get a copy you can open in Minecraft Java.",
      "The 3D map shows real blocks more than twice as far out on computers.",
    ],
  },
  {
    date: "2026-12-27",
    title: "See twice as far",
    items: [
      "Render Distance now goes up to 32 chunks instead of 16. Set your own: press Esc, then Options, Video Settings, Quality, Render Distance.",
      "Your current setting stays as it is. If the game feels slow after raising it, lower it again.",
    ],
  },
  {
    date: "2026-12-27",
    title: "Build three times as high",
    items: [
      "The build limit is now y 1023 instead of y 319 in every normal world. The Nether and the End stay as they were.",
    ],
  },
  {
    date: "2026-12-27",
    title: "Black Panther's energy burst",
    items: [
      "In the Black Panther Suit, sneak + right-click with an empty hand or a sword to send out a burst of energy. It throws every mob within 10 blocks back and hurts it. Pets, dragons and named mobs are safe.",
    ],
  },
  {
    date: "2026-12-25",
    title: "Portals, and a smoother Quinjet",
    items: [
      "Portals: ask Claude to turn a doorway into a working portal. It can lead anywhere in the same world, or to another world.",
      "The Quinjet flies as smoothly as the X-Wing and leans into its turns.",
      "Clear view from the Quinjet's cockpit: nothing blocks the windshield any more.",
      "Fall off the edge in Space and you land back on the landing pad.",
    ],
  },
  {
    date: "2026-12-23",
    title: "May the Force be with you",
    items: [
      "The Star Wars tab is full: eight outfits, thirteen named lightsabers, four blasters that shoot real lasers, with an exploding bowcaster for Chewbacca, and three starfighters.",
      "The Force: with a named lightsaber or a Jedi or dark lord outfit, push, pull, pick up and throw. The dark side also shoots lightning.",
      "Fly an X-Wing, a TIE Fighter or a TIE Interceptor, and shoot others out of the sky.",
      "Starfighters and Quinjets now take damage. Shoot one enough, crash it or let a creeper near it, and it explodes.",
      "The Web Shooter reaches 100 blocks, pulls much harder, and flings you past where the web landed.",
      "Press C to cloak the Quinjet.",
      "New world: Space, with a full-size Star Destroyer and the Death Star to walk through and fly around. Bring a starfighter, and mind the edges: there is no ground below.",
    ],
  },
  {
    date: "2026-12-23",
    title: "Throw it for real",
    items: [
      "When you throw Mjolnir or Captain America's Shield, it leaves your hand until it flies back.",
      "The Quinjet has a new shape: a rounded nose with an amber canopy, drooped wings, and two engine pods with fins. Its card now says how to fly it.",
      "New Quinjet Remover: point it at a parked jet and click to destroy it, even one that is stuck or far away.",
      "Your Claude can now use the same game commands as the server owner's: game rules, clearing mobs, messages, pets for friends, and commands on other players. The Lobby's Command Center is open to everyone too.",
      "Items show readable ids, like quinjet and web_shooter, and /mythos give takes them.",
      "Mjolnir and the Thor Suit have a super strike: sneak + left-click sends lightning where you look, and sneak + right-click kills every mob within 10 blocks. Pets, dragons and named mobs are safe.",
      "New Ant-Man Suit: with an empty hand, left-click shrinks you to the size of a coin and right-click makes you 20 blocks tall. The Ant-Man skin is on the Skins page too.",
      "The Falcon Suit has two uzis: press F to take them out or put them away, and hold right-click to fire. The ammo never runs out.",
      "Take a suit off, or put on another one, and it packs back into its case.",
      "The Web Shooter looks like one now, and shoots a white web.",
      "Captain America's Shield now has its star facing out when you carry it.",
      "The Items page lists what every item does as short steps.",
    ],
  },
  {
    date: "2026-12-22",
    title: "Marvel suits, skins and a Falcon jetpack",
    items: [
      "Items has a Marvel tab: suits with powers, Mjolnir, Captain America's Shield, the Quinjet and more. Mistborn, Middle-earth and Dragons have their own tabs too.",
      "Every item now has a picture, and each Items tab has its own color and banner so you can see where you are.",
      "The Grapple Launcher is now called the Web Shooter.",
      "New Falcon Suit: hold jump for the jetpack, tap jump in the air to open the wings, then hold it to go faster.",
      "The suits, the shield and the hammer have a new look. Accept the server pack when you join to see them.",
      "Six Marvel skins on the Skins page, if you only want the look.",
      "Friends can fly your Quinjet: right-click near the nose for the pilot's seat.",
    ],
  },
  {
    date: "2026-12-22",
    title: "Better voice chat",
    items: [
      "Voices keep playing when your connection to the panel drops for a moment.",
      "The list shows who is still connecting, and who can't connect.",
      "Press M to mute while you play, or switch to push to talk and hold V. Change the keys under Settings on the voice panel.",
      "Each player has their own volume slider.",
      "If you were in voice when you closed the game, you join again when you come back (muted if you were away more than 10 minutes).",
      "The voice panel's buttons work on the first click, and Nearby no longer goes quiet when the server lags.",
    ],
  },
  {
    date: "2026-12-22",
    title: "Your worlds are planets now",
    items: [
      "Home is a 3D space with every world as a planet. Drag to look around, scroll or pinch to zoom, or find a world by name. The frame button shows them all again.",
      "Point at a planet and press Hop in to go there. If the game isn't open yet, it opens and drops you in that world.",
      "Click a planet to fly into its map.",
      "Home lists everyone, with where they are or where they were last seen. Press Join to go to them.",
      "Maps show where people are, live. Point at someone's dot and press Join.",
    ],
  },
  {
    date: "2026-12-07",
    title: "People, Stats, and a tidier Worlds tab",
    items: [
      "The Worlds tab has three sections now: Worlds, People and Stats.",
      "People shows who's online (with Join) and every player: when they were last on, the worlds they own and how long they've played.",
      "Stats shows each player's time played, distance travelled, blocks broken and placed, mob kills, deaths and jumps. Click a column to sort.",
      "Worlds has a filter box, and you can fold away Your worlds or Everyone's worlds. Everyone's worlds are grouped by owner.",
      "The cards at the top of Home and Worlds are clickable and take you to the matching page.",
      "World creators can rename their worlds: hit Rename on the Worlds tab.",
      "People has Go buttons: jump to a player, or to the last place they were. Distances on Stats show in miles or kilometres (your choice).",
      "Stats can include Claude's builds: turn on Include Claude's builds to add the blocks Claude placed and broke for each player.",
      "The Shared World is called the Lobby again.",
    ],
  },
  {
    date: "2026-11-30",
    title: "One server, open worlds, no friend lists",
    items: [
      "There's one server now, so the panel just says Play. The \"26\" labels are gone.",
      "The Worlds tab and the guide explain what a world is: its own separate map with its own builds. Everyone starts in the Shared World, and you can make your own.",
      "Every world is now open in the game too: anyone can build in any world. No more sharing, and the Friends tab is gone because everyone is everyone's friend. See who's online and jump to them from Worlds.",
      "New Torch Bow: type /torchbow (or /torchbow crossbow) in the game. Each shot uses a torch and places it where the arrow lands.",
    ],
  },
  {
    date: "2026-11-17",
    title: "A Map tab for every world",
    items: [
      "New Map tab (shortcut M): each world drawn from its save in real Minecraft map colours. Zoom from the whole world down to single blocks.",
      "Walls, towers, gates, buildings, rail lines, planned work and keep-clear zones sit on top, and Claude keeps them up to date as it builds. Turn layers on and off, and tap anything for details, a teleport or to save it as a place.",
      "Areas like the fortress open floor by floor: every wire, lamp, piston, door, trap and rail where it sits, with live power. Pick a lever to see what it powers. World owners can flip it from the map and it flips in the game.",
      "Terrain refreshes every 10 minutes, or hit Render now.",
    ],
  },
  {
    date: "2026-11-17",
    title: "One Command Center that follows you",
    items: [
      "New Command tab (shortcut T): it finds the world you're standing in, on 1.8 or 26, and runs game mode, time, weather, teleports and items there. No more opening each world's own page.",
      "Each world still has its own Command page if you want it.",
      "Teleport to a player is now a list with a Go button per person, and long words no longer spill out of buttons and boxes.",
    ],
  },
  {
    date: "2026-11-16",
    title: "A new look: the panel is a dashboard now",
    items: [
      "Every page has a sidebar menu (a top bar on phones), live numbers at the top, and the 1.8 and 26 servers side by side so you can see which world lives where.",
      "Home shows how many people are on each server, your worlds, and both Play buttons in one place.",
      "This What's new list now sits in its own scroll box. Hit \"See older updates\" to read further back.",
      "Keyboard shortcuts still work: W Worlds, F Friends, C Claude, G Guide, B Feedback, P Profile, and Y to play.",
    ],
  },
  {
    date: "2026-11-16",
    title: "Claude is open to every player",
    items: [
      "Anyone can now connect Claude from the Claude tab. Add it in claude.ai under Settings → Connectors, sign in here, and ask it to build.",
      "Claude acts as you: it can build in the same worlds you can, and it only sees where your friends are, not everyone.",
      "Raw server commands stay with the server owner.",
    ],
  },
  {
    date: "2026-11-16",
    title: "Minecraft 26 is back, right beside 1.8",
    items: [
      "There are two servers again: the classic 1.8 one and modern Minecraft 26. Home has a Play button for each.",
      "Every world lives on one server and stays there. The Worlds page shows each server's worlds in its own column.",
    ],
  },
  {
    date: "2026-11-16",
    title: "Every world is open to everyone",
    items: [
      "Every player can visit and build in every world on both servers, and use the Command page of any world except the Shared World.",
      "The lobby is now called the Shared World.",
      "Anyone can upload a world they built in singleplayer (it goes to the 1.8 server).",
      "The Claude page now leads with the claude.ai connector, the easiest way to hook Claude up.",
    ],
  },
  {
    date: "2026-11-11",
    title: "Claude can build with you (admin preview)",
    items: [
      "Admins can now connect Claude (the AI) from the new Claude tab and ask it to build things — like \"an underground cart line from the village to the castle\".",
      "Claude plans the whole thing first (route, tunnels, bridges, powered rails, stations) and shows a preview before it builds. Every build can be undone.",
      "While Claude builds, a player called Claude with a gold helmet appears next to the work.",
      "It only builds where the person asking is allowed to build. It's admin-only while we try it out.",
    ],
  },
  {
    date: "2026-11-11",
    title: "The lobby is on the Worlds page",
    items: [
      "The shared lobby now shows at the top of the Worlds tab with Notes and Hop in. Everyone can still build there, same as before.",
      "Command Center: changing your game mode or giving yourself items now only works while you're standing in that world.",
    ],
  },
  {
    date: "2026-06-25",
    title: "Run commands in your own world",
    items: [
      "If you own a world, you can now use game commands like /gamemode, /give, /time, /weather, /gamerule and /difficulty while you are playing in it.",
      "These only work in worlds you own, not in the shared lobby or in other people's worlds.",
    ],
  },
  {
    date: "2026-06-25",
    title: "Clearer Guide and a new FAQ",
    items: [
      "The Guide now explains what this version of Minecraft (1.8) includes and what it does not, so things like crossbows not existing are no longer a mystery.",
      "Added a short FAQ covering the questions new players ask most, and reworded help text into plainer, friendlier language.",
    ],
  },
  {
    date: "2026-06-25",
    title: "Now works on phones",
    items: [
      "The panel is mobile-friendly now: the top menu no longer overlaps itself, and admin lists reflow into tidy, readable cards on a small screen.",
    ],
  },
  {
    date: "2026-06-25",
    title: "Make your own worlds + add friends",
    items: [
      "You can now create your own world from the Worlds tab — your own private space that saves automatically as you build.",
      "New Friends tab: add friends by username, or share a friend link. Friends can see when each other are online and jump straight to one another.",
      "“Who's online” now only shows your friends and people you share a world with, so your playing time stays private.",
      "Sharing a world is now a pick-from-a-list: choose a friend (or any player, if you're an admin) instead of typing their name.",
      "Plain-English help added throughout the panel explaining worlds, the lobby, and sharing.",
    ],
  },
];

// How many releases show before "See older updates".
const FEED_FIRST = 4;

function feedHtml(): string {
  const rels = CHANGELOG.map((rel, i) => `<div class="rel${i >= FEED_FIRST ? " old" : ""}">
    <div class="when">${esc(rel.date)}</div><div class="title">${esc(rel.title)}</div>
    <ul>${rel.items.map((it) => `<li>${esc(it)}</li>`).join("")}</ul></div>`).join("");
  const older = Math.max(0, CHANGELOG.length - FEED_FIRST);
  return `<div class="feed" id="feed">${rels}</div>
    ${older ? `<button type="button" class="feed-more" id="feed-more" aria-expanded="false" aria-controls="feed">See older updates (${older})</button>
    <script>(function(){var f=document.getElementById("feed"),b=document.getElementById("feed-more");if(!f||!b)return;
      b.addEventListener("click",function(){var o=f.classList.toggle("open");b.setAttribute("aria-expanded",o?"true":"false");
      b.textContent=o?"Show less":"See older updates (${older})";if(!o)f.scrollTop=0;});})();</script>` : ""}`;
}

// ── Home (/): every world is a planet ─────────────────────────────────────────
// Space in the middle (each world a planet drawn from its own map, map.ts
// planets()), the usual nav on the left, everyone on the right. Clicking a
// planet flies into it and lands on that world's map.
async function homePage(me: { sub: string; username: string; admin: boolean }): Promise<string> {
  const servers = enabledServers(), has18 = servers.includes("18"), has26 = servers.includes("26"), multi = multiServer();
  const people = await peopleNow();
  const list = planets();
  const replies = (db.query(`SELECT COUNT(*) AS n FROM feedback_replies r JOIN feedback f ON f.id = r.feedback_id
    WHERE f.user_id = ? AND r.created_at > ?`).get(me.sub, Math.floor(Date.now() / 1000) - 14 * 86400) as { n: number }).n;
  const boot = JSON.stringify({ me: me.username, planets: list, people, multi }).replace(/</g, "\\u003c");
  const body = `<style>${HOME_CSS}</style>
<div class="uni" id="uni">
  <section class="sky" id="sky" aria-label="Worlds">
    <canvas id="space" aria-hidden="true"></canvas>
    <div class="orbs" id="orbs">${list.map((p, i) => `<a class="orb" data-i="${i}" href="/map/${p.srv}/${encodeURIComponent(p.mv)}"><span class="orb-n">${esc(p.name)}</span><span class="orb-c"></span><span class="orb-s"></span></a>`).join("")}<button type="button" class="hopbtn uni-hop" id="hop" hidden>Hop in</button><button type="button" class="hopbtn uni-hop uni-shape" id="shape" hidden>Show as flat map</button></div>
    <div class="uni-near" id="near" hidden><b id="near-n"></b><button type="button" class="hopbtn" id="near-hop">Hop in</button><button type="button" class="hopbtn alt" id="near-shape">Show as globe</button><a class="hopbtn alt" id="near-map">Open map</a></div>
    <div class="uni-play">
      ${has26 ? `<a class="playbtn" id="play-26" href="/26" target="_blank" rel="noopener" title="Opens the game in a new tab. Shortcut: Y">${icon("play")} Play${multi ? " 26" : ""}</a>` : ""}
      ${has18 ? `<a class="playbtn${has26 ? " alt" : ""}" id="play-primary" href="js/" target="_blank" rel="noopener" title="Opens the game in a new tab">${icon("play")} Play${has26 ? " 1.8" : ""}</a>` : ""}
    </div>
    <div class="uni-find" role="search">${icon("search")}<input id="f-q" type="text" placeholder="Find a world" aria-label="Find a world" role="combobox" aria-expanded="false" aria-controls="f-l" aria-autocomplete="list" autocomplete="off" spellcheck="false"/><ul id="f-l" role="listbox" aria-label="Worlds" hidden></ul></div>
    <div class="uni-view"><button type="button" id="v-flat" title="Show every world as a flat map" aria-label="Show every world as a flat map" aria-pressed="false">${icon("map")}</button><button type="button" id="v-fit" title="Show all worlds" aria-label="Show all worlds">${icon("fit")}</button><button type="button" id="v-in" title="Zoom in" aria-label="Zoom in">${icon("plus")}</button><button type="button" id="v-out" title="Zoom out" aria-label="Zoom out">${icon("minus")}</button></div>
    <div class="uni-tools">
      <button type="button" class="pill" data-draw="d-new" aria-expanded="false">${icon("megaphone")} What's new</button>
      <button type="button" class="pill" data-draw="d-how" aria-expanded="false">${icon("book")} How it works</button>
      <a class="pill" href="/worlds#create">${icon("plus")} New world</a>
      ${replies ? `<a class="pill" href="/feedback">${icon("message")} ${replies} repl${replies === 1 ? "y" : "ies"} to your feedback</a>` : ""}
    </div>
    <div class="uni-draw" id="d-new" hidden><h3>What's new</h3>${feedHtml()}</div>
    <div class="uni-draw" id="d-how" hidden><h3>How it works</h3><ol>
      <li><b>Play</b> opens the game in a new tab and connects you by itself.</li>
      <li><b>First time only:</b> on the title screen, open <b>Edit Profile</b> and set your name to <b>${esc(me.username)}</b> so it matches your account.</li>
      <li>Each planet is a world. ${WORLD_EXPLAINER}</li>
      <li>Drag to move, right-drag (two fingers on a phone) to turn, and scroll or pinch to zoom. Drag a planet to spin it. The frame button brings every world back into view.</li>
      <li>Point at a planet and press <b>Show as flat map</b> to unroll it into its real 3D terrain. Zoom in as far as you like, and click the ground to open the map there.</li>
      <li>Point at a planet and press <b>Hop in</b> to go there, or <b>Join</b> beside a person to go to them. If the game isn't open yet, it opens and drops you there.</li>
      <li>Click a planet to open its map and see who is there. Click a person to go to where they are.</li>
      <li>A grey-rimmed planet hasn't been mapped yet, so its ground is worked out from the world's seed.</li>
    </ol><p class="hint">New here? <a href="/help">Read the guide</a></p></div>
  </section>
  <aside class="crew" id="crew" aria-label="People">
    <button type="button" class="crew-h" id="crew-h" aria-expanded="true" aria-controls="crew-l"><span>People</span><span class="crew-n" id="crew-n"></span></button>
    <div class="crew-l" id="crew-l"></div>
    <div class="crew-f"><a class="pill" href="/worlds?view=people">${icon("users")} All players and time played</a></div>
  </aside>
</div>
<script>window.UNI=${boot}</script><script src="/map/assets/universe.js?v=${mapAssetV()}"></script>
${has18 ? `<script>(function(){
  // 1.8 client choice: the WASM build is fastest where JSPI exists; iOS/Safari get the JS build.
  var ua=navigator.userAgent,ios=/iPad|iPhone|iPod/.test(ua)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1),saf=/^((?!chrome|android|crios|fxios).)*safari/i.test(ua);
  if(typeof WebAssembly!=="undefined"&&("Suspending" in WebAssembly)&&!ios&&!saf)document.getElementById("play-primary").href="wasm/";
})();</script>` : ""}`;
  // On Home, Y launches the game instead of navigating to Home.
  return shell({ title: "Home", active: "play", username: me.username, admin: me.admin, full: true, body, keys: { y: has26 ? "#play-26" : "#play-primary" } });
}
const HOME_CSS = `
.uni{height:100%;display:grid;grid-template-columns:minmax(0,1fr) var(--side);background:#05070b}
.sky{position:relative;overflow:hidden;min-width:0;touch-action:none;user-select:none;-webkit-user-select:none;cursor:grab}.sky.grab,.sky.grab .orb{cursor:grabbing}
.orbs{position:absolute;inset:0;z-index:1;isolation:isolate;pointer-events:none}.orb{pointer-events:auto}
.sky canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
.orb{position:absolute;left:0;top:0;display:block;border-radius:50%;color:var(--text);outline:0;-webkit-tap-highlight-color:transparent}
.orb-n,.orb-s{position:absolute;left:50%;transform:translateX(-50%);white-space:nowrap;text-align:center;text-shadow:0 1px 0 #000,0 0 8px #05070b,0 0 3px #05070b}
.orb-n{bottom:calc(100% + 7px);font-weight:700;font-size:.95rem;letter-spacing:-.005em;max-width:190px;overflow:hidden;text-overflow:ellipsis}
.orb-s{top:calc(100% + 7px);font-size:.78rem;color:#a9b2bf;opacity:0;transition:opacity .15s}
.orb.live .orb-s,.orb.hov .orb-s,.orb:focus-visible .orb-s{opacity:1}
.orb.live .orb-s{color:#8fe6b2}
.orb-n{transition:opacity .15s}.orb-n.off,.orb-s.off,.orb.away,.orb.dim .orb-n,.orb.dim .orb-s{opacity:0!important}.orb.away{pointer-events:none}
.orb.hov .orb-n,.orb.hov .orb-s,.orb:focus-visible .orb-n{opacity:1!important}
.orb.focus .orb-s{opacity:1}.orb.focus .orb-s::after{content:"Click to open the map";display:block;color:var(--muted)}
.hopbtn{height:28px;min-height:0;margin:0;padding:0 .8rem;border:0;border-radius:8px;background:var(--accent);color:#06140c;font-weight:750;font-size:.8rem;line-height:28px;white-space:nowrap;cursor:pointer}
.hopbtn:hover{background:#62e096;color:#06140c}.hopbtn:focus-visible{outline:2px solid #fff;outline-offset:2px}.hopbtn:disabled{opacity:.6}
.uni-hop{position:absolute;left:0;top:0;z-index:1002;pointer-events:auto;box-shadow:0 2px 12px rgba(0,0,0,.55)}.uni-hop[hidden],.sky.grab .uni-hop,.uni.fly .uni-hop{display:none}
.uni-shape,.hopbtn.alt{background:#1a2029;color:var(--text);border:1px solid var(--line2);line-height:26px}.uni-shape:hover,.hopbtn.alt:hover{background:var(--line2);color:#fff}
.orb.behind{pointer-events:none}.orb.cut .orb-c,.orb.cut .orb-s{display:none}
.orb.flat,.orb.flat .orb-c{border-radius:12px}.orb.flat .orb-c{display:none}
.uni-near{position:absolute;left:50%;bottom:64px;transform:translateX(-50%);z-index:4;display:flex;align-items:center;gap:.45rem;padding:.45rem .5rem .45rem .9rem;border-radius:12px;border:1px solid var(--line2);background:rgba(17,21,27,.92);white-space:nowrap}.uni-near[hidden]{display:none}.uni-near b{margin-right:.3rem;max-width:180px;overflow:hidden;text-overflow:ellipsis}
.uni-view button[aria-pressed="true"]{border-color:var(--accent-b);color:var(--accent)}
.uni.fly .uni-near{opacity:0;pointer-events:none}
.orb-c{position:absolute;inset:-5px;border-radius:50%;border:2px solid transparent;transition:border-color .15s}
.orb.hov .orb-c{border-color:rgba(230,233,238,.55)}
.orb:focus-visible .orb-c{border-color:var(--accent)}
.orb.lit .orb-c{border-color:var(--accent)}
.orb.hov,.orb:focus-visible{z-index:1001!important}
.uni.nogl .orb{background:#1a2029 center/cover;image-rendering:pixelated;box-shadow:inset -14px -14px 30px rgba(0,0,0,.65)}
.uni-play{position:absolute;top:20px;left:50%;transform:translateX(-50%);display:flex;gap:.6rem;z-index:4}
.playbtn{display:flex;align-items:center;justify-content:center;gap:.55rem;min-width:176px;height:52px;border-radius:12px;background:var(--accent);color:#06140c;font-weight:800;font-size:1.12rem;box-shadow:inset 0 -4px 0 rgba(0,0,0,.2)}
.playbtn .ic{fill:currentColor}
.playbtn:hover{background:#62e096;color:#06140c}.playbtn:active{transform:translateY(1px)}
.playbtn:focus-visible{outline:2px solid #fff;outline-offset:3px}
.playbtn.alt{background:#1a2029;color:var(--text);min-width:120px}
.uni-find{position:absolute;top:20px;left:16px;z-index:5;width:min(230px,calc(50% - 116px));cursor:auto}
.uni-find>.ic{position:absolute;left:12px;top:12px;width:16px;height:16px;color:var(--dim);pointer-events:none}
.uni-find input{width:100%;height:40px;margin:0;padding:0 .7rem 0 2.2rem;border-radius:10px;border:1px solid var(--line2);background:rgba(17,21,27,.9);color:var(--text);font-size:.92rem}
.uni-find ul{position:absolute;top:46px;left:0;width:max(100%,250px);max-height:min(340px,50vh);overflow:auto;margin:0;padding:.35rem;list-style:none;background:#11151b;border:1px solid var(--line2);border-radius:12px;box-shadow:0 18px 50px rgba(0,0,0,.6)}
.uni-find li{display:flex;justify-content:space-between;gap:.8rem;margin:0;padding:.5rem .6rem;border-radius:8px;font-size:.9rem;cursor:pointer}
.uni-find li b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:650}.uni-find li span{flex:none;font-size:.8rem;color:var(--dim)}
.uni-find li:hover,.uni-find li[aria-selected="true"]{background:var(--panel2)}.uni-find li.none{color:var(--muted);cursor:default;background:none}
.uni-view{position:absolute;right:16px;bottom:16px;z-index:4;display:flex;flex-direction:column;gap:.4rem}
.uni-view button{display:flex;align-items:center;justify-content:center;width:40px;height:40px;padding:0;margin:0;border-radius:10px;border:1px solid var(--line2);background:rgba(17,21,27,.9);color:var(--text)}
.uni-view button:hover{background:var(--line2)}.uni-view button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}.uni-view .ic{width:18px;height:18px;margin:0}
.uni-tools{position:absolute;left:16px;bottom:16px;display:flex;gap:.45rem;flex-wrap:wrap;z-index:4;max-width:calc(100% - 90px)}
.uni-tools .pill{min-height:36px;padding:0 .75rem;background:rgba(17,21,27,.9)}
.uni-tools .pill[aria-expanded="true"]{border-color:var(--accent-b);color:#fff}
.uni-draw{position:absolute;left:16px;bottom:62px;z-index:5;width:min(400px,calc(100% - 32px));max-height:min(520px,calc(100% - 150px));overflow:auto;background:#11151b;border:1px solid var(--line2);border-radius:12px;padding:1rem 1.1rem;box-shadow:0 18px 50px rgba(0,0,0,.6)}
.uni-draw ol{margin:0;padding-left:1.15rem;font-size:.9rem}.uni-draw li{margin:.35rem 0}
.uni.fly .orbs,.uni.fly .orb,.uni.fly .uni-find,.uni.fly .uni-view,.uni.fly .uni-play,.uni.fly .uni-tools,.uni.fly .uni-draw{opacity:0;pointer-events:none}
.orbs,.uni-play,.uni-tools,.uni-find,.uni-view{transition:opacity .25s}
.crew{display:flex;flex-direction:column;min-height:0;border-left:1px solid var(--line);background:linear-gradient(180deg,#0f1318,#0b0e12);z-index:6}
.crew-h{display:flex;align-items:center;justify-content:space-between;width:100%;height:68px;padding:0 1.3rem;border:0;background:none;border-radius:0;font-size:1.02rem;font-weight:800;letter-spacing:-.02em;text-align:left;cursor:default}
.crew-n{font-size:.82rem;font-weight:600;letter-spacing:0;color:var(--muted)}
.crew-l{flex:1;min-height:0;overflow-y:auto;scrollbar-width:thin;scrollbar-color:var(--line2) transparent;padding:0 .75rem}
.crew-g{font:700 .62rem var(--mono);letter-spacing:.14em;text-transform:uppercase;color:var(--dim);padding:.8rem .6rem .3rem}.crew-g:first-child{padding-top:.2rem}
.per{display:flex;align-items:center;gap:.6rem;padding:.48rem .6rem;margin-bottom:.15rem;border-radius:8px;border:1px solid transparent;color:#aeb6c2;min-width:0}

.per-r{position:relative}.per-j{position:absolute;right:.5rem;top:50%;transform:translateY(-50%);opacity:0;pointer-events:none}
.per-r:hover .per-j,.per-r:focus-within .per-j{opacity:1;pointer-events:auto}
.per-r.can:hover .per-t,.per-r.can:focus-within .per-t{padding-right:54px}.per-r.can:hover em,.per-r.can:focus-within em{display:none}
@media (hover:hover){.per-r.can:hover .per-b i,.per-r.can:focus-within .per-b i{display:none}}
.per-r:hover a.per,a.per:focus-visible{background:var(--panel2);color:var(--text);outline:0}
.per-t{min-width:0;flex:1}.per-a,.per-b{display:flex;align-items:baseline;gap:.35rem;min-width:0}
.per-a b{font-size:.9rem;font-weight:600;line-height:1.35;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.per i,.per em{font-style:normal;flex:none;white-space:nowrap;color:var(--dim)}.per-a i{font-size:.75rem}.per em{margin-left:auto;font-size:.72rem}
.per-b{font-size:.76rem;line-height:1.4;color:var(--muted)}.per-b span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.per-b i{overflow:hidden;text-overflow:ellipsis;flex:0 1 auto}
@media (hover:none){.per-j{opacity:1;pointer-events:auto}.per-r.can .per-t{padding-right:60px}.hopbtn.per-j{height:34px;line-height:34px}}
.per em.on{color:var(--accent);font-weight:650}
.crew-f{margin:0 .75rem;padding:.75rem 0;border-top:1px solid var(--line)}.crew-f .pill{display:flex;justify-content:center;width:100%;min-height:38px;font-size:.8rem;white-space:nowrap}
@media (max-width:900px){
  .uni{position:relative;display:block}.sky{height:calc(100% - 57px)}
  .crew{position:absolute;left:0;right:0;bottom:0;border-left:0;border-top:1px solid var(--line)}
  .crew-h{cursor:pointer;padding:0 1rem;height:56px}
  .crew.shut .crew-l,.crew.shut .crew-f{display:none}
  .crew-l{max-height:44dvh}
  .orb-n{font-size:.8rem;max-width:104px;bottom:calc(100% + 4px)}.orb-s{font-size:.72rem;top:calc(100% + 3px)}
  .uni-find{top:auto;bottom:54px;left:10px;width:min(230px,calc(100% - 70px))}.uni-find input{font-size:16px}.uni-find ul{top:auto;bottom:46px}
  .uni-view{right:10px;bottom:54px}#v-in,#v-out{display:none}
  .uni-near{bottom:150px;max-width:calc(100% - 16px)}.uni-near b{max-width:74px}.uni-near .hopbtn{padding:0 .6rem}
  .uni-play{top:12px}.playbtn{height:46px;min-width:150px}
  .uni-tools{left:10px;right:0;bottom:10px;max-width:none;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;gap:.35rem}.uni-tools .pill{flex:none;padding:0 .55rem;font-size:.8rem}.uni-draw{left:10px;bottom:54px;width:calc(100% - 20px)}
}
.mp-toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:95;max-width:min(92vw,520px);padding:.6rem .9rem;border-radius:10px;background:#13291d;border:1px solid var(--accent-d);color:#cdeede;font-size:.9rem;display:none}
.mp-toast.show{display:block}
.mp-toast.err{background:#2c151b;border-color:#6b2c39;color:#ffb3c0}
@media (prefers-reduced-motion:reduce){.orbs,.uni-play,.uni-tools{transition:none}}
`;

export function mountChangelog(app: Hono): void {
  app.get("/", async (c) => {
    const s = await currentSession(c);
    if (!s) return c.redirect("/login");
    c.header("Cache-Control", "no-store");
    return c.html(await homePage({ sub: s.sub, username: s.username, admin: !!s.admin }));
  });

  // Public-ish JSON feed (still behind the session gate at the Caddy layer for
  // the play page; harmless if read directly). Cached briefly by the browser.
  app.get("/whats-new", (c) => {
    c.header("Cache-Control", "public, max-age=300");
    return c.json({ releases: CHANGELOG });
  });
}
