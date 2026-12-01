"""Ruined Osgiliath, east bank + Dome of Stars. Generates a voxel model per stage.

  python3 gen.py preview          stats + PNG previews, no building
  python3 gen.py build <stage>    send one stage (through mtapi), record job ids
  python3 gen.py verify <stage>   scan the stage's footprint and diff against the model
"""
import sys, math, json, os, random, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, "/Users/matthewcoleman/Code/personal-repos/minecraft/builds/minas-tirith")
import mtapi
mtapi.LOG = os.path.join(HERE, "jobs.log")          # never touch the repo's jobs.log

HM = {tuple(map(int, k.split(","))): v[0] for k, v in json.load(open(os.path.join(HERE, "hm.json"))).items()}
Z0, Z1 = 1560, 1820
DCX, DCZ = 2822, 1690           # Dome of Stars centre
Y0 = 64                         # dome / plaza / bridgehead level (bridge lands at y64)
SPRING = 76                     # dome springline (top of the hall wall)


def rx(z): return 2800 + 110 * math.sin((z - 1830) / 260)
def xlo(z): return math.ceil(rx(z) + 38)
def xhi(z): return math.floor(rx(z) + 198)
def off(x, z): return x - rx(z)
def inplot(x, z): return Z0 <= z <= Z1 and xlo(z) <= x <= xhi(z)
def bridge_res(x, z):
    if 1686 <= z <= 1694:
        return x <= 2783          # bridge landing ends at x 2783 (scanned); 2784+ is ours, ramped
    return 1670 <= z <= 1710 and off(x, z) <= 41.5
def ok(x, z): return inplot(x, z) and not bridge_res(x, z)


def h(x, y, z, s=0):
    n = (x * 374761393 + y * 668265263 + z * 1274126177 + s * 2246822519 + 0x9E3779B9) & 0xFFFFFFFF
    n = ((n ^ (n >> 15)) * 2246822519) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 3266489917) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFF) / 0x1000000


def vn(x, z, sc, s):
    fx, fz = x / sc, z / sc
    ix, iz = math.floor(fx), math.floor(fz)
    tx, tz = fx - ix, fz - iz
    tx, tz = tx * tx * (3 - 2 * tx), tz * tz * (3 - 2 * tz)
    a, b = h(ix, 0, iz, s), h(ix + 1, 0, iz, s)
    c, d = h(ix, 0, iz + 1, s), h(ix + 1, 0, iz + 1, s)
    return (a + (b - a) * tx) * (1 - tz) + (c + (d - c) * tx) * tz


def pick(r, table):
    tot = sum(w for _, w in table)
    acc = 0
    for b, w in table:
        acc += w / tot
        if r < acc:
            return b
    return table[-1][0]


def east(x, z):
    return max(0.0, min(1.0, (off(x, z) - 40) / 150))


def burnt(x, y, z):
    """0..1 how burned this spot is: more toward Mordor, in patches."""
    return vn(x + y * 0.5, z, 7, 31) * 0.75 + east(x, z) * 0.45 - 0.25


def wallblock(x, y, z, g, extra_burn=0.0):
    r = h(x, y, z, 5)
    if burnt(x, y, z) + extra_burn > 0.62 and h(x, y, z, 6) < 0.75:
        return pick(r, [("blackstone", 3), ("cracked_polished_blackstone_bricks", 3), ("polished_blackstone_bricks", 1),
                        ("basalt", 1), ("smooth_basalt", 1), ("cracked_stone_bricks", 2)])
    moss = 0.35 if y - g <= 2 else 0.12
    return pick(r, [("stone_bricks", 40), ("cracked_stone_bricks", 25), ("mossy_stone_bricks", 100 * moss),
                    ("polished_andesite", 7), ("andesite", 3), ("cobblestone", 3)])


def rubbleblock(x, y, z, g, fine=False):
    r = h(x, y, z, 9)
    if burnt(x, y, z) > 0.6 and h(x, y, z, 10) < 0.6:
        return pick(r, [("blackstone", 3), ("basalt", 1), ("coal_block", 0.3), ("cobblestone", 2), ("cracked_stone_bricks", 2)])
    return pick(r, [("cobblestone", 25), ("cracked_stone_bricks", 20), ("stone_bricks", 15), ("mossy_cobblestone", 10),
                    ("andesite", 10), ("mossy_stone_bricks", 8), ("tuff", 5), ("polished_andesite", 4)])


def G(x, z):
    return HM.get((x, z), 64)


# ---------------------------------------------------------------- model
class Stage:
    def __init__(self, name):
        self.name, self.d = name, {}

    def put(self, x, y, z, b):
        if ok(x, z) and 60 <= y <= 120:
            self.d[(x, y, z)] = b


STAGES = collections.OrderedDict()
def stage(name):
    s = Stage(name); STAGES[name] = s; return s


def flat_zone(x, z):
    """Bridgehead square and dome plaza are levelled to y64."""
    if math.hypot(x - DCX, z - DCZ) <= 26.5:
        return True
    return 1680 <= z <= 1700 and x <= 2800


def ground(x, z):
    return Y0 if flat_zone(x, z) else G(x, z)


SIDE_X = [(2864, 2868), (2904, 2908)]
EW_Z = [(1623, 1627), (1755, 1759)]
WALL_IN, WALL_OUT = 185, 188          # wall occupies offsets [185,188)


def street(x, z):
    o = off(x, z)
    if o < 39:
        return None
    if math.hypot(x - DCX, z - DCZ) <= 25.5:
        return "plaza"
    if 1680 <= z <= 1700 and x <= 2800:
        return "square"
    if 1687 <= z <= 1693:
        return "main"
    if o >= WALL_IN - 0.5:
        return None
    if 40 <= o < 46:
        return "quay"
    if any(a <= x <= b for a, b in SIDE_X):
        return "side"
    if any(a <= z <= b for a, b in EW_Z):
        return "side"
    return None


