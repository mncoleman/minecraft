// A sparse block set keyed by position, shared by generators, scripts (also inside
// the script worker) and job splitting. No imports: safe to load in a Worker.
const SPAN = 32768, YOFF = 128;
export class Cells {
  /** Hard cap on cells (memory: ~130 bytes each) and on distinct block states (the plugin takes 4,096 per job). */
  limit = 1_000_000;
  private map = new Map<number, number>();
  palette: string[] = [];
  private idx = new Map<string, number>();
  constructor(public ox: number, public oz: number) {}
  key(x: number, y: number, z: number): number {
    const lx = x - this.ox + SPAN / 2, lz = z - this.oz + SPAN / 2, ly = y + YOFF;
    if (lx < 0 || lx >= SPAN || lz < 0 || lz >= SPAN || ly < 0 || ly >= 2048) throw new Error(`(${x}, ${y}, ${z}) is too far from the rest of the build (keep one plan within ±16000 blocks and y -64..1023).`);
    return (lx * SPAN + lz) * 2048 + ly;
  }
  unkey(k: number): [number, number, number] {
    const ly = k % 2048, r = (k - ly) / 2048, lz = r % SPAN, lx = (r - lz) / SPAN;
    return [lx - SPAN / 2 + this.ox, ly - YOFF, lz - SPAN / 2 + this.oz];
  }
  pi(block: string): number {
    let i = this.idx.get(block);
    if (i === undefined) {
      if (this.palette.length >= 4096) throw new Error("more than 4,096 different block states in one build; use fewer variants");
      i = this.palette.length; this.palette.push(block); this.idx.set(block, i); }
    return i;
  }
  private room(k: number): void { if (this.map.size >= this.limit && !this.map.has(k)) throw new Error(`more than ${this.limit.toLocaleString("en-US")} blocks in one plan or script; split it`); }
  set(x: number, y: number, z: number, block: string): void { const k = this.key(x, y, z); this.room(k); this.map.set(k, this.pi(block)); }
  /** Only if nothing is planned there yet. */
  add(x: number, y: number, z: number, block: string): void { const k = this.key(x, y, z); if (!this.map.has(k)) { this.room(k); this.map.set(k, this.pi(block)); } }
  /** Flat [x,y,z,paletteIndex,...] for sending across a worker boundary. */
  toFlat(): Int32Array { const f = new Int32Array(this.map.size * 4); let n = 0; for (const [k, i] of this.map) { const [x, y, z] = this.unkey(k); f[n++] = x; f[n++] = y; f[n++] = z; f[n++] = i; } return f; }
  static fromFlat(palette: string[], f: Int32Array, limit: number): Cells {
    const c = new Cells(f.length ? f[0] : 0, f.length ? f[2] : 0); c.limit = limit;
    for (let n = 0; n + 3 < f.length; n += 4) { const b = palette[f[n + 3]]; if (b === undefined) throw new Error("bad palette index"); c.set(f[n], f[n + 1], f[n + 2], b); }
    return c;
  }
  get(x: number, y: number, z: number): string | undefined { const i = this.map.get(this.key(x, y, z)); return i === undefined ? undefined : this.palette[i]; }
  delete(x: number, y: number, z: number): void { this.map.delete(this.key(x, y, z)); }
  get size(): number { return this.map.size; }
  *entries(): Generator<[number, number, number, string]> { for (const [k, i] of this.map) { const [x, y, z] = this.unkey(k); yield [x, y, z, this.palette[i]]; } }
  bbox(): { from: number[]; to: number[] } | null {
    let a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity];
    for (const k of this.map.keys()) { const p = this.unkey(k); for (let d = 0; d < 3; d++) { a[d] = Math.min(a[d], p[d]); b[d] = Math.max(b[d], p[d]); } }
    return this.map.size ? { from: a, to: b } : null;
  }
  counts(): Array<[string, number]> {
    const c = new Map<number, number>();
    for (const i of this.map.values()) c.set(i, (c.get(i) || 0) + 1);
    return [...c].map(([i, n]) => [short(this.palette[i]), n] as [string, number]).reduce((acc, [b, n]) => {
      const hit = acc.find((e) => e[0] === b); if (hit) hit[1] += n; else acc.push([b, n]); return acc;
    }, [] as Array<[string, number]>).sort((p, q) => q[1] - p[1]);
  }
}
export const short = (b: string) => b.replace(/^minecraft:/, "").replace(/\[.*$/, "");
export function countsText(c: Array<[string, number]>, k = 6): string {
  const s = c.slice(0, k).map(([b, n]) => `${b} ${n.toLocaleString("en-US")}`).join(", ");
  return c.length > k ? `${s}, +${c.length - k} more kinds` : s;
}
