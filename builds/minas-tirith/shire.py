"""The Shire: Hobbiton, first pass (landmarks), in the look of the films.

~14,000 blocks NW of Minas Tirith, ~6,000 W of Rivendell (Matthew 2026-12-18:
same scale between places; buildings at the city's half scale).

Rolling green hills; the Hill with Bag End under its great oak; a row of hobbit
holes with round coloured doors, round windows, chimneys and fenced gardens;
the pond with the mill and its wheel, a double-arched bridge to the Green Dragon
(thatched); the Party Field with the Party Tree; hedged lanes, gardens and fields.

    python3 shire.py preview | terrain | holes | landmarks | rcon
"""
import math, sys, json, os, random
import numpy as np
import mtapi
from plan import noise

S = (-9480, -8070)
sx, sz = S
HX, HZ, BLEND = 260, 220, 60
X0, Z0 = sx - HX, sz - HZ
NX, NZ = 2 * HX + 1, 2 * HZ + 1
G0 = 72                                   # meadow level
POND = (sx + 10, sz + 55, 46, 24)         # centre x, z, radii
WATER = G0 - 1
HM_CACHE = "/private/tmp/claude-501/s/109318375290/shire_hm.json"

HILL = (sx, sz - 62, 58, 36)              # The Hill: centre, radius, height
HILLS = [HILL, (sx - 95, sz - 30, 42, 17), (sx + 92, sz - 40, 46, 19), (sx - 40, sz + 120, 40, 12), (sx + 150, sz + 110, 50, 14)]
PARTY = (sx - 80, sz + 42, 34)            # Party Field centre, radius

# Hobbit holes: (door x, door z, colour, size) - all face south, dug north into a hill.
HOLES = [
    (sx - 4, sz - 30, "green", "bagend"),
    (sx - 34, sz - 14, "yellow", "small"), (sx - 18, sz - 10, "red", "small"), (sx + 14, sz - 10, "blue", "small"),
    (sx + 30, sz - 14, "lime", "small"), (sx + 46, sz - 20, "red", "small"),
    (sx - 104, sz - 2, "blue", "small"), (sx - 84, sz - 4, "green", "small"),
    (sx + 82, sz - 8, "yellow", "small"), (sx + 102, sz - 10, "green", "small"),
    (sx - 48, sz + 96, "red", "small"), (sx - 30, sz + 98, "orange", "small"),
]


def bump(x, z, cx, cz, r, h):
    d = math.hypot(x - cx, z - cz)
    return h * 0.5 * (1 + math.cos(math.pi * d / r)) if d < r else 0.0


def design_h(x, z):
    h = G0 + (noise(x, z, 70, 41) - 0.5) * 10 + (noise(x, z, 24, 42) - 0.5) * 4
    for (cx, cz, r, hh) in HILLS:
        h += bump(x, z, cx, cz, r, hh)
    for (dx, dz, _c, size) in HOLES:                   # a hump of hill over each hole
        rr, hh = (18, 16) if size == "bagend" else (14, 15)
        cover = bump(x, z, dx, dz - (9 if size == "bagend" else 6), rr, hh)
        h = max(h, door_y(dx, dz) + cover - (2 if cover else 99))
    pc = math.hypot((x - PARTY[0]) / PARTY[2], (z - PARTY[1]) / PARTY[2])
    if pc < 1.4:                                       # the Party Field is level
        t = max(0.0, min(1.0, (1.4 - pc) / 0.4))
        h = h + (G0 + 1 - h) * t
    pe = math.hypot((x - POND[0]) / POND[2], (z - POND[1]) / POND[3])
    if pe < 1.6:                                       # the pond and its gentle banks
        t = max(0.0, min(1.0, (1.6 - pe) / 0.6))
        h = h + (G0 - h) * t
        if pe <= 1.0:
            h = WATER - 3 + 2 * pe
    if stream_d(x, z) <= 2:
        h = WATER - 2
    return h


def stream_z(x):
    return POND[1] + 6 * math.sin((x - POND[0]) / 30)


def stream_d(x, z):
    if x < POND[0] + POND[2] - 4:
        return 99
    return abs(z - stream_z(x))


