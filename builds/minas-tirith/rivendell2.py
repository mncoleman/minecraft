"""Rivendell, movie-style (second pass, replaces rivendell.py's first pass).

Matched to stills from the Jackson films (Matthew 2026-12-18: "make it look like
that" / "make the overall landscape look like it"):
  * a deep, narrow gorge with near-vertical cliffs, mountains rising behind to
    snowy peaks (the Misty Mountains are east);
  * the house cluster on a rocky spur that juts into the gorge, in three stepped
    terraces, with side ravines either side of it;
  * many thin ribbon waterfalls off the cliffs (placed over RCON: water must flow);
  * pale stone buildings with steep grey roofs, dark timber balconies, arcades,
    round turrets with pointed spires, an open domed pavilion on the spur's tip;
  * a high mossy stone arch bridge across the gorge, reached from the south rim by
    a stair tunnel cut in the cliff;
  * golden autumn foliage (biome set to wooded badlands over RCON).

    python3 rivendell2.py preview | terrain | buildings | access
"""
import math, sys
import numpy as np
from scipy import ndimage
import mtapi
from plan import noise
from rivendell import load_hm, O

HX, HZ, BLEND = 280, 230, 55
X0, Z0 = O[0] - HX, O[1] - HZ
NX, NZ = 2 * HX + 1, 2 * HZ + 1
W, RW = 12, 5                       # gorge floor / river half-widths
ox, oz = O
ZC0 = oz + 22                       # river centre past the spur
EDGE0 = ZC0 - W                     # north edge of the floor at the spur (z = oz + 10)
TER = ((24, 104), (46, 112), (75, 121))   # spur terraces: (s limit, top y)


def zc(x):
    dx = x - ox
    wind = max(0.0, min(1.0, (abs(dx) - 90) / 60))
    return oz + 22 * math.exp(-(dx / 70) ** 2) + 12 * math.sin(dx / 85) * wind


def floor_y(x):
    return 72 + 0.025 * (x - ox + 260)


def hw(s):
    return 16 + 0.45 * s


def spur_top(s):
    for lim, y in TER:
        if s < lim:
            return y
    return None


def grids():
    """Design height grid h[i, k] (i = x - X0, k = z - Z0), and masks."""
    xs = np.arange(NX) + X0
    zs = np.arange(NZ) + Z0
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    zcv = np.vectorize(zc)(xs)[:, None]
    F = (72 + 0.025 * (X - ox + 260)).astype(float)
    d = np.abs(Z - zcv)
    gorge = (d <= W) & (X <= ox + 215)
    s = EDGE0 - Z
    spur = (s >= 0) & (s < 75) & (np.abs(X - ox) <= hw(s))
    bays = (s >= 0) & (s <= 58) & (np.abs(X - ox) <= 54) & ~spur
    open_ = gorge | bays
    dist = ndimage.distance_transform_edt(~open_)
    # mountains: a rim that rises east and away from the gorge, with ridged noise
    nz1 = np.vectorize(lambda x, z: noise(x, z, 90, 31))(X, Z)
    nz2 = np.vectorize(lambda x, z: noise(x, z, 28, 32))(X, Z)
    ridged = 1 - np.abs(2 * nz1 - 1)
    R = 160 + 0.10 * np.maximum(0, X - ox + 80) + ridged * 38 + (nz2 - 0.5) * 16 + 0.35 * np.maximum(0, dist - 25)
    R = np.minimum(R, 262)
    cliff = F + 7 * dist + (nz2 - 0.5) * 6
    h = np.where(open_, F, np.minimum(cliff, R))
    sp = np.zeros_like(h)
    for lim, y in reversed(TER):
        sp = np.where(s < lim, y, sp)
    h = np.where(spur, sp, h)
    # blend into natural ground at the box edges (the west mouth stays open)
    return X, Z, F, d, h, spur, open_


