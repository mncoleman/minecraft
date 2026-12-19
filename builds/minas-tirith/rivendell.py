"""Rivendell (Imladris), first pass: the valley and its landmarks.

Placed ~11,000 blocks NNW of Minas Tirith (Matthew 2026-12-18: same scale as the
Helm's Deep move, ~90 m per block between places; buildings at the city's half scale).
The land there was flat marsh, so the valley is built: a winding gorge running
east-west with the Bruinen on its floor, a broad shelf on the north side at y100
for the Last Homely House, rims rising east toward the Misty Mountains, all
blended into the natural ground at the edges.

    python3 rivendell.py terrain     # landform + river (big: ~100 builds)
    python3 rivendell.py buildings   # house, hall of fire, tower, council terrace, pavilion
    python3 rivendell.py paths       # south-rim path, bridge, cliff stair, lamps
    python3 rivendell.py --dry terrain   # count only
Waterfalls and trees go in over RCON afterwards (water must flow; trees use `place feature`).
"""
import json, math, os, sys
import mtapi
from plan import noise

O = (-3430, -8470)
HALF_X, HALF_Z, BLEND = 260, 210, 50          # terraform box and the blend into natural ground
SHELF_Y = 100                                  # house floor block; stand at 101
HM_CACHE = "/private/tmp/claude-501/s/109318375290/scratchpad/riv_hm.json"


def zc(x):
    """Valley centreline (z). Straight past the house, winding beyond."""
    dx = x - O[0]
    amp = 18 * max(0.0, min(1.0, (abs(dx) - 90) / 60))
    return O[1] + amp * math.sin(dx / 70)


def floor_y(x):
    return 70 + (x - O[0] + 220) * 0.02          # 70 at the west mouth, ~79 at the east head


def rim_y(x, z):
    return 122 + 0.08 * max(0, x - O[0] + 220) + (noise(x, z, 40, 21) - 0.5) * 16


W = 20                                          # half-width of the valley floor
SHELF = (O[0] - 75, O[0] + 75, 32, 95)          # x0, x1, d0, d1 (north side)


def design_h(x, z):
    d = abs(z - zc(x))
    F, R = floor_y(x), rim_y(x, z)
    if d <= W:
        h = F
    else:
        h = min(R, F + (d - W) * 2.4)
    if z < zc(x):                                # north side: the house shelf
        x0, x1, d0, d1 = SHELF
        ws = max(0.0, min(1.0, (min(x - x0, x1 - x)) / 20))
        if ws > 0 and d > W:
            if d <= d0:
                hs = min(SHELF_Y, F + (d - W) * 2.4)
            elif d <= d1:
                hs = SHELF_Y
            else:
                hs = min(R, SHELF_Y + (d - d1) * 2.4)
            h = h + (hs - h) * ws
    # the east head closes the valley: the floor rises into the mountains
    east = x - (O[0] + 200)
    if east > 0:
        h = max(h, min(R, F + east * 1.8))
    return h + (noise(x, z, 11, 23) - 0.5) * (3 if d > W else 0.6)


def load_hm():
    if os.path.exists(HM_CACHE):
        return {tuple(map(int, k.split(","))): tuple(v) for k, v in json.load(open(HM_CACHE)).items()}
    return mtapi.heightmap(O[0] - 300, O[1] - 220, O[0] + 300, O[1] + 220)


def target_h(x, z, hm):
    """Design height blended into the natural ground near the edges of the box."""
    nat = hm.get((x, z), (64, ""))[0]
    ex = HALF_X - abs(x - O[0]); ez = HALF_Z - abs(z - O[1])
    t = max(0.0, min(1.0, min(ex, ez) / BLEND))
    if x < O[0] - 200 and abs(z - zc(x)) <= W + 10:  # the open west mouth stays low
        t = max(t, 0.0)
    return int(round(nat + (design_h(x, z) - nat) * t)), nat, t


