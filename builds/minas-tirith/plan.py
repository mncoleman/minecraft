"""Minas Tirith, half scale (1 block = 2 m), in the 26 world `middleearth`.

Run one stage at a time:  python3 -I plan.py <stage> [--dry]
Stages (massing pass): terrain, mountain, tiers, prow, tower
--dry prints block counts without building.

Reference figures (ROTK "Minas Tirith"; Tolkien Gateway):
  7 circles on the out-thrust knee of Mindolluin, city faces east.
  Citadel ~700 ft above the plain, ~100 ft per circle.
  White Tower 50 fathoms = 300 ft.  Breadth est. ~3,100 ft.
  Great Gate at the east point; later gates alternate half south / half north.
  A keel-like pier of rock rises behind the Great Gate to the topmost circle,
  splitting every circle but the first; the road tunnels through it.
  First wall black like Orthanc.
"""
import math, sys
import mtapi

C = (420, 1830)            # centre of the circles, on the mountain face
P = 64                     # Pelennor plain level
R = [235, 195, 158, 124, 93, 65, 40]          # outer radius of each circle's wall
F = [66 + 17 * n for n in range(7)]           # floor y of circle 1..7 (citadel 168)
T = [6, 4, 4, 4, 4, 4, 4]                     # wall thickness
TH = 115.0                                    # arcs span -TH..+TH degrees from east
WALL1_TOP = 82
PROW_END = 225             # prow's east end, just behind the Great Gate
TOWER = (C[0] + 10, C[1]) # White Tower centre
TOWER_R, TOWER_TOP = 6, F[6] + 40       # slender: ~13 wide; spire takes it to ~+52

PELENNOR_R = 400          # flattened plain around the city (the rest stays natural)
PEAK = (C[0] - 260, C[1])  # Mindolluin summit
PEAK_Y = 300


def polar(x, z):
    dx, dz = x - C[0], z - C[1]
    return math.hypot(dx, dz), math.degrees(math.atan2(dz, dx))


def circle_at(r):
    """Index of the circle whose ring contains radius r (0..6), or None outside."""
    for n in range(6, -1, -1):
        if r <= R[n]:
            return n
    return None


def in_city(x, z):
    r, th = polar(x, z)
    return r <= R[0] and abs(th) <= TH


# --- deterministic smooth noise ------------------------------------------------
def _h(ix, iz, seed):
    n = (ix * 374761393 + iz * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def noise(x, z, scale, seed=1):
    gx, gz = x / scale, z / scale
    ix, iz = math.floor(gx), math.floor(gz)
    fx, fz = gx - ix, gz - iz
    sx, sz = fx * fx * (3 - 2 * fx), fz * fz * (3 - 2 * fz)
    a = _h(ix, iz, seed) + sx * (_h(ix + 1, iz, seed) - _h(ix, iz, seed))
    b = _h(ix, iz + 1, seed) + sx * (_h(ix + 1, iz + 1, seed) - _h(ix, iz + 1, seed))
    return a + sz * (b - a)   # 0..1


def mountain_h(x, z):
    """Mindolluin + the knee the city is cut into. None where it's below the plain."""
    if in_city(x, z):
        return None
    ddx, ddz = x - PEAK[0], z - PEAK[1]
    if ddx > 0:
        ddx *= 1.4                      # falls away faster toward the plain
    else:
        ddx = max(0.0, -ddx - 160)      # ridge of the White Mountains runs on west
    d = math.hypot(ddx, ddz)
    rough = (noise(x, z, 48, 3) - 0.5) * 30 + (noise(x, z, 13, 4) - 0.5) * 8
    h = PEAK_Y - 0.55 * d + rough
    r, th = polar(x, z)
    if r <= R[0] + 45 and abs(th) > TH:  # the knee behind the circles
        h = max(h, 200 - 0.45 * r + (noise(x, z, 9, 5) - 0.5) * 6)
    h = int(round(min(h, 318)))
    return h if h > P else None


# --- stages ---------------------------------------------------------------------
BOX = (C[0] - 600, C[1] - 560, C[0] + 450, C[1] + 560)   # x0, z0, x1, z1


def stage_terrain(b, hm):
    """Pelennor flat at P outside the city and mountain; clear the city footprint."""
    x0, z0, x1, z1 = BOX
    for x in range(C[0] - 60, x1 + 1):
        for z in range(z0, z1 + 1):
            g = hm.get((x, z))
            if g is None:
                continue
            gy, surf = g
            if in_city(x, z):
                r, _ = polar(x, z)
                n = circle_at(r)
                fy = F[n]
                if gy + 15 > fy:           # terrain or trees above the circle's floor
                    b.fill((x, fy + 1, z), (x, gy + 15, z), "air")
                continue
            if mountain_h(x, z) is not None or polar(x, z)[0] > PELENNOR_R:
                continue
            if gy > P:
                b.fill((x, P + 1, z), (x, gy + 10, z), "air")
                b.set((x, P, z), "grass_block")
            elif gy < P or "water" in surf:
                b.fill((x, min(gy, P - 1) - 1, z), (x, P - 1, z), "dirt")
                b.set((x, P, z), "grass_block")


def stage_mountain(b, hm):
    x0, z0, x1, z1 = BOX
    mh = {}
    for x in range(x0 - 1, x1 + 2):
        for z in range(z0 - 1, z1 + 2):
            mh[(x, z)] = mountain_h(x, z)
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            h = mh[(x, z)]
            if h is None:
                continue
            g = hm.get((x, z))
            gy = g[0] if g else P
            nb = [mh.get(k) for k in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1))]
            nb = [v if v is not None else (F[circle_at(polar(*k)[0])] if in_city(*k) and circle_at(polar(*k)[0]) is not None else P)
                  for v, k in zip(nb, ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)))]
            low = min(nb)
            bottom = max(min(low - 1, h - 3), min(gy, h - 3))
            steep = h - low > 2
            if h >= 238:
                top = "snow_block"
            elif h >= 150 or steep:
                top = ("stone", "andesite", "tuff", "stone")[int(noise(x, z, 5, 7) * 3.99)]
            else:
                top = "grass_block"
            body = "stone" if (h >= 150 or steep) else "dirt"
            if h - 1 >= bottom:
                b.fill((x, bottom, z), (x, h - 1, z), body)
            b.set((x, h, z), top)
            if bottom > gy + 1 and x % 12 == 0 and z % 12 == 0:   # light the hollow
                for ly in range(gy + 1, bottom, 12):
                    b.set((x, ly, z), "glowstone")


