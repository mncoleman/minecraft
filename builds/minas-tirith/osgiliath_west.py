"""Ruined Osgiliath, west bank. python3 osg.py dry | send <stage>"""
import math, random, sys, json, pickle
sys.path.insert(0, "/Users/matthewcoleman/Code/personal-repos/minecraft/builds/minas-tirith")
import mtapi

R = random.Random(1690)
rx = lambda z: 2800 + 110 * math.sin((z - 1830) / 260)
Z0, Z1 = 1560, 1820
def wb(z): return math.ceil(rx(z) - 198)
def eb(z): return math.floor(rx(z) - 38)
def inside(x, z): return Z0 <= z <= Z1 and wb(z) <= x <= eb(z)
def excl(x, z): return 1666 <= z <= 1714 and x >= 2700   # the bridge builder's bridgehead
STREET_END = 2702   # the bridge deck already starts at x 2703
G = 63  # ground / paving top block (matches the road and the bridge deck)

G_MODEL = {}          # everything placed so far (all stages, in order)
STAGES = []           # (name, dict)
V = None
def stage(name):
    global V
    V = {}
    STAGES.append((name, V))
def put(x, y, z, b, force=False):
    x, y, z = int(x), int(y), int(z)
    if inside(x, z) and 60 <= y <= 110 and (force or not excl(x, z)):
        V[(x, y, z)] = b
        G_MODEL[(x, y, z)] = b
def free(x, y, z):
    return G_MODEL.get((x, y, z), "air") in ("air",) or G_MODEL.get((x, y, z), "").startswith(("short_grass", "fern"))
def solid_at(x, y, z):
    b = G_MODEL.get((x, y, z))
    return b is not None and b != "air" and not b.startswith(("short_grass", "fern", "moss_carpet", "lantern", "vine"))

def pick(pal):
    t = R.random() * sum(w for _, w in pal)
    for b, w in pal:
        t -= w
        if t <= 0: return b
    return pal[-1][0]
FACE = ["north", "south", "east", "west"]
WALL = [("stone_bricks", 40), ("cracked_stone_bricks", 22), ("mossy_stone_bricks", 18), ("polished_andesite", 8), ("andesite", 4), ("cobblestone", 4), ("mossy_cobblestone", 3)]
WHITE = [("calcite", 30), ("smooth_stone", 25), ("polished_andesite", 15), ("cracked_stone_bricks", 15), ("mossy_stone_bricks", 10), ("chiseled_stone_bricks", 5)]
CHAR = [("blackstone", 30), ("basalt[axis=y]", 15), ("polished_blackstone_bricks", 15), ("cracked_polished_blackstone_bricks", 25), ("smooth_basalt", 10), ("cracked_stone_bricks", 10)]
RUB = [("cobblestone", 25), ("mossy_cobblestone", 22), ("cracked_stone_bricks", 15), ("andesite", 14), ("stone_bricks", 8), ("mossy_stone_bricks", 10), ("polished_andesite", 4), ("tuff", 3)]
PAVE = [("stone_bricks", 34), ("cracked_stone_bricks", 26), ("mossy_stone_bricks", 16), ("polished_andesite", 8), ("andesite", 6), ("cobblestone", 5), ("mossy_cobblestone", 5)]
SIDE = [("cobblestone", 25), ("mossy_cobblestone", 20), ("stone_bricks", 14), ("cracked_stone_bricks", 10), ("andesite", 10), ("coarse_dirt", 10), ("grass_block", 6), ("moss_block", 5)]
FLOOR = [("smooth_stone", 20), ("stone_bricks", 20), ("cracked_stone_bricks", 10), ("cobblestone", 8), ("grass_block", 22), ("moss_block", 10), ("coarse_dirt", 10)]
def rubtop():
    r = R.random()
    if r < 0.15: return "moss_carpet"
    if r < 0.5: return R.choice(["stone_brick_slab", "cobblestone_slab", "andesite_slab", "mossy_cobblestone_slab", "mossy_stone_brick_slab"]) + "[type=bottom]"
    return R.choice(["stone_brick_stairs", "cobblestone_stairs", "mossy_stone_brick_stairs", "andesite_stairs", "mossy_cobblestone_stairs"]) + "[facing=%s]" % R.choice(FACE)

# ---------------------------------------------------------------- layout
MAIN = (1687, 1693)
EW = [(1618, 1622), (1656, 1660), (1722, 1726), (1760, 1764)]
NS = [(2578, 2582), (2626, 2630), (2672, 2676)]
PLAZA = (2628, 1690, 14)
GATE_N = (2545, 2553, 1679, 1686)   # x0,x1,z0,z1
GATE_S = (2550, 2557, 1694, 1701)
GARRISON = (2562, 2574, 1671, 1683)
HALL = (2645, 2659, 1698, 1711)
STATUE_SQ = (2587, 2611, 1697, 1717)
TOWERS = [(2600, 1640, 4, 24), (2652, 1745, 4, 18), (2614, 1592, 3, 14), (2700, 1795, 3, 12)]
CLEAN = (2689, 9999, 1665, 1715)    # bridgehead: street only
def on_main(x, z): return MAIN[0] <= z <= MAIN[1] and x <= STREET_END
def on_street(x, z):
    if on_main(x, z): return True
    if any(a <= z <= b for a, b in EW): return True
    if any(a <= x <= b for a, b in NS): return True
    return False
def in_plaza(x, z, pad=0): return math.hypot(x - PLAZA[0], z - PLAZA[1]) <= PLAZA[2] + pad
def overlap(a, b, pad=0):
    return not (a[1] + pad < b[0] or b[1] + pad < a[0] or a[3] + pad < b[2] or b[3] + pad < a[2])
RESERVED = [GATE_N, GATE_S, GARRISON, HALL, STATUE_SQ, CLEAN, (2614, 2642, 1676, 1704)] + \
           [(x - r - 2, x + r + 2, z - r - 2, z + r + 2) for x, z, r, _ in TOWERS]