def surface(h):
    top = np.full(h.shape, "grass_block", dtype=object)
    gy, gx = np.gradient(h)
    steep = np.hypot(gx, gy) > 2.2
    rock = np.array(["stone", "andesite", "tuff", "stone", "mossy_cobblestone", "moss_block"], dtype=object)
    idx = (np.abs(np.sin(np.arange(h.size).reshape(h.shape) * 12.9898)) * 5.99).astype(int)
    top = np.where(steep, rock[idx], top)
    top = np.where(h >= 210, "snow_block", top)
    return top


def blended(hm):
    X, Z, F, d, h, spur, open_ = grids()
    nat = np.zeros_like(h)
    for i in range(NX):
        for k in range(NZ):
            nat[i, k] = hm.get((X0 + i, Z0 + k), (64, ""))[0]
    ex = HX - np.abs(X - ox)
    ez = HZ - np.abs(Z - oz)
    t = np.clip(np.minimum(ex, ez) / BLEND, 0, 1)
    mouth = (X < ox - 200) & (d <= W + 4)          # the gorge opens west onto the lowland
    t = np.where(mouth, np.maximum(t, np.clip((X - (ox - HX)) / 25, 0, 1)), t)
    hb = np.rint(nat + (h - nat) * t).astype(int)
    return X, Z, F, d, hb, nat.astype(int), t, spur


def stage_preview():
    hm = load_hm()
    X, Z, F, d, hb, nat, t, spur = blended(hm)
    for dx in (-200, -60, 0, 40, 120, 230):
        i = dx + HX
        print(f"{dx:5d}", " ".join(f"{hb[i, k]:3d}" for k in range(HZ - 120, HZ + 121, 10)))
    print("  dz:", " ".join(f"{k - HZ:3d}" for k in range(HZ - 120, HZ + 121, 10)))
    raised = np.maximum(hb - nat, 0).sum()
    print("columns", int((t > 0).sum()), "blocks raised", int(raised), "max", int(hb.max()))


def stage_terrain():
    hm = load_hm()
    X, Z, F, d, hb, nat, t, spur = blended(hm)
    top = surface(hb.astype(float))
    b = mtapi.Batcher("Rivendell v2 terrain")
    for i in range(NX):
        x = X0 + i
        for k in range(NZ):
            if t[i, k] <= 0:
                continue
            z = Z0 + k
            h, n = int(hb[i, k]), int(nat[i, k])
            if h > n:
                if h - 1 > n:
                    b.fill((x, n + 1, z), (x, h - 1, z), "stone" if h - n > 3 else "dirt")
            else:
                b.fill((x, h + 1, z), (x, n + 30, z), "air")
            b.set((x, h, z), top[i, k])
            if d[i, k] <= RW and x <= ox + 215 and t[i, k] >= 1:
                b.set((x, h - 3, z), "gravel")
                b.fill((x, h - 2, z), (x, h, z), "water")
    b.flush()
    print("jobs:", b.jobs)


# --- buildings ---------------------------------------------------------------------
WALL, WALL2, TIMBER = "calcite", "polished_diorite", "stripped_dark_oak_log"
ROOF_ST, ROOF, RIDGE = "polished_andesite_stairs", "polished_andesite", "andesite"
COL, ARCH = "diorite_wall", "smooth_quartz_stairs"
GLASS, RAIL = "white_stained_glass", "dark_oak_fence"


def ring(cx, cz, r):
    pts = set()
    for k in range(int(8 * r) + 8):
        a = 2 * math.pi * k / (8 * r + 8)
        pts.add((cx + round(r * math.cos(a)), cz + round(r * math.sin(a))))
    return pts


def disc(cx, cz, r):
    return [(x, z) for x in range(cx - r - 1, cx + r + 2) for z in range(cz - r - 1, cz + r + 2) if math.hypot(x - cx, z - cz) <= r + 0.4]


