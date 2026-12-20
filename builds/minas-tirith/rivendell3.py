"""Rivendell, third pass: the "classic reveal" (The Hobbit, arriving at Rivendell).

Adds to rivendell2.py's gorge and spur (Matthew 2026-12-19, with a still of the
reveal: "built out more", "cliffs need better texture", "waterfalls and everything"):
  * wings cut into the north wall either side of the spur, joined to it by
    multi-arched viaducts over the side ravines: the west wing (y112), a lower far
    west terrace (y100) and the east wing (y121), with halls, arcades and spires;
  * a domed rotunda on a high outcrop further east (y150), reached by a stair
    tunnel from the east wing;
  * pale streaky limestone cliff faces with moss, bushes and hanging vines;
  * the reveal ledge: a wooded balcony off the cliff tunnel on the south side, where
    the Portal Hall now lands you, looking across at all of it.
Waterfalls (water must flow) go in over RCON: see stage_rcon.

    python3 rivendell3.py platforms wings texture reveal | rcon
"""
import math, sys, random
import numpy as np
import mtapi
from plan import noise
import rivendell2 as r2
from rivendell2 import O, X0, Z0, NX, NZ, ox, oz, house, turret, cone, pavilion, steep_roof, disc, ring, COL, WALL, TIMBER, ARCH, RAIL, GLASS

# (name, x0, x1, z0, z1, floor y)
PLATFORMS = [
    ("west wing", ox - 92, ox - 55, oz - 42, oz - 8, 112),
    ("far west", ox - 142, ox - 98, oz - 40, oz - 4, 100),
    ("east wing", ox + 55, ox + 94, oz - 58, oz - 10, 121),
    ("rotunda", ox + 100, ox + 124, oz - 36, oz - 14, 150),
]
LZ1 = r2.ZC0 + r2.W + 15                       # the stair tunnel's centre line (z)
REVEAL = (ox + 28, ox + 46, oz + 34, oz + 43, 139)   # x0, x1, z0, z1, floor y


def heights():
    hm = r2.load_hm()
    X, Z, F, d, hb, nat, t, spur = r2.blended(hm)
    hb2 = hb.copy()
    for (_n, x0, x1, z0, z1, y) in PLATFORMS:
        hb2[x0 - X0:x1 - X0 + 1, z0 - Z0:z1 - Z0 + 1] = y
    x0, x1, z0, z1, y = REVEAL
    hb2[x0 - X0:x1 - X0 + 1, z0 - Z0:z1 - Z0 + 1] = np.maximum(hb2[x0 - X0:x1 - X0 + 1, z0 - Z0:z1 - Z0 + 1], y)
    return hb, hb2, t, spur


def stage_platforms():
    hb, hb2, t, spur = heights()
    b = mtapi.Batcher("Rivendell v3 terraces")
    for (_n, x0, x1, z0, z1, y) in PLATFORMS:
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                h = int(hb[x - X0, z - Z0])
                if h > y:
                    b.fill((x, y + 1, z), (x, h + 2, z), "air")
                else:
                    b.fill((x, h, z), (x, y - 1, z), "stone")
                b.set((x, y, z), "grass_block")
        b.flush()
    # the reveal ledge, built out from the south cliff, and a passage from the tunnel
    x0, x1, z0, z1, y = REVEAL
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            h = int(hb[x - X0, z - Z0])
            if h > y:
                b.fill((x, y + 1, z), (x, h + 2, z), "air")
            else:
                b.fill((x, max(h, y - 30), z), (x, y - 1, z), "stone")
            b.set((x, y, z), "grass_block")
    tx = ox + 37                                 # the tunnel's step at stand y 140 is at x ox+37
    b.fill((tx - 1, y, z1), (tx + 1, y, LZ1 - 2), "stone_bricks")
    b.fill((tx - 1, y + 1, z1), (tx + 1, y + 4, LZ1 - 2), "air")
    b.flush()
    print("jobs:", b.jobs)