# ---------------------------------------------------------------- S1 terrain + streets
def s1():
    stage("terrain")
    # level: y63 dirt, y64 grass, clear y65..70 (done as fills in send)
    stage("streets")
    for z in range(Z0, Z1 + 1):
        for x in range(wb(z), eb(z) + 1):
            if on_main(x, z) or in_plaza(x, z):
                continue
            if on_street(x, z):
                put(x, G, z, pick(SIDE))
    for z in range(MAIN[0], MAIN[1] + 1):
        for x in range(wb(z), STREET_END + 1):
            if in_plaza(x, z): continue
            edge = z in MAIN
            b = pick([("polished_andesite", 40), ("smooth_stone", 20), ("cracked_stone_bricks", 25), ("mossy_stone_bricks", 15)]) if edge else pick(PAVE)
            if edge and R.random() < 0.08: b = R.choice(["moss_block", "grass_block"])
            put(x, G, z, b)
    for z in (1686, 1694):
        for x in range(2695, STREET_END + 1): put(x, G, z, pick(PAVE))
    for z in range(1686, 1695):
        for x in range(2700, STREET_END + 1): put(x, G, z, pick(PAVE), force=True)
    # plaza
    cx, cz, r = PLAZA
    for x in range(cx - r, cx + r + 1):
        for z in range(cz - r, cz + r + 1):
            d = math.hypot(x - cx, z - cz)
            if d > r: continue
            ring = int(d) % 3
            b = ["polished_andesite", "stone_bricks", "smooth_stone"][ring]
            if R.random() < 0.3: b = pick([("cracked_stone_bricks", 3), ("mossy_stone_bricks", 2), ("moss_block", 1), ("grass_block", 1)])
            put(x, G, z, b)
    # statue square paving
    x0, x1, z0, z1 = STATUE_SQ
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            put(x, G, z, pick([("stone_bricks", 3), ("cracked_stone_bricks", 3), ("mossy_stone_bricks", 2), ("grass_block", 2), ("moss_block", 1), ("cobblestone", 1)]))

# ---------------------------------------------------------------- S2 wall + gate
def wallblock(y, top):
    if y == top and R.random() < 0.3: return "mossy_stone_bricks"
    return pick(WALL)
def s2():
    stage("wall+gate")
    # height profile along z
    prof, h = {}, 8.0
    for z in range(Z0, Z1 + 1):
        h += R.uniform(-0.8, 0.8); h = max(4, min(11, h)); prof[z] = h
    breaches = [(1598, 6), (1652, 4), (1716, 5), (1752, 7), (1803, 4)]
    for z in range(Z0, Z1 + 1):
        if GATE_N[2] - 1 <= z <= GATE_S[3]: continue
        hz = prof[z]
        for bz, bw in breaches:
            d = abs(z - bz)
            if d <= bw: hz = min(hz, R.randint(0, 1) + d * 0.6)
        x0 = wb(z) + 1
        for i in range(3):
            top = G + int(round(hz + R.choice([-1, 0, 0, 0, 1]) - (0.5 if i == 2 else 0)))
            for y in range(G + 1, top + 1):
                put(x0 + i, y, z, wallblock(y, top))
            if i == 0 and hz >= 6.5 and z % 2 == 0 and R.random() < 0.8:
                put(x0, top + 1, z, pick(WALL))
            if i == 1 and hz >= 5 and R.random() < 0.06:
                put(x0 + i, top + 1, z, "moss_carpet")
        if hz < 3:  # rubble spilling from breach
            for dx in (-2, -1, 3, 4, 5):
                if R.random() < 0.7:
                    hh = R.randint(1, 2)
                    for y in range(G + 1, G + hh + 1): put(x0 + dx, y, z, pick(RUB))
                    if R.random() < 0.5: put(x0 + dx, G + hh + 1, z, rubtop())
    for x in (2543, 2544):   # z1678 joint (patched live as b1796061952)
        for y in range(64, 71): put(x, y, 1678, "stone_bricks")
    # wall towers (solid stumps)
    for zc, ht in [(1585, 13), (1630, 9), (1740, 14), (1785, 10)]:
        x0 = max(wb(z) for z in range(zc - 3, zc + 4))
        for x in range(x0, x0 + 7):
            for z in range(zc - 3, zc + 4):
                top = G + ht + R.randint(-3, 1) - (2 if (x - x0) > 4 else 0)
                for y in range(G + 1, top + 1):
                    b = "chiseled_stone_bricks" if (x in (x0, x0 + 6) and z in (zc - 3, zc + 3) and y % 4 == 0) else pick(WALL)
                    put(x, y, z, b)
                if top > G + 8 and R.random() < 0.15:
                    for y in range(top - 3, top + 1): put(x, y, z, pick(CHAR))
    # gatehouse towers
    for (x0, x1, z0, z1), base in ((GATE_N, 19), (GATE_S, 10)):
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                slope = (x - x0) * 0.6 if base > 15 else (z1 - z) * 0.5
                top = G + base - int(slope) + R.randint(-1, 1)
                for y in range(G + 1, top + 1):
                    corner = x in (x0, x1) and z in (z0, z1)
                    b = "polished_andesite" if corner else pick(WALL)
                    if y in (G + 1,): b = "polished_andesite"
                    if y == G + 7 and not corner: b = "chiseled_stone_bricks" if (x + z) % 3 == 0 else "smooth_stone"
                    put(x, y, z, b)
                # merlons on the intact-ish parts
                edge = x in (x0, x1) or z in (z0, z1)
                if edge and (x + z) % 2 == 0 and top >= G + base - 2:
                    put(x, top + 1, z, "stone_bricks")
        # scorch streaks
        for _ in range(6):
            x, z = R.randint(x0, x1), R.choice([z0, z1])
            yb = R.randint(G + 5, G + base - 2)
            for y in range(yb, yb + R.randint(2, 5)):
                if G_MODEL.get((x, y, z), "air") != "air": put(x, y, z, pick(CHAR))
    # arrow slits (1-deep recesses) on west faces
    for z in (1681, 1684):
        for y in (G + 9, G + 10, G + 13, G + 14): put(GATE_N[0], y, z, "air")
    for z in (1696, 1699):
        for y in (G + 5, G + 6): put(GATE_S[0], y, z, "air")
    # lintel block over the passage: x 2548..2555, z 1687..1693, y 71..73
    for x in range(2548, 2556):
        for z in range(1687, 1694):
            for y in range(G + 7, G + 10):
                put(x, y, z, "stone_bricks" if y < G + 9 else pick(WALL))
            if z in (1687, 1693):
                put(x, G + 6, z, "stone_brick_stairs[facing=%s,half=top]" % ("north" if z == 1693 else "south"))
    # keystones + broken parapet
    for x in (2548, 2555):
        put(x, G + 7, 1690, "chiseled_stone_bricks")
    for x in range(2548, 2556):
        for z in range(1687, 1694):
            if R.random() < 0.45 and not (1689 <= z <= 1691 and x < 2551):
                put(x, G + 10, z, pick(WALL))
    for x, z in [(2548, 1691), (2549, 1690), (2548, 1690), (2549, 1691), (2550, 1690)]:  # collapsed notch in parapet
        put(x, G + 9, z, "air")
    # broken portcullis (iron bars) hanging
    for z in (1687, 1688, 1689, 1692, 1693):
        for y in range(G + 6 - (2 if z in (1687, 1693) else 1), G + 7):
            put(2549, y, z, "iron_bars")
    # banners on the west faces of the towers
    put(GATE_N[0] - 1, G + 10, 1682, "black_wall_banner[facing=west]")
    put(GATE_N[0] - 1, G + 10, 1683, "black_wall_banner[facing=west]")
    put(GATE_S[0] - 1, G + 4, 1697, "black_wall_banner[facing=west]")
    put(GATE_S[0] - 1, G + 4, 1698, "white_wall_banner[facing=west]")
    # passage floor (part of main street but under the gate: big slabs)
    for x in range(2548, 2556):
        for z in range(1687, 1694):
            put(x, G, z, pick([("polished_andesite", 3), ("stone_bricks", 3), ("cracked_stone_bricks", 2)]))
    # lintel stone fallen in front of the gate, to the side
    for x, z in [(2546, 1686), (2546, 1685), (2547, 1694), (2547, 1695)]:
        put(x, G + 1, z, pick(RUB))