def base_h(x, z):
    """Terrain without the hole humps (so door heights don't depend on themselves)."""
    h = G0 + (noise(x, z, 70, 41) - 0.5) * 10 + (noise(x, z, 24, 42) - 0.5) * 4
    for (cx, cz, r, hh) in HILLS:
        h += bump(x, z, cx, cz, r, hh)
    return h


def door_y(dx, dz):
    """Floor (standing) level of a hole: the ground just in front of its door."""
    return int(round(base_h(dx, dz + 2))) + 1


def load_hm():
    if os.path.exists(HM_CACHE):
        return {tuple(map(int, k.split(","))): tuple(v) for k, v in json.load(open(HM_CACHE)).items()}
    hm = mtapi.heightmap(X0 - 2, Z0 - 2, X0 + NX + 1, Z0 + NZ + 1)
    json.dump({f"{x},{z}": v for (x, z), v in hm.items()}, open(HM_CACHE, "w"))
    return hm


def blended(hm):
    hb = np.zeros((NX, NZ), dtype=int); nat = np.zeros((NX, NZ), dtype=int); tt = np.zeros((NX, NZ))
    for i in range(NX):
        x = X0 + i
        for k in range(NZ):
            z = Z0 + k
            n = hm.get((x, z), (64, ""))[0]
            t = max(0.0, min(1.0, min(HX - abs(x - sx), HZ - abs(z - sz)) / BLEND))
            hb[i, k] = int(round(n + (design_h(x, z) - n) * t)); nat[i, k] = n; tt[i, k] = t
    return hb, nat, tt


def stage_preview():
    hb, nat, t = blended(load_hm())
    for dz in (-120, -62, -30, -10, 0, 42, 55, 100):
        k = dz + HZ
        print(f"{dz:5d}", " ".join(f"{hb[i, k]:3d}" for i in range(HX - 200, HX + 201, 20)))
    print("  dx:", " ".join(f"{i - HX:3d}" for i in range(HX - 200, HX + 201, 20)))
    for (dx, dz, c, s) in HOLES:
        print("hole", dx - sx, dz - sz, c, "door y", door_y(dx, dz), "ground", hb[dx - X0, dz - Z0], "behind", hb[dx - X0, dz - 8 - Z0])


def stage_terrain():
    hb, nat, t = blended(load_hm())
    b = mtapi.Batcher("Shire terrain")
    for i in range(NX):
        x = X0 + i
        for k in range(NZ):
            if t[i, k] <= 0:
                continue
            z = Z0 + k
            h, n = int(hb[i, k]), int(nat[i, k])
            if h > n:
                if h - 1 > n:
                    b.fill((x, n + 1, z), (x, h - 1, z), "dirt")
            else:
                b.fill((x, h + 1, z), (x, n + 25, z), "air")
            pe = math.hypot((x - POND[0]) / POND[2], (z - POND[1]) / POND[3])
            wet = (pe <= 1.0 or stream_d(x, z) <= 2) and t[i, k] >= 1
            if wet:
                b.set((x, h, z), "sand" if pe > 0.85 else "mud")
                b.fill((x, h + 1, z), (x, WATER, z), "water")
            else:
                b.set((x, h, z), "grass_block")
    b.flush()
    print("jobs:", b.jobs)


# --- hobbit holes ----------------------------------------------------------------------
DOOR_COLOUR = {"green": "green_concrete", "yellow": "yellow_concrete", "red": "red_concrete", "blue": "blue_concrete",
               "lime": "lime_concrete", "orange": "orange_concrete"}