def viaduct(b, xa, xb, z, y, seg=6):
    """A multi-arched bridge along x at deck y, 3 wide (z-1..z+1), piers to the ground."""
    hb, _, _, _ = heights()
    lo, hi = min(xa, xb), max(xa, xb)
    for x in range(lo, hi + 1):
        k = (x - lo) % seg
        ground = min(int(hb[x - X0, zz - Z0]) for zz in (z - 1, z, z + 1))
        for zz in (z - 1, z, z + 1):
            if k == 0:
                b.fill((x, ground, zz), (x, y - 1, zz), "calcite" if zz == z else "polished_diorite")
            else:
                under = y - 1 - int(round(3 * math.sin(math.pi * k / seg)))
                b.fill((x, under, zz), (x, y - 1, zz), "calcite")
            b.set((x, y, zz), "smooth_quartz")
            b.fill((x, y + 1, zz), (x, y + 4, zz), "air")
        b.set((x, y + 1, z - 2), COL); b.set((x, y + 1, z + 2), COL)
        b.set((x, y, z - 2), "smooth_quartz"); b.set((x, y, z + 2), "smooth_quartz")
        if k == 0:
            b.set((x, y - 1 - 3, z - 2), "lantern[hanging=true]") if False else None
            b.set((x, y + 2, z - 2), "lantern"); b.set((x, y + 2, z + 2), "lantern")


def stage_wings():
    b = mtapi.Batcher("Rivendell v3 wings")
    # viaducts from the spur to the wings
    viaduct(b, ox - 31, ox - 57, oz - 25, 112)
    viaduct(b, ox + 40, ox + 57, oz - 46, 121)
    b.flush()
    # west wing: a long hall against the cliff, an arcade, a spired tower on the corner
    house(b, ox - 88, oz - 40, ox - 62, oz - 30, 113, storeys=2)
    turret(b, ox - 60, oz - 13, 2, 113, 134)
    turret(b, ox - 89, oz - 26, 2, 113, 128)
    b.flush()
    # stair down from the west wing to the far west terrace, cut through the rock
    for i in range(1, 13):
        x = ox - 92 - i
        for z in (oz - 26, oz - 25, oz - 24):
            b.fill((x, 100, z), (x, 112 - i, z), "calcite")
            b.set((x, 112 - i, z), "smooth_quartz_stairs[facing=east]")
            b.fill((x, 113 - i, z), (x, 117 - i + 4, z), "air")
    # far west: a smaller hall and the gazebo on its point
    house(b, ox - 136, oz - 38, ox - 116, oz - 28, 101, storeys=1)
    pavilion(b, ox - 112, oz - 12, 101, 4)
    b.flush()
    # east wing: a hall with an arcade and two spires
    house(b, ox + 60, oz - 56, ox + 88, oz - 44, 122, storeys=2)
    turret(b, ox + 92, oz - 40, 2, 122, 146)
    turret(b, ox + 60, oz - 38, 2, 122, 140)
    b.flush()
    # the stair tunnel from the east wing up to the rotunda terrace (rise 29)
    for i in range(1, 30):
        x = ox + 94 + i // 2 if False else ox + 95 + i
        if x > ox + 123:
            break
    for i in range(0, 29):
        x = ox + 95 + i
        y = 122 + i
        for z in (oz - 40, oz - 39, oz - 38):
            b.set((x, y - 1, z), "smooth_quartz_stairs[facing=east]")
            b.fill((x, y, z), (x, y + 3, z), "air")
        if i % 6 == 0:
            b.set((x, y + 3, oz - 39), "lantern[hanging=true]")
    b.fill((ox + 122, 150, oz - 40), (ox + 124, 150, oz - 37), "smooth_quartz")
    b.fill((ox + 122, 151, oz - 40), (ox + 124, 154, oz - 37), "air")
    # the domed rotunda
    cx, cz, y, r = ox + 112, oz - 24, 151, 7
    for (x, z) in disc(cx, cz, r + 1):
        b.set((x, y - 1, z), "smooth_quartz")
    for i in range(12):
        a = i * math.pi / 6
        b.fill((cx + round(r * math.cos(a)), y, cz + round(r * math.sin(a))), (cx + round(r * math.cos(a)), y + 6, cz + round(r * math.sin(a))), COL)
    for (x, z) in ring(cx, cz, r):
        b.set((x, y + 7, z), "smooth_quartz")
    for k in range(0, r + 1):                     # the dome: shrinking rings of pale copper
        rr = r * math.cos(k / r * math.pi / 2)
        for (x, z) in ring(cx, cz, max(0.5, rr)):
            b.set((x, y + 8 + k, z), "waxed_oxidized_cut_copper")
    b.fill((cx, y + 9 + r, cz), (cx, y + 11 + r, cz), "end_rod")
    b.set((cx, y + 6, cz), "lantern[hanging=true]")
    b.flush()
    # balustrades and lamps round the new terraces
    for (_n, x0, x1, z0, z1, yy) in PLATFORMS:
        for x in range(x0, x1 + 1):
            for z in (z0, z1):
                if z == z1:
                    b.set((x, yy + 1, z), COL)
        for (x, z) in ((x0 + 3, z1 - 2), (x1 - 3, z1 - 2)):
            b.fill((x, yy + 1, z), (x, yy + 2, z), RAIL); b.set((x, yy + 3, z), "lantern")
    b.flush()
    print("jobs:", b.jobs)


