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
TOWER = (C[0] + 30, C[1])  # White Tower: between the Court (east) and the Hall of Kings (west)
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
    """The White Tower shell: a hollow shaft (ground floor and top chamber only; the
    interior builder adds the stair and landings), eight ribs, window slits on
    every level, a balcony ring near the top, crown and spire."""
    tx, tz = TOWER
    base = F[6] + 1
    ring_y = TOWER_TOP - 7
    for x in range(tx - TOWER_R - 2, tx + TOWER_R + 3):
        for z in range(tz - TOWER_R - 2, tz + TOWER_R + 3):
            d = math.hypot(x - tx, z - tz)
            ang = math.degrees(math.atan2(z - tz, x - tx)) % 360
            if d <= TOWER_R - 1.5:
                b.fill((x, base, z), (x, TOWER_TOP - 1, z), "air")
                b.set((x, base, z), "smooth_quartz")                      # ground floor
                b.set((x, TOWER_TOP - 4, z), "smooth_quartz")             # floor of the top chamber
                b.set((x, TOWER_TOP, z), "smooth_quartz")                 # roof
            elif d <= TOWER_R + 0.5:
                b.fill((x, base, z), (x, TOWER_TOP, z), "smooth_quartz")
                if int(round(ang)) % 45 in (22, 23) and d > TOWER_R - 0.5:  # window slits between the ribs
                    for wy in range(base + 6, TOWER_TOP - 8, 6):
                        b.fill((x, wy, z), (x, wy + 2, z), "glass_pane")
                if d > TOWER_R - 0.5 and (x + z) % 2 == 0:
                    b.set((x, TOWER_TOP + 1, z), "smooth_quartz")         # crenels
            elif d <= TOWER_R + 1.5:
                if int(round(ang)) % 45 in (0, 1, 44):                   # eight ribs
                    b.fill((x, base, z), (x, TOWER_TOP - 2, z), "quartz_pillar")
                b.set((x, ring_y, z), "smooth_quartz_slab[type=top]")      # balcony ring
                if d > TOWER_R + 1:
                    b.set((x, ring_y + 1, z), "quartz_block" if int(round(ang)) % 45 in (0, 1, 44) else "diorite_wall")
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
    import os
    lo, hi = (int(v) for v in os.environ.get("PROW_X", f"{C[0] + 28},{PROW_TIP + 3}").split(","))
    xs = range(lo, hi + 1)                       # PROW_X=a,b rebuilds just a slice
    zs = range(C[1] - 28, C[1] + 29)
    for x in range(xs.start - 1, xs.stop + 1):
        for z in range(zs.start - 1, zs.stop + 1):
            tops[(x, z)] = prow_top(x, z)
    work = []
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
            work.append((x, z, n, top, platform))
            b.fill((x, F[n] + 1, z), (x, TOP_Y + 6, z), "air")
    b.flush()                                   # pass 1 (clear) lands before pass 2 (build)
    for (x, z, n, top, platform) in work:
            tier_column(b, x, z, hm, parapet=not platform)
    b.flush()                                   # pass 2 (walls, floors) lands before pass 3 (rock)
    for (x, z, n, top, platform) in work:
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
COURT = (C[0] + 50, C[1])      # fountain: east of the Tower, at the head of the esplanade
HALL = (C[0] + 2, C[1] - 9, C[0] + 23, C[1] + 9)    # 18 wide: nave + two aisles (book: black pillars, deep aisle windows)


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
    white_tree(b, cx + 4, y + 1, cz - 4)                 # beside the fountain, in the lawn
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
    # great doors at the east end, facing the Court of the Fountain
    mz = (z0 + z1) // 2
    b.fill((x1, y + 1, mz - 1), (x1, y + 6, mz + 1), "air")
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
    # turrets along both long sides
    for x in range(x0 + 3, x1 - 1, 6):
        for za, zb in ((z0 - 2, z0 - 1), (z1 + 1, z1 + 2)):
            b.fill((x - 1, y + 1, za), (x + 1, y + H + 6, zb), "smooth_quartz")
            b.fill((x, y + H + 2, za), (x, y + H + 4, zb), "air")              # belfry opening
            b.fill((x - 1, y + H + 7, za), (x + 1, y + H + 7, zb), "deepslate_tiles")
            b.set((x, y + H + 8, (za + zb) // 2), "deepslate_tile_wall")
    # tower doors: east onto the Court, west through into the Hall of Kings
    tx, tz = TOWER
    b.fill((tx + TOWER_R - 1, y + 1, tz - 1), (tx + TOWER_R, y + 4, tz + 1), "air")
    b.fill((tx - TOWER_R, y + 1, tz - 1), (tx - TOWER_R + 1, y + 5, tz + 1), "air")
    # lantern posts round the Court
    for a in range(0, 360, 30):
        t = math.radians(a)
        px, pz = int(round(cx + 12.5 * math.cos(t))), int(round(cz + 12.5 * math.sin(t)))
        b.set((px, y + 1, pz), "polished_blackstone_wall"); b.set((px, y + 2, pz), "lantern")


# --- the lower city: streets, houses, gates, ramps, prow tunnels, lights ------
GATE = [0.0, 50.0, -50.0, 50.0, -50.0, 50.0, -50.0]   # bearing of the gate in wall n (book: east, then half south / half north)
STREET_W = 6
HOUSE_MATS = [("calcite", 35), ("polished_diorite", 25), ("smooth_quartz", 15), ("stone_bricks", 15), ("smooth_stone", 10)]


def pick(weights, v):
    tot = sum(w for _, w in weights)
    acc = 0
    for m, w in weights:
        acc += w
        if v * tot <= acc:
            return m
    return weights[-1][0]


def ramp_spec(n):
    """Ramp on circle n climbing along wall n+1 to its gate. Returns (theta_start, theta_gate, arc_len)."""
    w = n + 1
    tg, tp = GATE[w], GATE[n]
    d = 1 if tg > tp else -1
    L = min(34.0, (R[w] + 2) * math.radians(25))
    dt = math.degrees(L / (R[w] + 2))
    return tg - d * dt, tg, L


def in_range(th, a, b, pad=0.0):
    lo, hi = min(a, b) - pad, max(a, b) + pad
    return lo <= th <= hi


def cardinal(tx, tz):
    if abs(tx) >= abs(tz):
        return "east" if tx > 0 else "west"
    return "south" if tz > 0 else "north"


def stage_city(b, hm):
    x0, z0, x1, z1 = C[0] - R[0], C[1] - R[0], C[0] + R[0], C[1] + R[0]
    prow = {}
    def prow_at(x, z):
        k = (x, z)
        if k not in prow:
            prow[k] = prow_top(x, z)
        return prow[k]

    for n in range(6):                                   # circles 1..6 (the Citadel is its own stage)
        rO, rI = R[n] - T[n], R[n + 1]                   # inner face of wall n, outer face of wall n+1
        Fn = F[n]
        ts, tg, L = ramp_spec(n)
        tprev = GATE[n]
        two_rows = (rO - STREET_W) - rI >= 20
        rows = [(rI, rI + 9), (rI + 12, rO - STREET_W)] if two_rows else [(rI, rO - STREET_W)]
        # house cells: radial wedges along each row; every 5th cell is an alley
        cuts = {}
        for j, (ra, rb) in enumerate(rows):
            rm = (ra + rb) / 2
            smax = math.radians(TH) * rm
            pos, k, lst = -smax, 0, []
            while pos < smax:
                alley = k % 5 == 4
                wdt = 3 if alley else 6 + int(_h(n * 31 + j, k, 41) * 5)
                lst.append((pos, pos + wdt, alley))
                pos += wdt
                k += 1
            cuts[j] = (rm, lst)

        hid = {}
        kind = {}       # 'street', 'lane', 'alley', 'ramp', 'prow', 'house', 'open'
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                r, th = polar(x, z)
                if not (rI < r <= rO) or abs(th) > TH:
                    continue
                if prow_at(x, z) is not None:
                    kind[(x, z)] = "prow_street" if r > rO - STREET_W else "prow"
                    continue
                if r > rO - STREET_W:
                    kind[(x, z)] = "street"; continue
                if r <= rI + 4 and in_range(th, ts, tg, 0.0):
                    kind[(x, z)] = "ramp"; continue
                arc_ts = abs(math.radians(th - ts)) * r
                if (r <= rI + 7 and in_range(th, ts, tg, math.degrees(3 / max(r, 1)))) or arc_ts <= 3:
                    kind[(x, z)] = "open"; continue         # clearance round the ramp and its foot
                row = None
                for j, (ra, rb) in enumerate(rows):
                    if ra < r <= rb:
                        row = j
                if row is None:
                    kind[(x, z)] = "lane"; continue
                rm, lst = cuts[row]
                sp = math.radians(th) * rm
                cell = None
                for k, (a, c, alley) in enumerate(lst):
                    if a <= sp < c:
                        cell = (k, alley); break
                if cell is None or cell[1]:
                    kind[(x, z)] = "alley"; continue
                kind[(x, z)] = "house"
                hid[(x, z)] = (n, row, cell[0])

        # streets, lanes and alleys
        for (x, z), kd in kind.items():
            r, th = polar(x, z)
            if kd in ("street", "prow_street"):
                b.set((x, Fn, z), "polished_andesite" if r <= rO - 1 else "andesite")
                if kd == "prow_street":                     # tunnel through the prow
                    b.fill((x, Fn + 1, z), (x, Fn + 6, z), "air")
                    b.set((x, Fn, z), "polished_andesite")
            elif kd in ("lane", "alley", "open"):
                b.set((x, Fn, z), "smooth_stone")
        # lamps along the street (against the wall) and in the tunnels
        for (x, z), kd in kind.items():
            r, th = polar(x, z)
            arc = int(round(math.radians(th) * rO))
            if kd == "street" and r > rO - 1 and arc % 12 == 0 and abs(th - tprev) * math.pi / 180 * rO > 4:
                b.fill((x, Fn + 1, z), (x, Fn + 2, z), "stone_brick_wall")
                b.set((x, Fn + 3, z), "lantern")
            if kd == "prow_street" and abs(r - (rO - STREET_W / 2)) < 0.6 and arc % 6 == 0:
                b.set((x, Fn + 6, z), "lantern[hanging=true]")
            if kd in ("lane", "alley") and _h(x, Fn, z) < 0.035:
                b.fill((x, Fn + 1, z), (x, Fn + 2, z), "stone_brick_wall")
                b.set((x, Fn + 3, z), "lantern")

        # houses
        members = {}
        for c, h in hid.items():
            members.setdefault(h, []).append(c)
        for h, cols in members.items():
            hv = _h(h[0] * 97 + h[1], h[2], 43)
            storeys = 1 + int(hv * 3) + (2 if _h(h[2], h[0] * 7 + h[1], 44) > 0.9 else 0)
            top = Fn + 5 * storeys
            mat = pick(HOUSE_MATS, _h(h[2], h[1] * 13 + h[0], 45))
            cs = set(cols)
            interior, front = [], []
            for (x, z) in cols:
                nbs = [(x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)]
                edge = [q for q in nbs if q not in cs]
                if edge:
                    b.fill((x, Fn + 1, z), (x, top + 1, z), mat)
                    opens = [q for q in edge if kind.get(q) in ("street", "lane", "alley", "open")]
                    if opens and (x + z) % 3 == 0:
                        for j in range(storeys):
                            b.fill((x, Fn + 5 * j + 2, z), (x, Fn + 5 * j + 3, z), "glass_pane")
                    if opens:
                        front.append((x, z))
                else:
                    interior.append((x, z))
                    for j in range(1, storeys):
                        b.set((x, Fn + 5 * j, z), "smooth_stone")
                    b.set((x, top, z), "smooth_stone")
            if front:                                       # open doorway on the street side
                front.sort(key=lambda q: polar(*q)[1])
                dx, dzz = front[len(front) // 2]
                b.fill((dx, Fn + 1, dzz), (dx, Fn + 2, dzz), "air")
            if interior:                                    # a light on every floor and the roof
                cx = sum(q[0] for q in interior) / len(interior)
                cz = sum(q[1] for q in interior) / len(interior)
                mx, mz = min(interior, key=lambda q: (q[0] - cx) ** 2 + (q[1] - cz) ** 2)
                b.set((mx, Fn + 4, mz), "lantern[hanging=true]")
                for j in range(1, storeys):
                    b.set((mx, Fn + 5 * j + 1, mz), "lantern")
                b.set((mx, top + 1, mz), "lantern")

        # ramp up to the gate in wall n+1
        w = n + 1
        steep = 17.0 / L > 0.6
        dsign = 1 if tg > ts else -1
        for (x, z), kd in kind.items():
            if kd != "ramp":
                continue
            r, th = polar(x, z)
            pr = max(0.0, min(1.0, (th - ts) / (tg - ts)))
            hgt = Fn + 17.0 * pr
            full = int(hgt)
            if full > Fn:
                b.fill((x, Fn + 1, z), (x, full, z), "stone_bricks")
            frac = hgt - full
            t = math.radians(th)
            face = cardinal(-math.sin(t) * dsign, math.cos(t) * dsign)
            if steep and pr < 1:
                b.set((x, full + 1, z), f"stone_brick_stairs[facing={face}]")
            elif frac >= 0.5 and pr < 1:
                b.set((x, full + 1, z), "stone_brick_slab[type=bottom]")
            if r > rI + 3.4:                                 # railing on the open side
                b.set((x, full + (2 if (steep or frac >= 0.5) else 1), z), "stone_brick_wall")
                if int(round(math.radians(th) * r)) % 8 == 0:
                    b.set((x, full + (3 if (steep or frac >= 0.5) else 2), z), "lantern")
        # gate: a gap in the parapet of wall n+1 where the ramp arrives
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                r, th = polar(x, z)
                if R[w] - T[w] < r <= R[w] + 0.5 and abs(math.radians(th - tg)) * R[w] <= 2.5:
                    b.fill((x, F[w] + 1, z), (x, F[w] + 3, z), "air")
                    b.set((x, F[w], z), "polished_andesite")

    # the Great Gate in the black first wall, with two towers, and the road out onto the Pelennor
    for x in range(C[0] + R[0] - 12, C[0] + R[0] + 14):
        for z in range(C[1] - 16, C[1] + 17):
            r, th = polar(x, z)
            s_arc = math.radians(th) * R[0]
            if R[0] - T[0] < r <= R[0] + 0.5 and abs(s_arc) <= 3.5:
                b.fill((x, 63, z), (x, 65, z), "polished_blackstone")
                b.set((x, 66, z), "polished_andesite")
                b.fill((x, 67, z), (x, 77, z), "air")
            for sgn in (-1, 1):                              # gate towers
                if R[0] - T[0] - 1 < r <= R[0] + 3 and 4.5 <= sgn * s_arc <= 12.5:
                    b.fill((x, 62, z), (x, 92, z), "polished_blackstone_bricks")
                    edge = abs(sgn * s_arc - 4.5) < 1 or abs(sgn * s_arc - 12.5) < 1 or r > R[0] + 2 or r < R[0] - T[0]
                    if edge and (x + z) % 2 == 0:
                        b.set((x, 93, z), "polished_blackstone_brick_wall")
                    if edge and (x + z) % 7 == 0:
                        b.set((x, 94, z), "lantern")
    for x in range(C[0] + R[0] + 1, C[0] + PELENNOR_R - 20):
        for z in range(C[1] - 3, C[1] + 4):
            b.set((x, P, z), "dirt_path" if abs(z - C[1]) < 3 else "coarse_dirt")
    for x in range(C[0] + R[0] + 2, C[0] + R[0] + 5):
        for z in range(C[1] - 3, C[1] + 4):
            b.set((x, P + 1, z), "air")

    # Citadel lights: round the court, along the esplanade parapet, in the Hall and up the Tower
    cx, cz = COURT
    for a in range(0, 360, 30):
        t = math.radians(a)
        px, pz = int(round(cx + 12.5 * math.cos(t))), int(round(cz + 12.5 * math.sin(t)))
        b.set((px, F[6] + 1, pz), "polished_blackstone_wall"); b.set((px, F[6] + 2, pz), "lantern")
    for x in range(PROW_X0 + 18, PROW_TIP, 10):
        hw = int(prow_top_hw(x))
        for z in (C[1] - hw + 1, C[1] + hw - 1):
            b.set((x, F[6] + 1, z), "polished_blackstone_wall"); b.set((x, F[6] + 2, z), "lantern")
    hx0, hz0, hx1, hz1 = HALL
    for x in range(hx0 + 3, hx1, 5):
        b.set((x, F[6] + 11, (hz0 + hz1) // 2), "lantern[hanging=true]")
    tx, tz = TOWER
    for fy in range(F[6] + 1, TOWER_TOP, 9):
        b.set((tx + 2, fy + 1, tz), "lantern")


# --- the main road: one continuous causeway per circle, gate to gate -------
ROAD_W = 5


def road_span(n):
    """(theta_start, theta_end) of the causeway on circle n: from where you come in
    (the gate in wall n) to the gate in wall n+1. Circle 1 starts just south of the
    prow, which rises behind the Great Gate."""
    ts, te = GATE[n], GATE[n + 1]
    if n == 0:
        ts = 6.0
    return ts, te


def in_landmark(x, z):
    r, th = polar(x, z)
    if 40 < r <= 55.6 and 55 <= th <= 105:          # Houses of Healing
        return True
    if 40 < r <= 61 and -116 <= th <= -86:          # Fen Hollen court and its plaza
        return True
    return False


def stage_road(b, hm):
    x0, z0, x1, z1 = C[0] - R[0], C[1] - R[0], C[0] + R[0], C[1] + R[0]
    plan_cols = {}
    for n in range(6):
        rO, rI = R[n] - T[n], R[n + 1]
        ts, te = road_span(n)
        lo, hi = min(ts, te), max(ts, te)
        two_rows = (rO - STREET_W) - rI >= 20
        clear_r = rI + 10.5 if two_rows else rO - STREET_W
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                r, th = polar(x, z)
                if not (rI < r <= rO - STREET_W) or abs(th) > TH or in_landmark(x, z):
                    continue
                arc_ts = abs(math.radians(th - ts)) * r
                avenue = arc_ts <= 3.0
                in_span = lo - 2 <= th <= hi + 2
                if not ((in_span and r <= clear_r) or avenue):
                    continue
                prow = prow_top(x, z) is not None
                road = in_span and r <= rI + ROAD_W and lo <= th <= hi
                plan_cols[(x, z)] = (n, r, th, prow, road, avenue)
    # pass 1: clear houses, old ramps and railings in the road zone (not the prow rock)
    for (x, z), (n, r, th, prow, road, avenue) in plan_cols.items():
        if not prow:
            b.fill((x, F[n] + 1, z), (x, F[n] + 30, z), "air")
    b.flush()
    # pass 2: paving, causeways, tunnels, railings, lights; houses again beside the road on the narrow circles
    for (x, z), (n, r, th, prow, road, avenue) in plan_cols.items():
        rI = R[n + 1]
        ts, te = road_span(n)
        if not road:
            if not prow:
                b.set((x, F[n], z), "smooth_stone")
                if _h(x, F[n] + 7, z) < 0.03:
                    b.fill((x, F[n] + 1, z), (x, F[n] + 2, z), "stone_brick_wall"); b.set((x, F[n] + 3, z), "lantern")
            continue
        pr = (th - ts) / (te - ts)
        hgt = F[n] + 17.0 * pr
        full = int(hgt)
        half = hgt - full >= 0.5
        edge = r > rI + ROAD_W - 0.6
        if full > F[n]:
            b.fill((x, F[n] + 1, z), (x, full - 1, z), "stone_bricks") if full - 1 > F[n] else None
        b.set((x, max(full, F[n]), z), "polished_andesite")
        surf = max(full, F[n])
        if half and not edge:
            b.set((x, surf + 1, z), "polished_andesite_slab[type=bottom]")
        walk = surf + (1 if (half and not edge) else 0)
        if prow:                                          # tunnel through the prow
            b.fill((x, surf + (2 if (half and not edge) else 1), z), (x, surf + 5, z), "air")
            if abs(r - (rI + ROAD_W / 2)) < 0.6 and int(round(math.radians(th) * r)) % 6 == 0:
                b.set((x, surf + 5, z), "lantern[hanging=true]")
        elif edge and surf >= F[n] + 1:                   # railing on the open side
            b.set((x, surf + 1, z), "andesite_wall")
            if int(round(math.radians(th) * r)) % 10 == 0:
                b.set((x, surf + 2, z), "lantern")
        elif edge and int(round(math.radians(th) * r)) % 10 == 0:
            b.set((x, surf + 1, z), "lantern")
    b.flush()
    # houses beside the causeway on the two narrow circles (5 and 6), in the cleared span
    for n in (4, 5):
        rO, rI = R[n] - T[n], R[n + 1]
        ts, te = road_span(n)
        lo, hi = min(ts, te), max(ts, te)
        Fn = F[n]
        ra, rb = rI + ROAD_W + 2, rO - STREET_W
        rm = (ra + rb) / 2
        cells, pos, k = [], math.radians(lo - 2) * rm, 0
        while pos < math.radians(hi + 2) * rm:
            alley = k % 5 == 4
            w = 3 if alley else 6 + int(_h(n * 53, k, 61) * 5)
            cells.append((pos, pos + w, alley)); pos += w; k += 1
        hid = {}
        for (x, z), (cn, r, th, prow, road, avenue) in plan_cols.items():
            if cn != n or prow or avenue or not (ra < r <= rb):
                continue
            sp = math.radians(th) * rm
            for kk, (a, c, alley) in enumerate(cells):
                if a <= sp < c:
                    if not alley:
                        hid[(x, z)] = kk
                    break
        members = {}
        for cxz, kk in hid.items():
            members.setdefault(kk, []).append(cxz)
        for kk, cols in members.items():
            storeys = 1 + int(_h(n * 97, kk, 63) * 3)
            top = Fn + 5 * storeys
            mat = pick(HOUSE_MATS, _h(kk, n * 13, 65))
            cs = set(cols); interior, front = [], []
            for (x, z) in cols:
                nbs = [(x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)]
                outside = [q for q in nbs if q not in cs]
                if outside:
                    b.fill((x, Fn + 1, z), (x, top + 1, z), mat)
                    if (x + z) % 3 == 0:
                        for j in range(storeys):
                            b.fill((x, Fn + 5 * j + 2, z), (x, Fn + 5 * j + 3, z), "glass_pane")
                    if any(polar(*q)[0] > polar(x, z)[0] for q in outside):
                        front.append((x, z))
                else:
                    interior.append((x, z))
                    for j in range(1, storeys):
                        b.set((x, Fn + 5 * j, z), "smooth_stone")
                    b.set((x, top, z), "smooth_stone")
            if front:
                front.sort(key=lambda q: polar(*q)[1])
                dx, dz2 = front[len(front) // 2]
                b.fill((dx, Fn + 1, dz2), (dx, Fn + 2, dz2), "air")
            if interior:
                cxm = sum(q[0] for q in interior) / len(interior); czm = sum(q[1] for q in interior) / len(interior)
                mx, mz = min(interior, key=lambda q: (q[0] - cxm) ** 2 + (q[1] - czm) ** 2)
                b.set((mx, Fn + 4, mz), "lantern[hanging=true]")
                for j in range(1, storeys):
                    b.set((mx, Fn + 5 * j + 1, mz), "lantern")
                b.set((mx, top + 1, mz), "lantern")
    b.flush()


def stage_citadel_clear(b, hm):
    """Wipe everything above the Citadel floor (old Hall, Tower, Court) so the top can be rebuilt.
    Keeps the esplanade's edge parapets (|dz| >= 14)."""
    for x in range(C[0] - R[6], C[0] + 64):
        for z in range(C[1] - R[6], C[1] + R[6] + 1):
            r, th = polar(x, z)
            inside = (r <= R[6] - T[6] and abs(th) <= TH) or (x >= C[0] + 36 and abs(z - C[1]) <= 13)
            if inside:
                b.fill((x, F[6] + 1, z), (x, F[6] + 70, z), "air")


STAGES = {"terrain": stage_terrain, "mountain": stage_mountain, "tiers": stage_tiers,
          "prow": stage_prow, "tower": stage_tower, "prow2": stage_prow2, "citadel": stage_citadel, "citadel_clear": stage_citadel_clear, "city": stage_city, "road": stage_road}


class DryBatcher(mtapi.Batcher):
    def _send(self, ops, n):
        self.part += 1
        self.n += n
        print(f"  [dry] part {self.part}: {len(ops)} ops, {n} blocks")


if __name__ == "__main__":
    stage, dry = sys.argv[1], "--dry" in sys.argv
    need_hm = stage in ("terrain", "mountain", "tiers", "prow2", "city")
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
