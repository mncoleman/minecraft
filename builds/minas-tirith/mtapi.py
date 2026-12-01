"""Tiny client for the ClaudeBuild API on the 26 server, over SSH.

Every call resolves the container IP and token on the server, so nothing
secret or volatile lives here. Builds are split into batches under the
plugin's 200k-block cap; each job id is appended to jobs.log so any stage can
be undone later with the MCP `undo` tool.
"""
import json, os, subprocess, time

HOST = "ubuntu@161.153.110.196"
KEY = os.path.expanduser("~/.ssh/id_mncoleman_arm.key")
WORLD = "middleearth"
LOG = os.path.join(os.path.dirname(__file__), "jobs.log")
REMOTE = (
    "TOK=$(sudo grep api-token /home/ubuntu/minecraft/server26/data/plugins/ClaudeBuild/config.yml"
    " | sed 's/.*: *//;s/[\"\\x27]//g'); "
    "IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' mc-eagler26); "
    "curl -sS -m 900 -X POST -H \"Authorization: Bearer $TOK\" -H 'Content-Type: application/json' "
    "--data-binary @- http://$IP:25581%s"
)


def call(path, body):
    out = subprocess.run(["ssh", "-i", KEY, HOST, REMOTE % path], input=json.dumps(body),
                         capture_output=True, text=True, timeout=1000)
    if out.returncode != 0 or not out.stdout.strip():
        raise RuntimeError(f"{path} failed: {out.stderr.strip()[:500]}")
    return json.loads(out.stdout)


def heightmap(x0, z0, x1, z1):
    """{(x,z): (ground_y, surface_block)} for a box, in 128x128 tiles."""
    res = {}
    for ax in range(x0, x1 + 1, 128):
        for az in range(z0, z1 + 1, 128):
            bx, bz = min(ax + 127, x1), min(az + 127, z1)
            d = call("/scan", {"world": WORLD, "mode": "heightmap", "from": [ax, 0, az], "to": [bx, 0, bz]})
            pal = d["palette"]
            for j, (row, srow) in enumerate(zip(d["ground_y"].strip().split("\n"), d["surface"].strip().split("\n"))):
                for i, (v, c) in enumerate(zip(row.split(), srow)):
                    if v != "?":
                        res[(ax + i, az + j)] = (int(v), pal.get(c, ""))
    return res


def build(label, ops, est_blocks):
    """Submit ops (already sized under the cap) and wait for completion."""
    st = call("/build", {"world": WORLD, "actor": "Claude", "label": label, "ops": ops,
                         "only_air": False, "wait_ms": 20000})
    if "error" in st:
        raise RuntimeError(f"{label}: {st['error']}")
    jid = st["id"]
    with open(LOG, "a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M')}\t{jid}\t{label}\t~{est_blocks} blocks\n")
    while st.get("state") not in ("done", "failed", "cancelled"):
        st = call("/job", {"id": jid, "wait_ms": 20000})
    if st["state"] != "done" or st.get("skipped_ungenerated_chunks", 0):
        raise RuntimeError(f"{label} ({jid}) ended {st.get('state')}, ungenerated skipped "
                           f"{st.get('skipped_ungenerated_chunks')}")
    return st