# --- cliff texture ----------------------------------------------------------------------
STREAK = ["calcite", "calcite", "diorite", "stone", "calcite", "polished_diorite", "andesite", "stone", "diorite", "tuff", "dripstone_block", "calcite"]
BUSH = ["oak_leaves[persistent=true]", "azalea_leaves[persistent=true]", "flowering_azalea_leaves[persistent=true]", "birch_leaves[persistent=true]"]


def stage_texture():
    hb, hb2, t, spur = heights()
    keep = [(x0 - 2, x1 + 2, z0 - 2, z1 + 2) for (_n, x0, x1, z0, z1, _y) in PLATFORMS]
    keep += [(REVEAL[0] - 2, REVEAL[1] + 2, REVEAL[2] - 2, REVEAL[3] + 6),
             (ox - 4, ox + 125, LZ1 - 4, LZ1 + 4),                       # the stair tunnel
             (ox - 4, ox + 4, r2.ZC0 + r2.W + 2, LZ1 + 2),                # bridge landing + corridor
             (ox - 3, ox + 3, r2.EDGE0, r2.ZC0 + r2.W + 5),               # the bridge
             (ox + 108, ox + 132, LZ1 - 12, LZ1 + 8),
             (ox - 107, ox - 89, oz - 29, oz - 21)]                    # the west wing stair cut                     # the rim viewpoint and portal
    keep += [(ox - 60, ox - 30, oz - 27, oz - 23), (ox + 40, ox + 58, oz - 48, oz - 44)]   # viaducts
    skip = lambda x, z: any(a <= x <= b and c <= z <= d for (a, b, c, d) in keep)
    R = random.Random(77)
    b = mtapi.Batcher("Rivendell v3 cliff texture")
    for i in range(1, NX - 1):
        x = X0 + i
        for k in range(1, NZ - 1):
            if t[i, k] < 1 or spur[i, k]:
                continue
            z = Z0 + k
            if skip(x, z):
                continue
            h = int(hb2[i, k])
            nb = [(int(hb2[i + a, k + c]), a, c) for a, c in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            lo = min(n[0] for n in nb)
            if h - lo < 3 or h >= 210:
                continue
            m = STREAK[int(noise(x * 3, z * 3, 4, 91) * len(STREAK) * 0.999)]
            b.fill((x, lo + 1, z), (x, h - 1, z), m)
            ledge = R.random()
            b.set((x, h, z), "moss_block" if ledge < 0.45 else m)
            if ledge < 0.12:
                b.set((x, h + 1, z), R.choice(BUSH))
            if R.random() < 0.06:                     # vines hanging down the open face
                n0, a, c = min(nb)
                face = {(1, 0): "west", (-1, 0): "east", (0, 1): "north", (0, -1): "south"}[(a, c)]
                for yy in range(h, max(lo, h - R.randint(4, 12)), -1):
                    b.set((x + a, yy, z + c), f"vine[{face}=true]")
    b.flush()
    print("jobs:", b.jobs)


def stage_reveal():
    b = mtapi.Batcher("Rivendell v3 reveal ledge")
    x0, x1, z0, z1, y = REVEAL
    for x in range(x0, x1 + 1):                   # railing on the gorge side
        b.set((x, y + 1, z0), COL)
    for z in range(z0, z1 + 1):
        b.set((x0, y + 1, z), COL); b.set((x1, y + 1, z), COL)
    b.fill((ox + 36, y, z0 + 1), (ox + 38, y, z1), "smooth_sandstone")
    pavilion(b, ox + 32, oz + 38, y + 1, 3)
    for x in (x0 + 4, x1 - 6):
        b.set((x, y + 1, z0 + 2), "dark_oak_stairs[facing=south]")
    b.flush()
    print("jobs:", b.jobs)


def stage_rcon(path):
    hb, hb2, t, spur = heights()
    H = lambda x, z: int(hb2[x - X0, z - Z0])
    D = "execute in minecraft:middleearth run "
    cmds = []
    def lip(x, zs, ze, step):
        z = zs
        while z != ze:
            if H(x, z) - H(x, z + step) >= 6:
                return z
            z += step
    for x in (ox - 200, ox - 165, ox + 130, ox + 160, ox + 200):     # north wall
        z = lip(x, oz - 140, int(r2.zc(x)), 1)
        if z is not None:
            cmds.append(D + f"fill {x} {H(x, z)} {z} {x + 1} {H(x, z)} {z} minecraft:water")
    for x in (ox - 160, ox - 60, ox + 60, ox + 150):                 # south wall
        z = lip(x, oz + 150, int(r2.zc(x)), -1)
        if z is not None:
            cmds.append(D + f"fill {x} {H(x, z)} {z} {x + 1} {H(x, z)} {z} minecraft:water")
    # falls pouring from troughs at the front of the wings, down beneath the buildings
    for (x, zt0, zt1, y) in ((ox - 72, oz - 12, oz - 8, 112), (ox + 75, oz - 14, oz - 10, 121), (ox - 120, oz - 8, oz - 4, 100)):
        cmds.append(D + f"fill {x} {y - 1} {zt0} {x} {y - 1} {zt1} minecraft:stone")
        cmds.append(D + f"fill {x} {y} {zt0} {x} {y} {zt1} minecraft:water")
        cmds.append(D + f"setblock {x} {y + 1} {zt1} minecraft:air")
    # trees on the terraces and the reveal ledge
    for (x, z, y) in ((ox - 66, oz - 14, 113), (ox - 84, oz - 14, 113), (ox - 104, oz - 30, 101), (ox + 66, oz - 16, 122), (ox + 84, oz - 20, 122),
                      (REVEAL[0] + 2, REVEAL[3] - 1, 140), (REVEAL[1] - 2, REVEAL[3] - 1, 140), (REVEAL[0] + 1, REVEAL[2] + 6, 140)):
        cmds.append(D + f"place feature minecraft:{random.Random(x).choice(['fancy_oak', 'pine', 'spruce', 'birch'])} {x} {y} {z}")
    open(path, "w").write("\n".join(cmds) + "\n")
    print(len(cmds), "commands")


if __name__ == "__main__":
    w = sys.argv[1:]
    if "platforms" in w: stage_platforms()
    if "wings" in w: stage_wings()
    if "texture" in w: stage_texture()
    if "reveal" in w: stage_reveal()
    if "rcon" in w: stage_rcon("/private/tmp/claude-501/s/109318375290/riv3_rcon.txt")
