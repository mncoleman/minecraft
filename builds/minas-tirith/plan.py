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


def tier_column(b, x, z, hm, parapet=True):
    """Walls and floors of the circles for one column (r <= R1, |th| <= TH)."""
    r, th = polar(x, z)
    n = circle_at(r)
    inner = R[n] - T[n]
    g = hm.get((x, z))
    gy = g[0] if g else P
    if r > inner:                                   # wall n
        outer_edge = r > R[n] - 1
        if n == 0:
            base = min(gy - 2, P - 4)
            b.fill((x, base, z), (x, WALL1_TOP - 2, z), "polished_blackstone")
            if outer_edge and parapet:
                crenel = (int(round(th * R[0] * math.pi / 180)) // 2) % 2 == 0
                b.fill((x, WALL1_TOP - 1, z), (x, WALL1_TOP + (1 if crenel else 0), z), "polished_blackstone_bricks")
            else:
                b.set((x, WALL1_TOP - 1, z), "polished_blackstone_bricks")
        else:
            b.fill((x, min(gy, F[n - 1] - 3), z), (x, F[n] - 1, z), "calcite")
            b.set((x, F[n], z), "polished_diorite")
            if outer_edge and parapet:
                crenel = (int(round(th * R[n] * math.pi / 180)) // 2) % 2 == 0
                b.fill((x, F[n] + 1, z), (x, F[n] + (2 if crenel else 1), z), "polished_diorite")
    else:                                           # floor of circle n
        b.fill((x, min(gy, F[n] - 3), z), (x, F[n] - 1, z), "stone")   # solid core
        b.set((x, F[n], z), "stone_bricks")


def stage_tiers(b, hm):
    x0, z0, x1, z1 = C[0] - R[0], C[1] - R[0], C[0] + R[0], C[1] + R[0]
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            r, th = polar(x, z)
            if r > R[0] or abs(th) > TH:
                continue
            tier_column(b, x, z, hm)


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


# --- prow v2: a spur of the mountain with the Citadel's esplanade on top -----
PROW_X0 = C[0] + 40            # joins the Citadel here
PROW_TIP = C[0] + PROW_END     # sharp end, just behind the Great Gate
TOP_Y = F[6]                   # esplanade level = Citadel floor
ROCK = [("stone", 40), ("andesite", 20), ("tuff", 12), ("diorite", 8), ("cobblestone", 8),
        ("calcite", 6), ("mossy_cobblestone", 4), ("dripstone_block", 2)]
_ROCK_CUM = []
_acc = 0
for _m, _w in ROCK:
    _acc += _w
    _ROCK_CUM.append((_acc, _m))


def rock_at(x, y, z):
    v = (noise(x * 1.0, y * 0.35 + z * 1.0, 4, 11) * 0.7 + _h(x, y * 7 + z, 12) * 0.3) * _acc
    for c, m in _ROCK_CUM:
        if v <= c:
            return m
    return "stone"


def prow_top_hw(x):
    t = min(1.0, max(0.0, (x - PROW_X0) / (PROW_TIP - PROW_X0)))
    return 15.0 * (1 - t) + 1.5


def prow_hw(x, y, z):
    """Half-width of the rock at height y: flares toward the base, with crags."""
    crag = (noise(x, y * 0.5, 6, 21) - 0.5) * 3.0 + (noise(x * 0.5, y, 3, 22 + (z > C[1])) - 0.5) * 1.6
    return prow_top_hw(x) + max(0, TOP_Y - y) * 0.10 + crag


def prow_top(x, z):
    """Top y of the prow rock in this column, or None. Esplanade columns return TOP_Y."""
    if x < PROW_X0 - 6 or x > PROW_TIP + 2:
        return None
    r, th = polar(x, z)
    n = circle_at(r)
    if n is None or abs(th) > TH:
        return None
    dz = abs(z - C[1])
    tip = PROW_TIP + (noise(z, 0, 3, 23) - 0.5) * 2
    if x > tip:
        return None
    if x < PROW_X0:                                   # blend into the Citadel disk
        return TOP_Y if dz <= prow_top_hw(PROW_X0) else None
    if dz <= prow_top_hw(x):
        return TOP_Y
    for y in range(TOP_Y - 1, F[n], -1):
        if dz <= prow_hw(x, y, z):
            return y
    return None


def stage_prow2(b, hm):
    tops = {}
    xs = range(C[0] + 28, PROW_TIP + 4)
    zs = range(C[1] - 28, C[1] + 29)
    for x in range(xs.start - 1, xs.stop + 1):
        for z in range(zs.start - 1, zs.stop + 1):
            tops[(x, z)] = prow_top(x, z)
    for x in xs:
        for z in zs:
            r, th = polar(x, z)
            if r > R[0] or abs(th) > TH:
                continue
            n = circle_at(r)
            top = tops[(x, z)]
            old = x >= C[0] + 30 and abs(z - C[1]) <= 14      # the first prow's footprint
            if not old and top is None:
                continue
            platform = top == TOP_Y and abs(z - C[1]) <= prow_top_hw(max(x, PROW_X0)) + 0.01
            b.fill((x, F[n] + 1, z), (x, TOP_Y + 6, z), "air")
            tier_column(b, x, z, hm, parapet=not platform)
            if top is None:
                continue
            nb = [tops.get((x + 1, z)), tops.get((x - 1, z)), tops.get((x, z + 1)), tops.get((x, z - 1))]
            low = min((v if v is not None else F[n]) for v in nb)
            ceil_y = top - 1 if platform else top
            if low >= top - 1:                                 # hidden core
                b.fill((x, F[n], z), (x, ceil_y, z), "stone")
            else:                                              # visible crag face, banded
                b.fill((x, F[n], z), (x, max(F[n], low - 1), z), "stone")
                y = max(F[n], low)
                while y <= ceil_y:
                    y2 = min(ceil_y, y + 3 + int(_h(x, y, z + 5) * 4))
                    b.fill((x, y, z), (x, y2, z), rock_at(x, y, z))
                    y = y2 + 1
            if platform:
                line = (x - C[0]) % 6 == 0 or (z - C[1]) % 6 == 0
                b.set((x, TOP_Y, z), "smooth_stone" if line else "polished_diorite")
                if low < TOP_Y:                                # parapet on the esplanade edge
                    b.set((x, TOP_Y + 1, z), "diorite_wall")
            elif _h(x, top, z) < 0.18:                         # ledge with moss or grass
                b.set((x, top, z), "moss_block" if _h(z, top, x) < 0.5 else "grass_block")


# --- the Citadel top: Court of the Fountain, White Tree, Hall of Kings ------
COURT = (C[0] + 40, C[1])      # fountain at the head of the esplanade
HALL = (C[0] - 8, C[1] - 24, C[0] + 24, C[1] - 13)   # x0, z0, x1, z1 (north side, inside the Citadel wall)


def white_tree(b, x0, y0, z0):
    """The withered White Tree of Gondor: pale trunk, spreading bare branches."""
    for y in range(y0, y0 + 6):
        b.set((x0, y, z0), "birch_wood")
    b.set((x0, y0, z0 + 1), "birch_wood"); b.set((x0 + 1, y0, z0), "birch_wood")   # root flare
    b.set((x0 - 1, y0, z0), "stripped_birch_wood"); b.set((x0, y0, z0 - 1), "stripped_birch_wood")
    arms = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)]
    for k, (dx, dz) in enumerate(arms):
        y = y0 + 4 + (k % 3)
        length = 3 + (k % 2)
        for step in range(1, length + 1):
            b.set((x0 + dx * step, y + step // 2, z0 + dz * step), "birch_wood" if step < length else "stripped_birch_wood")
        tip = (x0 + dx * length, y + length // 2 + 1, z0 + dz * length)
        b.set(tip, "birch_fence")
    b.set((x0, y0 + 6, z0), "stripped_birch_wood")
    b.set((x0, y0 + 7, z0), "birch_fence")
    # a few white blossoms (Aragorn's sapling is still to come)
    for (dx, dy, dz) in ((3, 6, 1), (-2, 7, -3), (1, 8, 2), (-3, 6, 2)):
        b.set((x0 + dx, y0 + dy, z0 + dz), "white_stained_glass")


def stage_citadel(b, hm):
    y = F[6]
    cx, cz = COURT
    # paving over the whole citadel disk (inside its wall)
    for x in range(C[0] - R[6], C[0] + R[6] + 1):
        for z in range(C[1] - R[6], C[1] + R[6] + 1):
            r, th = polar(x, z)
            if r > R[6] - T[6] or abs(th) > TH or math.hypot(x - cx, z - cz) <= 11.5:   # lawn is laid below
                continue
            line = (x - C[0]) % 6 == 0 or (z - C[1]) % 6 == 0
            b.set((x, y, z), "smooth_stone" if line else "polished_diorite")
    # Court of the Fountain: round lawn in four quarters, paths, fountain
    for x in range(cx - 12, cx + 13):
        for z in range(cz - 12, cz + 13):
            d = math.hypot(x - cx, z - cz)
            if d > 11.5:
                continue
            path = abs(x - cx) <= 1 or abs(z - cz) <= 1
            b.set((x, y, z), "polished_diorite" if path or d > 10.5 else "grass_block")
            if not path and d <= 10.5 and _h(x, 3, z) < 0.07:
                b.set((x, y + 1, z), "lily_of_the_valley")
    for x in range(cx - 3, cx + 4):
        for z in range(cz - 3, cz + 4):
            d = math.hypot(x - cx, z - cz)
            if d <= 2.2:
                b.set((x, y, z), "water")
            elif d <= 3.4:
                b.set((x, y, z), "polished_diorite"); b.set((x, y + 1, z), "smooth_quartz_slab")
    b.fill((cx, y - 1, cz), (cx, y - 1, cz), "stone")
    b.fill((cx, y + 1, cz), (cx, y + 2, cz), "quartz_pillar")
    white_tree(b, cx - 6, y + 1, cz + 6)
    # Hall of Kings: long pale hall, grey roof, turrets along the court side
    x0, z0, x1, z1 = HALL
    H = 12
    b.fill((x0, y, z0), (x1, y, z1), "polished_blackstone")                 # black marble floor
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            wall = x in (x0, x1) or z in (z0, z1)
            if wall:
                b.fill((x, y + 1, z), (x, y + H, z), "smooth_quartz")
            else:
                b.fill((x, y + 1, z), (x, y + H, z), "air")
    # tall windows on the long sides
    for x in range(x0 + 3, x1 - 1, 4):
        for z in (z0, z1):
            b.fill((x, y + 5, z), (x, y + 9, z), "glass_pane")
    # door to the court (south side, centre)
    mx = (x0 + x1) // 2
    b.fill((mx - 1, y + 1, z1), (mx + 1, y + 5, z1), "air")
    # pillars down the nave, throne dais at the west end
    for x in range(x0 + 4, x1 - 2, 5):
        for z in (z0 + 3, z1 - 3):
            b.fill((x, y + 1, z), (x, y + H - 1, z), "polished_blackstone_bricks")
    b.fill((x0 + 1, y + 1, z0 + 4), (x0 + 3, y + 1, z1 - 4), "polished_blackstone")
    b.set((x0 + 2, y + 2, (z0 + z1) // 2), "quartz_stairs[facing=east]")
    # gabled roof (ridge along x)
    half = (z1 - z0) // 2
    for k in range(half + 1):
        zz0, zz1 = z0 + k, z1 - k
        b.fill((x0 - 1, y + H + 1 + k, zz0), (x1 + 1, y + H + 1 + k, zz0), "deepslate_tile_stairs[facing=south]")
        b.fill((x0 - 1, y + H + 1 + k, zz1), (x1 + 1, y + H + 1 + k, zz1), "deepslate_tile_stairs[facing=north]")
        if zz1 - zz0 > 1:
            b.fill((x0, y + H + 1 + k, zz0 + 1), (x0, y + H + 1 + k, zz1 - 1), "smooth_quartz")
            b.fill((x1, y + H + 1 + k, zz0 + 1), (x1, y + H + 1 + k, zz1 - 1), "smooth_quartz")
    # turrets along the court side
    for x in range(x0 + 2, x1 - 1, 6):
        b.fill((x - 1, y + 1, z1 + 1), (x + 1, y + H + 6, z1 + 2), "smooth_quartz")
        b.fill((x, y + H + 2, z1 + 1), (x, y + H + 4, z1 + 2), "air")             # belfry opening
        b.fill((x - 1, y + H + 7, z1 + 1), (x + 1, y + H + 7, z1 + 2), "deepslate_tiles")
        b.set((x, y + H + 8, z1 + 1), "deepslate_tile_wall")
    # tower door facing the court
    tx, tz = TOWER
    b.fill((tx + TOWER_R - 1, y + 1, tz - 1), (tx + TOWER_R, y + 4, tz + 1), "air")


STAGES = {"terrain": stage_terrain, "mountain": stage_mountain, "tiers": stage_tiers,
          "prow": stage_prow, "tower": stage_tower, "prow2": stage_prow2, "citadel": stage_citadel}


class DryBatcher(mtapi.Batcher):
    def _send(self, ops, n):
        self.part += 1
        self.n += n
        print(f"  [dry] part {self.part}: {len(ops)} ops, {n} blocks")


if __name__ == "__main__":
    stage, dry = sys.argv[1], "--dry" in sys.argv
    need_hm = stage in ("terrain", "mountain", "tiers", "prow2")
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