def steep_roof(b, x0, z0, x1, z1, y):
    """A steep gable roof along x (one block up per block in), overhanging by one."""
    k = 0
    while True:
        za, zb = z0 - 1 + k, z1 + 1 - k
        if za > zb:
            break
        if za == zb or zb - za == 1:
            b.fill((x0 - 1, y + k, za), (x1 + 1, y + k, zb), RIDGE)
            break
        b.fill((x0 - 1, y + k, za), (x1 + 1, y + k, za), f"{ROOF_ST}[facing=south,half=bottom]")
        b.fill((x0 - 1, y + k, zb), (x1 + 1, y + k, zb), f"{ROOF_ST}[facing=north,half=bottom]")
        if zb - za >= 2:
            b.fill((x0, y + k, za + 1), (x0, y + k, zb - 1), WALL)
            b.fill((x1, y + k, za + 1), (x1, y + k, zb - 1), WALL)
        k += 1
    return y + k


def cone(b, cx, cz, r, y, finial=True):
    """A pointed round spire: rings shrinking by one every two layers."""
    rr, yy = r + 1, y
    while rr >= 0:
        for (x, z) in disc(cx, cz, rr):
            b.set((x, yy, z), ROOF)
            b.set((x, yy + 1, z), ROOF)
        rr -= 1
        yy += 2
    if finial:
        b.fill((cx, yy, cz), (cx, yy + 3, cz), "end_rod")
    return yy


def turret(b, cx, cz, r, y0, y1):
    for (x, z) in disc(cx, cz, r):
        b.set((x, y0 - 1, z), WALL2)
    for (x, z) in ring(cx, cz, r):
        b.fill((x, y0, z), (x, y1, z), WALL)
    for yy in range(y0 + 3, y1 - 1, 5):
        for (x, z) in ((cx + r, cz), (cx - r, cz), (cx, cz + r), (cx, cz - r)):
            b.fill((x, yy, z), (x, yy + 2, z), GLASS)
    for (x, z) in ring(cx, cz, r + 1):
        b.set((x, y1 + 1, z), "polished_diorite_slab[type=bottom]")
    cone(b, cx, cz, r, y1 + 2)


def house(b, x0, z0, x1, z1, y, storeys=2, arcade=True):
    """Pale walls with dark timber posts, tall windows, an arcade and balcony on the
    south front, and a steep slate roof. Floor block at y-1."""
    sh = 6
    top = y + storeys * sh
    b.fill((x0, y - 1, z0), (x1, y - 1, z1), "smooth_sandstone")
    for (a, c) in (((x0, z0), (x1, z0)), ((x0, z1), (x1, z1)), ((x0, z0), (x0, z1)), ((x1, z0), (x1, z1))):
        b.fill((a[0], y, a[1]), (c[0], top - 1, c[1]), WALL)
    for x in range(x0, x1 + 1, 4):
        for z in (z0, z1):
            b.fill((x, y, z), (x, top - 1, z), TIMBER)
    for z in range(z0, z1 + 1, 4):
        for x in (x0, x1):
            b.fill((x, y, z), (x, top - 1, z), TIMBER)
    for st in range(storeys):
        yy = y + st * sh
        for x in range(x0 + 2, x1 - 1, 4):
            for z in (z0, z1):
                b.fill((x, yy + 1, z), (x, yy + 4, z), GLASS)
                b.set((x, yy + 5, z), f"{ARCH}[facing={'south' if z == z0 else 'north'},half=top]")
        if st:
            b.fill((x0 + 1, yy - 1, z0 + 1), (x1 - 1, yy - 1, z1 - 1), "dark_oak_planks")
            for (xx, zz) in ((x0 + 4, z0 + 4), (x1 - 4, z1 - 4)):
                b.set((xx, yy - 2, zz), "lantern[hanging=true]")
    for i in range(sh):                                  # stair to the upper storey
        b.set((x0 + 1 + i, y + i, z0 + 1), "dark_oak_stairs[facing=east]")
        b.fill((x0 + 1 + i, y + i + 1, z0 + 1), (x0 + 1 + i, y + sh, z0 + 1), "air")
    b.fill((x0 - 1, top, z0 - 1), (x1 + 1, top, z1 + 1), "polished_diorite_slab[type=bottom]")
    ridge = steep_roof(b, x0, z0, x1, z1, top + 1)
    if arcade:                                           # south arcade with pointed arches + balcony
        az0, az1 = z1 + 1, z1 + 3
        b.fill((x0, y - 1, az0), (x1, y - 1, az1), "smooth_sandstone")
        for x in range(x0, x1 + 1, 3):
            b.fill((x, y, az1), (x, y + 3, az1), COL)
        for x in range(x0, x1, 3):
            b.set((x + 1, y + 4, az1), f"{ARCH}[facing=east,half=top]")
            b.set((x + 2, y + 4, az1), f"{ARCH}[facing=west,half=top]")
        b.fill((x0, y + 5, az0), (x1, y + 5, az1), "dark_oak_slab[type=top]")
        b.fill((x0, y + 6, az1), (x1, y + 6, az1), RAIL)
        for x in range(x0 + 2, x1, 6):
            b.set((x, y + 4, az0 + 1), "lantern[hanging=true]")
        dx = (x0 + x1) // 2
        b.fill((dx - 1, y, z1), (dx + 1, y + 3, z1), "air")
        b.set((dx - 1, y + 4, z1), f"{ARCH}[facing=east,half=top]")
        b.set((dx + 1, y + 4, z1), f"{ARCH}[facing=west,half=top]")
    return ridge