def stage_terrain(dry):
    hm = load_hm()
    b = mtapi.Batcher("Rivendell terrain")
    cols = blocks = 0
    for x in range(O[0] - HALF_X, O[0] + HALF_X + 1):
        for z in range(O[1] - HALF_Z, O[1] + HALF_Z + 1):
            h, nat, t = target_h(x, z, hm)
            if t <= 0:
                continue
            d = abs(z - zc(x))
            river = d <= 3 and x < O[0] + 205
            top = "grass_block"
            if h >= 150:
                top = "stone"
            elif h - target_h(x, z + 1, hm)[0] > 3 or h - target_h(x, z - 1, hm)[0] > 3 or h - target_h(x + 1, z, hm)[0] > 3 or h - target_h(x - 1, z, hm)[0] > 3:
                top = ("stone", "andesite", "stone", "tuff", "mossy_cobblestone")[int(noise(x, z, 4, 25) * 4.99)]
            cols += 1
            if h > nat:
                blocks += h - nat
                if not dry:
                    if h - 1 > nat:
                        b.fill((x, nat + 1, z), (x, h - 1, z), "stone" if h - nat > 4 else "dirt")
                    b.set((x, h, z), top)
            else:
                blocks += min(40, nat + 30 - h)
                if not dry:
                    b.fill((x, h + 1, z), (x, max(nat, h) + 30, z), "air")    # trees too
                    b.set((x, h, z), top)
            if river and not dry:
                b.fill((x, h - 3, z), (x, h - 3, z), "gravel" if d <= 1 else "dirt")
                b.fill((x, h - 2, z), (x, h, z), "water")
    print(f"terrain: {cols} columns, ~{blocks} blocks")
    if not dry:
        b.flush()
        print("jobs:", b.jobs)


# --- buildings ---------------------------------------------------------------------
S = SHELF_Y                 # floor block
G = S + 1                   # first standing level
WALL, TRIM, PILLAR, FLOOR = "calcite", "smooth_quartz", "stripped_birch_log", "smooth_sandstone"
ROOF, ROOF_ST = "waxed_weathered_cut_copper", "waxed_weathered_cut_copper_stairs"
GLASS = "white_stained_glass"


def box_walls(b, x0, z0, x1, z1, y0, y1, block):
    for (a, c) in (((x0, z0), (x1, z0)), ((x0, z1), (x1, z1)), ((x0, z0), (x0, z1)), ((x1, z0), (x1, z1))):
        b.fill((a[0], y0, a[1]), (c[0], y1, c[1]), block)


def gable_roof(b, x0, z0, x1, z1, y):
    """A copper roof along x: stairs rising from both long sides to a ridge."""
    zm = (z0 + z1) / 2
    k = 0
    while z0 - 1 + k <= zm and z1 + 1 - k >= zm:
        za, zb = z0 - 1 + k, z1 + 1 - k
        if za >= zb:
            b.fill((x0 - 1, y + k, za), (x1 + 1, y + k, za), ROOF)
            break
        b.fill((x0 - 1, y + k, za), (x1 + 1, y + k, za), f"{ROOF_ST}[facing=south,half=bottom]")
        b.fill((x0 - 1, y + k, zb), (x1 + 1, y + k, zb), f"{ROOF_ST}[facing=north,half=bottom]")
        if zb - za >= 2:   # gable ends
            b.fill((x0, y + k, za + 1), (x0, y + k, zb - 1), WALL)
            b.fill((x1, y + k, za + 1), (x1, y + k, zb - 1), WALL)
        k += 1