def paving(x, z, kind):
    r = h(x, 0, z, 1)
    g = ground(x, z)
    if vn(x, z, 5, 2) > 0.72 and h(x, 0, z, 3) < 0.6:      # shell craters / scorched
        return pick(r, [("coarse_dirt", 3), ("blackstone", 2 + 4 * east(x, z)), ("cobblestone", 2), ("tuff", 1)])
    if r < 0.07: return "grass_block"
    if r < 0.10: return "moss_block"
    r2 = h(x, 1, z, 4)
    if kind == "main":
        if z in (1687, 1693): return pick(r2, [("smooth_stone", 6), ("cracked_stone_bricks", 2), ("andesite", 1)])
        if 1689 <= z <= 1691: return pick(r2, [("polished_andesite", 6), ("cracked_stone_bricks", 2), ("stone_bricks", 1)])
        return pick(r2, [("stone_bricks", 5), ("cracked_stone_bricks", 3), ("mossy_stone_bricks", 1.5), ("polished_andesite", 1)])
    if kind in ("plaza", "square"):
        rr = math.hypot(x - DCX, z - DCZ)
        if kind == "plaza" and int(rr) % 4 == 0:
            return pick(r2, [("smooth_stone", 5), ("cracked_stone_bricks", 1)])
        return pick(r2, [("polished_andesite", 4), ("stone_bricks", 4), ("cracked_stone_bricks", 3), ("mossy_stone_bricks", 1)])
    if kind == "quay":
        return pick(r2, [("smooth_stone", 3), ("stone_bricks", 4), ("cracked_stone_bricks", 3), ("mossy_stone_bricks", 2)])
    return pick(r2, [("cobblestone", 3), ("stone_bricks", 3), ("cracked_stone_bricks", 3), ("mossy_cobblestone", 2), ("andesite", 1)])


# ---------------------------------------------------------------- stage 1: ground + streets
def gen_streets():
    S = stage("streets")
    for z in range(Z0, Z1 + 1):
        for x in range(xlo(z), xhi(z) + 1):
            if not ok(x, z):
                continue
            o = off(x, z)
            k = street(x, z)
            if flat_zone(x, z) and o >= 39:
                g0 = G(x, z)
                for y in range(Y0 + 1, g0 + 1):
                    S.put(x, y, z, "air")
                for y in range(g0 + 1, Y0):
                    S.put(x, y, z, "stone_bricks")
            g = ground(x, z)
            if k:
                S.put(x, g, z, paving(x, z, k))
            if 39 <= o < 40 and not k:   # broken river parapet
                pass
            if 39 <= o < 40 and not (1686 <= z <= 1694):
                if h(x, 0, z, 11) < 0.55:
                    S.put(x, g + 1, z, wallblock(x, g + 1, z, g))
                    if h(x, 1, z, 11) < 0.3:
                        S.put(x, g + 2, z, "stone_brick_wall" if h(x, 2, z, 11) < 0.5 else "cracked_stone_bricks")
    # ramp off the bridge: landing walk level is y64 (deck blocks at y63) -> our street (blocks at y64)
    for z in range(1686, 1695):
        for y in (64, 65, 66):
            S.put(2784, y, z, "air")
        S.put(2784, 63, z, "stone_bricks")
        S.put(2785, 65, z, "air")
        S.put(2785, 64, z, "stone_brick_slab[type=bottom]")
        S.put(2785, 63, z, "stone_bricks")
    # bridgehead: two broken gate piers flanking the street
    for pz in (1684, 1696):
        for x in range(2786, 2789):
            for z in range(pz - 1, pz + 2):
                top = Y0 + (5 if pz == 1684 else 3) + int(h(x, 0, z, 12) * 2)
                for y in range(Y0 + 1, top + 1):
                    S.put(x, y, z, "chiseled_stone_bricks" if y == Y0 + 1 else wallblock(x, y, z, Y0))
    return S


# ---------------------------------------------------------------- reusable ruins
def tower(S, cx, cz, R, top, cdir, seed, burn=0.0, door=None):
    """Round broken tower, open to the sky. cdir = direction (radians) it collapsed toward."""
    for x in range(int(cx - R - 9), int(cx + R + 10)):
        for z in range(int(cz - R - 9), int(cz + R + 10)):
            if not ok(x, z):
                continue
            d = math.hypot(x - cx, z - cz)
            az = math.atan2(z - cz, x - cx)
            g = G(x, z)
            if d <= R + 0.5:
                fb = g
                if d >= R - 1.3:                      # wall
                    t = top - 9 * max(0.0, math.cos(az - cdir)) ** 1.5 - 3 * vn(az * 6, 0, 1, seed)
                    t = int(round(t))
                    for y in range(fb + 1, max(fb + 1, t) + 1):
                        if door is not None and abs(((az - door + math.pi) % (2 * math.pi)) - math.pi) < 0.32 and y <= fb + 3:
                            continue
                        if (y - fb) % 5 == 0 and abs(math.sin(2 * az)) > 0.97:
                            continue                     # arrow slits
                        S.put(x, y, z, wallblock(x, y, z, fb, burn))
                    S.put(x, fb, z, "stone_bricks")
                else:                                 # floor + rubble
                    S.put(x, fb, z, rubbleblock(x, fb, z, fb))
                    hh = int(3 * max(0.0, vn(x, z, 2.5, seed + 1) - 0.35))
                    for y in range(fb + 1, fb + 1 + hh):
                        S.put(x, y, z, rubbleblock(x, y, z, fb))
            elif d <= R + 8:                          # spill toward the collapse
                da = abs(((az - cdir + math.pi) % (2 * math.pi)) - math.pi)
                if da < 0.9 and street(x, z) != "main":
                    hh = int(round((R + 8 - d) / 3 * (1 - da / 0.9) * (0.6 + 0.8 * h(x, 0, z, seed + 2))))
                    for y in range(g + 1, g + 1 + hh):
                        S.put(x, y, z, rubbleblock(x, y, z, g))


TOWERS = [(2885, 1655, 4.5, 20, 0.3), (2845, 1773, 4.5, 16, -2.6), (2800, 1610, 4.0, 18, 2.2)]
WALL_TOWER_Z = [1590, 1640, 1740, 1790]
GATE = dict(x0=2925, x1=2935, nz=(1679, 1686), sz=(1694, 1701))


def wt_center(z):
    return (round(rx(z) + 186.5), z)


