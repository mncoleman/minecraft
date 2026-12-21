// Server-side build scripts: the AI sends a short JavaScript program that loops,
// does maths and noise, reads the terrain and places blocks here, instead of
// streaming huge block lists through the conversation.
//
// Isolation: the script runs in QuickJS compiled to WebAssembly (quickjs-emscripten),
// inside a Bun Worker (script_worker.ts). The VM has no host objects except a few
// functions taking numbers and strings: no network, files, process, timers or
// modules. Its wasm memory is capped, CPU time is checked by an interrupt handler,
// and the panel kills the whole worker if it runs past the wall-clock limit, so a
// script can't stall or crash the panel. Everything it reads or builds is asked of
// this thread, in the one world the caller was allowed to build in, under the
// caller's name: every block goes through the plugin's /build (deny list, caps,
// undo journal) and every job is recorded for undo.
import { MessageChannel } from "node:worker_threads";
import { type Ctx, Cells, buildCells, mergeVerify, getTemplate, pasteTemplate, ground } from "./buildtools.ts";
import { makePlan, getPlan, buildPlan, PLAN_KINDS } from "./generators.ts";

const SCRIPT_CHUNKS = 3_000;
export const SCRIPT_LIMITS = { memoryMb: 48, cpuMs: 10_000, wallMs: 180_000, blocks: 500_000, hostCalls: 200, outputChars: 8_000, codeChars: 50_000 };
const running = new Set<string>();
let runningAll = 0;