# ---------------------------------------------------------------- S3 buildings
def mound(cx, cz, r, hmax, pal=RUB, allow_street=False):
    for x in range(int(cx - r - 1), int(cx + r + 2)):
        for z in range(int(cz - r - 1), int(cz + r + 2)):
            d = math.hypot(x - cx, z - cz)
            if d > r + 0.3: continue
            if on_main(x, z) and not (z in MAIN and R.random() < 0.3): continue
            if not allow_street and on_street(x, z) and R.random() < 0.6: continue
            if in_plaza(x, z, 1): continue
            if not inside(x, z) or CLEAN[0] <= x and CLEAN[2] <= z <= CLEAN[3]: continue
            h = int(hmax * (1 - d / (r + 0.6)) + R.random() * 0.9)
            y = G + 1
            while y <= G + h and free(x, y, z):
                put(x, y, z, pick(pal)); y += 1
            if free(x, y, z) and R.random() < 0.55 and (y == G + 1 or solid_at(x, y - 1, z)):
                put(x, y, z, rubtop())

def shell(x0, x1, z0, z1, H, style, door_side, partial=False):
    perim = []
    for x in range(x0, x1 + 1): perim.append((x, z0))
    for z in range(z0 + 1, z1 + 1): perim.append((x1, z))
    for x in range(x1 - 1, x0 - 1, -1): perim.append((x, z1))
    for z in range(z1 - 1, z0, -1): perim.append((x0, z))
    n = len(perim)
    collapses = [(R.randrange(n), R.randint(3, 7)) for _ in range(R.choice([1, 1, 2]))]
    corner = R.choice([(x0, z0), (x1, z0), (x0, z1), (x1, z1)])
    cr = R.randint(2, 4)
    keep = None
    if partial:  # only an L of two walls survives
        c = R.choice([(x0, z0), (x1, z0), (x0, z1), (x1, z1)])
        keep = lambda x, z: x == c[0] or z == c[1]
    pal = {"grey": WALL, "white": WHITE, "fire": WALL}[style]
    heights = {}
    for i, (x, z) in enumerate(perim):
        h = H
        for ci, L in collapses:
            d = min(abs(i - ci), n - abs(i - ci))
            if d < L: h = min(h, int(H * d / L) + R.randint(0, 1))
        dc = max(abs(x - corner[0]), abs(z - corner[1]))
        if dc <= cr: h = min(h, dc + R.randint(-1, 0))
        h += R.choice([-1, 0, 0, 0, 0, 1])
        h = max(0, min(h, H + 1))
        if keep and not keep(x, z): h = min(h, R.randint(0, 1))
        heights[(x, z)] = h
        is_corner = x in (x0, x1) and z in (z0, z1)
        for y in range(G + 1, G + h + 1):
            if is_corner: b = "polished_andesite" if style != "white" else "chiseled_stone_bricks"
            elif style == "fire" and y > G + H * 0.45 and R.random() < 0.7: b = pick(CHAR)
            elif y == G + 5 and H >= 7: b = "smooth_stone" if style != "fire" else "polished_blackstone_bricks"
            elif y == G + 1: b = "polished_andesite" if R.random() < 0.6 else pick(pal)
            else: b = pick(pal)
            put(x, y, z, b)
        if h >= 2 and R.random() < 0.18:
            put(x, G + h + 1, z, rubtop() if R.random() < 0.7 else "moss_carpet")
    # windows
    for side in ("n", "s", "w", "e"):
        if side in "ns":
            zz = z0 if side == "n" else z1
            cols = [(x, zz) for x in range(x0 + 2, x1 - 1)]
        else:
            xx = x0 if side == "w" else x1
            cols = [(xx, z) for z in range(z0 + 2, z1 - 1)]
        for k, (x, z) in enumerate(cols):
            if k % 3 != 1 or R.random() < 0.15: continue
            for yb in ((G + 2, G + 3), (G + 7, G + 8)):
                if heights.get((x, z), 0) > yb[1] - G + (0 if R.random() < 0.3 else 1):
                    for y in yb: put(x, y, z, "air")
                    if R.random() < 0.5 and yb[0] == G + 7:
                        put(x, yb[1] + 1, z, "stone_brick_stairs[facing=%s,half=top]" % ({"n": "north", "s": "south", "w": "west", "e": "east"}[side]))
    # door
    if door_side in "ns":
        zz = z0 if door_side == "n" else z1; xm = (x0 + x1) // 2
        cells = [(xm, zz), (xm + 1, zz)]
    else:
        xx = x0 if door_side == "w" else x1; zm = (z0 + z1) // 2
        cells = [(xx, zm), (xx, zm + 1)]
    for x, z in cells:
        for y in range(G + 1, G + 4): put(x, y, z, "air")
        if heights.get((x, z), 0) >= 4:
            put(x, G + 4, z, "chiseled_stone_bricks" if style != "fire" else "polished_blackstone_bricks")
    # floor
    for x in range(x0 + 1, x1):
        for z in range(z0 + 1, z1):
            b = pick(FLOOR)
            if style == "fire" and R.random() < 0.25: b = R.choice(["blackstone", "coal_block", "basalt[axis=y]"])
            put(x, G, z, b)
    # rubble at the collapses (inside and spilling out)
    for ci, L in collapses:
        px, pz = perim[ci]
        mound(px + R.randint(-1, 1), pz + R.randint(-1, 1), R.uniform(1.5, 3), R.randint(2, 4), CHAR + RUB if style == "fire" else RUB)
    mound(corner[0], corner[1], R.uniform(1.5, 3), R.randint(2, 3))
    # vines down the south face
    if R.random() < 0.5:
        for x in range(x0, x1 + 1):
            if R.random() < 0.3:
                top = G + heights.get((x, z1), 0)
                for y in range(top, max(G + 1, top - R.randint(1, 4)) - 1, -1):
                    if free(x, y, z1 + 1) and solid_at(x, y, z1): put(x, y, z1 + 1, "vine[north=true]")
                    else: break