def stage_buildings():
    b = mtapi.Batcher("Rivendell buildings")
    ox, oz = O
    # level the shelf where the buildings stand
    b.fill((ox - 70, S - 3, oz - 92), (ox + 60, S, oz - 34), "dirt")
    b.fill((ox - 70, S, oz - 92), (ox + 60, S, oz - 34), "grass_block")
    for zz in range(oz - 92, oz - 33, 15):
        b.fill((ox - 70, G, zz), (ox + 60, G + 40, min(zz + 14, oz - 34)), "air")
        b.flush()   # separately: merged, this clear is over the 200k-block cap
    b.flush()

    # 1. The Last Homely House: x ox-30..ox+10, z oz-76..oz-56, two storeys
    x0, x1, z0, z1 = ox - 30, ox + 10, oz - 76, oz - 56
    b.fill((x0, S, z0), (x1, S, z1), FLOOR)
    box_walls(b, x0, z0, x1, z1, G, G + 13, WALL)
    for x in range(x0, x1 + 1, 4):                      # birch pilasters
        for z in (z0, z1):
            b.fill((x, G, z), (x, G + 13, z), PILLAR)
    for z in range(z0, z1 + 1, 5):
        for x in (x0, x1):
            b.fill((x, G, z), (x, G + 13, z), PILLAR)
    for x in range(x0 + 2, x1 - 1, 4):                  # tall arched windows, both storeys
        for z in (z0, z1):
            b.fill((x, G + 1, z), (x, G + 4, z), GLASS)
            b.fill((x, G + 8, z), (x, G + 11, z), GLASS)
    b.fill((x0 + 1, G + 6, z0 + 1), (x1 - 1, G + 6, z1 - 1), "birch_planks")   # upper floor
    for i in range(6):                                          # stair to the upper floor
        b.set((x0 + 1 + i, G + i, z0 + 1), "birch_stairs[facing=east]")
        b.fill((x0 + 1 + i, G + i + 1, z0 + 1), (x0 + 1 + i, G + 6, z0 + 1), "air")
    b.fill((x0 - 1, G + 14, z0 - 1), (x1 + 1, G + 14, z1 + 1), TRIM)          # cornice
    gable_roof(b, x0, z0, x1, z1, G + 15)
    # south loggia: an open colonnade along the whole front with a balcony above
    lz0, lz1 = z1 + 1, z1 + 4
    b.fill((x0, S, lz0), (x1, S, lz1), FLOOR)
    for x in range(x0, x1 + 1, 4):
        b.fill((x, G, lz1), (x, G + 5, lz1), PILLAR)
    b.fill((x0, G + 6, lz0), (x1, G + 6, lz1), "birch_slab[type=top]")
    b.fill((x0, G + 7, lz1), (x1, G + 7, lz1), "birch_fence")
    for x in range(x0 + 2, x1, 4):
        b.set((x, G + 5, lz0 + 1), "lantern[hanging=true]")
    b.fill((ox - 12, G, z1), (ox - 9, G + 3, z1), PILLAR)                    # great doors
    b.fill((ox - 11, G + 2, z1), (ox - 10, G + 3, z1), TRIM)
    b.set((ox - 11, G, z1), "birch_door[facing=north,half=lower,hinge=left]")
    b.set((ox - 11, G + 1, z1), "birch_door[facing=north,half=upper,hinge=left]")
    b.set((ox - 10, G, z1), "birch_door[facing=north,half=lower,hinge=right]")
    b.set((ox - 10, G + 1, z1), "birch_door[facing=north,half=upper,hinge=right]")
    # the Hall of Fire (west half): a great hearth on the north wall, benches round it
    hx = ox - 20
    b.fill((hx - 3, G, z0), (hx + 3, G + 5, z0), "stone_bricks")
    b.fill((hx - 2, G, z0 + 1), (hx + 2, G + 3, z0 + 1), "stone_bricks")
    b.fill((hx - 1, G, z0 + 1), (hx + 1, G + 2, z0 + 1), "air")
    b.set((hx, G, z0 + 1), "campfire[lit=true]")
    b.fill((hx, G + 3, z0), (hx, G + 22, z0), "stone_bricks")                  # chimney
    b.set((hx, G + 23, z0), "campfire[lit=true,signal_fire=false]")
    for i in range(-4, 5):
        b.set((hx + i, G, z0 + 6), "birch_stairs[facing=north]")
    for i in range(-2, 3):
        b.set((hx - 5, G, z0 + 3 + i + 2), "birch_stairs[facing=east]")
        b.set((hx + 5, G, z0 + 3 + i + 2), "birch_stairs[facing=west]")
    b.fill((hx - 6, G, z0 + 1), (hx - 6, G, z0 + 1), "lectern[facing=east]")
    # dining hall (east half): a long table and benches
    b.fill((ox - 8, G, oz - 67), (ox + 6, G, oz - 66), "birch_slab[type=top]")
    b.fill((ox - 8, G, oz - 68), (ox + 6, G, oz - 68), "birch_stairs[facing=south]")
    b.fill((ox - 8, G, oz - 65), (ox + 6, G, oz - 65), "birch_stairs[facing=north]")
    for x in range(ox - 6, ox + 6, 4):
        b.set((x, G + 1, oz - 67), "candle[candles=3,lit=true]")
    for x in range(x0 + 4, x1 - 2, 6):                   # lights in both storeys
        for z in (z0 + 4, z1 - 4):
            b.set((x, G + 5, z), "lantern[hanging=true]")
            b.set((x, G + 13, z), "lantern[hanging=true]")
    # upper floor: guest rooms with beds along the north wall
    for i, x in enumerate(range(x0 + 6, x1 - 2, 6)):
        b.fill((x + 3, G + 7, z0 + 1), (x + 3, G + 12, z0 + 7), WALL)
        b.fill((x + 3, G + 7, z0 + 5), (x + 3, G + 8, z0 + 5), "air")
        b.set((x, G + 7, z0 + 1), "white_bed[facing=north,part=head]")
        b.set((x, G + 7, z0 + 2), "white_bed[facing=north,part=foot]")
        b.set((x + 1, G + 7, z0 + 1), "birch_trapdoor[half=top,facing=south]")
    b.flush()

    # 2. The tower (library below, lantern room above): x ox+14..ox+20, z oz-84..oz-78
    tx0, tz0 = ox + 14, oz - 84
    b.fill((tx0, S, tz0), (tx0 + 6, S, tz0 + 6), FLOOR)
    box_walls(b, tx0, tz0, tx0 + 6, tz0 + 6, G, G + 34, WALL)
    for (x, z) in ((tx0, tz0), (tx0 + 6, tz0), (tx0, tz0 + 6), (tx0 + 6, tz0 + 6)):
        b.fill((x, G, z), (x, G + 34, z), PILLAR)
    for y in range(G + 3, G + 32, 7):
        b.fill((tx0 + 3, y, tz0), (tx0 + 3, y + 2, tz0), GLASS)
        b.fill((tx0 + 3, y, tz0 + 6), (tx0 + 3, y + 2, tz0 + 6), GLASS)
        b.fill((tx0, y, tz0 + 3), (tx0, y + 2, tz0 + 3), GLASS)
        b.fill((tx0 + 6, y, tz0 + 3), (tx0 + 6, y + 2, tz0 + 3), GLASS)
    b.fill((tx0 + 3, G, tz0 + 6), (tx0 + 3, G + 2, tz0 + 6), "air")
    for z in range(tz0 + 1, tz0 + 6):                     # bookshelves on the ground floor
        b.set((tx0 + 1, G, z), "chiseled_bookshelf[facing=east]")
        b.set((tx0 + 1, G + 1, z), "bookshelf")
    for k in range(30):                                   # a ladder up the inside
        b.set((tx0 + 5, G + k, tz0 + 1), "ladder[facing=west]")
    b.fill((tx0 + 1, G + 30, tz0 + 1), (tx0 + 5, G + 30, tz0 + 5), "birch_planks")
    b.set((tx0 + 5, G + 30, tz0 + 1), "ladder[facing=west]")
    b.set((tx0 + 3, G + 33, tz0 + 3), "lantern[hanging=true]")
    b.fill((tx0 - 1, G + 35, tz0 - 1), (tx0 + 7, G + 35, tz0 + 7), TRIM)
    for k in range(0, 4):                                 # copper spire
        b.fill((tx0 + k, G + 36 + k * 2, tz0 + k), (tx0 + 6 - k, G + 37 + k * 2, tz0 + 6 - k), ROOF)
    b.fill((tx0 + 3, G + 44, tz0 + 3), (tx0 + 3, G + 47, tz0 + 3), "end_rod")
    b.flush()

    # 3. The Council of Elrond: a round open terrace on the shelf's edge, east of the house
    cx, cz, r = ox + 38, oz - 46, 9
    for x in range(cx - r - 1, cx + r + 2):
        for z in range(cz - r - 1, cz + r + 2):
            dd = math.hypot(x - cx, z - cz)
            if dd <= r + 0.5:
                b.set((x, S, z), "chiseled_quartz_block" if dd < 2 else FLOOR)
    for i in range(12):                                   # a ring of columns and a ring beam
        a = i * math.pi / 6
        x, z = cx + round(r * math.cos(a)), cz + round(r * math.sin(a))
        b.fill((x, G, z), (x, G + 6, z), PILLAR)
        b.set((x, G + 7, z), TRIM)
    for k in range(72):
        a = k * math.pi / 36
        b.set((cx + round(r * math.cos(a)), G + 7, cz + round(r * math.sin(a))), TRIM)
    for k in range(48):                                   # seats facing the centre
        a = k * math.pi / 24
        x, z = cx + round((r - 2.5) * math.cos(a)), cz + round((r - 2.5) * math.sin(a))
        f = ("east", "south", "west", "north")[int(((a + math.pi / 4) % (2 * math.pi)) // (math.pi / 2))]
        if not (abs(z - cz) <= 1 and x < cx):             # gap on the walk side (west)
            b.set((x, G, z), f"birch_stairs[facing={f}]")
    for x in range(cx - r, cx + r + 1):                   # railing on the valley side
        z = cz + round(math.sqrt(max(0, r * r - (x - cx) ** 2))) + 1
        b.set((x, G, z), "birch_fence")
    b.flush()

    # 4. A round pavilion on the west of the shelf
    px, pz, pr = ox - 55, oz - 44, 4
    for x in range(px - pr, px + pr + 1):
        for z in range(pz - pr, pz + pr + 1):
            if math.hypot(x - px, z - pz) <= pr + 0.4:
                b.set((x, S, z), FLOOR)
    for i in range(6):
        a = i * math.pi / 3
        x, z = px + round(pr * math.cos(a)), pz + round(pr * math.sin(a))
        b.fill((x, G, z), (x, G + 4, z), PILLAR)
    for k, rr in enumerate((pr + 0.5, pr - 0.5, pr - 1.5, pr - 2.5, 0.6)):
        for x in range(px - pr - 1, px + pr + 2):
            for z in range(pz - pr - 1, pz + pr + 2):
                if math.hypot(x - px, z - pz) <= rr:
                    b.set((x, G + 5 + k, z), ROOF)
    b.set((px, G + 4, pz), "lantern[hanging=true]")
    b.fill((px - 2, G, pz - 2), (px - 2, G, pz + 2), "birch_stairs[facing=east]")
    b.flush()

    # 5. Paths between them, garden beds and lamp posts
    b.fill((ox - 60, S, oz - 52), (ox + 30, S, oz - 51), "smooth_sandstone")       # terrace walk
    b.fill((ox - 10, S, oz - 55), (ox - 10, S, oz - 34), "smooth_sandstone")
    for x in range(ox - 58, ox + 30, 8):
        b.set((x, G, oz - 50), "birch_fence"); b.set((x, G + 1, oz - 50), "birch_fence"); b.set((x, G + 2, oz - 50), "lantern")
    for (x, z) in ((ox - 40, oz - 64), (ox + 26, oz - 66), (ox - 44, oz - 82), (ox + 30, oz - 60)):
        b.fill((x - 2, S, z - 2), (x + 2, S, z + 2), "grass_block")
        for dx, dz, fl in ((-1, -1, "lily_of_the_valley"), (1, -1, "oxeye_daisy"), (-1, 1, "allium"), (1, 1, "azure_bluet"), (0, 0, "white_tulip")):
            b.set((x + dx, G, z + dz), fl)
    b.flush()
    print("jobs:", b.jobs)


# --- paths: south rim -> river (contour path), bridge, cliff stair -> shelf ------------
def contour_z(x, y):
    """z on the SOUTH valley wall where the design ground is at height y."""
    return int(round(zc(x) + W + max(0.0, y - floor_y(x)) / 2.4))


def path_step(b, x, y, z, half=1, along="x"):
    """One 3-wide step of path: dirt path to stand on at y, support below, headroom above."""
    for k in range(-half, half + 1):
        p = (x, y - 1, z + k) if along == "x" else (x + k, y - 1, z)
        b.fill((p[0], y - 8, p[2]), (p[0], y - 2, p[2]), "stone")
        b.set(p, "dirt_path")
        b.fill((p[0], y, p[2]), (p[0], y + 3, p[2]), "air")


def stage_paths():
    b = mtapi.Batcher("Rivendell paths")
    ox, oz = O
    bx = ox - 39                                     # bridge centre line (x), 3 wide: bx-1..bx+1
    # 1. south path: from the bridge's south end west and up the valley wall to the rim
    pts = []
    y, x = 75, bx - 2
    while True:
        R = rim_y(x, contour_z(x, y))
        if y >= R - 1:
            break
        pts.append((x, y, contour_z(x, y)))
        x -= 2
        y += 1
    for (x, y, z) in pts:
        path_step(b, x, y, z)
        path_step(b, x + 1, y, z)
    for i, (x, y, z) in enumerate(pts):
        if i % 4 == 0:
            b.fill((x, y, z + 2), (x, y + 1, z + 2), "birch_fence")
            b.set((x, y + 2, z + 2), "lantern")
    top = pts[-1]
    # a viewpoint terrace at the top of the path: the arrival point
    tx, ty, tz = top
    b.fill((tx - 6, ty - 1, tz - 3), (tx + 1, ty - 1, tz + 4), "smooth_sandstone")
    b.fill((tx - 6, ty - 6, tz - 3), (tx + 1, ty - 2, tz + 4), "stone")
    b.fill((tx - 6, ty, tz - 3), (tx + 1, ty + 4, tz + 4), "air")
    b.fill((tx - 6, ty, tz - 3), (tx + 1, ty, tz - 3), "birch_fence")      # railing on the valley side
    b.flush()
    # 2. the bridge over the Bruinen: deck at floor+2 from the south floor to the north floor
    deck = 76
    for z in range(oz - 8, oz + 9):
        d = abs(z - oz)
        y = deck if d <= 5 else deck - (d - 5)
        b.fill((bx - 1, y, z), (bx + 1, y, z), "smooth_sandstone_slab[type=bottom]" if d > 5 else "smooth_sandstone")
        b.fill((bx - 1, y + 1, z), (bx + 1, y + 4, z), "air")
        if d <= 6:
            b.set((bx - 2, y + 1, z), "birch_fence")
            b.set((bx + 2, y + 1, z), "birch_fence")
        if d <= 5:
            arch = deck - 1 - int(round(3 * (1 - (d / 5.0) ** 2)))
            b.fill((bx - 1, arch, z), (bx + 1, deck - 1, z), "calcite") if d >= 4 else b.fill((bx - 1, deck - 1, z), (bx + 1, deck - 1, z), "calcite")
    for z in (oz - 6, oz + 6):
        b.fill((bx - 2, deck + 2, z), (bx - 2, deck + 2, z), "lantern")
        b.fill((bx + 2, deck + 2, z), (bx + 2, deck + 2, z), "lantern")
    b.flush()
    # 3. the stair up the north cliff: east along the cliff foot from the bridge to the shelf
    sz = oz - 21
    for i in range(0, 26):
        x, y = bx + 2 + i, 75 + i
        for z in (sz, sz - 1, sz - 2):
            b.fill((x, 70, z), (x, y - 1, z), "calcite" if z == sz else "stone")
            b.set((x, y, z), "smooth_sandstone_stairs[facing=east]" if i < 25 else "smooth_sandstone")
            b.fill((x, y + 1, z), (x, y + 4, z), "air")
        b.set((x, y + 1, sz + 1), "birch_fence")
        b.fill((x, 70, sz + 1), (x, y, sz + 1), "calcite")
        if i % 5 == 0:
            b.set((x, y + 2, sz + 1), "lantern")
    # the landing at the top runs north to the shelf edge, then the walk to the house doors
    lx = bx + 27
    b.fill((lx, 70, sz - 2), (lx + 2, SHELF_Y, oz - 34), "stone")
    b.fill((lx, SHELF_Y, sz - 2), (lx + 2, SHELF_Y, oz - 34), "smooth_sandstone")
    b.fill((lx, SHELF_Y + 1, sz - 2), (lx + 2, SHELF_Y + 4, oz - 34), "air")
    b.fill((lx - 1, SHELF_Y + 1, sz - 2), (lx - 1, SHELF_Y + 1, oz - 34), "birch_fence")
    b.fill((lx, SHELF_Y, oz - 34), (ox - 10, SHELF_Y, oz - 33), "smooth_sandstone")
    b.flush()
    print("arrival (top of the south path):", top)
    print("jobs:", b.jobs)


if __name__ == "__main__":
    dry = "--dry" in sys.argv
    what = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "terrain" in what:
        stage_terrain(dry)
    if "buildings" in what:
        stage_buildings()
    if "paths" in what:
        stage_paths()
