"""Middle-earth long roads (world `middleearth`, server 26).

  The Great East Road   Shire east edge -> Bree -> Weathertop -> Last Bridge -> Rivendell west edge
  The Great West Road   Rivendell junction -> west of the Misty Mountains -> Gap of Rohan ->
                        north of the White Mountains -> north of Mindolluin -> the Pelennor,
                        joining the Road to Osgiliath near (800,64,1830)

Pipeline per road (python3 roads.py <stage> <road> [--dry]):
  gen      pre-generate a corridor along the base line with Chunky (rectangles)
  scan     heightmap the corridor into a local cache (scratch dir, not committed)
  route    pick the actual line inside the corridor (DP over lateral offsets:
           avoid water and steep ground), smooth it, compute the height profile
  build    terrain + road + bridges/viaducts, in Batcher parts (each logged to jobs.log)
  verify   heightmap the built road and report gaps / wrong surface
  marks    waymarkers every ~500 blocks and signposts (RCON for glowing text)

Road: 5 wide dirt_path with a coarse_dirt/gravel mix at the edges, 1-block grade
steps softened with a slab so nobody has to jump, trees cleared 3 either side,
banks cut/filled 1:1 out to 20 blocks, stone-brick bridges over water and deep
dips (piers every ~10, low arches), waymarkers every ~500.
"""
import json, math, os, pickle, subprocess, sys, time
import numpy as np
import mtapi

CACHE = os.environ.get("ROADS_CACHE", "/private/tmp/claude-501/s/109318375290/scratchpad/roads")
os.makedirs(CACHE, exist_ok=True)
DRY = "--dry" in sys.argv

# ---------------------------------------------------------------- base lines
ROADS = {
    "east": {
        "name": "Great East Road",
        # round the inland sea to the south (scouted 2026-12-20), then north to Rivendell
        "pts": [(-9215, -8061), (-8500, -8030), (-7900, -7900), (-7600, -7740), (-6700, -7720),
                (-6350, -7500), (-5400, -7470), (-5050, -7250), (-4300, -7230), (-4050, -7440),
                (-3930, -7700), (-3930, -8280), (-3810, -8440), (-3715, -8470)],
        "half": 100,      # corridor half-width the route may wander in
        "pin_start": 12, "pin_end": 12,
    },
    "west": {
        "name": "Great West Road",
        # branches off the East Road at k5060 (-4752,-7219), south down the west side of the
        # mountains, east through the Gap, along the north of the White Mountains to the Pelennor
        "pts": [(-4752, -7219), (-4760, -6900), (-4800, -6400), (-4850, -5800), (-4880, -5200),
                (-4900, -4600), (-4940, -4000), (-4980, -3500), (-5000, -3000), (-4850, -2600),
                (-4600, -2200), (-4250, -1850), (-3800, -1500), (-3300, -1200), (-2800, -900),
                (-2300, -600), (-1800, -300), (-1400, 50), (-1000, 400), (-700, 750), (-450, 1000),
                (-150, 1130), (200, 1170), (480, 1250), (640, 1420), (760, 1620), (800, 1823)],
        "half": 100,
        "pin_start": 12, "pin_end": 30,
        "junction_k": 5060,      # on the East Road
    },
}

# boxes the road must not touch (x0, z0, x1, z1)
KEEP_OUT = [
    (-9740, -8290, -9220, -7850),     # the Shire
    (-3710, -8700, -3150, -8240),     # Rivendell
    (-200, 1390, 130, 1901),          # Helm's Deep (for now)
    (-470, 1300, 400, 2400),          # Mindolluin and its ridge
]
MT_C, MT_CITY_R = (420, 1830), 245   # Minas Tirith walls


def ssh(cmd, inp=None, timeout=900):
    out = subprocess.run(["ssh", "-i", mtapi.KEY, "-o", "IdentitiesOnly=yes", "-o", "ControlMaster=auto",
                          "-o", "ControlPath=/tmp/roads-ssh-%r@%h", "-o", "ControlPersist=600", mtapi.HOST, cmd],
                         input=inp, capture_output=True, text=True, timeout=timeout)
    return out.stdout + out.stderr


def healthy():
    """The server must be healthy and answer RCON before any heavy step (owner's rule)."""
    out = ssh('docker ps --filter name=mc-eagler26 --format "{{.Status}}"; docker exec mc-eagler26 rcon-cli list </dev/null')
    ok = "(healthy)" in out and "players online" in out
    if not ok:
        raise SystemExit(f"SERVER NOT HEALTHY, stopping: {out.strip()[:300]}")
    return True


def rcon(*cmds):
    """Run console commands in one ssh session; returns the combined output."""
    script = "\n".join(cmds) + "\n"
    remote = "while IFS= read -r c; do echo \">> $c\"; docker exec mc-eagler26 rcon-cli \"$c\" </dev/null; done"
    return ssh(remote, script)


# ---------------------------------------------------------------- geometry
def densify(pts, step=1.0):
    """Points every `step` blocks along a polyline, with cumulative distance."""
    out = []
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        L = math.hypot(bx - ax, bz - az)
        n = max(1, int(L / step))
        for i in range(n):
            t = i / n
            out.append((ax + (bx - ax) * t, az + (bz - az) * t))
    out.append(pts[-1])
    return np.array(out)


def chaikin(pts, it=4):
    p = np.asarray(pts, float)
    for _ in range(it):
        q = [p[0]]
        for a, b in zip(p[:-1], p[1:]):
            q.append(0.75 * a + 0.25 * b)
            q.append(0.25 * a + 0.75 * b)
        q.append(p[-1])
        p = np.array(q)
    return p


def resample(p, step=1.0):
    """Arc-length resample of a polyline (numpy Nx2)."""
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    s = np.arange(0, d[-1], step)
    return np.c_[np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])], s