class Batcher:
    """Collects fills, merges vertical columns into boxes along z, and flushes in
    batches under the plugin caps (2,000 ops and 200k blocks per build)."""
    CAP_BLOCKS = 180_000
    CAP_OPS = 1_900
    CAP_CHUNKS = 1_000
    SMALL = 6
    CAP_HEAVY = 1_900   # plugin: max 2,000 fluid/falling/waterlogged blocks per build
    HEAVY = ("water", "lava", "sand", "gravel", "concrete_powder", "anvil", "waterlogged=true", "suspicious", "dragon_egg", "scaffolding", "pointed_dripstone")

    def __init__(self, label):
        self.label, self.cols, self.part, self.jobs, self.n = label, [], 0, [], 0

    def fill(self, a, b, block):
        x0, x1 = sorted((a[0], b[0])); y0, y1 = sorted((a[1], b[1])); z0, z1 = sorted((a[2], b[2]))
        self.cols.append((x0, x1, y0, y1, z0, z1, block, len(self.cols)))   # last field: write order

    def set(self, p, block):
        self.fill(p, p, block)

    def _merged(self):
        # merge runs that share x-span, y-span and block and touch along z
        # A merged box takes the EARLIEST write order of its parts. (Taking the latest
        # let a merged clear land after another column's fill: the hole at x 514-520.)
        # Stages that clear and then build should flush() between the two passes.
        key = lambda c: (c[0], c[1], c[2], c[3], c[6], c[4])
        out = []
        for c in sorted(self.cols, key=key):
            if out:
                o = out[-1]
                if (o[0], o[1], o[2], o[3], o[6]) == (c[0], c[1], c[2], c[3], c[6]) and c[4] <= o[5] + 1:
                    out[-1] = (o[0], o[1], o[2], o[3], o[4], max(o[5], c[5]), o[6], min(o[7], c[7])); continue
            out.append(c)
        # second pass: merge boxes that share z-span, y-span and block and touch along x
        out2 = []
        for c in sorted(out, key=lambda c: (c[4], c[5], c[2], c[3], c[6], c[0])):
            if out2:
                o = out2[-1]
                if (o[4], o[5], o[2], o[3], o[6]) == (c[4], c[5], c[2], c[3], c[6]) and c[0] <= o[1] + 1:
                    out2[-1] = (o[0], max(o[1], c[1]), o[2], o[3], o[4], o[5], o[6], min(o[7], c[7])); continue
            out2.append(c)
        return out2

    def flush(self):
        if not self.cols:
            return
        boxes = self._merged()
        # Strictly in the order the generator wrote them (later writes win). Grouping
        # by area here once let a clear in one area land after a fill in the next
        # (the slot through the esplanade at x=512). Generators walk x then z, so
        # batches stay compact enough for the 1,024-chunk limit.
        boxes.sort(key=lambda c: c[7])
        # Small boxes (<= SMALL blocks) are packed, in order, into one 'blocks' op so
        # terrain-style work doesn't hit the 2,000-op cap; big boxes stay 'fill' ops.
        ops, n, chunks, cur, heavy = [], 0, set(), None, 0
        for (x0, x1, y0, y1, z0, z1, blk, _o) in boxes:
            vol = (x1 - x0 + 1) * (y1 - y0 + 1) * (z1 - z0 + 1)
            hv = vol if (blk != "air" and any(k in blk for k in self.HEAVY) and "sandstone" not in blk) else 0
            cs = {(cx, cz) for cx in range(x0 >> 4, (x1 >> 4) + 1) for cz in range(z0 >> 4, (z1 >> 4) + 1)}
            nops = len(ops) + (0 if (vol <= self.SMALL and cur is not None) else 1)
            if ops and (n + vol > self.CAP_BLOCKS or nops > self.CAP_OPS or len(chunks | cs) > self.CAP_CHUNKS or heavy + hv > self.CAP_HEAVY):
                self._send(ops, n); ops, n, chunks, cur, heavy = [], 0, set(), None, 0
            heavy += hv
            if vol <= self.SMALL:
                if cur is None:
                    cur = {"type": "blocks", "origin": [0, 0, 0], "list": []}
                    ops.append(cur)
                for x in range(x0, x1 + 1):
                    for y in range(y0, y1 + 1):
                        for z in range(z0, z1 + 1):
                            cur["list"].append([x, y, z, blk])
            else:
                cur = None
                ops.append({"type": "fill", "from": [x0, y0, z0], "to": [x1, y1, z1], "block": blk})
            n += vol
            chunks |= cs
        self._send(ops, n)
        self.cols = []

    def _send(self, ops, n):
        self.part += 1
        self.n += n
        st = build(f"{self.label} part {self.part}", ops, n)
        self.jobs.append(st["id"])
        print(f"  {self.label} part {self.part}: {st['id']} {len(ops)} ops placed {st.get('placed')}", flush=True)