def reserved(x, z):
    o = off(x, z)
    if o < 47 or o >= 180:
        return True
    if math.hypot(x - DCX, z - DCZ) <= 28:
        return True
    if 1678 <= z <= 1702 and x <= 2803:
        return True
    for dx in (-2, -1, 0, 1, 2):
        for dz in (-2, -1, 0, 1, 2):
            if street(x + dx, z + dz):
                return True
    for (tx, tz, R, *_r) in TOWERS:
        if math.hypot(x - tx, z - tz) <= R + 9:
            return True
    return False


# ---------------------------------------------------------------- stage 2: ruined buildings
BUILDINGS = []


def ruin(S, x0, z0, x1, z1, seed):
    rng = random.Random(seed)
    cells = [(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)]
    fb = max(G(x, z) for x, z in cells)
    e = east((x0 + x1) // 2, (z0 + z1) // 2)
    hb = 2 + rng.random() * 7 * (1 - 0.55 * e)
    if rng.random() < 0.15:
        hb = 1.5                                       # razed to the foundations
    burn = 0.15 if rng.random() < 0.35 + 0.4 * e else 0.0
    # door on the side facing the nearest street
    sides = {"n": (x0 + x1) // 2, "s": (x0 + x1) // 2, "w": (z0 + z1) // 2, "e": (z0 + z1) // 2}
    best = None
    for sd in sides:
        for dist in range(1, 6):
            px, pz = {"n": ((x0 + x1) // 2, z0 - dist), "s": ((x0 + x1) // 2, z1 + dist),
                      "w": (x0 - dist, (z0 + z1) // 2), "e": (x1 + dist, (z0 + z1) // 2)}[sd]
            if street(px, pz):
                if best is None or dist < best[1]:
                    best = (sd, dist)
                break
    dside = best[0] if best else rng.choice("nswe")
    cross = rng.random() < 0.4 and (x1 - x0) >= 8
    cxw = (x0 + x1) // 2 + rng.choice((-1, 0, 1))
    for (x, z) in cells:
        g = G(x, z)
        for y in range(g + 1, fb):
            S.put(x, y, z, "stone_bricks")             # foundation where ground dips
        edge = x in (x0, x1) or z in (z0, z1)
        inner_wall = cross and x == cxw and not edge
        if edge or inner_wall:
            jag = (vn(x, z, 3.5, seed) - 0.5) * 6
            top = fb + int(round(hb + jag))
            if vn(x * 1.3, z * 1.3, 3, seed + 7) > 0.74:
                top = fb + rng.randint(0, 1)          # breach
            if inner_wall:
                top = min(top, fb + 3)
            top = max(top, fb + (1 if h(x, 0, z, seed) < 0.7 else 0))
            corner = x in (x0, x1) and z in (z0, z1)
            if corner:
                top += 1
            S.put(x, fb, z, "stone_bricks")
            for y in range(fb + 1, top + 1):
                along = x if z in (z0, z1) else z
                if not corner and 3 <= y - fb <= 4 and along % 3 == 1 and not inner_wall:
                    continue                           # window
                isdoor = (dside == "n" and z == z0 or dside == "s" and z == z1) and abs(x - (x0 + x1) // 2) <= 0 \
                    or (dside == "w" and x == x0 or dside == "e" and x == x1) and abs(z - (z0 + z1) // 2) <= 0
                if isdoor and y <= fb + 3 and not corner:
                    continue
                if y == fb + 1 and not inner_wall and h(x, y, z, 1) < 0.5:
                    S.put(x, y, z, "chiseled_stone_bricks" if corner else wallblock(x, y, z, fb, burn))
                else:
                    S.put(x, y, z, wallblock(x, y, z, fb, burn))
            if top > fb + 1 and h(x, top, z, 77) < 0.2:
                S.put(x, top + 1, z, "moss_carpet")
        else:
            r = h(x, 0, z, seed + 3)
            if burnt(x, fb, z) + burn > 0.55 and h(x, 1, z, seed) < 0.6:
                fl = pick(r, [("blackstone", 3), ("coarse_dirt", 2), ("smooth_basalt", 1)])
            else:
                fl = pick(r, [("smooth_stone", 4), ("stone_bricks", 3), ("polished_andesite", 2), ("cracked_stone_bricks", 2),
                              ("grass_block", 2), ("moss_block", 1)])
            S.put(x, fb, z, fl)
            # rubble heaped against the walls and in drifts
            dwall = min(x - x0, x1 - x, z - z0, z1 - z)
            hh = vn(x, z, 2.5, seed + 4) * 2.2 + (1.2 if dwall == 1 else 0) - 0.9
            hh = int(max(0, min(hb - 1, hh)))
            for y in range(fb + 1, fb + 1 + hh):
                S.put(x, y, z, rubbleblock(x, y, z, fb))
            if hh == 0 and fl == "grass_block" and h(x, 2, z, seed) < 0.35:
                S.put(x, fb + 1, z, "short_grass")
    # charred fallen beam
    if burn and (x1 - x0) >= 6 and rng.random() < 0.7:
        bz = rng.randint(z0 + 1, z1 - 1)
        for x in range(x0 + 1, x0 + 1 + rng.randint(3, x1 - x0 - 1)):
            S.put(x, fb + 1, bz, "dark_oak_log[axis=x]" if h(x, 0, bz, 3) < 0.6 else "basalt[axis=x]")
    # spill out through breaches
    for x in range(x0 - 2, x1 + 3):
        for z in range(z0 - 2, z1 + 3):
            if x0 <= x <= x1 and z0 <= z <= z1:
                continue
            if street(x, z) == "main" or not ok(x, z):
                continue
            if vn(x * 1.3, z * 1.3, 3, seed + 7) > 0.7 and h(x, 0, z, seed + 8) < 0.6:
                g = G(x, z)
                S.put(x, g + 1, z, rubbleblock(x, g + 1, z, g))


def gen_buildings():
    S = stage("buildings")
    n = 0
    for cx in range(2744, 3000, 14):
        for cz in range(Z0, Z1 + 1, 13):
            seed = cx * 7 + cz * 13
            rng = random.Random(seed)
            if rng.random() < 0.08:
                continue                              # empty lot
            placed = False
            for attempt in range(6):
                w = rng.randint(6, 11) - attempt
                d = rng.randint(6, 10) - attempt // 2
                if w < 4 or d < 4:
                    break
                x0 = cx + 1 + rng.randint(0, max(0, 12 - w))
                z0 = cz + 1 + rng.randint(0, max(0, 11 - d))
                x1, z1 = x0 + w - 1, z0 + d - 1
                good = all(ok(x, z) and not reserved(x, z) for x in range(x0 - 1, x1 + 2) for z in range(z0 - 1, z1 + 2))
                if good:
                    ruin(S, x0, z0, x1, z1, seed)
                    BUILDINGS.append((x0, z0, x1, z1))
                    placed = True; n += 1
                    break
            if not placed:
                # rubble field where nothing fits
                for x in range(cx, cx + 14):
                    for z in range(cz, cz + 13):
                        if ok(x, z) and not reserved(x, z) and vn(x, z, 3, seed) > 0.68:
                            g = G(x, z)
                            for y in range(g + 1, g + 1 + int((vn(x, z, 3, seed) - 0.6) * 10)):
                                S.put(x, y, z, rubbleblock(x, y, z, g))
    for i, (tx, tz, R, top, cd) in enumerate(TOWERS):
        g = G(tx, tz)
        tower(S, tx, tz, R, g + top, cd, 500 + i, burn=0.1, door=cd + math.pi)
    return S


# ---------------------------------------------------------------- stage 3: east wall + gate
def gen_wall():
    S = stage("wall")
    for z in range(Z0, Z1 + 1):
        for x in range(xlo(z), xhi(z) + 1):
            o = off(x, z)
            g = G(x, z)
            if WALL_IN <= o < WALL_OUT and not (1687 <= z <= 1693):
                if GATE["x0"] <= x <= GATE["x1"] and (GATE["nz"][0] <= z <= GATE["nz"][1] or GATE["sz"][0] <= z <= GATE["sz"][1]):
                    continue
                base = 10 + (vn(z, 0, 4, 41) - 0.5) * 4
                br = vn(z, 0, 11, 42)
                if br > 0.62:
                    base = 1 + (br - 0.62) * -6 + h(x, 0, z, 43) * 2   # collapsed breach
                top = g + max(1, int(round(base)))
                for y in range(g + 1, top + 1):
                    S.put(x, y, z, wallblock(x, y, z, g, 0.1 if o >= WALL_OUT - 1 else 0.0))
                if top >= g + 9 and o >= WALL_OUT - 1 and z % 3 == 0:
                    S.put(x, top + 1, z, wallblock(x, top + 1, z, g, 0.1))      # merlon
                if top <= g + 4 or top >= g + 9 and h(x, 0, z, 44) < 0.1:
                    pass
            # rubble skirts on both sides of breaches
            elif (WALL_IN - 4 <= o < WALL_IN or WALL_OUT <= o < WALL_OUT + 5) and not (1686 <= z <= 1694):
                br = vn(z, 0, 11, 42)
                dist = WALL_IN - o if o < WALL_IN else o - WALL_OUT + 1
                if br > 0.55 and h(x, 0, z, 45) < 0.8:
                    hh = int(round((br - 0.5) * 12 / (1 + dist)))
                    for y in range(g + 1, g + 1 + hh):
                        S.put(x, y, z, rubbleblock(x, y, z, g))
                elif h(x, 0, z, 46) < 0.06:
                    S.put(x, g + 1, z, rubbleblock(x, g + 1, z, g))
    for i, tz in enumerate(WALL_TOWER_Z):
        tx, tz = wt_center(tz)
        tower(S, tx, tz, 4.5, G(tx, tz) + 15 + (i % 2) * 4, 0.0 + (i - 1.5) * 0.4, 600 + i, burn=0.2, door=math.pi)
    # gate towers: square, hollow, open to the sky; north one mostly thrown down
    for (z0, z1), hmax, sd in ((GATE["nz"], 7, 61), (GATE["sz"], 17, 62)):
        x0, x1 = GATE["x0"], GATE["x1"]
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                g = G(x, z)
                edge = x in (x0, x1) or z in (z0, z1) or x in (x0 + 1, x1 - 1) and z in (z0, z1) or z in (z0 + 1, z1 - 1) and x in (x0, x1)
                wall2 = x <= x0 + 1 or x >= x1 - 1 or z <= z0 + 1 or z >= z1 - 1
                S.put(x, g, z, "stone_bricks")
                if wall2:
                    top = g + int(round(hmax - 4 * vn(x, z, 2.5, sd) - (3 if x >= x1 - 1 else 0)))
                    for y in range(g + 1, top + 1):
                        if (y - g) in (5, 6, 10, 11) and (x == (x0 + x1) // 2 or z == (z0 + z1) // 2):
                            continue                  # slits
                        S.put(x, y, z, "chiseled_stone_bricks" if y == g + 1 and (x, z) in ((x0, z0), (x1, z0), (x0, z1), (x1, z1))
                              else wallblock(x, y, z, g, 0.25))
                else:
                    S.put(x, g, z, rubbleblock(x, g, z, g))
                    for y in range(g + 1, g + 1 + int(vn(x, z, 2, sd) * 3)):
                        S.put(x, y, z, rubbleblock(x, y, z, g))
        # door into each tower from the city side
        for z in range((z0 + z1) // 2, (z0 + z1) // 2 + 1):
            for x in (x0, x0 + 1):
                for y in range(G(x, z) + 1, G(x, z) + 4):
                    S.put(x, y, z, "air")
    # north tower's fall: heap spilling east and into the gateway edge
    for x in range(2925, 2942):
        for z in range(1672, 1690):
            if not ok(x, z) or (GATE["x0"] <= x <= GATE["x1"] and 1679 <= z <= 1686):
                continue
            if 1688 <= z <= 1692:
                continue                              # keep a lane through the gate
            d = math.hypot(x - 2934, z - 1683)
            hh = int(round(max(0, 4.5 - d * 0.55) * (0.6 + 0.7 * h(x, 0, z, 63))))
            g = G(x, z)
            for y in range(g + 1, g + 1 + hh):
                S.put(x, y, z, rubbleblock(x, y, z, g))
    # arch springers: stubs only, the arch itself has fallen
    for x in range(2929, 2932):
        g = G(x, 1690)
        for y in range(g + 8, g + 11):
            S.put(x, y, 1693, wallblock(x, y, 1693, g, 0.3))
            if y <= g + 9:
                S.put(x, y, 1692, wallblock(x, y, 1692, g, 0.3))
        S.put(x, g + 9, 1691, "cracked_stone_bricks")
    # fallen voussoirs and the burnt gate on the road
    for (x, z, b) in [(2927, 1688, "chiseled_stone_bricks"), (2928, 1688, "cracked_stone_bricks"), (2933, 1692, "stone_bricks"),
                      (2934, 1692, "cracked_stone_bricks"), (2933, 1688, "blackstone"),
                      (2937, 1689, "dark_oak_planks"), (2938, 1689, "dark_oak_planks"), (2938, 1690, "dark_oak_planks"),
                      (2939, 1690, "iron_bars"), (2937, 1690, "coal_block")]:
        S.put(x, G(x, z) + 1, z, b)
    return S


# ---------------------------------------------------------------- stage 4: the Dome of Stars
R_IN, R_OUT = 16.5, 18.3
KEEP_LO, KEEP_HI = math.radians(150), math.radians(285)       # surviving sector: west round to north


def keep_sector(az):
    a = az % (2 * math.pi)
    return KEEP_LO <= a <= KEEP_HI


def shell_keep(az):
    """Elevation (deg) up to which the shell survives at this azimuth."""
    a = az % (2 * math.pi)
    n = vn(a * 9, 0, 1, 71)
    if keep_sector(a):
        mid = (KEEP_LO + KEEP_HI) / 2
        t = 1 - abs(a - mid) / ((KEEP_HI - KEEP_LO) / 2)
        return 25 + 45 * t ** 0.6 + 18 * (n - 0.5)
    return 4 + 16 * n


RIBS = 16
RIB_KEEP = []
for k in range(RIBS):
    a = k * 2 * math.pi / RIBS
    r = h(k, 0, 0, 72)
    RIB_KEEP.append(80 if keep_sector(a) and r < 0.6 else (25 + 50 * r if keep_sector(a) else 10 + 35 * r))

def rib_k(az):
    ka = (az % (2 * math.pi / RIBS)); ka = min(ka, 2 * math.pi / RIBS - ka)
    return round((az % (2 * math.pi)) / (2 * math.pi / RIBS)) % RIBS, ka


def tooth(az, r):
    k, ka = rib_k(az)
    return RIB_KEEP[k] > 20 and ka * r < 1.6


def wall_full(az, r):
    return keep_sector(az) or tooth(az, r)


DOME_LANTERNS = []
DOME_STATS = {}


def gen_dome():
    S = stage("dome")
    cols = {}                       # (x,z) -> column id
    ring = []
    for R, n, a0 in ((8, 8, math.pi / 8), (13, 16, math.pi / 16)):
        for i in range(n):
            a = a0 + i * 2 * math.pi / n
            cx, cz = round(DCX + R * math.cos(a)), round(DCZ + R * math.sin(a))
            if 1688 <= cz <= 1692 and R == 13:
                continue          # keep the axis walkway clear (none land there, but be safe)
            ring.append((cx, cz, a, R))
    shell_total = shell_kept = 0
    floor = []
    for x in range(DCX - 22, DCX + 23):
        for z in range(DCZ - 22, DCZ + 23):
            dx, dz = x - DCX, z - DCZ
            r = math.hypot(dx, dz)
            az = math.atan2(dz, dx)
            if r < R_IN:
                floor.append((x, z))
                for y in range(Y0 + 1, Y0 + 2):
                    S.put(x, y, z, "air")
                S.put(x, Y0 - 1, z, "stone_bricks")
                # patterned floor
                th = (az % (math.pi / 4)) - math.pi / 8
                star = 2.5 < r < 9.5 and abs(th) * r < max(0.0, (9.5 - r) * 0.55)
                if r < 2.6:
                    b = "chiseled_stone_bricks"
                elif star:
                    b = "lapis_block"
                elif 9.5 <= r < 10.5 or 4 <= r < 4.8 or 12.5 <= r < 13.5:
                    b = "calcite"
                elif r < 9.5:
                    b = "polished_diorite"
                elif r < 12.5:
                    b = "polished_andesite" if (int(math.degrees(az) // 11.25) % 2) else "polished_diorite"
                else:
                    b = "lapis_block" if h(x, 0, z, 81) < 0.045 else "polished_diorite"
                if b not in ("lapis_block", "chiseled_stone_bricks"):
                    q = vn(x, z, 3, 82)
                    if q > 0.74 and not keep_sector(az):
                        b = pick(h(x, 1, z, 83), [("cracked_stone_bricks", 3), ("blackstone", 2), ("cobblestone", 2), ("moss_block", 1)])
                    elif h(x, 2, z, 84) < 0.04:
                        b = "moss_block"
                S.put(x, Y0, z, b)
            elif r < R_OUT:
                # hall wall
                S.put(x, Y0, z, "polished_andesite")
                sect = keep_sector(az)
                top = SPRING if sect else int(SPRING - 4 - 8 * vn(math.degrees(az % 6.2832) / 9, 0, 1, 85))
                if wall_full(az, r):
                    top = SPRING
                axis_door = abs(dz) <= 2 and True
                ns_door = abs(dx) <= 1
                for y in range(Y0 + 1, top + 1):
                    if axis_door and y <= Y0 + 6:
                        continue
                    if axis_door and y == Y0 + 7 and abs(dz) <= 1:
                        continue
                    if ns_door and y <= Y0 + 4:
                        continue
                    if y in (Y0 + 1, Y0 + 2):
                        b = "polished_andesite"
                    elif y >= SPRING - 1:
                        b = "calcite"
                    elif (y - Y0) in (8, 9) and int(math.degrees(az % 6.2832) // 7.5) % 3 == 0:
                        continue                       # clerestory windows
                    else:
                        b = wallblock(x, y, z, Y0, 0.0 if sect else 0.15)
                    S.put(x, y, z, b)
            elif r < 20.2:
                # buttress piers at each rib
                ka = (az % (2 * math.pi / RIBS))
                ka = min(ka, 2 * math.pi / RIBS - ka)
                if ka * r < 1.0 and not (abs(dz) <= 2) and not (abs(dx) <= 1):
                    k = round((az % (2 * math.pi)) / (2 * math.pi / RIBS)) % RIBS
                    t = SPRING - int((r - R_OUT) * 2) if RIB_KEEP[k] > 20 else Y0 + 3 + int(h(k, 0, 1, 87) * 4)
                    for y in range(Y0 + 1, t + 1):
                        S.put(x, y, z, wallblock(x, y, z, Y0))
            # dome shell + ribs
            if r < 19:
                for y in range(SPRING + 1, SPRING + 20):
                    d3 = math.sqrt(dx * dx + dz * dz + (y - SPRING) ** 2)
                    elev = math.degrees(math.asin(max(-1, min(1, (y - SPRING) / max(d3, 0.01)))))
                    ka = (az % (2 * math.pi / RIBS))
                    ka = min(ka, 2 * math.pi / RIBS - ka)
                    k = round((az % (2 * math.pi)) / (2 * math.pi / RIBS)) % RIBS
                    rib = 16.4 <= d3 < 18.5 and ka * max(r, 1) < 0.95 and elev < 84
                    if 16.6 <= d3 < 17.8:
                        shell_total += 1
                        if elev < shell_keep(az) and h(x, y, z, 88) > 0.05 and (keep_sector(az) or tooth(az, 17.5)):
                            shell_kept += 1
                            b = pick(h(x, y, z, 89), [("calcite", 70), ("polished_diorite", 14), ("smooth_stone", 10), ("lapis_block", 4)])
                            if not keep_sector(az) and h(x, y, z, 90) < 0.4:
                                b = "cracked_stone_bricks"
                            S.put(x, y, z, b)
                            continue
                    if rib and elev < RIB_KEEP[k] and (keep_sector(az) or tooth(az, 17.5)):
                        S.put(x, y, z, "chiseled_stone_bricks" if (y % 5 == 0) else ("stone_bricks" if h(x, y, z, 91) < 0.7 else "cracked_stone_bricks"))
    DOME_STATS["shell_total"], DOME_STATS["shell_kept"] = shell_total, shell_kept
    occupied = set()
    # rubble of the fallen dome, heaped under the lost sector
    for (x, z) in floor:
        dx, dz = x - DCX, z - DCZ
        r = math.hypot(dx, dz); az = math.atan2(dz, dx)
        if r < 4.2 or keep_sector(az):
            continue
        hh = vn(x, z, 3.2, 92) * 4.5 - 1.6 + (1.0 if r > 13 else 0)
        if abs(dz) <= 2:
            hh = min(hh, 0.0 if abs(dz) <= 1 else 1.0)   # walkway stays passable
        hh = int(max(0, hh))
        for y in range(Y0 + 1, Y0 + 1 + hh):
            b = pick(h(x, y, z, 93), [("calcite", 35), ("cracked_stone_bricks", 20), ("smooth_stone", 10), ("polished_diorite", 10),
                                      ("cobblestone", 10), ("stone_bricks", 10), ("blackstone", 5)])
            S.put(x, y, z, b)
            occupied.add((x, z))
        if hh and h(x, 9, z, 94) < 0.25:
            S.put(x, Y0 + 1 + hh, z, "smooth_stone_slab")
    # big fallen shell fragments (tilted calcite plates)
    for (fx, fz, ddx, ddz) in ((2829, 1700, 1, 0), (2812, 1702, 0, 1), (2832, 1678, -1, 0)):
        for i in range(6):
            for j in range(4):
                x = fx + ddx * i + (j if ddx == 0 else 0)
                z = fz + ddz * i + (j if ddz == 0 else 0)
                if math.hypot(x - DCX, z - DCZ) < R_IN - 0.5:
                    y = Y0 + 1 + i // 2
                    S.put(x, y, z, "calcite" if h(x, y, z, 95) < 0.85 else "lapis_block")
                    for yy in range(Y0 + 1, y):
                        S.put(x, yy, z, "cracked_stone_bricks")
                    occupied.add((x, z))
    # a fallen rib leaning from the floor onto the wall
    for t in range(0, 15):
        x = round(2826 + t * 0.62); z = round(1696 + t * 0.55); y = Y0 + 1 + int(t * 0.55)
        if math.hypot(x - DCX, z - DCZ) < R_OUT:
            S.put(x, y, z, "stone_bricks" if t % 4 else "chiseled_stone_bricks")
            for yy in range(Y0 + 1, y):
                S.put(x, yy, z, pick(h(x, yy, z, 103), [("calcite", 2), ("cracked_stone_bricks", 2), ("cobblestone", 1)]))
            occupied.add((x, z))
    # columns
    colcells = set()
    for (cx, cz, a, R) in ring:
        sect = keep_sector(a)
        full = SPRING - 1
        rr = h(cx, 0, cz, 96)
        top = full if (sect and rr < 0.7) else (Y0 + 2 + int(rr * 7))
        cells = [(cx + ox, cz + oz) for ox, oz in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))]
        for (x, z) in cells:
            colcells.add((x, z))
            for y in range(Y0 + 1, max(top, Y0 + 2) + 1):
                if y == Y0 + 1:
                    b = "chiseled_stone_bricks"
                elif y == top and top == full:
                    b = "chiseled_stone_bricks"
                else:
                    b = "calcite" if h(x, y, z, 97) < 0.8 else "polished_diorite"
                    if (x, z) != (cx, cz) and y > top - 1 and top != full:
                        continue
                S.put(x, y, z, b)
            for y in range(max(top, Y0 + 2) + 1, Y0 + 6):
                if (x, z) in occupied:
                    continue
                S.put(x, y, z, "air")
        if top != full and h(cx, 1, cz, 98) < 0.7:
            # drums of the fallen shaft lying on the floor
            ang = a + (h(cx, 2, cz, 99) - 0.5) * 2
            sx, sz = math.cos(ang), math.sin(ang)
            n = min(6, (full - top) // 2)
            for t in range(2, 2 + n):
                x, z = round(cx + sx * t), round(cz + sz * t)
                if math.hypot(x - DCX, z - DCZ) < R_IN - 0.5 and (x, z) not in colcells and math.hypot(x - DCX, z - DCZ) > 3.5:
                    S.put(x, Y0 + 1, z, "calcite" if t % 3 else "polished_diorite")
                    occupied.add((x, z))
    # central plinth where the palantir stood: broken
    for x in range(DCX - 2, DCX + 3):
        for z in range(DCZ - 2, DCZ + 3):
            S.put(x, Y0 + 1, z, "polished_andesite" if max(abs(x - DCX), abs(z - DCZ)) == 2 else "chiseled_stone_bricks")
            colcells.add((x, z))
            if max(abs(x - DCX), abs(z - DCZ)) <= 1 and (x - DCX, z - DCZ) != (1, 1):
                S.put(x, Y0 + 2, z, "polished_diorite" if (x, z) != (DCX, DCZ) else "chiseled_stone_bricks")
    S.put(DCX, Y0 + 3, DCZ, "polished_diorite_slab")
    S.put(DCX + 1, Y0 + 2, DCZ + 1, "air")
    S.put(DCX + 3, Y0 + 1, DCZ + 2, "cracked_stone_bricks")
    S.put(DCX - 3, Y0 + 1, DCZ - 1, "polished_diorite_slab")
    # plaza: rubble thrown out of the fallen side
    for x in range(DCX - 26, DCX + 27):
        for z in range(DCZ - 26, DCZ + 27):
            r = math.hypot(x - DCX, z - DCZ); az = math.atan2(z - DCZ, x - DCX)
            if 20.3 <= r <= 25 and not keep_sector(az) and abs(z - DCZ) > 3:
                hh = int(max(0, vn(x, z, 2.5, 101) * 3 - 1.3 - (r - 20) * 0.25))
                for y in range(Y0 + 1, Y0 + 1 + hh):
                    S.put(x, y, z, pick(h(x, y, z, 102), [("calcite", 3), ("cracked_stone_bricks", 3), ("cobblestone", 2), ("smooth_stone", 1)]))
    # lanterns: walkway edges every ~12, then greedy cover so every floor cell is within 5.5
    must = [(2811, 1687), (2823, 1693), (2834, 1687)]
    lan = []
    def free(x, z):
        return (x, z) not in colcells and (x, z) in fset and abs(z - DCZ) > 2 or (x, z) in must
    fset = set(floor)
    for p in must:
        lan.append(p)
    thresh = [(x, z) for x in range(DCX - 19, DCX + 20) for z in range(DCZ - 19, DCZ + 20)
              if R_IN <= math.hypot(x - DCX, z - DCZ) < R_OUT and (abs(z - DCZ) <= 2 or abs(x - DCX) <= 1)]
    DOME_STATS["threshold_cells"] = len(thresh)
    unc = {c for c in floor + thresh if all(math.hypot(c[0] - l[0], c[1] - l[1]) > 5.5 for l in lan)}
    cands = [c for c in floor if free(*c)]
    while unc:
        best = max(cands, key=lambda c: sum(1 for u in unc if math.hypot(u[0] - c[0], u[1] - c[1]) <= 5.5))
        lan.append(best)
        unc = {u for u in unc if math.hypot(u[0] - best[0], u[1] - best[1]) > 5.5}
    for (x, z) in lan:
        for y in range(Y0 + 1, Y0 + 8):
            S.d.pop((x, y, z), None)
            S.put(x, y, z, "air")
        S.put(x, Y0 + 1, z, "lantern")
        DOME_LANTERNS.append((x, Y0 + 1, z))
    return S


# ---------------------------------------------------------------- stage 5: street lanterns
STREET_LANTERNS = []


def gen_lights():
    S = stage("lights")
    posts = [(2788, 1694), (2800, 1686), (2848, 1694), (2860, 1686), (2872, 1694), (2884, 1686), (2896, 1694),
             (2908, 1686), (2920, 1694), (2940, 1686)]
    for (x, z) in posts:
        g = ground(x, z)
        S.put(x, g + 1, z, "chiseled_stone_bricks")
        S.put(x, g + 2, z, "stone_brick_wall")
        S.put(x, g + 3, z, "lantern")
        STREET_LANTERNS.append((x, g + 3, z))
    return S


FLOAT_FIXED = {}


def build_all():
    gen_streets(); gen_buildings(); gen_wall(); gen_dome(); gen_lights()
    fl, by = floating()
    for k in fl:
        for nm, st in STAGES.items():
            if k in st.d:
                st.d[k] = "air"
                FLOAT_FIXED.setdefault(nm, []).append(k)


def final_model():
    W = {}
    for s in STAGES.values():
        W.update(s.d)
    return W


def runs(d):
    cols = collections.defaultdict(list)
    for (x, y, z), b in d.items():
        cols[(x, z)].append((y, b))
    out = []
    for (x, z), lst in cols.items():
        lst.sort()
        y0, b0 = lst[0]; yp = y0
        for y, b in lst[1:]:
            if b == b0 and y == yp + 1:
                yp = y; continue
            out.append((x, y0, yp, z, b0)); y0, b0, yp = y, b, y
        out.append((x, y0, yp, z, b0))
    return out


def check_plot(ops):
    for op in ops:
        if op["type"] == "fill":
            (x0, y0, z0), (x1, y1, z1) = op["from"], op["to"]
            for z in range(z0, z1 + 1):
                assert xlo(z) <= x0 and x1 <= xhi(z), op
                for x in range(x0, x1 + 1):
                    assert not bridge_res(x, z), op
            assert 60 <= y0 and y1 <= 120 and Z0 <= z0 and z1 <= Z1, op
        else:
            for x, y, z, b in op["list"]:
                assert ok(x, z) and 60 <= y <= 120, (x, y, z)


class SafeBatcher(mtapi.Batcher):
    def _send(self, ops, n):
        check_plot(ops)
        assert len(ops) < 2000
        super()._send(ops, n)


def norm(b):
    b = b.replace("minecraft:", "")
    return b.split("[")[0]


def verify(name):
    d = STAGES[name].d
    W = final_model()      # later stages may legitimately overwrite: compare against this stage only where it is final
    order = list(STAGES)
    later = {}
    for s in order[order.index(name) + 1:]:
        later.update(STAGES[s].d)
    xs = [k[0] for k in d]; ys = [k[1] for k in d]; zs = [k[2] for k in d]
    bad, n, missing = 0, 0, []
    mm = collections.Counter()
    # tile the bounding box in 32x(ys)x32-ish chunks under 32768
    yr = (min(ys), max(ys)); hgt = yr[1] - yr[0] + 1
    side = max(4, int(math.sqrt(32768 / hgt)))
    keys = set(d)
    for ax in range(min(xs), max(xs) + 1, side):
        for az in range(min(zs), max(zs) + 1, side):
            bx, bz = min(ax + side - 1, max(xs)), min(az + side - 1, max(zs))
            if not any(ax <= k[0] <= bx and az <= k[2] <= bz for k in keys):
                continue
            res = mtapi.call("/scan", {"world": "middleearth", "mode": "blocks", "from": [ax, yr[0], az], "to": [bx, yr[1], bz]})
            pal = res["palette"]
            for L in res["layers"]:
                y = L["y"]
                if "grid" not in L:
                    pal["\0"] = "minecraft:air" if L.get("all_air") else "?"
                    L["grid"] = "\n".join("\0" * (bx - ax + 1) for _ in range(bz - az + 1))
                for j, row in enumerate(L["grid"].strip("\n").split("\n")):
                    for i, c in enumerate(row):
                        k = (ax + i, y, az + j)
                        if k in d and k not in later:
                            n += 1
                            got = norm(pal[c]); want = norm(d[k])
                            if got != want:
                                bad += 1; mm[(want, got)] += 1
    print(f"verify {name}: {n} blocks checked, {bad} mismatches")
    for k, v in mm.most_common(12):
        print("   ", k, v)
    return n, bad


def floating():
    W = final_model()
    solid = {k for k, b in W.items() if b != "air"}
    seen = set(); q = []
    for (x, y, z) in solid:
        below = (x, y - 1, z)
        nat = y - 1 <= G(x, z) and W.get(below, "stone") != "air"
        if below in solid or nat:
            seen.add((x, y, z)); q.append((x, y, z))
    while q:
        x, y, z = q.pop()
        for d in ((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)):
            n = (x+d[0], y+d[1], z+d[2])
            if n in solid and n not in seen:
                seen.add(n); q.append(n)
    fl = solid - seen
    by = collections.Counter()
    for k in fl:
        for nm, st in STAGES.items():
            if k in st.d: owner = nm
        by[owner] += 1
    return fl, by


def preview():
    from PIL import Image
    W = final_model()
    xs = range(2740, 3000); zs = range(Z0, Z1 + 1)
    top = {}
    for (x, y, z), b in W.items():
        if b != "air" and (top.get((x, z), (-1,))[0] < y):
            top[(x, z)] = (y, b)
    col = {"stone_bricks": (150, 150, 150), "cracked_stone_bricks": (125, 125, 125), "mossy_stone_bricks": (100, 130, 90),
           "calcite": (235, 235, 230), "lapis_block": (40, 70, 180), "polished_diorite": (200, 200, 200), "blackstone": (40, 35, 40),
           "lantern": (255, 200, 0), "polished_andesite": (140, 145, 140), "smooth_stone": (170, 170, 170), "grass_block": (90, 150, 60)}
    img = Image.new("RGB", (len(xs), len(zs)), (90, 150, 60))
    for (x, z), (y, b) in top.items():
        c = col.get(norm(b), (110, 110, 110))
        sh = max(0.5, min(1.4, 0.75 + (y - 64) * 0.04))
        img.putpixel((x - 2740, z - Z0), tuple(min(255, int(v * sh)) for v in c))
    for z in zs:
        for x in (xlo(z) - 1, xhi(z) + 1):
            if 2740 <= x < 3000:
                img.putpixel((x - 2740, z - Z0), (255, 0, 0))
    img.resize((len(xs) * 3, len(zs) * 3), Image.NEAREST).save(os.path.join(HERE, "top.png"))
    # dome elevation (looking north, slice through centre +-0) and isometric-ish side silhouette
    el = Image.new("RGB", (60, 45), (180, 210, 240))
    for (x, y, z), b in W.items():
        if abs(x - DCX) < 30 and Y0 - 1 <= y < Y0 + 44 and b != "air" and DCZ - 22 <= z <= DCZ + 22:
            px, py = x - DCX + 30, Y0 + 43 - y
            if 0 <= px < 60 and 0 <= py < 45:
                c = col.get(norm(b), (110, 110, 110))
                el.putpixel((px, py), c)
    el.resize((480, 360), Image.NEAREST).save(os.path.join(HERE, "dome_side.png"))


if __name__ == "__main__":
    build_all()
    cmd = sys.argv[1]
    if cmd == "preview":
        for n, s in STAGES.items():
            print(n, len(s.d), "voxels", len(runs(s.d)), "runs")
        print("dome shell kept", DOME_STATS, round(DOME_STATS["shell_kept"] / DOME_STATS["shell_total"], 3))
        print("dome lanterns", len(DOME_LANTERNS), DOME_LANTERNS)
        print("buildings", len(BUILDINGS))
        fl, by = floating(); print("floating", len(fl), dict(by), sorted(fl)[:30])
        preview()
    elif cmd == "build":
        name = sys.argv[2]
        b = SafeBatcher(f"Osgiliath east: {name}")
        for (x, y0, y1, z, blk) in runs(STAGES[name].d):
            b.fill((x, y0, z), (x, y1, z), blk)
        b.flush()
        with open(os.path.join(HERE, "jobs.json"), "a") as f:
            f.write(json.dumps({"stage": name, "jobs": b.jobs}) + "\n")
        print(name, "jobs", b.jobs)
    elif cmd == "verify":
        verify(sys.argv[2])