def hole(b, dx, dz, colour, size):
    y = door_y(dx, dz)
    big = size == "bagend"
    hw, depth, ht = (6, 16, 5) if big else (3, 9, 4)
    # the shell: oak panelling, then the rooms inside it
    b.fill((dx - hw - 1, y - 1, dz - depth - 1), (dx + hw + 1, y + ht, dz - 1), "oak_planks")
    b.fill((dx - hw, y, dz - depth), (dx + hw, y + ht - 1, dz - 1), "air")
    b.fill((dx - hw, y - 1, dz - depth), (dx + hw, y - 1, dz - 1), "spruce_planks")
    for z in range(dz - depth, dz, 3):                     # ceiling beams
        b.fill((dx - hw, y + ht - 1, z), (dx + hw, y + ht - 1, z), "stripped_oak_log[axis=x]")
    for z in range(dz - depth + 1, dz - 1, 5):
        b.set((dx, y + ht - 2, z), "lantern[hanging=true]")
    if big:                                              # Bag End: a hall with rooms off it
        for side in (-1, 1):
            xw = dx + side * 3
            b.fill((xw, y, dz - depth), (xw, y + ht - 1, dz - 2), "oak_planks")
            for zz in (dz - 4, dz - 10):
                b.fill((xw, y, zz - 1), (xw, y + 2, zz + 1), "air")      # round-ish doorways
                b.set((xw, y + 2, zz - 1), "oak_planks"); b.set((xw, y + 2, zz + 1), "oak_planks")
        b.fill((dx - 6, y, dz - 13), (dx - 4, y, dz - 13), "bookshelf")
        b.fill((dx - 6, y + 1, dz - 13), (dx - 4, y + 1, dz - 13), "bookshelf")
        b.set((dx - 5, y, dz - 7), "lectern[facing=east]")
        b.set((dx + 5, y, dz - 14), "red_bed[facing=south,part=head]"); b.set((dx + 5, y, dz - 13), "red_bed[facing=south,part=foot]")
        b.fill((dx + 4, y, dz - 6), (dx + 5, y, dz - 5), "spruce_slab[type=top]")   # kitchen table
        b.set((dx + 6, y, dz - 4), "smoker[facing=west]")
        b.set((dx + 6, y, dz - 7), "barrel[facing=west]")
    else:
        b.set((dx - hw, y, dz - depth + 1), "white_bed[facing=north,part=head]"); b.set((dx - hw, y, dz - depth + 2), "white_bed[facing=north,part=foot]")
        b.set((dx + 1, y, dz - 4), "spruce_slab[type=top]")
        b.set((dx + 2, y, dz - 4), "spruce_stairs[facing=west]")
        b.set((dx + hw, y, dz - 2), "barrel[facing=west]")
    # hearth on the back wall and a chimney up through the hill
    hx = dx + (2 if not big else 0)
    b.fill((hx - 1, y, dz - depth - 1), (hx + 1, y + 2, dz - depth - 1), "bricks")
    b.set((hx, y, dz - depth), "campfire[lit=true,signal_fire=false]")
    b.fill((hx - 1, y, dz - depth + 1), (hx - 1, y, dz - depth + 1), "air")
    top = int(round(design_h(hx, dz - depth - 1)))
    b.fill((hx, y + 3, dz - depth - 1), (hx, top + 2, dz - depth - 1), "bricks")
    b.set((hx, top + 3, dz - depth - 1), "campfire[lit=true,signal_fire=false]")
    # the round door: a ring of oak, coloured boards, a real door in the middle
    r = 3 if big else 2
    cyc = y + (1.5 if not big else 2)
    for i in range(-r - 1, r + 2):
        for j in range(-1, 2 * r + 2):
            d = math.hypot(i, (y + j) - cyc)
            p = (dx + i, y + j, dz)
            if d <= r - 0.4:
                b.set(p, DOOR_COLOUR[colour])
            elif d <= r + 0.6:
                b.set(p, "stripped_oak_log[axis=z]")
    b.fill((dx, y, dz), (dx, y + 1, dz), "air")
    b.set((dx, y, dz), "oak_door[facing=south,half=lower,hinge=left]")
    b.set((dx, y + 1, dz), "oak_door[facing=south,half=upper,hinge=left]")
    b.set((dx, y + (2 if not big else 2), dz + 1) if False else (dx, y - 1, dz), "stone_bricks")
    # round windows either side
    for side in (-1, 1):
        wx = dx + side * (r + 3)
        for (i, j) in ((0, 0), (0, 1), (1, 0), (1, 1)):
            b.set((wx + (i if side > 0 else -i), y + 1 + j, dz), "glass")
        b.set((wx, y + 3, dz), "stripped_oak_log[axis=x]"); b.set((wx + side, y + 3, dz), "stripped_oak_log[axis=x]")
        b.set((wx, y, dz), "stripped_oak_log[axis=x]"); b.set((wx + side, y, dz), "stripped_oak_log[axis=x]")
        b.fill((wx, y + 1, dz - 1), (wx + side, y + 2, dz - 1), "air")
    # the front: a level yard, a path, a picket fence with a gate, flowers and a bench
    yd = 6 if not big else 8
    ax0, ax1 = dx - (hw + 2), dx + (hw + 2)
    b.fill((ax0, y - 1, dz + 1), (ax1, y - 1, dz + yd), "grass_block")
    b.fill((ax0, y, dz + 1), (ax1, y + 3, dz + yd), "air")
    b.fill((ax0, y - 4, dz + 1), (ax1, y - 2, dz + yd), "dirt")
    b.fill((dx, y - 1, dz + 1), (dx, y - 1, dz + yd), "dirt_path")
    b.fill((ax0, y, dz + yd), (ax1, y, dz + yd), "oak_fence")
    b.fill((ax0, y, dz + 1), (ax0, y, dz + yd), "oak_fence")
    b.fill((ax1, y, dz + 1), (ax1, y, dz + yd), "oak_fence")
    b.set((dx, y, dz + yd), "oak_fence_gate[facing=south]")
    fl = ["poppy", "dandelion", "oxeye_daisy", "cornflower", "allium", "red_tulip", "orange_tulip", "azure_bluet", "peony"]
    R = random.Random(dx * 31 + dz)
    for xx in range(ax0 + 1, ax1):
        if abs(xx - dx) > 1:
            b.set((xx, y, dz + yd - 1), R.choice(fl[:-1]))
    b.set((dx - 2, y, dz + 2), "oak_stairs[facing=east]" if big else "oak_stairs[facing=east]")
    b.set((dx + 2, y, dz + 2), "composter")
    if big:
        b.set((dx + 3, y, dz + yd - 1), "oak_fence"); b.set((dx + 3, y + 1, dz + yd - 1), "oak_wall_sign[facing=south]") if False else None
    # a lantern post by the gate
    b.fill((dx + 1, y, dz + yd + 1), (dx + 1, y + 1, dz + yd + 1), "oak_fence")
    b.set((dx + 1, y + 2, dz + yd + 1), "lantern")