def stage_tiers(b, hm):
    x0, z0, x1, z1 = C[0] - R[0], C[1] - R[0], C[0] + R[0], C[1] + R[0]
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            r, th = polar(x, z)
            if r > R[0] or abs(th) > TH:
                continue
            n = circle_at(r)
            inner = R[n] - T[n]
            if r > inner:                                   # wall n
                outer_edge = r > R[n] - 1
                if n == 0:
                    g = hm.get((x, z))
                    base = min((g[0] if g else P) - 2, P - 4)
                    b.fill((x, base, z), (x, WALL1_TOP - 2, z), "polished_blackstone")
                    if outer_edge:
                        crenel = (int(round(th * R[0] * math.pi / 180)) // 2) % 2 == 0
                        b.fill((x, WALL1_TOP - 1, z), (x, WALL1_TOP + (1 if crenel else 0), z), "polished_blackstone_bricks")
                    else:
                        b.set((x, WALL1_TOP - 1, z), "polished_blackstone_bricks")
                else:
                    g = hm.get((x, z))
                    gy = g[0] if g else P
                    b.fill((x, min(gy, F[n - 1] - 3), z), (x, F[n] - 1, z), "calcite")
                    b.set((x, F[n], z), "polished_diorite")
                    if outer_edge:
                        crenel = (int(round(th * R[n] * math.pi / 180)) // 2) % 2 == 0
                        b.fill((x, F[n] + 1, z), (x, F[n] + (2 if crenel else 1), z), "polished_diorite")
            else:                                           # floor of circle n
                g = hm.get((x, z))
                gy = g[0] if g else P
                b.fill((x, min(gy, F[n] - 3), z), (x, F[n] - 1, z), "stone")   # solid core
                b.set((x, F[n], z), "stone_bricks")


def stage_prow(b, hm):
    yb, yc = F[0], F[6]
    for x in range(C[0] + 30, C[0] + PROW_END + 1):
        for dz in range(-14, 15):
            z = C[1] + dz
            r, th = polar(x, z)
            n = circle_at(r)
            if n is None:
                continue
            w = abs(dz)
            ytop = int(yc - max(0, w - 1) * (yc - yb) / 13.0)
            xend = C[0] + PROW_END - (ytop - yb) * 0.12
            if x > xend or ytop <= F[n]:
                continue
            b.fill((x, F[n] - 3, z), (x, ytop, z), "calcite")


def stage_tower(b, hm):
    tx, tz = TOWER
    base = F[6] + 1
    for x in range(tx - TOWER_R, tx + TOWER_R + 1):
        for z in range(tz - TOWER_R, tz + TOWER_R + 1):
            d = math.hypot(x - tx, z - tz)
            if d > TOWER_R + 0.5:
                continue
            if d > TOWER_R - 1.5:
                b.fill((x, base, z), (x, TOWER_TOP, z), "smooth_quartz")
            for fy in range(base, TOWER_TOP, 9):            # floors every 9
                b.set((x, fy, z), "smooth_quartz")
            b.set((x, TOWER_TOP, z), "smooth_quartz")
            if d > TOWER_R - 0.5 and (x + z) % 2 == 0:
                b.set((x, TOWER_TOP + 1, z), "smooth_quartz")
    # pinnacle
    for i, rad in enumerate((4, 4, 3, 3, 2, 2, 1, 1, 1, 0, 0, 0)):
        for x in range(tx - rad, tx + rad + 1):
            for z in range(tz - rad, tz + rad + 1):
                if math.hypot(x - tx, z - tz) <= rad + 0.4:
                    b.set((x, TOWER_TOP + 2 + i, z), "smooth_quartz")
    b.set((tx, TOWER_TOP + 14, tz), "quartz_pillar")


STAGES = {"terrain": stage_terrain, "mountain": stage_mountain, "tiers": stage_tiers,
          "prow": stage_prow, "tower": stage_tower}


class DryBatcher(mtapi.Batcher):
    def _send(self, ops, n):
        self.part += 1
        self.n += n
        print(f"  [dry] part {self.part}: {len(ops)} ops, {n} blocks")


if __name__ == "__main__":
    stage, dry = sys.argv[1], "--dry" in sys.argv
    need_hm = stage in ("terrain", "mountain", "tiers")
    hm = {}
    if need_hm:
        import json, os
        cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".heightmap-cache.json")
        if os.path.exists(cache):          # natural terrain, scanned once before any building
            hm = {tuple(map(int, k.split(","))): tuple(v) for k, v in json.load(open(cache)).items()}
        else:
            hm = mtapi.heightmap(*BOX)
            json.dump({f"{k[0]},{k[1]}": v for k, v in hm.items()}, open(cache, "w"))
    b = (DryBatcher if dry else mtapi.Batcher)(f"minas tirith {stage}")
    STAGES[stage](b, hm)
    b.flush()
    print("done", stage, "total blocks", b.n, "jobs:", b.jobs)