# ---------------------------------------------------------------- chunk generation
def corridor_rects(pts, half, size=480):
    """Axis-aligned rectangles (x0,z0,x1,z1) covering the corridor of the base line."""
    p, _ = resample(np.array(pts, float), 8.0)
    rects, i = [], 0
    while i < len(p):
        j = min(len(p) - 1, i + size // 8)
        seg = p[i:j + 1]
        x0, z0 = seg.min(axis=0) - half
        x1, z1 = seg.max(axis=0) + half
        rects.append((int(x0), int(z0), int(x1), int(z1)))
        i = j + 1
    return rects


def chunky_progress():
    return ssh("docker exec mc-eagler26 rcon-cli 'chunky progress'")


def split_rect(x0, z0, x1, z1, side=400):
    """Pieces of at most side x side (Chunky radius <= 200, owner's rule)."""
    out = []
    for ax in range(x0, x1 + 1, side):
        for az in range(z0, z1 + 1, side):
            out.append((ax, az, min(x1, ax + side - 1), min(z1, az + side - 1)))
    return out


def gen_rects(rects, tag):
    done_f = os.path.join(CACHE, f"gen_{tag}.json")
    done = json.load(open(done_f)) if os.path.exists(done_f) else []
    pieces = [p for r in rects for p in split_rect(*r)]
    for k, p in enumerate(pieces):
        if list(p) in done:
            continue
        print(f"gen {tag} {k+1}/{len(pieces)}: {p}", flush=True)
        if chunky_rect(*p):
            done.append(list(p)); json.dump(done, open(done_f, "w"))


def stage_gen(road):
    r = ROADS[road]
    gen_rects(corridor_rects(r["pts"], r["half"] + 24, 320), "c_" + road)
    print("gen done", flush=True)


# ---------------------------------------------------------------- scouting (a lattice of 1-chunk strips)
SCOUT = {
    "east": {"box": (-9312, -10304, -3584, -5824), "step": 256},
    "west": {"box": (-6400, -8640, 1280, 1920), "step": 320},
}


def scout_lines(name):
    x0, z0, x1, z1 = SCOUT[name]["box"]; st = SCOUT[name]["step"]
    xs = list(range(x0, x1 + 1, st)); zs = list(range(z0, z1 + 1, st))
    return xs, zs


def chunky_rect(x0, z0, x1, z1):
    assert x1 - x0 <= 400 and z1 - z0 <= 400, "chunky radius must stay <= 200"
    while "No tasks running" not in chunky_progress():
        time.sleep(5)
    healthy()
    out = rcon("chunky world middleearth", "chunky shape rectangle",
               f"chunky corners {x0} {z0} {x1} {z1}", "chunky start")
    if "Task started" not in out:
        print(out); return False
    time.sleep(3)
    while "No tasks running" not in chunky_progress():
        time.sleep(5)
    return True


def stage_scoutgen(name):
    xs, zs = scout_lines(name)
    x0, z0, x1, z1 = SCOUT[name]["box"]
    jobs = [p for x in xs for p in split_rect(x + 8, z0, x + 8, z1)] + [p for z in zs for p in split_rect(x0, z + 8, x1, z + 8)]
    done_f = os.path.join(CACHE, f"scoutgen_{name}.json")
    done = json.load(open(done_f)) if os.path.exists(done_f) else []
    for n, j in enumerate(jobs):
        if list(j) in done:
            continue
        print(f"scout gen {name} {n+1}/{len(jobs)} {j}", flush=True)
        if chunky_rect(*j):
            done.append(list(j)); json.dump(done, open(done_f, "w"))


def stage_scoutscan(name, xlo=-10**6, xhi=10**6):
    """Scan the generated strips in 16x128 boxes, one request at a time (owner's rule);
    keeps the line through the middle of each strip -> {(x,z): (y, block)}."""
    xs, zs = scout_lines(name)
    x0, z0, x1, z1 = SCOUT[name]["box"]
    f = os.path.join(CACHE, f"scout_{name}.pkl")
    data = pickle.load(open(f, "rb")) if os.path.exists(f) else {}
    boxes = []
    for x in xs:
        if xlo <= x <= xhi:
            cx = (x + 8) >> 4 << 4
            boxes += [(cx, a, cx + 15, min(z1, a + 127)) for a in range(z0, z1 + 1, 128)]
    for z in zs:
        cz = (z + 8) >> 4 << 4
        boxes += [(a, cz, min(x1, a + 127), cz + 15) for a in range(max(x0, xlo), min(x1, xhi) + 1, 128)]
    todo = [bx for bx in boxes if (bx[0] + 8 if bx[2] - bx[0] == 15 else bx[0], bx[1] + 8 if bx[3] - bx[1] == 15 else bx[1]) not in data]
    print(f"scout scan {name}: {len(todo)} boxes", flush=True)
    for n, (ax, az, bx, bz) in enumerate(todo):
        if n % 50 == 0:
            healthy()
        d = scan1(ax, az, bx, bz)
        pal = d["palette"]
        rows = d["ground_y"].strip("\n").split("\n"); srows = d["surface"].strip("\n").split("\n")
        for j, (row, srow) in enumerate(zip(rows, srows)):
            for i, (v, c) in enumerate(zip(row.split(), srow)):
                if v == "?":
                    continue
                x, z = ax + i, az + j
                if (bx - ax == 15 and x == ax + 8) or (bz - az == 15 and z == az + 8):
                    data[(x, z)] = (int(v), pal.get(c, "").replace("minecraft:", "").split("[")[0])
        if n % 40 == 39:
            pickle.dump(data, open(f, "wb")); print(f"  {n + 1}/{len(todo)}", flush=True)
    pickle.dump(data, open(f, "wb"))


def rdp(pts, eps):
    pts = np.asarray(pts, float)
    if len(pts) < 3:
        return pts
    a, b = pts[0], pts[-1]
    v = b - a; L = np.hypot(*v) or 1e-9
    d = np.abs(v[0] * (pts[:, 1] - a[1]) - v[1] * (pts[:, 0] - a[0])) / L
    i = int(np.argmax(d))
    if d[i] > eps:
        return np.vstack([rdp(pts[:i + 1], eps)[:-1], rdp(pts[i:], eps)])
    return np.array([a, b])


def stage_lattice(name, start, end, water_w=14.0, eps=70):
    """Cheapest path over the scouted lattice from start to end -> base waypoints."""
    import heapq
    data = pickle.load(open(os.path.join(CACHE, f"scout_{name}.pkl"), "rb"))
    xs, zs = scout_lines(name)
    x0, z0, x1, z1 = SCOUT[name]["box"]
    S = 8
    nodes = set()
    for x in xs:
        for z in range(z0 + 8, z1 + 1, S):
            if (x + 8, z) in data: nodes.add((x + 8, z))
    for z in zs:
        for x in range(x0 + 8, x1 + 1, S):
            if (x, z + 8) in data: nodes.add((x, z + 8))

    def wcost(p):
        y, s = data[p]
        c = 0.0
        if is_water(s) or s == "lava":
            c += water_w
        if y > 100:
            c += 0.04 * (y - 100)
        if in_box(p[0], p[1], KEEP_OUT, 2) or math.hypot(p[0] - MT_C[0], p[1] - MT_C[1]) < MT_CITY_R + 30:
            c += 1e6
        return c

    def nbrs(p):
        for dx, dz in ((S, 0), (-S, 0), (0, S), (0, -S)):
            q = (p[0] + dx, p[1] + dz)
            if q in nodes:
                yield q
    nearest = lambda pt: min(nodes, key=lambda n: (n[0] - pt[0]) ** 2 + (n[1] - pt[1]) ** 2)
    a, b = nearest(start), nearest(end)
    dist = {a: 0.0}; prev = {}; pq = [(0.0, a)]
    while pq:
        d, p = heapq.heappop(pq)
        if p == b:
            break
        if d > dist.get(p, 1e18):
            continue
        for q in nbrs(p):
            dh = data[q][0] - data[p][0]
            c = S * (1 + 0.5 * (wcost(p) + wcost(q))) + 3.0 * dh * dh / S
            if d + c < dist.get(q, 1e18):
                dist[q] = d + c; prev[q] = p; heapq.heappush(pq, (d + c, q))
    path = [b]
    while path[-1] != a:
        path.append(prev[path[-1]])
    path = path[::-1]
    wet = sum(1 for p in path if is_water(data[p][1])) * S
    pts = [start] + path + [end]
    way = rdp(pts, eps)
    print(f"lattice {name}: {len(path) * S} blocks on lattice, ~{wet} wet; {len(way)} waypoints")
    print([tuple(int(v) for v in w) for w in way])
    return way


# ---------------------------------------------------------------- scanning
SCAN_REMOTE = (
    "TOK=$(sudo grep api-token /home/ubuntu/minecraft/server26/data/plugins/ClaudeBuild/config.yml"
    " | sed 's/.*: *//;s/[\"\\x27]//g'); "
    "IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' mc-eagler26); "
    "while IFS= read -r body; do echo \"$body\" | curl -sS -m 300 -X POST -H \"Authorization: Bearer $TOK\" "
    "-H 'Content-Type: application/json' --data-binary @- http://$IP:25581/scan; echo; echo '@@END@@'; done"
)


def scan1(ax, az, bx, bz):
    """One heightmap request (<=128x128) over the shared ssh connection."""
    assert bx - ax < 128 and bz - az < 128
    body = json.dumps({"world": mtapi.WORLD, "mode": "heightmap", "from": [ax, 0, az], "to": [bx, 0, bz]})
    out = ssh(SCAN_REMOTE, body + "\n", timeout=600)
    return json.loads(out.split("@@END@@")[0].strip())


class HMap:
    """Tile cache of the heightmap: 128x128 tiles keyed by (tx, tz) = (x>>7, z>>7).
    h: int16 ground y (-999 = ungenerated), s: surface block names per cell."""

    def __init__(self, name):
        self.f = os.path.join(CACHE, f"hm_{name}.pkl")
        self.tiles = pickle.load(open(self.f, "rb")) if os.path.exists(self.f) else {}

    def save(self):
        pickle.dump(self.tiles, open(self.f + ".tmp", "wb"))
        os.replace(self.f + ".tmp", self.f)

    def fetch(self, keys, force=False):
        keys = [k for k in keys if force or k not in self.tiles or (self.tiles[k][0] == -999).any()]
        for i in range(0, len(keys), 1):
            if i % 40 == 0:
                healthy()
            grp = keys[i:i + 1]
            bodies = "\n".join(json.dumps({"world": mtapi.WORLD, "mode": "heightmap",
                                           "from": [tx * 128, 0, tz * 128], "to": [tx * 128 + 127, 0, tz * 128 + 127]})
                               for tx, tz in grp) + "\n"
            out = ssh(SCAN_REMOTE, bodies, timeout=1800)
            parts = [p.strip() for p in out.split("@@END@@")]
            for (tx, tz), p in zip(grp, parts):
                d = json.loads(p)
                pal = d["palette"]
                h = np.full((128, 128), -999, np.int16)
                s = np.empty((128, 128), object)
                for j, (row, srow) in enumerate(zip(d["ground_y"].strip("\n").split("\n"), d["surface"].strip("\n").split("\n"))):
                    for ii, (v, c) in enumerate(zip(row.split(), srow)):
                        if v != "?":
                            h[j, ii] = int(v)
                        s[j, ii] = pal.get(c, "").replace("minecraft:", "")
                self.tiles[(tx, tz)] = (h, s)
            if i % 20 == 19 or i == len(keys) - 1:
                self.save()
                print(f"  scanned {i + 1}/{len(keys)} tiles", flush=True)

    def get(self, x, z):
        t = self.tiles.get((x >> 7, z >> 7))
        if t is None:
            return None
        hv = t[0][z & 127, x & 127]
        return None if hv == -999 else (int(hv), t[1][z & 127, x & 127].split("[")[0])


def tiles_for(points, rad):
    keys = set()
    for x, z in points:
        for dx in (-rad, 0, rad):
            for dz in (-rad, 0, rad):
                keys.add((int(x + dx) >> 7, int(z + dz) >> 7))
    return sorted(keys)


def stage_scan(road, rad=None):
    r = ROADS[road]
    hm = HMap(road)
    p, _ = resample(np.array(r["pts"], float), 32.0)
    keys = tiles_for(p, rad or r["half"] + 16)
    print(f"scan {road}: {len(keys)} tiles", flush=True)
    hm.fetch(keys)
    return hm




# ---------------------------------------------------------------- terrain helpers
NATURAL = ("grass_block", "dirt", "coarse_dirt", "podzol", "mycelium", "sand", "gravel", "stone", "andesite",
           "diorite", "granite", "deepslate", "tuff", "calcite", "snow", "ice", "water", "clay", "mud", "moss",
           "terracotta", "sandstone", "rooted_dirt", "dripstone", "mangrove_roots", "dirt_path", "lava",
           "magma", "obsidian", "bedrock", "basalt", "blackstone", "coal_ore", "iron_ore", "copper_ore",
           "emerald_ore", "gold_ore", "pale_moss", "farmland", "amethyst", "budding", "cobblestone")


def natural(s):
    return any(k in s for k in NATURAL)


def is_water(s):
    return s in ("water", "bubble_column") or "waterlogged=true" in s or s in ("ice", "packed_ice", "blue_ice", "frosted_ice", "kelp", "kelp_plant", "seagrass", "tall_seagrass")


def in_box(x, z, boxes, m=0):
    return any(x0 - m <= x <= x1 + m and z0 - m <= z <= z1 + m for x0, z0, x1, z1 in boxes)


# existing roads we join but must not touch: (polyline, half-width)
SKIP_LINES = [
    ([(661, 1830), (800, 1830), (2540, 1690)], 4.6),        # Minas Tirith -> Osgiliath
]


def near_skip_line(x, z):
    for pts, hw in SKIP_LINES:
        for (ax, az), (bx, bz) in zip(pts, pts[1:]):
            vx, vz = bx - ax, bz - az
            t = max(0, min(1, ((x - ax) * vx + (z - az) * vz) / (vx * vx + vz * vz)))
            if math.hypot(x - ax - vx * t, z - az - vz * t) <= hw:
                return True
    return False


# ---------------------------------------------------------------- route
def stage_route(road, plot=True):
    """DP over lateral offsets along the (smoothed) base line."""
    r = ROADS[road]
    hm = HMap(road)
    half = r["half"]
    base, _ = resample(chaikin(np.array(r["pts"], float), 3), 16.0)
    base = np.vstack([base, r["pts"][-1]])
    T = np.gradient(base, axis=0)
    T /= np.hypot(T[:, 0], T[:, 1])[:, None]
    N = np.c_[-T[:, 1], T[:, 0]]
    offs = np.arange(-(half // 8) * 8, (half // 8) * 8 + 1, 8)
    # built things (villages, ruins, other builds): 8-block cells, grown by one cell
    built = set()
    for (tx, tz), (h, s) in hm.tiles.items():
        for j in range(0, 128):
            for i in range(0, 128):
                b = str(s[j, i]).split("[")[0]
                if b and not natural(b) and not is_water(b):
                    built.add(((tx * 128 + i) >> 3, (tz * 128 + j) >> 3))
    near_built = {(cx + a, cz + c) for cx, cz in built for a in (-1, 0, 1) for c in (-1, 0, 1)}
    n, m = len(base), len(offs)
    hbar = np.zeros((n, m)); node = np.zeros((n, m))
    for i in range(n):
        for j, l in enumerate(offs):
            qx, qz = base[i] + l * N[i]
            hs, wat, bad = [], 0, 0
            for dx in (-4, 0, 4):
                for dz in (-4, 0, 4):
                    g = hm.get(int(round(qx + dx)), int(round(qz + dz)))
                    if g is None:
                        bad += 1; continue
                    hs.append(g[0])
                    if is_water(g[1]) or g[1] == "lava":
                        wat += 1
            if not hs:
                node[i, j] = 1e7; hbar[i, j] = 64; continue
            hbar[i, j] = np.mean(hs)
            c = 0.03 * abs(l) + 1.5 * np.std(hs) + 70.0 * wat / 9 + 1e6 * bad
            if any((int(qx + dx) >> 3, int(qz + dz) >> 3) in near_built for dx in (-8, 0, 8) for dz in (-8, 0, 8)):
                c += 1e7
            if in_box(qx, qz, KEEP_OUT, 14) or math.hypot(qx - MT_C[0], qz - MT_C[1]) < MT_CITY_R + 20:
                c += 1e8
            node[i, j] = c
    # pins
    for i in list(range(r["pin_start"] // 16 + 1)) + list(range(n - 1 - r["pin_end"] // 16, n)):
        node[i, offs != 0] += 1e9
    cost = node[0].copy(); back = np.zeros((n, m), int)
    for i in range(1, n):
        new = np.full(m, np.inf)
        for j in range(m):
            for jj in range(max(0, j - 2), min(m, j + 3)):
                dh = hbar[i, j] - hbar[i - 1, jj]
                c = cost[jj] + 0.6 * dh * dh + 0.4 * abs(offs[j] - offs[jj])
                if c < new[j]:
                    new[j] = c; back[i, j] = jj
        cost = new + node[i]
    j = int(np.argmin(cost)); path = [j]
    for i in range(n - 1, 0, -1):
        j = back[i, j]; path.append(j)
    path = path[::-1]
    pts = np.array([base[i] + offs[path[i]] * N[i] for i in range(n)])
    line, _ = resample(chaikin(pts, 4), 1.0)
    line = np.vstack([line, pts[-1]])
    pins = None
    if road == "west":
        eY = load_route("east")["prof"]["Y"]
        pins = [(0, int(eY[r["junction_k"]]), 40), (len(line) - 1, 64, 30)]
    prof = profile(road, line, hm, pins)
    pickle.dump({"line": line, "prof": prof}, open(os.path.join(CACHE, f"route_{road}.pkl"), "wb"))
    summarize(road, line, prof)
    return line, prof


def cross(hm, line, T, k, ws=(-2, -1, 0, 1, 2)):
    out = []
    for w in ws:
        x = int(round(line[k, 0] - T[k, 1] * w)); z = int(round(line[k, 1] + T[k, 0] * w))
        out.append(hm.get(x, z))
    return out


def sym_limit(h, g):
    up = h.copy(); lo = h.copy()
    for k in range(1, len(h)):
        up[k] = max(up[k], up[k - 1] - g); lo[k] = min(lo[k], lo[k - 1] + g)
    for k in range(len(h) - 2, -1, -1):
        up[k] = max(up[k], up[k + 1] - g); lo[k] = min(lo[k], lo[k + 1] + g)
    return (up + lo) / 2


def raise_limit(h, g):
    h = h.copy()
    for k in range(1, len(h)):
        h[k] = max(h[k], h[k - 1] - g)
    for k in range(len(h) - 2, -1, -1):
        h[k] = max(h[k], h[k + 1] - g)
    return h


GRADE = 0.34


def tangents(line):
    T = np.gradient(line, axis=0)
    T[0] = line[min(3, len(line) - 1)] - line[0]; T[-1] = line[-1] - line[max(0, len(line) - 4)]
    return T / np.maximum(1e-9, np.hypot(T[:, 0], T[:, 1]))[:, None]


def profile(road, line, hm, pins=None):
    """Road surface y per centreline block, plus water level and kind flags."""
    T = tangents(line)
    K = len(line)
    g = np.zeros(K); wl = np.full(K, -999.0); wet = np.zeros(K, bool); wmax = np.full(K, -999.0)
    for k in range(K):
        cs = cross(hm, line, T, k)
        land = [c[0] for c in cs if c and not is_water(c[1])]
        wat = [c[0] for c in cs if c and is_water(c[1])]
        wide = [c for c in cross(hm, line, T, k, range(-6, 7)) if c and is_water(c[1])]
        if wide:
            wmax[k] = max(c[0] for c in wide)
        if len(wat) >= 3 or (not land and wat):
            wet[k] = True; wl[k] = max(wat); g[k] = wl[k]
        else:
            g[k] = float(np.median(land)) if land else (g[k - 1] if k else 64)
    # a wet run gets its deck height from the water; short dry gaps inside a wet run join it
    base = g.copy()
    base[wet] = wl[wet] + 4
    W = 31
    pad = np.r_[np.full(W // 2, base[0]), base, np.full(W // 2, base[-1])]
    sm = np.convolve(pad, np.ones(W) / W, mode="valid")
    if pins:
        for k0, y0, span in pins:      # blend toward fixed heights at the ends
            for k in range(max(0, k0 - span), min(K, k0 + span + 1)):
                t = min(1, abs(k - k0) / span)
                sm[k] = y0 * (1 - t) + sm[k] * t
    h = sym_limit(sm, GRADE)
    hmin = np.where(wet, wl + 4, np.where(wmax > -999, wmax + 1, -999))
    h = raise_limit(np.maximum(h, hmin), GRADE)
    if pins:
        for k0, y0, span in pins:
            h[k0] = y0
        h = sym_limit(h, GRADE)
        h = raise_limit(np.maximum(h, hmin), GRADE)
    Y = np.round(h).astype(int)
    bridge = wet | (Y - g > 6)
    # tidy: close bridge gaps < 6 and extend each bridge 2 into land for abutments
    idx = np.where(bridge)[0]
    for a, b in zip(idx, idx[1:]):
        if 1 < b - a < 6:
            bridge[a:b] = True
    br2 = bridge.copy()
    for k in np.where(bridge)[0]:
        br2[max(0, k - 2):k + 3] = True
    return {"Y": Y, "g": g, "wet": wet, "wl": wl, "bridge": br2}


def runs(mask):
    out, k = [], 0
    while k < len(mask):
        if mask[k]:
            j = k
            while j + 1 < len(mask) and mask[j + 1]:
                j += 1
            out.append((k, j)); k = j + 1
        else:
            k += 1
    return out


def summarize(road, line, prof):
    Y, g = prof["Y"], prof["g"]
    land = ~prof["bridge"]
    d = Y - g
    print(f"{road}: {len(line)} blocks; y {Y.min()}..{Y.max()}; ground {g.min():.0f}..{g.max():.0f}")
    print(f"  cut>8: {(land & (d < -8)).sum()}  cut>15: {(land & (d < -15)).sum()}  fill>4: {(land & (d > 4)).sum()}")
    for a, b in runs(prof["bridge"]):
        kind = "water" if prof["wet"][a:b + 1].any() else "viaduct"
        print(f"  bridge {kind} k{a}-{b} ({b - a + 1} long) at {line[a].round().astype(int).tolist()} y{Y[a]} max drop {int((Y[a:b+1]-g[a:b+1]).max())}")
    for k in range(0, len(line), 200):
        print(f"   k{k}: {line[k].round().astype(int).tolist()} y{Y[k]} g{g[k]:.0f}{' W' if prof['wet'][k] else ''}")


# ---------------------------------------------------------------- build
def rnd(x, z, salt=0):
    v = (x * 73856093) ^ (z * 19349663) ^ (salt * 83492791)
    return ((v * 2654435761) & 0xffffffff) / 2**32


R_ROAD, R_DECK, R_SHOULDER, R_BANK = 2.6, 3.6, 5.6, 20.5


def load_route(road):
    return pickle.load(open(os.path.join(CACHE, f"route_{road}.pkl"), "rb"))


def cells_for(road, line, k0, k1, other=None):
    """{(x,z): (k, d)} for cells whose nearest centreline block is in [k0,k1)."""
    from scipy.spatial import cKDTree
    tree = cKDTree(line)
    T = tangents(line)
    seg = line[k0:k1]
    x0, z0 = np.floor(seg.min(axis=0) - R_BANK - 1).astype(int)
    x1, z1 = np.ceil(seg.max(axis=0) + R_BANK + 1).astype(int)
    xs, zs = np.meshgrid(np.arange(x0, x1 + 1), np.arange(z0, z1 + 1))
    q = np.c_[xs.ravel(), zs.ravel()]
    d, k = tree.query(q, distance_upper_bound=R_BANK)
    ok = np.isfinite(d) & (k >= k0) & (k < k1)
    out = {}
    K = len(line)
    otree = cKDTree(other) if other is not None else None
    for (x, z), dd, kk in zip(q[ok], d[ok], k[ok]):
        x, z = int(x), int(z)
        if kk in (0, K - 1):
            t = (x - line[kk, 0]) * T[kk, 0] + (z - line[kk, 1]) * T[kk, 1]
            if (kk == 0 and t < -0.5) or (kk == K - 1 and t > 0.5):
                continue
        if in_box(x, z, KEEP_OUT) or math.hypot(x - MT_C[0], z - MT_C[1]) < MT_CITY_R or near_skip_line(x, z):
            continue
        if otree is not None and otree.query((x, z))[0] <= R_SHOULDER:
            continue                       # the other road owns this cell (junction)
        out[(x, z)] = (int(kk), float(dd))
    return out


def surf_top(s):
    if s in ("sand", "red_sand", "snow_block", "podzol", "mycelium", "mud", "moss_block", "stone", "andesite",
             "diorite", "granite", "tuff", "calcite", "deepslate", "terracotta", "red_sandstone", "sandstone"):
        return s
    if "terracotta" in s:
        return s
    return "grass_block"


def wall_state(cell, walls):
    x, z = cell
    c = {"north": (x, z - 1) in walls, "south": (x, z + 1) in walls, "east": (x + 1, z) in walls, "west": (x - 1, z) in walls}
    straight = (c["north"] and c["south"] and not c["east"] and not c["west"]) or \
               (c["east"] and c["west"] and not c["north"] and not c["south"])
    st = ",".join(f"{k}={'low' if v else 'none'}" for k, v in c.items())
    return f"stone_brick_wall[{st},up={'false' if straight else 'true'}]"


def plan_cells(road, k0, k1, other=None):
    """Column ops for a stretch: list of (x, z, [(y0, y1, block), ...]) with disjoint y ranges."""
    rt = load_route(road)
    line, P = rt["line"], rt["prof"]
    Y, g_c, wet, wl, bridge = P["Y"], P["g"], P["wet"], P["wl"], P["bridge"]
    hm = HMap(road)
    cells = cells_for(road, line, k0, k1, other)
    brun = {}
    for a, b in runs(bridge):
        for k in range(a, b + 1):
            brun[k] = (a, b)
    deck_cells = {c for c, (k, d) in cells.items() if bridge[k] and d <= R_DECK}
    walls = {c for c in deck_cells if cells[c][1] > R_ROAD}
    road_cells = {c: Y[cells[c][0]] for c, (k, d) in cells.items() if d <= R_ROAD}
    plan = []
    for (x, z), (k, d) in cells.items():
        y = int(Y[k])
        gg = hm.get(x, z)
        if gg is None:
            continue
        g, s = gg
        water = is_water(s)
        if not water and not natural(s):
            continue                       # never touch a built column
        ops = []
        if bridge[k] and d <= R_DECK:
            a, b = brun[k]
            ky = (k - a) % 10
            pier = (b - a) >= 12 and ky in (4, 5, 6) and a + 3 <= k <= b - 3
            top = "stone_bricks" if rnd(x, z, 3) > 0.12 else ("mossy_stone_bricks" if rnd(x, z, 4) > 0.5 else "cracked_stone_bricks")
            if (x, z) in walls:
                ops.append((y + 1, y + 1, wall_state((x, z), walls)))
                ops.append((y + 2, max(y + 12, g + 12 if g > y else 0), "air"))
                ops.append((y, y, "stone_bricks"))
            else:
                slab = any(road_cells.get(nb, -999) == y + 1 for nb in ((x+1, z), (x-1, z), (x, z+1), (x, z-1)))
                if slab:
                    ops.append((y + 1, y + 1, "stone_brick_slab[type=bottom]"))
                    ops.append((y + 2, max(y + 12, g + 12 if g > y else 0), "air"))
                else:
                    ops.append((y + 1, max(y + 12, g + 12 if g > y else 0), "air"))
                ops.append((y, y, top))
            ops.append((y - 1, y - 1, "stone_bricks"))
            solid = not wet[k] and y - g_c[k] <= 6        # abutment: solid to the ground
            if water:
                floor = g - 45
            else:
                floor = g - 1
            if solid and not water:
                if y - 2 >= g + 1:
                    ops.append((g, y - 2, "stone_bricks"))
            elif pier:
                if y - 2 >= floor:
                    ops.append((floor, y - 2, "stone_bricks"))
            else:
                # arch spandrel: deeper near the piers
                if (b - a) >= 12:
                    t = ((k - a - 5) % 10) / 10.0
                    depth = int(round(3 * (1 - math.sin(math.pi * t))))
                else:
                    t = (k - a) / max(1, b - a)
                    depth = int(round(3 * (1 - math.sin(math.pi * t))))
                lo = max(y - 1 - depth, (g + 1) if not water else (g + 1))
                if depth > 0 and lo <= y - 2:
                    ops.append((lo, y - 2, "stone_bricks"))
            plan.append((x, z, ops)); continue
        if bridge[k]:
            # bridge shoulder: only clear trees / cut terrain above the deck
            if not water and g > y:
                ops.append((y + 1, g + 12, "air"))
                ops.append((y, y, surf_top(s)))
            elif not water:
                ops.append((max(y + 1, g + 1), y + 12, "air"))
            if ops:
                plan.append((x, z, ops))
            continue
        if d <= R_SHOULDER:
            top_air = max(y + 12, g + 12) if g > y else y + 12
            if d <= R_ROAD:
                if d <= 1.6:
                    top = "dirt_path" if rnd(x, z, 1) > 0.06 else "coarse_dirt"
                else:
                    r_ = rnd(x, z, 2)
                    top = "coarse_dirt" if r_ < 0.4 else ("gravel" if r_ < 0.65 else "dirt_path")
                slab = any(road_cells.get(nb, -999) == y + 1 for nb in ((x+1, z), (x-1, z), (x, z+1), (x, z-1)))
                if slab:
                    if top == "dirt_path":
                        top = "coarse_dirt"
                    ops.append((y + 1, y + 1, "mud_brick_slab[type=bottom]"))
                    ops.append((y + 2, top_air, "air"))
                else:
                    ops.append((y + 1, top_air, "air"))
            else:
                ops.append((y + 1, top_air, "air"))
                top = surf_top(s) if not water else "grass_block"
                if top in ("sand", "red_sand"):
                    pass
            ops.append((y, y, top))
            sub = "dirt" if top != "gravel" else "dirt"
            if water:
                ops.append((g - 12, y - 1, "dirt"))
            elif g < y - 1:
                ops.append((g + 1, y - 1, "dirt"))
            else:
                ops.append((y - 3, y - 1, "dirt"))      # seal caves under the road (gravel falls)
            plan.append((x, z, ops)); continue
        # bank: 1:1 slope from the shoulder edge
        if water:
            continue
        e = d - R_SHOULDER + 0.5
        lo, hi = y - e, y + e
        tb = int(round(min(max(g, lo), hi)))
        if tb == g:
            continue
        if tb < g:
            # don't cut below a neighbouring water surface
            wn = [hm.get(x + dx, z + dz) for dx in (-1, 0, 1) for dz in (-1, 0, 1)]
            if any(w and is_water(w[1]) and w[0] >= tb for w in wn):
                continue
            ops.append((tb + 1, g + 12, "air"))
            ops.append((tb, tb, surf_top(s)))
        else:
            ops.append((tb + 1, tb + 8, "air"))
            ops.append((tb, tb, surf_top(s) if s not in ("sand", "red_sand") else s))
            if tb - 1 >= g + 1:
                ops.append((g + 1, tb - 1, "dirt"))
            if s in ("sand", "red_sand", "gravel"):
                pass
        plan.append((x, z, ops))
    return plan, cells


def emit(b, plan, order):
    """Write a plan into a Batcher in road order (the Batcher keeps write order)."""
    for x, z, ops in sorted(plan, key=lambda p: order[(p[0], p[1])]):
        for y0, y1, blk in ops:
            if y1 < y0:
                continue
            y0, y1 = max(-63, y0), min(318, y1)
            b.fill((x, y0, z), (x, y1, z), blk)


STRETCH = 700


def stage_build(road, k_from=0, k_to=None):
    rt = load_route(road)
    line = rt["line"]
    other = load_route("east")["line"] if road == "west" else None
    K = len(line)
    k_to = K if k_to is None else min(K, k_to)
    name = ROADS[road]["name"]
    for k0 in range(k_from, k_to, STRETCH):
        k1 = min(k_to, k0 + STRETCH)
        plan, cells = plan_cells(road, k0, k1, other)
        order = {c: (kd[0], kd[1]) for c, kd in cells.items()}
        nb = sum(max(0, y1 - y0 + 1) for _, _, ops in plan for y0, y1, _ in ops)
        print(f"{name} k{k0}-{k1}: {len(plan)} columns, ~{nb} blocks", flush=True)
        if DRY:
            continue
        b = mtapi.Batcher(f"{name} k{k0}-{k1}")
        emit(b, plan, order)
        b.flush()
        bad = verify(road, k0, k1)
        print(f"  verify k{k0}-{k1}: {len(bad)} problems {bad[:8]}", flush=True)


ROADTOP = ("dirt_path", "coarse_dirt", "gravel", "mud_brick_slab", "stone_brick", "stone_bricks", "mossy_stone_bricks",
           "cracked_stone_bricks", "stone_brick_slab")


def verify(road, k0, k1):
    """Re-scan the stretch and check every road cell is road surface at y (or a slab at y+1)."""
    rt = load_route(road)
    line, Y = rt["line"], rt["prof"]["Y"]
    seg = line[k0:k1]
    keys = tiles_for(seg[::4], 4)
    hm = HMap(road + "_verify")
    hm.fetch(keys, force=True)
    other = load_route("east")["line"] if road == "west" else None
    cells = cells_for(road, line, k0, k1, other)
    bad = []
    for (x, z), (k, d) in cells.items():
        if d > R_ROAD:
            continue
        g = hm.get(x, z)
        y = int(Y[k])
        if g is None:
            bad.append((x, z, "ungenerated")); continue
        gy, s = g
        okb = any(s.startswith(t) for t in ROADTOP)
        if not okb or gy not in (y, y + 1):
            bad.append((x, z, y, gy, s))
    # walkability: no rise over 0.6 between neighbouring road cells
    def top(c):
        g = hm.get(*c)
        if g is None:
            return None
        return g[0] + (0.5 if "slab" in g[1] else 0.9375 if g[1] == "dirt_path" else 1.0)
    road = {c for c, (k, d) in cells.items() if d <= R_ROAD}
    for c in road:
        t = top(c)
        for nb in ((c[0] + 1, c[1]), (c[0], c[1] + 1)):
            if nb in road and t is not None and top(nb) is not None and abs(top(nb) - t) > 0.6:
                bad.append(("rise", c, nb, t, top(nb)))
    return bad



# ---------------------------------------------------------------- waymarkers and signposts
ARROWS = {"ahead": "\\u2191", "right": "\\u2192", "left": "\\u2190", "behind": "\\u2193"}


def cardinal(vx, vz):
    if abs(vx) >= abs(vz):
        return ("east", (1, 0)) if vx > 0 else ("west", (-1, 0))
    return ("south", (0, 1)) if vz > 0 else ("north", (0, -1))


def arrow(F, D):
    """Arrow for direction D as seen by a reader facing F (x east, z south)."""
    right = (-F[1], F[0])
    a, r_ = F[0] * D[0] + F[1] * D[1], right[0] * D[0] + right[1] * D[1]
    if abs(a) >= abs(r_):
        return ARROWS["ahead" if a > 0 else "behind"]
    return ARROWS["right" if r_ > 0 else "left"]


def side_cell(line, k, side, dist):
    T = tangents(line)
    N = np.array([-T[k, 1], T[k, 0]])
    p = line[k] + side * dist * N
    return int(round(p[0])), int(round(p[1])), N * side


def signpost(b, rcons, line, Y, k, side, lines_for):
    """Fence post on the shoulder at k, one glowing wall sign facing the road.
    lines_for(F) -> 4 sign lines given the reader's facing F (unit, x/z)."""
    x, z, out = side_cell(line, k, side, 5)
    y = int(Y[k])
    face, step = cardinal(-out[0], -out[1])          # the sign faces back toward the road
    F = (-step[0], -step[1])                         # the reader faces the post
    b.fill((x, y + 1, z), (x, y + 2, z), "oak_fence")
    b.set((x, y + 3, z), "lantern[hanging=false]")
    sx, sz = x + step[0], z + step[1]
    b.set((sx, y + 2, sz), f"oak_wall_sign[facing={face}]")
    msgs = ",".join('"%s"' % m for m in lines_for(F))
    rcons.append((sx, y + 2, sz, msgs))
    return (x, y + 1, z)


def waymarker(b, line, Y, k, side=1):
    x, z, _ = side_cell(line, k, side, 4.6)
    y = int(Y[k])
    b.set((x, y + 1, z), "stone_brick_wall[up=true]")
    b.set((x, y + 2, z), "stone_brick_wall[up=true]")
    b.set((x, y + 3, z), "lantern[hanging=false]")
    return (x, y + 1, z)


def apply_signs(rcons):
    cmds = []
    for x, y, z, msgs in rcons:
        cmds += [f"execute in minecraft:middleearth run forceload add {x} {z}",
                 f"execute in minecraft:middleearth run data merge block {x} {y} {z} "
                 f"{{front_text:{{has_glowing_text:1b,color:\"black\",messages:[{msgs}]}},is_waxed:1b}}",
                 f"execute in minecraft:middleearth run forceload remove {x} {z}"]
    print(rcon(*cmds))


def dirvec(line, k, fwd):
    T = tangents(line)
    v = T[k] * (1 if fwd else -1)
    return (float(v[0]), float(v[1]))


def stage_marks(road):
    rt = load_route(road)
    line, P = rt["line"], rt["prof"]
    Y, br = P["Y"], P["bridge"]
    K = len(line)
    b = mtapi.Batcher(f"{ROADS[road]['name']} markers")
    placed = []
    for k in range(500, K - 150, 500):
        kk = next((k + o for o in sorted(range(-60, 61), key=abs)
                   if 0 <= k + o < K and not br[max(0, k + o - 6):k + o + 7].any()), None)
        if kk is not None:
            placed.append(("waymarker", waymarker(b, line, Y, kk)))
    rcons = []
    if road == "east":
        k = 8
        placed.append(("sign Shire end", signpost(b, rcons, line, Y, k, 1, lambda F: [
            "The Shire", "", arrow(F, dirvec(line, k, True)) + " Rivendell", ""])))
        k2 = K - 9
        placed.append(("sign Rivendell end", signpost(b, rcons, line, Y, k2, -1, lambda F: [
            "Rivendell", "", arrow(F, dirvec(line, k2, False)) + " The Shire", ""])))
    else:
        east = load_route("east")["line"]
        from scipy.spatial import cKDTree
        kj = int(cKDTree(east).query(line[0])[1])
        eY = load_route("east")["prof"]["Y"]
        # on the East Road's south shoulder, just east of the mouth of the West Road
        kk = min(len(east) - 20, kj + 9)
        ws = line[min(40, len(line) - 1)] - line[0]
        ws = (float(ws[0]) / np.hypot(*ws), float(ws[1]) / np.hypot(*ws))
        T = tangents(east)
        side = 1 if (-T[kk, 1] * ws[0] + T[kk, 0] * ws[1]) > 0 else -1
        placed.append(("sign junction", signpost(b, rcons, east, eY, kk, side, lambda F: [
            arrow(F, dirvec(east, kk, True)) + " Rivendell", arrow(F, dirvec(east, kk, False)) + " The Shire",
            arrow(F, ws) + " Minas Tirith", ""])))
        k2 = K - 14
        placed.append(("sign Pelennor end", signpost(b, rcons, line, Y, k2, 1, lambda F: [
            arrow(F, (-1.0, 0.0)) + " Minas Tirith", arrow(F, (1.0, 0.0)) + " Osgiliath",
            arrow(F, dirvec(line, k2, False)) + " Rivendell", ""])))
    for p in placed:
        print(p)
    if DRY:
        print(rcons); return
    b.flush()
    apply_signs(rcons)
    json.dump(placed, open(os.path.join(CACHE, f"marks_{road}.json"), "w"))


if __name__ == "__main__":
    stage, road = sys.argv[1], sys.argv[2]
    args = [int(a) for a in sys.argv[3:] if a.lstrip("-").isdigit()]
    healthy()
    {"gen": stage_gen, "scan": stage_scan, "scoutgen": stage_scoutgen, "scoutscan": stage_scoutscan, "route": stage_route, "build": stage_build, "marks": stage_marks,
     "verify": lambda r, *a: print(verify(r, *a))}[stage](road, *args)