def pavilion(b, cx, cz, y, r):
    """The open domed pavilion: slender columns and a ribbed dome of dark timber."""
    for (x, z) in disc(cx, cz, r):
        b.set((x, y - 1, z), "chiseled_quartz_block" if (x, z) == (cx, cz) else "smooth_sandstone")
    cols = [(cx + round(r * math.cos(a)), cz + round(r * math.sin(a))) for a in [i * math.pi / 4 for i in range(8)]]
    for (x, z) in cols:
        b.fill((x, y, z), (x, y + 4, z), COL)
    for (x, z) in ring(cx, cz, r):
        b.set((x, y + 5, z), "smooth_quartz_slab[type=bottom]")
    for i in range(8):                                   # ribs curving up to the crown
        a = i * math.pi / 4
        for k in range(0, 13):
            t = k / 12
            rr = r * math.cos(t * math.pi / 2)
            yy = y + 5 + round(r * math.sin(t * math.pi / 2))
            b.set((cx + round(rr * math.cos(a)), yy, cz + round(rr * math.sin(a))), RAIL)
    b.set((cx, y + 6 + r, cz), "lantern")
    b.set((cx, y + 4 + r, cz), "lantern[hanging=true]")
    for i in range(8):                                   # benches facing in, between the columns
        a = i * math.pi / 4 + math.pi / 8
        x, z = cx + round((r - 1) * math.cos(a)), cz + round((r - 1) * math.sin(a))
        f = ("east", "south", "west", "north")[int(((a + math.pi / 4) % (2 * math.pi)) // (math.pi / 2))]
        b.set((x, y, z), f"dark_oak_stairs[facing={f}]")


def rails(b, hb_get, cells, y):
    """A low balustrade on terrace edges that drop away."""
    for (x, z) in cells:
        if any(hb_get(x + dx, z + dz) < y - 2 for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            b.set((x, y + 1, z), COL)


def stage_buildings():
    hm = load_hm()
    X, Z, F, d, hb, nat, t, spur = blended(hm)
    hget = lambda x, z: int(hb[x - X0, z - Z0])
    b = mtapi.Batcher("Rivendell v2 buildings")
    # balustrades round every spur terrace edge
    for lim_prev, (lim, y) in zip((0, 24, 46), TER):
        cells = [(x, EDGE0 - s) for s in range(lim_prev, lim) for x in range(int(ox - hw(s)), int(ox + hw(s)) + 1)]
        rails(b, hget, cells, y)
    b.flush()
    # tip: the domed pavilion
    pavilion(b, ox, oz + 1, 105, 5)
    # mid terrace: the Last Homely House with corner turrets
    house(b, ox - 22, oz - 33, ox + 22, oz - 21, 113, storeys=2)
    turret(b, ox - 24, oz - 19, 2, 113, 132)
    turret(b, ox + 24, oz - 19, 2, 113, 132)
    # Hall of Fire inside the house: hearth on the north wall
    hx = ox - 10
    b.fill((hx - 2, 113, oz - 33), (hx + 2, 117, oz - 33), "stone_bricks")
    b.fill((hx - 1, 113, oz - 32), (hx + 1, 115, oz - 32), "stone_bricks")
    b.set((hx, 113, oz - 32), "campfire[lit=true]")
    b.fill((hx, 116, oz - 33), (hx, 142, oz - 33), "stone_bricks")
    for i in range(-3, 4):
        b.set((hx + i, 113, oz - 28), "dark_oak_stairs[facing=north]")
    b.fill((ox + 2, 113, oz - 28), (ox + 16, 113, oz - 27), "dark_oak_slab[type=top]")   # dining table
    b.flush()
    # back terrace: library hall and the tall tower
    house(b, ox - 30, oz - 60, ox + 4, oz - 46, 122, storeys=1, arcade=True)
    for z in range(oz - 59, oz - 46):
        b.set((ox - 29, 122, z), "bookshelf"); b.set((ox - 29, 123, z), "bookshelf")
        b.set((ox + 3, 122, z), "bookshelf"); b.set((ox + 3, 123, z), "bookshelf")
    turret(b, ox + 20, oz - 54, 4, 122, 160)
    for k in range(0, 36):
        b.set((ox + 23, 122 + k, oz - 54), "ladder[facing=west]")
    b.flush()
    # stairs between the terraces (tip -> mid east of the pavilion, mid -> back east of the house)
    for i in range(1, 9):
        z = oz - 5 - i
        for x in range(ox + 10, ox + 13):
            b.fill((x, 104, z), (x, 104 + i - 1, z), "smooth_sandstone")
            b.set((x, 104 + i, z), "smooth_sandstone_stairs[facing=north]")
            b.fill((x, 105 + i, z), (x, 109 + i, z), "air")
    for i in range(1, 10):
        z = oz - 26 - i
        for x in range(ox + 27, ox + 30):
            b.fill((x, 112, z), (x, 112 + i - 1, z), "smooth_sandstone")
            b.set((x, 112 + i, z), "smooth_sandstone_stairs[facing=north]")
            b.fill((x, 113 + i, z), (x, 117 + i, z), "air")
    # lamps and garden beds on the terraces
    for (x, z, y) in ((ox - 12, oz + 6, 105), (ox + 12, oz + 6, 105), (ox - 18, oz - 15, 113), (ox + 18, oz - 15, 113), (ox - 20, oz - 40, 122), (ox + 10, oz - 40, 122)):
        b.fill((x, y, z), (x, y + 1, z), RAIL); b.set((x, y + 2, z), "lantern")
    for (x, z, y) in ((ox - 8, oz - 6, 104), (ox + 6, oz - 9, 104), (ox - 32, oz - 26, 112), (ox + 32, oz - 22, 112)):
        for dx, dz, fl in ((0, 0, "white_tulip"), (1, 0, "oxeye_daisy"), (0, 1, "lily_of_the_valley"), (1, 1, "allium")):
            b.set((x + dx, y, z + dz), "grass_block"); b.set((x + dx, y + 1, z + dz), fl)
    b.flush()
    print("jobs:", b.jobs)


def stage_access():
    """The bridge across the gorge, the landing, and the stair tunnel up to the south rim."""
    hm = load_hm()
    X, Z, F, d, hb, nat, t, spur = blended(hm)
    hget = lambda x, z: int(hb[x - X0, z - Z0])
    b = mtapi.Batcher("Rivendell v2 bridge and tunnel")
    zs, ze = EDGE0 + 1, ZC0 + W + 4               # bridge from the spur tip to the south cliff
    fl = int(round(floor_y(ox)))
    for z in range(zs, ze + 1):
        tt = (z - zs) / (ze - zs)
        under = int(round(fl + (101 - fl) * math.sin(math.pi * tt)))
        for x in range(ox - 2, ox + 3):
            blk = ("mossy_stone_bricks", "stone_bricks", "mossy_stone_bricks", "cracked_stone_bricks")[(x * 7 + z * 3) % 4]
            b.fill((x, under, z), (x, 103, z), blk)
            b.set((x, 104, z), "mossy_stone_bricks" if (x + z) % 3 else "stone_bricks")
            b.fill((x, 105, z), (x, 110, z), "air")
        b.set((ox - 2, 105, z), "mossy_stone_brick_slab[type=bottom]")
        b.set((ox + 2, 105, z), "mossy_stone_brick_slab[type=bottom]")
        if (z - zs) % 5 == 2:
            b.set((ox - 1, 105, z), "moss_carpet")
    # landing cut into the south cliff, then a corridor south into the rock
    lz0, lz1 = ze + 1, ZC0 + W + 15
    b.fill((ox - 2, 104, lz0), (ox + 2, 104, lz1), "stone_bricks")
    b.fill((ox - 2, 105, lz0), (ox + 2, 109, lz0 + 3), "air")
    b.fill((ox - 1, 105, lz0), (ox + 1, 108, lz1), "air")
    b.set((ox - 2, 107, lz0 + 1), "lantern"); b.set((ox + 2, 107, lz0 + 1), "lantern")
    # stair tunnel east and up to the rim
    tz = (lz1 - 1, lz1, lz1 + 1)
    x, y = ox + 2, 105
    while True:
        for z in tz:
            b.set((x, y - 1, z), "stone_brick_stairs[facing=east]" if x > ox + 2 else "stone_bricks")
            b.fill((x, y, z), (x, y + 3, z), "air")
        if (x - ox) % 6 == 0:
            b.set((x, y + 3, lz1), "lantern[hanging=true]")
        surf = max(hget(x, z) for z in tz)
        if y > surf:
            break
        x += 1
        y += 1
    ex, ey = x, y
    # the viewpoint at the top: a terrace on the rim looking back across the gorge
    vz0, vz1 = lz1 - 6, lz1 + 2
    b.fill((ex, ey - 1, vz0), (ex + 8, ey - 1, vz1), "smooth_sandstone")
    b.fill((ex, ey - 6, vz0), (ex + 8, ey - 2, vz1), "stone")
    b.fill((ex, ey, vz0), (ex + 8, ey + 5, vz1), "air")
    b.fill((ex, ey, vz0), (ex + 8, ey, vz0), COL)
    b.flush()
    print("arrival:", (ex + 4, ey, vz1 - 1), "portal column:", (ex + 8, ey, vz1 - 3))
    print("jobs:", b.jobs)


def stage_rcon(out_path):
    """RCON commands that can't go through build: the autumn biome, waterfalls (water
    must flow) and trees (`place feature`)."""
    import random
    hm = load_hm()
    X, Z, F, d, hb, nat, t, spur = blended(hm)
    H = lambda x, z: int(hb[x - X0, z - Z0])
    D = "execute in minecraft:middleearth run "
    cmds = []
    # golden autumn foliage and grass: wooded badlands, in slabs under the modification cap
    for x in range(X0, X0 + NX, 64):
        cmds.append(D + f"fillbiome {x} 40 {Z0} {min(x + 63, X0 + NX - 1)} 270 {Z0 + NZ - 1} minecraft:wooded_badlands")
    # waterfalls: a pair of sources on a cliff lip, and a stream from the foot to the river
    def lip_north(x, z_from, z_to):
        for z in range(z_from, z_to):          # going south: the lip is where the ground drops 5+
            if H(x, z) - H(x, z + 1) >= 5:
                return z
    def lip_south(x, z_from, z_to):
        for z in range(z_from, z_to, -1):      # going north
            if H(x, z) - H(x, z - 1) >= 5:
                return z
    def stream(x, z0, step):
        z = z0
        while abs(z - zc(x)) > RW and Z0 < z < Z0 + NZ - 1:
            cmds.append(D + f"setblock {x} {H(x, z)} {z} minecraft:water")
            z += step
    falls = []
    for x in (ox - 46, ox + 46, ox - 150, ox + 140, ox - 230):          # north wall
        z = lip_north(x, oz - 120, int(zc(x)))
        if z is not None:
            falls.append((x, z))
            cmds.append(D + f"fill {x} {H(x, z)} {z} {x + 1} {H(x, z)} {z} minecraft:water")
            foot = next(zz for zz in range(z + 1, int(zc(x))) if H(x, zz) <= floor_y(x) + 1)
            stream(x, foot, 1)
    for x in (ox - 110, ox + 22, ox + 105):                                # south wall
        z = lip_south(x, oz + 140, int(zc(x)))
        if z is not None:
            falls.append((x, z))
            cmds.append(D + f"fill {x} {H(x, z)} {z} {x + 1} {H(x, z)} {z} minecraft:water")
            foot = next(zz for zz in range(z - 1, int(zc(x)), -1) if H(x, zz) <= floor_y(x) + 1)
            stream(x, foot, -1)
    hx = ox + 216                                                          # the valley head
    while H(hx + 1, int(zc(ox + 215))) - H(hx, int(zc(ox + 215))) < 5 and hx < ox + 260:
        hx += 1
    hz = int(zc(ox + 215))
    cmds.append(D + f"fill {hx + 1} {H(hx + 1, hz)} {hz - 1} {hx + 1} {H(hx + 1, hz)} {hz + 1} minecraft:water")
    falls.append((hx + 1, hz))
    # trees: golden oaks and dark spruce on the rims and ledges, oaks on the floor and terraces
    R = random.Random(2212)
    n = 0
    while n < 140:
        x = R.randint(X0 + 30, X0 + NX - 30); z = R.randint(Z0 + 30, Z0 + NZ - 30)
        i, k = x - X0, z - Z0
        if t[i, k] < 1 or spur[i, k] or abs(z - zc(x)) <= RW + 1:
            continue
        nb = [H(x + a, z + c) for a, c in ((2, 0), (-2, 0), (0, 2), (0, -2))]
        if max(nb) - min(nb) > 4 or H(x, z) >= 205:
            continue
        kind = R.choice(["oak", "fancy_oak", "dark_oak", "spruce", "spruce", "pine", "birch"]) if H(x, z) > 140 else R.choice(["oak", "fancy_oak", "birch", "dark_oak"])
        cmds.append(D + f"place feature minecraft:{kind} {x} {H(x, z) + 1} {z}")
        n += 1
    for (x, z, y) in ((ox - 13, oz + 3, 105), (ox + 14, oz + 2, 105), (ox - 34, oz - 16, 113), (ox + 34, oz - 30, 113), (ox - 36, oz - 62, 122), (ox + 34, oz - 66, 122)):
        cmds.append(D + f"place feature minecraft:fancy_oak {x} {y} {z}")
    open(out_path, "w").write("\n".join(cmds) + "\n")
    print(len(cmds), "commands; falls at", falls)


if __name__ == "__main__":
    what = sys.argv[1:]
    if "preview" in what: stage_preview()
    if "terrain" in what: stage_terrain()
    if "buildings" in what: stage_buildings()
    if "access" in what: stage_access()
    if "rcon" in what: stage_rcon("/private/tmp/claude-501/s/109318375290/riv2_rcon.txt")
