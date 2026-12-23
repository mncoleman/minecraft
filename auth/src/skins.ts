// ── Skins tab ────────────────────────────────────────────────────────────────
// The 26 client's Edit Profile skin dropdown doesn't open (client bug in the
// Eaglercraft 26.3 zeus build, reproduced 2026-12-18), but "Add Skin" uploads a
// PNG fine. This page offers every built-in preset (extracted from the client's
// assets.epk) and our Middle-earth skins (auth/scripts/make_middle_earth_skins.py)
// as downloads, with the steps to apply one.

import type { Hono, Context } from "hono";
import { readdir } from "node:fs/promises";
import { currentSession } from "./session.ts";
import { shell, esc, pageHead, panel, profileTabs } from "./layout.ts";

const DIR = new URL("../public/skins/", import.meta.url).pathname;
const SAFE = /^[a-z0-9][a-z0-9._-]{0,60}\.png$/;

function label(file: string): string {
  const base = file.replace(/\.png$/, "").replace(/^(me|mv)-/, "").replace(/^\d+\./, "");
  return base.split(/[_-]/).map((w) => w[0].toUpperCase() + w.slice(1)).join(" ");
}

async function skinsPage(m: { username: string; admin: boolean }): Promise<string> {
  const files = (await readdir(DIR)).filter((f) => SAFE.test(f)).sort();
  const me = files.filter((f) => f.startsWith("me-"));
  const mv = files.filter((f) => f.startsWith("mv-"));
  const presets = files.filter((f) => !/^(me|mv)-/.test(f));
  const card = (f: string) => `<div class="card sk-card">
  <canvas class="sk-fig" width="16" height="32" data-src="/skins/${esc(f)}" aria-label="${esc(label(f))}"></canvas>
  <b>${esc(label(f))}</b>
  <a class="pill" href="/skins/${esc(f)}" download="${esc(f)}">Download</a>
</div>`;
  const css = `<style>
.sk-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(9.5rem,1fr));gap:.75rem}
.sk-card{display:flex;flex-direction:column;align-items:center;gap:.45rem;text-align:center}
.sk-fig{width:64px;height:128px;image-rendering:pixelated}
.sk-steps{margin:.2rem 0 0;padding-left:1.2rem}
</style>`;
  const js = `<script>
document.querySelectorAll(".sk-fig").forEach(function(cv){
  var im=new Image(); im.onload=function(){
    var g=cv.getContext("2d"); g.imageSmoothingEnabled=false;
    function p(sx,sy,w,h,dx,dy){g.drawImage(im,sx,sy,w,h,dx,dy,w,h);}
    p(8,8,8,8,4,0); p(40,8,8,8,4,0);            // face + hat layer
    p(20,20,8,12,4,8); p(44,20,4,12,0,8);        // body, right arm
    if(im.height>=64){p(36,52,4,12,12,8);p(20,52,4,12,8,20);} else {p(44,20,4,12,12,8);p(4,20,4,12,8,20);}
    p(4,20,4,12,4,20);                           // right leg
  }; im.src=cv.getAttribute("data-src");
});
</script>`;
  const how = `<ol class="sk-steps">
<li>Press <b>Download</b> under the skin you want.</li>
<li>In the game, go to the <b>main menu</b> (leave the server if you're in one) and open <b>Edit Profile</b>.</li>
<li>Press <b>Add Skin</b>, pick the file you downloaded, then <b>Done</b>.</li>
<li>Join again: other players see your new skin.</li>
</ol>
<p class="hint" style="margin:.5rem 0 0">The skin dropdown on that screen doesn't open in the current 26 client, so uploading is the way to change skins for now. Your choice is saved in your browser.</p>`;
  const body = css + pageHead({ eyebrow: "You", title: "Skins", sub: "Pick a skin, download it, and add it in the game. Marvel and Middle-earth characters and every built-in skin." }) + profileTabs("skin")
    + panel("How to change your skin", how)
    + (mv.length ? panel("Marvel", `<div class="sk-grid">${mv.map(card).join("")}</div>
<p class="hint" style="margin:.6rem 0 0">A skin only changes how you look. The suits with powers are armor: get them under <a href="/packs?view=marvel">Items, Marvel</a>.</p>`) : "")
    + panel("Middle-earth", `<div class="sk-grid">${me.map(card).join("")}</div>`)
    + panel("Built-in skins", `<div class="sk-grid">${presets.map(card).join("")}</div>`)
    + js;
  return shell({ title: "Skins", active: "skins", username: m.username, admin: m.admin, body });
}

export function mountSkins(app: Hono): void {
  app.get("/skins", async (c: Context) => {
    const s = await currentSession(c);
    if (!s) return c.redirect("/login");
    return c.html(await skinsPage({ username: s.username, admin: !!s.admin }));
  });
  app.get("/skins/:file", async (c: Context) => {
    const f = c.req.param("file") ?? "";
    if (!SAFE.test(f)) return c.text("Not found", 404);
    const file = Bun.file(DIR + f);
    if (!(await file.exists())) return c.text("Not found", 404);
    return new Response(file, { headers: { "Content-Type": "image/png", "Cache-Control": "public, max-age=86400" } });
  });
}