export async function runScript(ctx: Ctx, code: string, label: string): Promise<any> {
  if (typeof code !== "string" || !code.trim()) throw new Error("code: the script to run.");
  if (code.length > SCRIPT_LIMITS.codeChars) throw new Error(`Scripts are limited to ${SCRIPT_LIMITS.codeChars.toLocaleString("en-US")} characters.`);
  if (running.has(ctx.userId)) throw new Error("You already have a script running; wait for it to finish.");
  if (runningAll >= 1) throw new Error("Another script is running on the server right now; try again in a minute.");
  running.add(ctx.userId); runningAll++;
  const jobs: string[] = [], verifies: any[] = [], errors: string[] = [];
  let placed = 0, extraBlocks = 0;
  let worker: Worker | null = null;
  try {
    worker = new Worker(new URL("./script_worker.ts", import.meta.url).href);
    const w = worker;
    const budget = (scriptBlocks: number, more: number) => {
      if (scriptBlocks + extraBlocks + more > SCRIPT_LIMITS.blocks) throw new Error(`that would take the script past ${SCRIPT_LIMITS.blocks.toLocaleString("en-US")} blocks`);
      extraBlocks += more;
    };
    // World reads load chunks on the game's main thread: at most SCRIPT_CHUNKS per script in total.
    let chunks = 0;
    const charge = (x1: number, z1: number, x2: number, z2: number) => {
      const n = (Math.abs((x2 >> 4) - (x1 >> 4)) + 1) * (Math.abs((z2 >> 4) - (z1 >> 4)) + 1);
      if ((chunks += n) > SCRIPT_CHUNKS) throw new Error(`the script's reads would cover more than ${SCRIPT_CHUNKS.toLocaleString("en-US")} chunks in total; read smaller areas`);
    };
    const handle = async (fn: string, a: any): Promise<any> => {
      if (fn === "flush") {
        const cells = Cells.fromFlat(a.palette, a.flat, SCRIPT_LIMITS.blocks);
        const r = await buildCells(ctx, cells, a.label || label, { verify: true });
        jobs.push(...r.jobs); verifies.push(...r.verify); errors.push(...r.errors); placed += r.placed;
        if (r.errors.length) throw new Error("build failed: " + r.errors.join("; "));
        return { jobs: r.jobs, placed: r.placed, verify: mergeVerify(r.verify) };
      }
      if (fn === "ground") {
        const [x1, z1, x2, z2] = a as number[];
        if ((Math.abs(x2 - x1) + 1) * (Math.abs(z2 - z1) + 1) > 262_144) throw new Error("ground(): at most 512x512 columns per call");
        charge(x1, z1, x2, z2);
        const g = await ground(ctx, x1, z1, x2, z2);
        return { x0: g.x0, z0: g.z0, nx: g.nx, nz: g.nz, h: [...g.h], top: [...g.top], floor: [...g.floor], water: [...g.water], built: [...g.built], surface: g.surface.map((s) => s ?? null) };
      }
      if (fn === "read") {
        const o = JSON.parse(a.json);
        const v3 = (p: any, n: string) => { if (!Array.isArray(p) || p.length !== 3 || !p.every((q: any) => Number.isInteger(q))) throw new Error(`${n}: [x,y,z] integers`); return p; };
        charge(v3(o.from, "from")[0], o.from[2], v3(o.to, "to")[0], o.to[2]);
        if (a.kind === "survey") return ctx.plugin("/survey", { world: ctx.world, from: v3(o.from, "from"), to: v3(o.to, "to") }, 60000, ctx.srv);
        const mode = String(o.mode ?? "heightmap");
        if (!/^(heightmap|blocks|find|count|slice)$/.test(mode)) throw new Error("scan mode: heightmap | blocks | find | count | slice");
        const body: any = { world: ctx.world, mode, from: v3(o.from, "from"), to: v3(o.to, "to") };
        for (const k of ["step", "encoding", "blocks", "limit", "states", "top", "y"]) if (o[k] !== undefined) body[k] = o[k];
        return ctx.plugin("/scan", body, 60000, ctx.srv);
      }
      if (fn === "paste") {
        const t = getTemplate(ctx.userId, ctx.srv, a.name);
        if (!t) throw new Error(`no template called '${a.name}' (yours only; see templates)`);
        const at = JSON.parse(a.at), o = JSON.parse(a.o);
        if (!Array.isArray(at) || at.length !== 3 || !at.every((q: any) => Number.isInteger(q))) throw new Error("paste(name, [x,y,z], {rotate, mirror, skip_air})");
        budget(a.blocks, t.blocks);
        const r = await pasteTemplate(ctx, t, at, { rotate: o.rotate, mirror: o.mirror, skipAir: o.skip_air, label: `${label}: paste ${t.name}` });
        if (r.id) jobs.push(r.id);
        if (r.verify) verifies.push(r.verify);
        placed += r.placed || 0;
        return r;
      }
      if (fn === "plan") {
        if (!PLAN_KINDS.includes(a.kind)) throw new Error(`plan kind: ${PLAN_KINDS.join(" | ")}`);
        return makePlan(ctx, a.kind, JSON.parse(a.params));
      }
      if (fn === "buildPlan") {
        const p = getPlan(a.id, ctx.userId);
        budget(a.blocks, p.cells.size);
        const r = await buildPlan(ctx, p, false);
        jobs.push(...r.jobs); placed += r.placed || 0;
        if (r.verify) verifies.push(r.verify);
        return r;
      }
      throw new Error("unknown call");
    };
    const { port1, port2 } = new MessageChannel();
    const result: any = await new Promise((resolve) => {
      // hard stop: the script's own time plus up to 5 minutes for its last build
      const kill = setTimeout(() => { w.terminate(); resolve({ error: `stopped: over ${SCRIPT_LIMITS.wallMs / 1000 + 300} s` }); }, SCRIPT_LIMITS.wallMs + 300_000);
      port1.on("message", (m: any) => {
        const answer = (msg: any) => { try { port1.postMessage(msg); } catch { /* worker gone */ } const c = new Int32Array(m.ctl); Atomics.store(c, 0, 1); Atomics.notify(c, 0); };
        handle(String(m.fn), m.args).then(
          (value) => answer({ id: m.id, value }),
          (err) => answer({ id: m.id, error: String(err?.message || err).slice(0, 400) }));
      });
      w.onmessage = (e: MessageEvent) => { if (e.data?.type === "done") { clearTimeout(kill); resolve(e.data.result); } };
      w.onerror = (e: any) => { clearTimeout(kill); resolve({ error: "script runner failed: " + String(e?.message || e).slice(0, 200) }); };
      w.postMessage({ type: "run", code, world: ctx.world, limits: SCRIPT_LIMITS, port: port2 }, [port2 as any]);
    });
    port1.close();
    const res: any = { ok: !result.error && !errors.length, jobs, placed, verify: mergeVerify(verifies) };
    if (result.error) res.error = result.error;
    if (result.notBuilt) res.not_built = `${result.notBuilt} pending blocks were not built because the script failed`;
    if (result.result !== undefined) res.result = result.result;
    if (result.output) res.output = result.output;
    if (result.used) res.used = result.used;
    if (jobs.length) res.next = "Undo with undo(id) for each job id.";
    return res;
  } finally {
    try { worker?.terminate(); } catch { /* gone */ }
    running.delete(ctx.userId); runningAll--;
  }
}