ZC, XC = [1620, 1658, 1690, 1724, 1762], [2580, 2628, 2674]
def door_side(x0, x1, z0, z1):
    c = [(min(abs(z0 - z) for z in ZC), "n"), (min(abs(z1 - z) for z in ZC), "s"),
         (min(abs(x0 - x) for x in XC), "w"), (min(abs(x1 - x) for x in XC), "e")]
    return min(c)[1]

BUILT = []
def s3():
    stage("buildings")
    xb = [(None, 2577), (2583, 2625), (2631, 2671), (2677, None)]
    zb = [(1562, 1615), (1625, 1653), (1662, 1684), (1696, 1719), (1729, 1757), (1767, 1818)]
    for za, zz in zb:
        rows = [(za, zz)] if zz - za <= 24 else [(za, (za + zz) // 2 - 2), ((za + zz) // 2 + 1, zz)]
        for ra, rb in rows:
            for xlo, xhi in xb:
                lo = xlo if xlo else max(wb(z) for z in range(ra, rb + 1)) + 7
                hi = xhi if xhi else min(eb(z) for z in range(ra, rb + 1)) - 3
                x = lo + R.randint(0, 2)
                while x + 7 <= hi:
                    w = R.randint(8, 15); x1 = min(x + w - 1, hi)
                    if x1 - x < 6: break
                    lot = (x, x1, ra, rb); x = x1 + R.randint(3, 5)
                    if any(overlap(lot, r, 1) for r in RESERVED): continue
                    if any(on_street(a, b) for a in (lot[0], lot[1]) for b in (lot[2], lot[3])): continue
                    d = rb - ra + 1
                    depth = R.randint(7, min(15, d))
                    zs = R.randint(ra, rb - depth + 1)
                    if rb == 1684: zs = rb - depth + 1      # front onto the main street
                    if ra == 1696: zs = ra
                    b = (lot[0], lot[1], zs, zs + depth - 1)
                    if not all(inside(bx, bz) for bx in (b[0] - 5, b[1] + 2) for bz in (b[2], b[3])): continue
                    r = R.random()
                    if r < 0.12:   # empty lot: rubble field + a lone wall
                        mound((b[0] + b[1]) / 2, (b[2] + b[3]) / 2, R.uniform(2, 3.5), R.randint(2, 4))
                        hz = R.randint(3, 7)
                        for xx in range(b[0], b[0] + R.randint(3, 6)):
                            for y in range(G + 1, G + hz + 1 - (xx - b[0]) // 2): put(xx, y, b[2], pick(WALL))
                        continue
                    style = "fire" if r < 0.3 else ("white" if r < 0.45 else "grey")
                    H = R.choice([3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
                    shell(*b, H, style, door_side(*b), partial=(R.random() < 0.18))
                    BUILT.append(b)
    for b, H, style in [((2645, 2657, 1672, 1684), 9, "fire"), ((2602, 2611, 1675, 1684), 6, "white")]:
        if not any(overlap(b, o, 1) for o in BUILT):
            shell(*b, H, style, "s"); BUILT.append(b)

# ---------------------------------------------------------------- S4 landmarks
def s4():
    stage("landmarks")
    # --- dry fountain
    cx, cz = PLAZA[0], PLAZA[1]
    for x in range(cx - 6, cx + 7):
        for z in range(cz - 6, cz + 7):
            d = math.hypot(x - cx, z - cz)
            if 4.5 <= d <= 5.5:
                broken = (x > cx + 2 and z < cz - 1)
                put(x, G + 1, z, "polished_andesite" if not broken else "air")
                if not broken and R.random() < 0.85: put(x, G + 2, z, "stone_brick_slab[type=bottom]" if R.random() < 0.7 else "mossy_stone_brick_slab[type=bottom]")
                if broken and R.random() < 0.5: put(x, G + 1, z, pick(RUB))
            elif d < 4.5:
                put(x, G, z, pick([("coarse_dirt", 4), ("moss_block", 3), ("cracked_stone_bricks", 2), ("rooted_dirt", 1)]))
                if d > 2 and R.random() < 0.08: put(x, G + 1, z, "dead_bush")
    for x in range(cx - 1, cx + 2):
        for z in range(cz - 1, cz + 2):
            for y in range(G + 1, G + 4): put(x, y, z, "chiseled_stone_bricks" if (x == cx and z == cz) else "polished_andesite")
    for x in range(cx - 2, cx + 3):     # the upper bowl, a third of it gone
        for z in range(cz - 2, cz + 3):
            if x >= cx + 1 and z <= cz - 1: continue
            put(x, G + 4, z, "smooth_stone_slab[type=top]" if max(abs(x - cx), abs(z - cz)) == 2 else "smooth_stone")
    put(cx, G + 5, cz, "calcite"); put(cx, G + 6, cz, "cracked_stone_bricks")  # statue stump
    for p in [(cx + 3, cz - 2), (cx + 2, cz - 3), (cx + 3, cz - 3)]: put(p[0], G + 1, p[1], "smooth_stone_slab[type=bottom]")
    # --- broken colonnade round the plaza (ring r=11, skipping the street axis)
    for k in range(16):
        a = 2 * math.pi * k / 16
        x, z = round(cx + 11 * math.cos(a)), round(cz + 11 * math.sin(a))
        if MAIN[0] - 1 <= z <= MAIN[1] + 1 or NS[1][0] - 1 <= x <= NS[1][1] + 1: continue
        h = R.choice([1, 2, 3, 4, 6, 7, 8, 9])
        put(x, G + 1, z, "chiseled_stone_bricks")
        for y in range(G + 2, G + 2 + h): put(x, y, z, "calcite" if R.random() < 0.75 else "smooth_stone")
        if h >= 8: put(x, G + 2 + h, z, "chiseled_stone_bricks")
        else: put(x, G + 2 + h, z, rubtop() if R.random() < 0.6 else "air")
    # fallen columns lying in the plaza edge
    for (xa, za, dx, dz, L) in [(2617, 1699, 1, 1, 6), (2636, 1679, 1, -1, 5)]:
        for i in range(L):
            if i == 3: continue  # a break
            put(xa + dx * i, G + 1, za + dz * (i // 2), "calcite" if i else "chiseled_stone_bricks")
    # --- the fallen king: pedestal + legs, head on its side, an arm
    for x in range(2591, 2598):
        for z in range(1699, 1706):
            for y in range(G + 1, G + 4):
                edge = x in (2591, 2597) or z in (1699, 1705)
                put(x, y, z, "polished_andesite" if edge and y < G + 3 else ("chiseled_stone_bricks" if edge else "stone_bricks"))
    for (lx, top) in [(2592, G + 11), (2595, G + 7)]:     # two legs, snapped
        for x in (lx, lx + 1):
            for z in (1701, 1702, 1703):
                put(x, G + 4, z, "smooth_stone")  # feet
            for z in (1702, 1703):
                for y in range(G + 5, top + R.randint(-1, 1)): put(x, y, z, "calcite" if R.random() < 0.8 else "cracked_stone_bricks")
    hx, hy, hz = 2604, G + 3, 1710   # head centre; crown toward +x, face plane at w=-3 (north)
    for x in range(hx - 6, hx + 7):
        for y in range(G, hy + 6):
            for z in range(hz - 3, hz + 6):
                u, v, w = x - hx, y - hy, z - hz
                if (u / 5.2) ** 2 + (v / 4.2) ** 2 + (w / 4.2) ** 2 <= 1:
                    surf = (u / 4.2) ** 2 + (v / 3.2) ** 2 + (w / 3.2) ** 2 > 1 or w == -3
                    b = "calcite" if R.random() < 0.6 else "smooth_stone"
                    if surf and R.random() < 0.15: b = R.choice(["mossy_stone_bricks", "cracked_stone_bricks", "mossy_cobblestone"])
                    put(x, y, z, b)
    fz = hz - 3
    for v in (-2, 2):                       # eyes (deep sockets)
        put(hx + 1, hy + v, fz, "air"); put(hx + 1, hy + v, fz + 1, "smooth_basalt")
    for v in (-2, -1, 1, 2):                # brow ridge
        put(hx + 2, hy + v, fz - 1, "smooth_stone")
    for u in (0, -1):                       # nose
        put(hx + u, hy, fz - 1, "calcite")
    put(hx - 1, hy, fz - 2, "calcite")
    for v in range(-1, 2):                  # mouth
        put(hx - 3, hy + v, fz, "air"); put(hx - 3, hy + v, fz + 1, "smooth_basalt")
    for u in (-5, -6):                      # beard
        for v in range(-2, 3):
            for w in range(-2, 1):
                if abs(v) + abs(w + 1) <= 3 - (u == -6) and hy + v >= G: put(hx + u, hy + v, hz + w, "smooth_stone" if R.random() < 0.6 else "calcite")
    for v in range(-5, 6):                  # crown band + spikes
        for w in range(-4, 6):
            d = math.hypot(v, w)
            if hy + v < G or w < -3: continue
            if 3.3 <= d <= 4.3: put(hx + 3, hy + v, hz + w, "chiseled_stone_bricks")
            if 3.0 <= d <= 3.8 and (v + w) % 2 == 0:
                put(hx + 4, hy + v, hz + w, "polished_andesite")
                if (v + w) % 4 == 0: put(hx + 5, hy + v, hz + w, "polished_andesite")
    for u in range(0, 4):                   # the seabird wing of the helm, up in the air
        for w in range(0, 3):
            for v in range(4, 5 + (u // 2) + 1):
                put(hx + u, hy + v, hz + w, "calcite")
    put(hx, hy + 5, hz + 1, "smooth_stone")  # ear
    for (x, z) in [(hx - 2, hz - 1), (hx + 2, hz + 2), (hx, hz + 3)]:
        put(x, hy + 5, z, "moss_carpet")
    for x in range(2589, 2598):              # fallen arm
        for z in (1712, 1713):
            for y in (G + 1, G + 2):
                if x == 2593 and y == G + 2: continue
                put(x, y, z, "calcite" if R.random() < 0.7 else "cracked_stone_bricks")
    for z in (1711, 1712, 1713, 1714): put(2588, G + 1, z, "smooth_stone")   # hand
    for x in range(2582 + 4, 2588): put(x, G + 1, 1709, "polished_andesite")  # broken sword blade
    mound(2599, 1704, 2, 2); mound(2609, 1702, 1.6, 2)
    # --- snapped towers (hollow, roofless; a lantern at the foot)
    for (tx, tz, r, ht) in TOWERS:
        slope = R.choice([-0.9, 0.9])
        for x in range(tx - r, tx + r + 1):
            for z in range(tz - r, tz + r + 1):
                d = math.hypot(x - tx, z - tz)
                if d > r + 0.4: continue
                if d >= r - 1.2:
                    top = G + int(ht + slope * (x - tx) + R.randint(-2, 1))
                    for y in range(G + 1, top + 1):
                        b = pick(WALL)
                        if (y - G) % 6 == 0: b = "smooth_stone"
                        if y > G + ht * 0.6 and R.random() < 0.25: b = pick(CHAR)
                        put(x, y, z, b)
                else:
                    put(x, G, z, pick(FLOOR))
                    for y in range(G + 1, G + ht + 4): put(x, y, z, "air")
        for z in (tz, tz + 1):     # doorway on the west side (streets nearby)
            for y in range(G + 1, G + 4): put(tx - r, y, z, "air"); put(tx - r + 1, y, z, "air")
        for y in (G + 7, G + 8, G + 13, G + 14):   # slit windows
            put(tx + r, y, tz, "air"); put(tx, y, tz - r, "air")
        put(tx, G + 1, tz, "lantern")
        mound(tx + r + 2, tz - 1, 2.2, 3)
    # --- garrison house (survives whole, flat roof)
    x0, x1, z0, z1 = GARRISON
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            edge = x in (x0, x1) or z in (z0, z1)
            corner = x in (x0, x1) and z in (z0, z1)
            put(x, G, z, "smooth_stone" if not edge else "polished_andesite")
            for y in range(G + 1, G + 7):
                if edge: put(x, y, z, "polished_andesite" if corner else ("smooth_stone" if y == G + 1 else pick([("stone_bricks", 7), ("cracked_stone_bricks", 2), ("mossy_stone_bricks", 1)])))
                else: put(x, y, z, "air")
            put(x, G + 7, z, "stone_bricks")
            if edge and (x + z) % 2 == 0: put(x, G + 8, z, "stone_bricks")
            elif edge: put(x, G + 8, z, "air")
    for x in range(x1 - 3, x1):   # roof hole in the NE corner
        for z in range(z0 + 1, z0 + 4): put(x, G + 7, z, "air")
    mound(x1 - 1, z0 + 2, 0.9, 2)
    for x in range(x0 + 2, x1 - 1, 3):
        for z in (z0, z1):
            for y in (G + 3, G + 4): put(x, y, z, "air")
    for z in range(z0 + 2, z1 - 1, 3):
        for x in (x0, x1):
            for y in (G + 3, G + 4): put(x, y, z, "air")
    for x in (2567, 2568):
        for y in range(G + 1, G + 4): put(x, y, z1, "air")
    put(2567, G + 4, z1, "stone_brick_stairs[facing=east,half=top]"); put(2568, G + 4, z1, "stone_brick_stairs[facing=west,half=top]")
    for x in range(x0 + 1, x0 + 6): put(x, G + 1, z0 + 1, "barrel[facing=up]")
    put(x1 - 1, G + 1, z1 - 1, "crafting_table"); put(x1 - 1, G + 1, z1 - 2, "barrel[facing=up]")
    put(2566, G + 4, z0 + 1, "black_wall_banner[facing=south]")
    put(2569, G + 4, z0 + 1, "white_wall_banner[facing=south]")
    for (lx, lz) in [(2565, 1674), (2571, 1674), (2565, 1680), (2571, 1680), (2568, 1677)]:
        put(lx, G + 1, lz, "lantern")
    # --- the hall (survives mostly whole, pitched roof with a hole)
    x0, x1, z0, z1 = HALL
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            edge = x in (x0, x1) or z in (z0, z1)
            corner = x in (x0, x1) and z in (z0, z1)
            put(x, G, z, "polished_andesite" if (x + z) % 2 else "smooth_stone")
            for y in range(G + 1, G + 8):
                if edge: put(x, y, z, "chiseled_stone_bricks" if corner else ("polished_andesite" if y == G + 1 else pick([("calcite", 5), ("smooth_stone", 3), ("cracked_stone_bricks", 1), ("mossy_stone_bricks", 1)])))
                else: put(x, y, z, "air")
    for k in range(7):
        for x in range(x0 - 1, x1 + 2):
            mat = "stone_brick_stairs" if R.random() < 0.8 else "mossy_stone_brick_stairs"
            put(x, G + 8 + k, z0 + k, mat + "[facing=south]")
            put(x, G + 8 + k, z1 - k, mat + "[facing=north]")
        for z in range(z0 + k + 1, z1 - k):    # gable ends
            for x in (x0, x1): put(x, G + 8 + k, z, "calcite" if k < 6 else "stone_bricks")
            for x in range(x0 + 1, x1):
                put(x, G + 8 + k, z, "air")
    for x in range(x0 + 4, x0 + 7):            # the hole in the north slope
        for k in (2, 3): put(x, G + 8 + k, z0 + k, "air")
    mound(x0 + 5, z0 + 3, 1.2, 1)
    for z in range(z0 + 2, z1 - 1, 3):          # tall windows
        for x in (x0, x1):
            for y in range(G + 2, G + 6): put(x, y, z, "air")
    for x in range(x0 + 2, x1 - 1, 3):
        if x in (2651, 2652, 2653): continue
        for y in range(G + 2, G + 6): put(x, y, z1, "air")
    for x in (2651, 2652, 2653):                # door, facing the main street
        for y in range(G + 1, G + 5): put(x, y, z0, "air")
    put(2652, G + 6, z0, "chiseled_stone_bricks")
    put(2652, G + 4, z1 - 1, "black_wall_banner[facing=north]")
    for (lx, lz) in [(2649, 1702), (2655, 1702), (2649, 1707), (2655, 1707), (2652, 1705)]:
        put(lx, G + 1, lz, "lantern")

# ---------------------------------------------------------------- S5 rubble, greenery
def s5():
    stage("rubble+green")
    # rubble on the side streets and open ground
    for _ in range(260):
        z = R.randint(Z0, Z1); x = R.randint(wb(z) + 5, eb(z) - 1)
        if in_plaza(x, z, 2) or on_main(x, z): continue
        if CLEAN[0] <= x and CLEAN[2] <= z <= CLEAN[3]: continue
        if any(overlap((x - 3, x + 3, z - 3, z + 3), r) for r in (GARRISON, HALL, GATE_N, GATE_S)): continue
        mound(x, z, R.uniform(0.8, 2.5), R.randint(1, 3), allow_street=True)
    # scattered single stones, slabs and stairs
    for _ in range(900):
        z = R.randint(Z0, Z1); x = R.randint(wb(z) + 4, eb(z))
        if on_main(x, z) and z not in MAIN: continue
        if CLEAN[0] <= x and CLEAN[2] <= z <= CLEAN[3]: continue
        if free(x, G + 1, z) and not in_plaza(x, z, -4):
            put(x, G + 1, z, rubtop() if R.random() < 0.6 else pick(RUB))
    # small trees and bushes in empty lots
    trees = 0
    for _ in range(400):
        if trees >= 14: break
        z = R.randint(Z0 + 3, Z1 - 3); x = R.randint(wb(z) + 6, eb(z) - 3)
        if on_street(x, z) or in_plaza(x, z, 2): continue
        if CLEAN[0] - 3 <= x and CLEAN[2] - 3 <= z <= CLEAN[3] + 3: continue
        if not all(free(x + dx, y, z + dz) for dx in range(-2, 3) for dz in range(-2, 3) for y in range(G + 1, G + 7)): continue
        if G_MODEL.get((x, G, z), "grass_block") not in ("grass_block", "moss_block", "coarse_dirt"): continue
        trees += 1
        kind = R.choice(["oak", "birch", "oak"])
        th = R.randint(3, 5)
        for y in range(G + 1, G + th + 1): put(x, y, z, f"{kind}_log[axis=y]")
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                for dy in range(-1, 2):
                    if abs(dx) + abs(dz) + abs(dy) <= 3 and (dx or dz or dy > 0) and R.random() < 0.85:
                        if free(x + dx, G + th + dy, z + dz): put(x + dx, G + th + dy, z + dz, f"{kind}_leaves[persistent=true]")
    # grass tufts, ferns, moss on the ground
    for z in range(Z0, Z1 + 1):
        for x in range(wb(z), eb(z) + 1):
            g = G_MODEL.get((x, G, z), "grass_block")
            if not free(x, G + 1, z): continue
            r = R.random()
            if g == "grass_block":
                if r < 0.10: put(x, G + 1, z, "short_grass")
                elif r < 0.13: put(x, G + 1, z, "fern")
                elif r < 0.135: put(x, G + 1, z, R.choice(["poppy", "dandelion", "cornflower", "oxeye_daisy"]))
            elif g in ("moss_block",) and r < 0.3:
                put(x, G + 1, z, "moss_carpet")
            elif g in ("cobblestone", "mossy_cobblestone", "cracked_stone_bricks", "coarse_dirt") and not on_main(x, z) and r < 0.04:
                put(x, G + 1, z, "moss_carpet")

# ---------------------------------------------------------------- S6 garrison + lanterns
def post_lantern(x, z, h=2):
    for y in range(G + 1, G + 1 + h): put(x, y, z, "stone_brick_wall")
    put(x, G + 1 + h, z, "lantern")
def s6():
    stage("garrison+lanterns")
    # barricades at the bridgehead (beside the road, not across it)
    for z in (1684, 1685, 1695, 1696):
        for x in range(2688, 2699):
            if (x + z) % 4 == 0: continue
            put(x, G + 1, z, "spruce_log[axis=x]" if z in (1685, 1695) else "spruce_fence")
            if z in (1685, 1695) and x % 3 == 0: put(x, G + 2, z, "spruce_fence")
    for x, z in [(2690, 1683), (2691, 1683), (2694, 1697), (2695, 1697)]:
        put(x, G + 1, z, "barrel[facing=up]")
    put(2697, G + 1, 1683, "hay_block"); put(2697, G + 2, 1683, "barrel[facing=up]")
    put(2699, G + 1, 1686, "spruce_fence"); put(2699, G + 2, 1686, "black_banner[rotation=12]")
    put(2699, G + 1, 1694, "spruce_fence"); put(2699, G + 2, 1694, "black_banner[rotation=12]")
    # barricade across the north end of the river street where it meets the main street
    for x in range(2671, 2678):
        if x in (2674,): continue
        put(x, G + 1, 1680, "spruce_fence" if x % 2 else "spruce_log[axis=x]")
        if x % 2 == 0: put(x, G + 2, 1680, "spruce_fence")
    put(2674, G + 1, 1679, "barrel[facing=up]")
    # barricades inside the west gate, leaving the middle three open
    for z in (1687, 1688, 1692, 1693):
        put(2559, G + 1, z, "spruce_log[axis=z]"); put(2559, G + 2, z, "spruce_fence")
        put(2560, G + 1, z, "spruce_fence")
    for x, z in [(2558, 1685), (2559, 1685), (2558, 1696)]:
        put(x, G + 1, z, "barrel[facing=up]")
    put(2560, G + 1, 1696, "hay_block")
    # main street lanterns, ~12 apart, alternating sides
    for x, z in [(2562, 1686), (2574, 1694), (2586, 1686), (2598, 1694), (2610, 1686),
                 (2622, 1683), (2634, 1683), (2622, 1697), (2634, 1697),
                 (2646, 1686), (2658, 1694), (2670, 1686), (2682, 1694), (2694, 1686)]:
        if x == 2694:  # inside the barricade line; put it on the barricade post instead
            put(x, G + 1, z, "spruce_fence"); put(x, G + 2, z, "lantern"); continue
        post_lantern(x, z)
    # gate: lanterns in the passage and hanging under the arch
    for x, z in [(2549, 1687), (2554, 1687), (2549, 1693), (2554, 1693)]:
        put(x, G + 1, z, "stone_brick_wall"); put(x, G + 2, z, "lantern")
    for z in (1688, 1692):
        put(2555, G + 6, z, "lantern[hanging=true]")
    post_lantern(2547, 1686, 1) if False else None
    # lantern at the hall door and the garrison door
    post_lantern(2650, 1696); post_lantern(2566, 1685)

def gen():
    s1(); s2(); s3(); s4(); s5(); s6()
    # drop loose carpets / slabs / stairs left hanging in the air (not the hall roof)
    for k, b in validate():
        if b.startswith("moss_carpet") or (("slab" in b or "stairs" in b) and not (HALL[0] - 1 <= k[0] <= HALL[1] + 1 and HALL[2] <= k[2] <= HALL[3])):
            G_MODEL[k] = "air"
            for _, d in STAGES:
                if k in d: d[k] = "air"

def solid(x, y, z):
    b = G_MODEL.get((x, y, z))
    if b is None: return y <= G
    return b != "air" and not b.startswith(("short_grass", "fern", "moss_carpet", "lantern", "vine", "poppy", "dandelion", "cornflower", "oxeye_daisy", "dead_bush", "black_banner", "white_banner", "iron_bars")) and "wall_banner" not in b
def validate():
    bad = []
    OPP = {"west": (1, 0), "east": (-1, 0), "north": (0, 1), "south": (0, -1)}
    for (x, y, z), b in G_MODEL.items():
        need = None
        if "wall_banner" in b:
            f = b.split("facing=")[1].rstrip("]"); dx, dz = OPP[f]; need = (x + dx, y, z + dz)
        elif b.startswith("lantern[hanging=true"): need = (x, y + 1, z)
        elif b.startswith(("lantern", "moss_carpet", "short_grass", "fern", "poppy", "dandelion", "cornflower", "oxeye_daisy", "dead_bush", "black_banner")) or "_slab[type=bottom" in b or "stairs" in b and "half=top" not in b:
            need = (x, y - 1, z)
            if b.startswith(("lantern", "black_banner")) and G_MODEL.get(need, "").startswith(("stone_brick_wall", "spruce_fence")): continue
        elif b.startswith("vine[north"): need = (x, y, z - 1)
        if need and not solid(*need):
            if b.startswith(("vine",)) and G_MODEL.get((x, y + 1, z), "").startswith("vine"): continue
            bad.append(((x, y, z), b))
    return bad

def terrain_ops():
    ops = []
    for z in range(Z0, Z1 + 1):
        a, b = wb(z), eb(z)
        if 1666 <= z <= 1714: b = min(b, 2699)
        ops.append({"type": "fill", "from": [a, 62, z], "to": [b, 62, z], "block": "dirt"})
        ops.append({"type": "fill", "from": [a, 63, z], "to": [b, 63, z], "block": "grass_block"})
        ops.append({"type": "fill", "from": [a, 64, z], "to": [b, 72, z], "block": "air"})
    return ops

def ops_of(d):
    items = [[x, y, z, b] for (x, y, z), b in d.items()]
    # plants and attached blocks last so their support exists
    late = lambda b: b.startswith(("short_grass", "fern", "poppy", "dandelion", "cornflower", "oxeye_daisy", "dead_bush", "moss_carpet", "lantern", "vine", "black_banner", "white_banner")) or "wall_banner" in b
    items.sort(key=lambda it: (late(it[3]), it[1]))
    return items

if __name__ == "__main__":
    gen()
    cmd = sys.argv[1]
    if cmd == "dry":
        for name, d in STAGES:
            print(name, len(d))
        bad = [k for name, d in STAGES for k in d if not inside(k[0], k[2])]
        print("outside:", len(bad))
        v = validate(); print("unsupported:", len(v)); print([e for e in v if not ("slab" in e[1] or "stairs" in e[1] or "moss_carpet" in e[1])][:40]); print(v[:15])
        from collections import Counter
        print(Counter(b.split("[")[0] for _, d in STAGES for b in d.values()).most_common(60))
    elif cmd == "send":
        name = sys.argv[2]
        if name == "terrain":
            ops = terrain_ops()
            for i in range(0, len(ops), 150):
                st = mtapi.build(f"osgiliath-west terrain {i//150+1}", ops[i:i + 150], 0)
                print(st["id"], st.get("state"), {k: v for k, v in st.items() if k not in ("id", "state")})
        else:
            d = dict(STAGES)[name]
            items = ops_of(d)
            CH = 60000
            for i in range(0, len(items), CH):
                part = items[i:i + CH]
                st = mtapi.build(f"osgiliath-west {name} {i//CH+1}", [{"type": "blocks", "origin": [0, 0, 0], "list": part}], len(part))
                print(st["id"], st.get("state"), {k: v for k, v in st.items() if k not in ("id", "state", "log")})