def stage_holes():
    b = mtapi.Batcher("Shire hobbit holes")
    for (dx, dz, c, s) in HOLES:
        hole(b, dx, dz, c, s)
        b.flush()
    print("jobs:", b.jobs)


# --- landmarks ------------------------------------------------------------------------
def big_tree(b, cx, cz, y, trunk=13, crown=10):
    """A great oak: a 3x3 trunk, a few thick limbs and a broad rounded crown."""
    b.fill((cx - 1, y, cz - 1), (cx + 1, y + trunk, cz + 1), "oak_wood")
    for (ax, az) in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1)):
        for k in range(1, 8):
            b.set((cx + ax * k, y + trunk - 3 + k // 2, cz + az * k), "oak_log[axis=y]")
    cy = y + trunk + 3
    for x in range(cx - crown - 2, cx + crown + 3):
        for z in range(cz - crown - 2, cz + crown + 3):
            for yy in range(cy - crown // 2 - 1, cy + crown // 2 + 2):
                e = ((x - cx) / (crown + 1.5)) ** 2 + ((z - cz) / (crown + 1.5)) ** 2 + ((yy - cy) / (crown / 2 + 1.5)) ** 2
                if e <= 1.0 and (x * 7 + z * 13 + yy * 5) % 11 != 0:
                    b.set((x, yy, z), "oak_leaves[persistent=true]")
    for k in range(-1, 2):
        b.fill((cx + k, y, cz - 1), (cx + k, y + trunk, cz + 1), "oak_wood")
    for (r, dy) in ((6, 0), (9, 1)):
        for a in range(0, 360, 30):
            b.set((cx + round(r * math.cos(math.radians(a))), cy - crown // 2 - 1 - dy, cz + round(r * math.sin(math.radians(a)))), "lantern[hanging=true]")


def thatch_roof(b, x0, z0, x1, z1, y):
    k = 0
    while True:
        za, zb = z0 - 1 + k, z1 + 1 - k
        if za > zb:
            break
        b.fill((x0 - 1, y + k, za), (x1 + 1, y + k, za), "hay_block")
        b.fill((x0 - 1, y + k, zb), (x1 + 1, y + k, zb), "hay_block")
        if zb - za >= 2:
            b.fill((x0, y + k, za + 1), (x0, y + k, zb - 1), "white_terracotta")
            b.fill((x1, y + k, za + 1), (x1, y + k, zb - 1), "white_terracotta")
        k += 1


def stage_landmarks():
    b = mtapi.Batcher("Shire landmarks")
    hy = lambda x, z: int(round(design_h(x, z)))
    # the great oak above Bag End, on the Hill's summit
    big_tree(b, HILL[0], HILL[1] - 4, hy(HILL[0], HILL[1] - 4) + 1, trunk=12, crown=11)
    b.flush()
    # the Party Tree in the middle of the Party Field, with a ring of benches
    px, pz = PARTY[0], PARTY[1]
    big_tree(b, px, pz, G0 + 2, trunk=14, crown=13)
    for a in range(0, 360, 20):
        x, z = px + round(18 * math.cos(math.radians(a))), pz + round(18 * math.sin(math.radians(a)))
        f = ("west", "north", "east", "south")[int(((math.radians(a) + math.pi / 4) % (2 * math.pi)) // (math.pi / 2))]
        b.set((x, G0 + 2, z), f"oak_stairs[facing={f}]")
    b.flush()
    # the mill on the stream's north bank, with its wheel in the water
    mx, mz = POND[0] + POND[2] + 14, int(stream_z(POND[0] + POND[2] + 14)) - 9
    my = G0 + 1
    b.fill((mx - 5, my - 1, mz - 5), (mx + 5, my - 1, mz + 5), "cobblestone")
    for (a, c) in (((mx - 5, mz - 5), (mx + 5, mz - 5)), ((mx - 5, mz + 5), (mx + 5, mz + 5)), ((mx - 5, mz - 5), (mx - 5, mz + 5)), ((mx + 5, mz - 5), (mx + 5, mz + 5))):
        b.fill((a[0], my, a[1]), (c[0], my + 3, c[1]), "cobblestone")
        b.fill((a[0], my + 4, a[1]), (c[0], my + 7, c[1]), "white_terracotta")
    for x in (mx - 5, mx, mx + 5):
        for z in (mz - 5, mz + 5):
            b.fill((x, my + 4, z), (x, my + 7, z), "dark_oak_log")
    b.fill((mx - 4, my, mz - 4), (mx + 4, my + 7, mz + 4), "air")
    b.fill((mx, my, mz + 5), (mx, my + 1, mz + 5), "air")
    thatch_roof(b, mx - 5, mz - 5, mx + 5, mz + 5, my + 8)
    wz = mz + 7
    wy = WATER + 1
    for a in range(0, 360, 10):                          # the wheel, upright in the x-y plane
        r = 4
        b.set((mx + round(r * math.cos(math.radians(a))), wy + round(r * math.sin(math.radians(a))), wz), "spruce_planks")
    for a in range(0, 360, 45):
        for k in range(1, 4):
            b.set((mx + round(k * math.cos(math.radians(a))), wy + round(k * math.sin(math.radians(a))), wz), "stripped_spruce_log[axis=z]")
    b.fill((mx, wy, mz + 5), (mx, wy, wz), "stripped_spruce_log[axis=z]")
    b.flush()
    # the double-arched bridge over the stream, and the Green Dragon beyond
    bx = POND[0] + POND[2] + 2
    zs = int(stream_z(bx))
    for z in range(zs - 7, zs + 8):
        d = abs(z - zs)
        deck = WATER + 3
        for x in range(bx - 2, bx + 3):
            b.set((x, deck, z), "stone_bricks" if (x + z) % 4 else "mossy_stone_bricks")
            b.fill((x, deck + 1, z), (x, deck + 4, z), "air")
            under = WATER + 1 if d in (2, 3, 4) else WATER - 3            # two arches either side of a pier
            if d <= 1 or d >= 5:
                b.fill((x, WATER - 3, z), (x, deck - 1, z), "stone_bricks")
            else:
                b.fill((x, deck - 1, z), (x, deck - 1, z), "stone_bricks")
        b.set((bx - 3, deck + 1, z), "stone_brick_wall"); b.set((bx + 3, deck + 1, z), "stone_brick_wall")
    gx, gz = bx + 6, zs + 22
    gy = hy(gx, gz) + 1
    b.fill((gx - 8, gy - 1, gz - 6), (gx + 8, gy - 1, gz + 6), "spruce_planks")
    for (a, c) in (((gx - 8, gz - 6), (gx + 8, gz - 6)), ((gx - 8, gz + 6), (gx + 8, gz + 6)), ((gx - 8, gz - 6), (gx - 8, gz + 6)), ((gx + 8, gz - 6), (gx + 8, gz + 6))):
        b.fill((a[0], gy, a[1]), (c[0], gy + 2, c[1]), "cobblestone")
        b.fill((a[0], gy + 3, a[1]), (c[0], gy + 7, c[1]), "white_terracotta")
    for x in range(gx - 8, gx + 9, 4):
        for z in (gz - 6, gz + 6):
            b.fill((x, gy + 3, z), (x, gy + 7, z), "dark_oak_log")
            if x + 2 <= gx + 8:
                b.fill((x + 2, gy + 1, z), (x + 2, gy + 1, z), "glass")
                b.fill((x + 2, gy + 4, z), (x + 2, gy + 5, z), "glass")
    b.fill((gx - 7, gy, gz - 5), (gx + 7, gy + 7, gz + 5), "air")
    b.fill((gx - 7, gy + 4, gz - 5), (gx + 7, gy + 4, gz + 5), "spruce_planks")
    b.fill((gx - 1, gy, gz - 6), (gx, gy + 1, gz - 6), "air")
    thatch_roof(b, gx - 8, gz - 6, gx + 8, gz + 6, gy + 8)
    b.fill((gx + 2, gy, gz - 2), (gx + 6, gy, gz - 2), "spruce_slab[type=top]")        # the bar
    for x in range(gx + 3, gx + 7):
        b.set((x, gy, gz + 4), "barrel[facing=north]")
    for (x, z) in ((gx - 5, gz - 2), (gx - 5, gz + 2), (gx - 1, gz + 2)):
        b.set((x, gy, z), "spruce_slab[type=top]"); b.set((x - 1, gy, z), "spruce_stairs[facing=east]"); b.set((x + 1, gy, z), "spruce_stairs[facing=west]")
    for (x, z) in ((gx - 4, gz), (gx + 3, gz)):
        b.set((x, gy + 3, z), "lantern[hanging=true]")
    b.set((gx - 1, gy + 3, gz - 7), "spruce_wall_sign[facing=north]")
    b.flush()
    print("green dragon sign:", (gx - 1, gy + 3, gz - 7), "door", (gx, gy, gz - 6))
    print("jobs:", b.jobs)


# --- lanes, hedges, fields, the arrival point ------------------------------------------
def lane(b, pts, width=1, hedge=False, skip=()):
    """A dirt lane along a polyline, following the ground; hedges either side if asked."""
    done = set()
    for (a, c) in zip(pts, pts[1:]):
        n = int(max(abs(c[0] - a[0]), abs(c[1] - a[1])))
        for i in range(n + 1):
            x = round(a[0] + (c[0] - a[0]) * i / max(n, 1)); z = round(a[1] + (c[1] - a[1]) * i / max(n, 1))
            for dx in range(-width, width + 1):
                for dz in range(-width, width + 1):
                    p = (x + dx, z + dz)
                    if p in done:
                        continue
                    done.add(p)
                    y = int(round(design_h(*p)))
                    b.set((p[0], y, p[1]), "dirt_path")
                    b.fill((p[0], y + 1, p[1]), (p[0], y + 3, p[1]), "air")
    if hedge:
        for (x, z) in list(done):
            for (ax, az) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (x + ax, z + az)
                if q in done or any(abs(q[0] - kx) <= 1 and abs(q[1] - kz) <= 2 for (kx, kz) in skip):
                    continue
                y = int(round(design_h(*q)))
                b.fill((q[0], y + 1, q[1]), (q[0], y + 2, q[1]), "oak_leaves[persistent=true]")
    return done


def stage_lanes():
    b = mtapi.Batcher("Shire lanes and fields")
    gates = [(dx, dz + (8 if s == "bagend" else 6)) for (dx, dz, _c, s) in HOLES]
    row_z = sz + 9
    lane(b, [(sx - 205, sz + 20), (sx - 140, sz + 20), (sx - 110, row_z), (sx + 112, row_z)], hedge=True, skip=gates)
    for (gx, gz) in gates:                                # short paths up to each garden gate
        if gz < row_z:
            lane(b, [(gx, gz + 1), (gx, row_z)], width=0)
    lane(b, [(sx + 40, row_z), (sx + 50, sz + 30), (POND[0] + POND[2] + 2, int(stream_z(POND[0] + POND[2] + 2)) - 9)])
    bx = POND[0] + POND[2] + 2; zs = int(stream_z(bx))
    lane(b, [(bx, zs + 9), (bx + 6, zs + 15)])
    lane(b, [(sx - 60, row_z), (sx - 62, sz + 80), (sx - 40, sz + 106), (sx - 20, sz + 106)])
    b.flush()
    # fields east of the Hill: wheat, carrots and potatoes in rows, with water lines
    crops = ["wheat[age=7]", "carrots[age=7]", "potatoes[age=7]", "beetroots[age=3]"]
    for fi, (fx0, fz0) in enumerate(((sx + 130, sz - 130), (sx + 130, sz - 90), (sx + 175, sz - 130))):
        for x in range(fx0, fx0 + 36):
            for z in range(fz0, fz0 + 32):
                y = int(round(design_h(x, z)))
                b.fill((x, y + 1, z), (x, y + 4, z), "air")
                if (z - fz0) % 6 == 5:
                    b.set((x, y, z), "water")
                else:
                    b.set((x, y, z), "farmland[moisture=7]")
                    b.set((x, y + 1, z), crops[(fi + (x - fx0) // 12) % len(crops)])
            if x == fx0:
                pass
        for x in range(fx0 - 1, fx0 + 37):
            for z in (fz0 - 1, fz0 + 32):
                b.set((x, int(round(design_h(x, z))) + 1, z), "oak_fence")
        for z in range(fz0 - 1, fz0 + 33):
            for x in (fx0 - 1, fx0 + 36):
                b.set((x, int(round(design_h(x, z))) + 1, z), "oak_fence")
    b.flush()
    # small allotments in front of some holes: pumpkins, sunflowers and beehives
    for (dx, dz, _c, s) in HOLES[1:6]:
        y = door_y(dx, dz)
        b.set((dx + 4, y, dz + 3), "pumpkin")
        b.set((dx - 4, y, dz + 3), "sunflower[half=lower]"); b.set((dx - 4, y + 1, dz + 3), "sunflower[half=upper]")
    b.set((sx + 8, door_y(sx - 4, sz - 30), sz - 24), "beehive[facing=south]")
    # the arrival: a signpost at the west end of the lane and a round green door portal
    ax, az = sx - 196, sz + 20
    ay = int(round(design_h(ax, az))) + 1
    b.fill((ax - 4, ay - 1, az - 5), (ax + 4, ay - 1, az + 5), "dirt_path")
    b.fill((ax - 4, ay, az - 5), (ax + 4, ay + 6, az + 5), "air")
    b.fill((ax - 4, ay - 4, az - 5), (ax + 4, ay - 2, az + 5), "dirt")
    px = ax - 3                                            # the portal: a round door facing east
    r, cy = 3, ay + 2
    for j in range(-1, 7):
        for i in range(-4, 5):
            d = math.hypot(i, (ay + j) - cy)
            p = (px, ay + j, az + i)
            if d <= r - 0.4:
                b.set(p, "green_concrete")
            elif d <= r + 0.6:
                b.set(p, "stripped_oak_log[axis=x]")
    b.fill((px - 1, ay - 1, az - 4), (px - 1, ay + 5, az + 4), "dirt")
    b.fill((px, ay, az), (px, ay + 3, az), "air")           # gateway column goes here (RCON)
    b.set((px + 1, ay + 5, az), "oak_wall_sign[facing=east]")
    b.fill((ax + 3, ay, az + 4), (ax + 3, ay + 2, az + 4), "oak_fence")    # signpost
    b.set((ax + 3, ay + 2, az + 3), "oak_wall_sign[facing=north]")
    b.set((ax + 3, ay + 1, az + 5), "oak_wall_sign[facing=south]")
    b.flush()
    print("arrival:", (ax + 1, ay, az), "portal column:", (px, ay, az), "signs:", (px + 1, ay + 5, az), (ax + 3, ay + 2, az + 3), (ax + 3, ay + 1, az + 5))
    print("jobs:", b.jobs)


if __name__ == "__main__":
    w = sys.argv[1:]
    if "preview" in w: stage_preview()
    if "terrain" in w: stage_terrain()
    if "holes" in w: stage_holes()
    if "landmarks" in w: stage_landmarks()
    if "lanes" in w: stage_lanes()
