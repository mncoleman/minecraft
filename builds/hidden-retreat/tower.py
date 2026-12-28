"""The Grand Tower on the south rim of the small ring, and the slender bridge from the lodge.

Everything hangs on a square stair: equal flights of five steps round a 5x5 lift core, a landing
at each corner, so every floor is exactly ten blocks (two flights) above the last.
Floors 72, 92, 112, 132, 152, 172, 192 land at the north-west corner, the others at the south-east.
"""
from kit import *

CX, CZ = 187, 262
GARDEN_DOOR = (187, 72, 254)            # doorway; my porch runs out to z 249 at floor y 72
RIM_WEST, RIM_EAST = (174, 132, 262), (200, 132, 262)
BRIDGE_N, BRIDGE_S = (187, 142, 134), (187, 142, 247)
R_SHAFT, R_HOUSE = 8, 12
FLOORS = {72: 7, 132: 11, 142: 11, 152: 7, 162: 7, 172: 7, 182: 11, 192: 11}      # floor y -> inner radius
LINED = range(82, 132)                  # the closed stair up the cliff
COP = "waxed_oxidized_cut_copper"
PF, DF = "pale_oak_fence", "dark_oak_fence"
DL = "stripped_dark_oak_log[axis=y]"
REPLANT = [(207, 280), (213, 262)]


def T(w, dx, y, dz, s): w.set(CX + dx, y, CZ + dz, s)
def N(w, dx, y, dz): return w.name(CX + dx, y, CZ + dz)
def D(r): return {(x - CX, z - CZ) for x, z in disc(CX, CZ, r)}
def cheb(p): return max(abs(p[0]), abs(p[1]))
def ntype(F): return (F - 72) % 20 == 0          # True: lands north-west, lift door south


CORE = {(a, b) for a in range(-2, 3) for b in range(-2, 3)}
# flights: direction climbed, cells of step i (two wide)
SIDES = [("east", lambda i: [(-2 + i, -4), (-2 + i, -3)], (-2, -5)), ("south", lambda i: [(3, -2 + i), (4, -2 + i)], (5, -2)),
         ("west", lambda i: [(2 - i, 3), (2 - i, 4)], (2, 5)), ("north", lambda i: [(-4, 2 - i), (-3, 2 - i)], (-5, 2))]
CORNER = [(1, -1), (1, 1), (-1, 1), (-1, -1)]           # landing reached by each flight


def hole(F):
    if F == 72: return set()
    s = SIDES[3] if ntype(F) else SIDES[1]
    return {c for i in range(5) for c in s[1](i)}


# --- shell --------------------------------------------------------------------------------
def ringcols(r, n):
    e = edge8(D(r)); out = set()
    for i in range(n):
        a = 2 * math.pi * i / n
        out.add(min(e, key=lambda p: (round(math.hypot(p[0] - r * math.cos(a), p[1] - r * math.sin(a)), 3), p)))
    return e, out


def wall(w, r, n, y0, y1, body=WALL, kind="window", sill=1, books=False):
    """round wall from y0 to y1 (inclusive) with columns and tall pointed lights"""
    e, cols = ringcols(r, n)
    for p in e:
        near = min(math.hypot(p[0] - c[0], p[1] - c[1]) for c in cols)
        a = math.degrees(math.atan2(p[1], p[0])) % 360; k = int((a / (360 / n)) % n)
        for y in range(y0, y1 + 1):
            if p in cols: b = COL + "[axis=y]" if body == WALL else "polished_diorite"
            elif kind == "blind" or y < y0 + sill or y >= y1 - 1: b = body
            elif near < 1.5 and y >= y1 - 2: b = stair_top(p, cols, body)
            elif books and (k % 2 or books == 'all'): b = "bookshelf" if hsh(p[0], y, p[1]) > .16 else None
            else: b = GL
            if b is None:
                f = ("east" if p[0] < 0 else "west") if abs(p[0]) > abs(p[1]) else ("south" if p[1] < 0 else "north")
                b = f"chiseled_bookshelf[facing={f},slot_0_occupied=true,slot_2_occupied=true,slot_3_occupied=true,slot_5_occupied=true]"
            T(w, p[0], y, p[1], b)


def stair_top(p, cols, body):
    return body


def lancets(w):
    """lit lancet windows between the ribs of the cliff shaft"""
    e, cols = ringcols(8, 12)
    for p in e:
        near = min(math.hypot(p[0] - c[0], p[1] - c[1]) for c in cols)
        if near < 1.5 or cheb(p) < 6: continue
        q = (p[0] - (p[0] > 0) + (p[0] < 0), p[1] - (p[1] > 0) + (p[1] < 0))
        for F in range(82, 122, 10):
            for k in range(3, 8):
                if N(w, p[0], F + k, p[1]) != "calcite": continue
                T(w, p[0], F + k, p[1], "white_stained_glass_pane")
                if N(w, q[0], F + k, q[1]) == "calcite": T(w, q[0], F + k, q[1], "ochre_froglight")


def band(w, r, y, mat=BEAM):
    e = edge8(D(r))
    for a, b in e:
        ew = (a - 1, b) in e and (a + 1, b) in e or ((a - 1, b) in e or (a + 1, b) in e) and abs(b) > abs(a)
        T(w, a, y, b, f"{mat}[axis={'x' if ew else 'z'}]")


def corbel(w, r0, r1, y1, step=2, mat="calcite"):
    """flares the wall outwards going up to y1; ribs of pale oak"""
    n = r1 - r0
    for k in range(n * step):
        y = y1 - k; r = r1 - k // step
        inner = D(r0) if mat != 'calcite' else D(r0 - 1)
        for p in D(r) - inner:
            if True:
                a = (math.atan2(p[1], p[0]) / (2 * math.pi) * 16) % 1
                T(w, p[0], y, p[1], "stripped_pale_oak_log[axis=y]" if min(a, 1 - a) * 2 * math.pi * r / 16 < .7 else mat)


def shell(w):
    rock = np.load(SCRATCH + "/ground.npy")
    # solid plinth and plugged pockets: any covered air within two blocks of the shaft becomes rock
    for a, b in D(R_SHAFT + 3):
        g = int(rock[CX + a - X0, CZ + b - Z0])
        for y in range(56, min(g, 131)):
            n = N(w, a, y, b)
            if is_air(n) or n in ("water", "lava") or n in ("pointed_dripstone",): T(w, a, y, b, "stone")
    for a, b in D(R_SHAFT):
        for y in range(56, 73):
            if y < 72 and (is_air(N(w, a, y, b)) or y > 66): T(w, a, y, b, "calcite" if (a, b) in edge8(D(R_SHAFT)) else "stone")
    # clear the insides
    for y0, y1, r in ((72, 131, 7), (132, 152, 11), (152, 181, 7), (182, 214, 11)):
        for a, b in D(r):
            for y in range(y0, y1 + 1): T(w, a, y, b, "air")
    # lower shaft: pale stone with twelve ribs, dark belts at each floor
    wall(w, 8, 12, 68, 131, "calcite", "blind")
    lights(w)
    for y in (82, 92, 102, 112, 122): band(w, 8, y, "stripped_pale_oak_log")
    for k, r in ((68, 10), (69, 10), (70, 10), (71, 9), (72, 9), (73, 9)):
        for p in D(r) - D(7):
            if p not in D(8) and (r == 10 or True): T(w, p[0], k, p[1], "polished_diorite" if k in (70, 73) else "calcite")
    for p in edge8(D(10)): 
        T(w, p[0], 71, p[1], slab("polished_diorite")) if is_air(N(w, p[0], 71, p[1])) else None
    for p in edge8(D(9)): T(w, p[0], 74, p[1], slab("polished_diorite")) if is_air(N(w, p[0], 74, p[1])) else None
    corbel(w, 8, 12, 131, 3)
    # the house
    for F in (132, 142): wall(w, 12, 16, F + 1, F + 9, sill=1)
    for y in (132, 142, 152): band(w, 12, y)
    # the library shaft
    for F in (152, 162, 172): wall(w, 8, 12, F + 1, F + 9, books=True if F < 172 else "all")
    for y in (162, 172): band(w, 8, y)
    corbel(w, 8, 12, 181, 2, "pale_oak_planks")
    # crown
    wall(w, 12, 16, 183, 191, sill=1); wall(w, 12, 16, 193, 201, sill=2)
    for y in (182, 192, 202): band(w, 12, y)


def lights(w):
    """windows of the cliff stair: a niche beside the middle step of each flight that looks out"""
    pass


def lining(w):
    """closed stair in the cliff: panelled square well inside the round shaft"""
    for a, b in D(7):
        if cheb((a, b)) >= 5:
            for y in range(82, 132):
                T(w, a, y, b, "calcite" if cheb((a, b)) > 5 else
                  "stripped_birch_log[axis=y]" if abs(a) == 5 and abs(b) == 5 else "dark_oak_planks" if (y - 72) % 10 == 0 else "pale_oak_planks")
    ground = np.load(SCRATCH + "/ground.npy")
    for L in range(82, 127, 5):
        f, cells, _ = SIDES[(L - 72) // 5 % 4]; i = 2
        c = cells(i); ox, oz = max(c, key=cheb); ux, uz = (0, -1) if f == "east" else (1, 0) if f == "south" else (0, 1) if f == "west" else (-1, 0)
        px, pz = -uz, ux
        g = int(ground[CX + ux * 9 - X0, CZ + uz * 9 - Z0])
        seat = L + 4
        for s in (-1, 0, 1):
            for d in (5, 6, 7):
                for y in range(seat, seat + 4):
                    T(w, ux * d + px * s, y, uz * d + pz * s, "air" if not (s and y == seat + 3) else "pale_oak_planks")
                T(w, ux * d + px * s, seat - 1, uz * d + pz * s, "birch_planks")
            for y in range(seat, seat + 3):
                if g < seat - 1: T(w, ux * 8 + px * s, y, uz * 8 + pz * s, GL)
        if g < seat - 1:
            T(w, ux * 7 + px, seat, uz * 7 + pz, "white_candle[candles=3,lit=true]"); T(w, ux * 7 - px, seat, uz * 7 - pz, "potted_lily_of_the_valley")
        else:                                       # no view inside the rock: a lit alcove instead
            for s, b in ((-1, "potted_white_tulip"), (0, "decorated_pot"), (1, "potted_allium")): T(w, ux * 7 + px * s, seat, uz * 7 + pz * s, b)
        T(w, ux * 6, seat + 3, uz * 6, "pearlescent_froglight"); T(w, ux * 5, seat + 3, uz * 5, stair("pale_oak", {(0, -1): "north", (1, 0): "east", (0, 1): "south", (-1, 0): "west"}[(ux, uz)], True))


# --- stairs, lift core, floors ----------------------------------------------------------------
def core(w):
    for a, b in CORE:
        for y in range(71, 199):
            if cheb((a, b)) < 2: T(w, a, y, b, "air" if 71 < y < 197 else "stone")
            elif abs(a) == 2 and abs(b) == 2: T(w, a, y, b, "stripped_birch_log[axis=y]")
            elif (y - 72) % 10 == 0: T(w, a, y, b, "dark_oak_planks")
            elif abs(a) == 2 and b == 0 and (y - 72) % 10 in (3, 4, 5, 6): T(w, a, y, b, "white_stained_glass")
            elif (a == 0 or b == 0) and (y - 72) % 10 == 8: T(w, a, y, b, "pearlescent_froglight")
            else: T(w, a, y, b, "pale_oak_planks")
    for a, b in CORE: T(w, a, 198, b, "dark_oak_slab" if cheb((a, b)) == 2 else "pale_oak_planks")
    for F in FLOORS:
        s = 1 if ntype(F) else -1; f = "south" if s > 0 else "north"
        for k, h in ((1, "lower"), (2, "upper")): T(w, 0, F + k, 2 * s, f"iron_door[facing={OPP[f]},half={h},hinge=left]")
        T(w, 0, F + 3, 2 * s, "gold_block")
    # the cabin, parked at the garden floor
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            T(w, a, 72, b, "pale_oak_planks" if a or b else "dark_oak_planks")
            T(w, a, 75, b, "dark_oak_planks" if a or b else "pearlescent_froglight")
            if a:
                for y in (73, 74): T(w, a, y, b, "stripped_birch_log[axis=y]" if b else "air")
    T(w, 0, 71, 0, "stone")


def flights(w):
    for L in range(72, 192, 5):
        f, cells, _ = SIDES[(L - 72) // 5 % 4]; closed = L in LINED and L + 5 < 132 or L == 127 or L == 77 and False
        out = {"east": (0, -1), "south": (1, 0), "west": (0, 1), "north": (-1, 0)}[f]
        for i in range(5):
            for c in cells(i):
                T(w, c[0], L + 1 + i, c[1], stair("birch", f))
                T(w, c[0], L + i, c[1], stair("dark_oak", OPP[f], True) if i or True else "")
                for y in range(L + 2 + i, L + 5 + i): T(w, c[0], y, c[1], "air")
            if not (82 <= L < 132):
                o = max(cells(i), key=cheb); s = (o[0] + out[0], o[1] + out[1])
                T(w, s[0], L + 1 + i, s[1], "pale_oak_planks"); T(w, s[0], L + 2 + i, s[1], PF)
                if L + i > 72: T(w, s[0], L + i, s[1], stair("dark_oak", OPP[f], True))
        qx, qz = CORNER[(L - 72) // 5 % 4]
        lvl = L + 5
        for a in (3, 4):
            for b in (3, 4): T(w, a * qx, lvl, b * qz, "birch_planks" if a == b else "pale_oak_planks")
        if (lvl - 72) % 10 and not (82 <= lvl < 132):           # half landing in an open room
            for a, b in ((5, 3), (5, 4), (5, 5), (4, 5), (3, 5)):
                T(w, a * qx, lvl, b * qz, "dark_oak_planks"); T(w, a * qx, lvl + 1, b * qz, PF)
            T(w, 5 * qx, lvl + 1, 5 * qz, DL); T(w, 5 * qx, lvl + 2, 5 * qz, "lantern")
            if FLOORS[lvl - 5] > 7:
                for y in range(lvl - 4, lvl): T(w, 5 * qx, y, 5 * qz, DL)
            T(w, 4 * qx, lvl - 1, 4 * qz, "lantern[hanging=true]")
            for a, b in ((3, 3), (3, 4), (4, 3)): T(w, a * qx, lvl - 1, b * qz, slab("dark_oak", True))


def floors(w):
    fld = {72: star8, 132: star8, 142: lambda x, z: parquet("birch_planks", "stripped_birch_log[axis=x]")(x, z), 152: birch_floor, 162: compass, 172: birch_floor, 182: heavens, 192: parquet("pale_oak_planks", "birch_planks")}
    for F, r in FLOORS.items():
        h = hole(F)
        for p in D(r):
            if p in CORE or p in h: continue
            T(w, p[0], F, p[1], "dark_oak_planks" if p in edge8(D(r)) else fld[F](CX + p[0], CZ + p[1]))
        if not h: continue
        # rail round the stairwell
        for a, b in h:
            o = (a + (1 if a > 2 else -1 if a < -2 else 0), b)
            if cheb(o) == 5: T(w, o[0], F, o[1], "dark_oak_planks"); T(w, o[0], F + 1, o[1], PF)
        for a in ((-4, -3) if ntype(F) else (3, 4)):
            T(w, a, F + 1, 3 if ntype(F) else -3, PF)
        q = (-5, 3) if ntype(F) else (5, -3)
        T(w, q[0], F + 1, q[1], DL); T(w, q[0], F + 2, q[1], "lantern")


def star8(x, z):
    r = math.hypot(x - CX, z - CZ); a = math.degrees(math.atan2(z - CZ, x - CX)) % 45; k = min(a, 45 - a)
    return "dark_oak_planks" if 9.4 < r < 10.4 or 5.4 < r < 5.9 else "pale_oak_planks" if k < (10 - r) * 3 else "birch_planks"


def compass(x, z):
    a, b = abs(x - CX), abs(z - CZ)
    return "dark_oak_planks" if min(a, b) == 0 else "pale_oak_planks" if a == b else "birch_planks"


def heavens(x, z):
    """night-blue floor with inlaid stars"""
    if hsh(x, 5, z) < .07: return "sea_lantern"
    r = math.hypot(x - CX, z - CZ)
    return "gold_block" if (x - CX, z - CZ) in ((7, -7), (-7, 7), (7, 7), (-7, -7)) else "blue_terracotta" if 7.4 < r < 8.5 else "black_concrete" if hsh(x, 1, z) < .35 else "blue_concrete"


# --- outside pieces ---------------------------------------------------------------------------------
def deck(w, r0, r1, y, gate=lambda a, b: False, dusk=False):
    m = D(r1) - D(r0); e = edge8(D(r1))
    for a, b in m: 
        T(w, a, y, b, "dark_oak_planks" if (a, b) in e else birch_floor(a + 200, b + 200))
        for k in range(1, 4): T(w, a, y + k, b, "air")
        T(w, a, y - 1, b, slab("dark_oak", True) if (a, b) in e else "air") if y != 132 else None
    n = 16
    for a, b in e:
        if gate(a, b): continue
        t = (math.atan2(b, a) / (2 * math.pi) * n + .5) % 1; post = min(t, 1 - t) * 2 * math.pi * r1 / n < .5
        if post and dusk:
            T(w, a, y + 1, b, DL); T(w, a, y + 2, b, "redstone_lamp"); T(w, a, y + 3, b, "daylight_detector[inverted=true]")
        elif post: T(w, a, y + 1, b, DL); T(w, a, y + 2, b, "lantern")
        else: T(w, a, y + 1, b, PF)
    for i in range(n):            # curled brackets
        a = 2 * math.pi * i / n
        for k, q in ((1, r1 - .6), (2, r1 - 1.4), (3, r1 - 2.2)):
            p = (round(q * math.cos(a)), round(q * math.sin(a)))
            if p not in D(r0): T(w, p[0], y - k, p[1], "pale_oak_planks")
        p = (round((r1 - 1) * math.cos(a + .2)), round((r1 - 1) * math.sin(a + .2)))
        if i % 2 == 0 and p not in D(r0) and N(w, p[0], y - 1, p[1]) == "air": T(w, p[0], y - 1, p[1], "lantern[hanging=true]")


def doors(w):
    # rim doors west and east, bridge door north, crown doors on four sides, garden door north
    for F, spots in ((132, ("west", "east")), (142, ("north", "west", "east")), (182, tuple(DIR)), (72, ("north",))):
        r = 8 if F == 72 else 12
        for f in spots:
            dx, dz = DIR[f]; px, pz = abs(dz), abs(dx)
            for s in (-2, -1, 0, 1, 2):
                a, b = dx * r + px * s, dz * r + pz * s
                for y in range(F + 1, F + 6):
                    T(w, a, y, b, COL + "[axis=y]" if abs(s) == 2 else "air")
                T(w, a, F, b, "dark_oak_planks"); T(w, a, F + 6, b, "dark_oak_planks")
                if abs(s) == 1:
                    inw = {(1, 0): ("west", "east"), (0, 1): ("north", "south")}[(px, pz)][0 if s < 0 else 1]
                    T(w, a, F + 5, b, stair("pale_oak", inw, True))
            T(w, dx * r, F + 5, dz * r, "lantern[hanging=true]")


def ribs_and_green(w):
    """raised ribs down the cliff shaft, and climbing azalea round its foot"""
    for i in range(8):
        a = math.pi * (2 * i + 1) / 8; p = (round(9 * math.cos(a)), round(9 * math.sin(a)))
        for y in range(74, 128):
            if is_air(N(w, p[0], y, p[1])): T(w, p[0], y, p[1], "stripped_pale_oak_log[axis=y]")
        for y in (82, 92, 102, 112, 122):
            if N(w, p[0], y, p[1]).startswith("stripped_pale"): T(w, p[0], y, p[1], "stripped_birch_log[axis=y]")
    for a, b in edge8(D(9)):
        top = 76 + int(18 * fb(a, b))
        for y in range(74, top):
            if is_air(N(w, a, y, b)) and not (abs(a) < 4 and b < 0) and hsh(a, y, b, 4) < .72 and N(w, a - (a > 0) + (a < 0), y, b - (b > 0) + (b < 0)) not in ("air",):
                T(w, a, y, b, ("flowering_azalea_leaves" if hsh(a, y, b, 9) < .35 else "azalea_leaves") + "[persistent=true]")


def fb(a, b): return .5 + .5 * math.sin(3 * math.atan2(b, a) + 1.3) * math.cos(1.7 * math.atan2(b, a))


def perimeter(w, F, r, plants, seats=True, skip=lambda a, b: False):
    """built-in furniture under the windows: a lit pedestal by each column, seats between"""
    e, cols = ringcols(r + 1, 16); inner = edge8(D(r))
    for a, b in sorted(inner):
        if min(abs(a), abs(b)) <= 2 or skip(a, b) or N(w, a, F + 1, b) != "air" or N(w, a, F + 2, b) != "air" or cheb((a, b)) <= 5: continue
        near = min(math.hypot(a - c[0], b - c[1]) for c in cols)
        k = hsh(a, F, b)
        if near <= 1.05:
            T(w, a, F + 1, b, "stripped_dark_oak_log[axis=y]"); T(w, a, F + 2, b, "lantern" if (a + b) % 2 else plants[int(k * len(plants))])
        elif seats and (a + dirsign(a), b) in e or (a, b + dirsign(b)) in e:
            f = ("east" if a > 0 else "west") if abs(a) > abs(b) else ("south" if b > 0 else "north")
            T(w, a, F + 1, b, stair("pale_oak", f))


def dirsign(v): return (v > 0) - (v < 0)


def porch(w):
    """garden porch: a pillared landing at y 72, z 249..253"""
    for x in range(-3, 4):
        for z in range(-13, -8):
            a, b = CX + x, CZ + z
            w.set(a, 72, b, "dark_oak_planks" if abs(x) == 3 or z == -13 else birch_floor(a, b))
            for y in range(71, 56, -1):
                if is_air(w.name(a, y, b)) or w.name(a, y, b) in ("grass_block",): w.set(a, y, b, "calcite" if abs(x) == 3 or z == -13 else "stone")
                else: break
            for y in range(73, 80): 
                if (x, z) not in D(8) and (z <= -10 or abs(x) <= 2): w.set(a, y, b, "air")
    for x in (-3, 3):
        for z in (-13, -10):
            for y in range(73, 77): w.set(CX + x, y, CZ + z, COL + "[axis=y]")
        for z in (-12, -11): w.set(CX + x, 73, CZ + z, PF); w.set(CX + x, 76, CZ + z, stair("pale_oak", "north" if z == -12 else "south", True))
    for x in range(-4, 5):
        for z in range(-14, -8):
            h = 4 - abs(x)
            if h < 0: continue
            y = 77 + h
            if (x, z) in D(8): continue
            w.set(CX + x, y, CZ + z, stair("pale_oak" if z == -14 else "dark_oak", "east" if x < 0 else "west") if x else slab("pale_oak" if z == -14 else "dark_oak"))
            if h: w.set(CX + x, y - 1, CZ + z, ("pale_oak" if z == -14 else "dark_oak") + "_planks") if h > 0 else None
            if z == -13:
                for q in range(77, y - 1): w.set(CX + x, q, CZ + z, "white_stained_glass" if abs(x) < 2 else "pale_oak_planks")
    for x in (-2, 2): w.set(CX + x, 76, CZ - 13, stair("pale_oak", "west" if x < 0 else "east", True))
    for z in (-11,): w.set(CX, 79, CZ + z, "iron_chain[axis=y]"); w.set(CX, 78, CZ + z, "iron_chain[axis=y]"); w.set(CX, 77, CZ + z, "lantern[hanging=true]")
    for x in (-2, 2): w.set(CX + x, 73, CZ - 10, "potted_flowering_azalea_bush")


def roofs(w):
    # skirt over the house
    m = {(CX + a, CZ + b) for a, b in D(14) - D(8)}
    d = {p: 14.35 - math.hypot(p[0] - CX, p[1] - CZ) for p in m}
    prof = [1, 2, 4, 6, 9, 12, 14]
    for (x, z), q in d.items():
        k = min(int(q), 6); h = prof[k]; p = prof[k - 1] if k else 0; mt = "pale_oak" if k == 0 else "dark_oak"
        w.set(x, 152, z, "pale_oak_planks") if (x - CX, z - CZ) in D(11) else None
        for y in range(0, (h + 1) // 2): w.set(x, 153 + y, z, mt + "_planks")
        w.set(x, 153 + (h - 1) // 2, z, slab(mt) if h % 2 else mt + "_planks")
    for i in range(12):                      # lanterns along the skirt and the crown's foot
        a = 2 * math.pi * (i + .5) / 12; q = (round(11 * math.cos(a)), round(11 * math.sin(a)))
        y = next(y for y in range(162, 151, -1) if N(w, q[0], y, q[1]) != "air")
        if parse(w.get(CX + q[0], y, CZ + q[1]))[1].get("type") == "bottom": T(w, q[0], y, q[1], "dark_oak_planks")
        T(w, q[0], y + 1, q[1], "lantern")
    # crown: eave, ribbed copper dome, open lantern, spire
    for a, b in D(14) - D(11): T(w, a, 203, b, slab("pale_oak") if (a, b) in edge8(D(14)) else "pale_oak_planks")
    for a, b in D(13) - D(11): T(w, a, 204, b, "dark_oak_slab")
    dome(w, CX, CZ, 12.3, 204, 14, rib="stripped_pale_oak_log", ribs=12, power=2.2, thick=1.4)
    for a, b in D(2): T(w, a, 218, b, "stripped_pale_oak_log[axis=y]"); T(w, a, 217, b, "air")
    for a, b in D(3): T(w, a, 219, b, "dark_oak_slab" if cheb((a, b)) > 2 else "pale_oak_planks")
    for i in range(8):
        a, b = round(2 * math.cos(i * math.pi / 4)), round(2 * math.sin(i * math.pi / 4))
        for y in range(220, 224): T(w, a, y, b, "stripped_birch_log[axis=y]" if i % 2 else PF)
    for y in (220, 221, 222): T(w, 0, y, 0, "ochre_froglight")
    spire(w, CX, CZ, 3.6, 224, 13, curve=1.7, tip=5)
    from lodge import gable
    for f, (a, b) in DIR.items(): gable(w, CX + 12 * a, CZ + 12 * b, f, 3, 203, 3, mat="dark_oak")
    for f, (a, b) in DIR.items(): T(w, 4 * a, 230, 4 * b, "light[level=12]")
    # four little pinnacles on the eave
    for a, b in ((9, 9), (-9, 9), (9, -9), (-9, -9)):
        for y in range(204, 208): T(w, a, y, b, "stripped_birch_log[axis=y]")
        T(w, a, 208, b, COP); T(w, a, 209, b, PF); T(w, a, 210, b, "end_rod")


# --- the bridge -----------------------------------------------------------------------------------------
Z_A, Z_B = 134, 247


def hb(z): return min(16, min(z - Z_A, Z_B - z) // 3)       # height of the walk above y 143, in half blocks


def bridge(w):
    def clear(x, y, z):
        if y > 142 and w.name(x, y, z) != "air": w.set(x, y, z, "air")
    mid = disc(187, 190, 5) | disc(187, 191, 5)
    cells = {(x, z) for z in range(Z_A, Z_B + 1) for x in range(185, 190)} | mid
    for x, z in cells:
        h = 16 if (x, z) in mid else hb(z); ed = (x in (185, 189)) and (x, z) not in mid or (x, z) in edge8(mid) and x not in (186, 187, 188)
        base = 142 + h // 2
        for y in range(base + 1, base + 5): clear(x, y, z)
        if ed:
            y = base + h % 2; w.set(x, y, z, "pale_oak_planks"); w.set(x, y - 1, z, slab("dark_oak", True))
            w.set(x, y + 1, z, PF)
        elif h % 2: w.set(x, base, z, slab("dark_oak", True)); w.set(x, base + 1, z, slab("birch"))
        else: w.set(x, base, z, "stripped_birch_log[axis=x]" if (z - Z_A) % 9 == 4 else "birch_planks" if x != 187 else "pale_oak_planks")
    for z in range(Z_A + 4, Z_B, 8):
        for x in (185, 189):
            if (x, z) in mid: continue
            y = 142 + hb(z) // 2 + hb(z) % 2
            w.set(x, y + 1, z, DL); w.set(x, y + 2, z, "lantern")
    # twin ribs: a shallow parabola from cliff to tower, tied by spandrel posts
    def ay(z): return 147.4 - 35.5 * ((z - 190.5) / 57) ** 2
    for z in range(128, 256):
        lo, hi = sorted((ay(z), ay(z + (1 if z < 190.5 else -1))))
        for x in (185, 189):
            if (x - CX, z - CZ) in D(8): continue
            y0, y1 = math.floor(ay(z)), max(math.floor(hi) , math.floor(ay(z)) + 1)
            for y in range(y0, y1 + 1 if hi - lo > 1 else y0 + 1):
                if is_air(w.name(x, y, z)): w.set(x, y, z, "pale_oak_planks")
            if is_air(w.name(x, y0 - 1, z)): w.set(x, y0 - 1, z, stair("pale_oak", "north" if z < 190.5 else "south", True) if hi - lo > .5 else slab("pale_oak", True))
    for z in list(range(Z_A + 4, Z_B, 8)):
        top = 142 + hb(z) // 2 + hb(z) % 2 - 2
        for x in (185, 189):
            for y in range(math.floor(ay(z)) + 1, top + 2):
                if is_air(w.name(x, y, z)) or w.name(x, y, z).endswith("_slab"): w.set(x, y, z, "stripped_pale_oak_log[axis=y]")
            for s, f in ((-1, "south"), (1, "north")):
                if top - math.floor(ay(z)) > 5 and is_air(w.name(x, top, z + s)): w.set(x, top, z + s, stair("pale_oak", f, True))
        y = math.floor(ay(z))
        if top - y > 3:
            for x in (186, 187, 188): w.set(x, y, z, "dark_oak_planks")
            w.set(187, y - 1, z, "lantern[hanging=true]")
    pavilion(w)


def pavilion(w):
    m = disc(187, 190, 5) | disc(187, 191, 5); F = 150
    posts = [(183, 187), (191, 187), (183, 194), (191, 194), (184, 186), (190, 186), (184, 195), (190, 195)][:0]
    e = edge8(m)
    for x, z in e:
        if x in (186, 187, 188): continue
        a = (math.degrees(math.atan2(z - 190.5, x - 187.0)) + 360) % 360
        if min(abs((a - t + 180) % 360 - 180) for t in (22, 67, 113, 158, 202, 247, 293, 338)) < 5.5: posts.append((x, z))
    for x, z in posts:
        for y in range(F + 1, F + 6): w.set(x, y, z, "stripped_birch_log[axis=y]")
    for x, z in e: w.set(x, F + 6, z, "stripped_dark_oak_log[axis=x]" if abs(z - 190.5) > abs(x - 187) else "stripped_dark_oak_log[axis=z]")
    for x, z in e:
        if (x, z) in posts: continue
        q = min(posts, key=lambda p: math.hypot(p[0] - x, p[1] - z))
        if math.hypot(q[0] - x, q[1] - z) < 1.5:
            f = ("east" if q[0] > x else "west") if abs(q[0] - x) >= abs(q[1] - z) else ("south" if q[1] > z else "north")
            w.set(x, F + 5, z, stair("pale_oak", f, True))
    prof = [6.2, 5.0, 4.3, 3.7, 3.1, 2.5, 1.9, 1.4, .9]
    for k, r in enumerate(prof):
        for x, z in disc(187, 190, r) | disc(187, 191, r):
            if k < 3 and (x, z) in disc(187, 190, prof[k + 1] - 1) & disc(187, 191, prof[k + 1] - 1): continue
            w.set(x, F + 7 + k, z, slab("pale_oak") if k == 0 else COP)
    for z in (190, 191): w.set(187, F + 16, z, COP); w.set(187, F + 17, z, "end_rod" if z == 190 else "end_rod")
    for x in (184, 190):
        for z in (188, 193): w.set(x, 148, z, "lantern[hanging=true]") if w.name(x, 149, z) != "air" else None
    for x in (185, 189):
        for z in range(186, 196):
            if w.name(x, 148, z) == "air" and w.name(x, 147, z) != "air": w.set(x, 148, z, slab("pale_oak"))
    # hanging light, benches and planters off the walking line
    for z in (190, 191):
        w.set(187, F + 8, z, "pearlescent_froglight"); w.set(187, F + 7, z, "iron_chain[axis=y]"); w.set(187, F + 6, z, "lantern[hanging=true]")
    for x, f in ((183, "west"), (191, "east")):
        for z in (189, 190, 191, 192): w.set(x, F + 1, z, stair("pale_oak", f))
    for x in (184, 190):
        for z in (187, 194): w.set(x, F + 1, z, "potted_cherry_sapling")


# --- furniture ---------------------------------------------------------------------------------------------
def seat(w, dx, y, dz, back, m="dark_oak"): T(w, dx, y, dz, stair(m, back))


def table(w, dx, y, dz, leg=DF, top="pale_oak_pressure_plate"): T(w, dx, y, dz, leg); T(w, dx, y + 1, dz, top)


def chandelier(w, dx, top, dz, drop, mat="lantern[hanging=true]"):
    for k in range(drop): T(w, dx, top - k, dz, "iron_chain[axis=y]")
    y = top - drop
    T(w, dx, y, dz, "stripped_dark_oak_log[axis=y]"); T(w, dx, y - 1, dz, mat)
    for f, (a, b) in DIR.items():
        T(w, dx + a, y, dz + b, DF); T(w, dx + a, y + 1, dz + b, "white_candle[candles=4,lit=true]"); T(w, dx + a, y - 1, dz + b, mat)


def shelf(w, dx, y, dz, f, m="pale_oak"): T(w, dx, y, dz, f"{m}_shelf[facing={f}]")


def golem(w, dx, y, dz, f, pose="standing", ox=""): T(w, dx, y, dz, f"waxed_{ox}copper_golem_statue[facing={f},copper_golem_pose={pose}]")


def rugs(w, cells, y, a, b=None):
    c = set(cells)
    for x, z in cells:
        rim = any((x + i, z + j) not in c for i, j in DIR.values())
        T(w, x, y, z, (a if rim or b is None else b) + "_carpet")


def books(f, s="101101"): return f"chiseled_bookshelf[facing={f}," + ",".join(f"slot_{i}_occupied={'true' if c == '1' else 'false'}" for i, c in enumerate(s)) + "]"


def furnish(w):
    garden_hall(w); rim_hall(w); bridge_hall(w); library(w); observatory(w); suite(w)
    perimeter(w, 132, 11, ["potted_fern", "potted_oak_sapling", "decorated_pot", "potted_azure_bluet"], skip=lambda a, b: b > 6 or (b < -9 and abs(a) < 5))
    perimeter(w, 142, 11, ["potted_white_tulip", "potted_allium", "potted_cherry_sapling"])
    perimeter(w, 182, 11, ["potted_blue_orchid", "blue_candle[candles=4,lit=true]", "potted_open_eyeblossom"], skip=lambda a, b: a > 4 and b < -3)
    perimeter(w, 192, 11, ["potted_white_tulip", "white_candle[candles=4,lit=true]", "potted_lily_of_the_valley"], seats=False)


def garden_hall(w):
    y = 73
    for a, b, f in ((6, -2, "west"), (6, 2, "west"), (-6, 3, "east")): golem(w, a, y, b, f, "standing", "oxidized_")
    for b in (-1, 0, 1): T(w, 7, y, b, stair("pale_oak", "east"))
    for b in (-1, 1): T(w, -7, y, b, "potted_flowering_azalea_bush"); 
    T(w, -7, y, 0, "decorated_pot")
    for a, b in ((5, 5), (-5, 5), (5, -5), (-5, -5)): T(w, a, 81, b, "iron_chain[axis=y]"); T(w, a, 80, b, "iron_chain[axis=y]"); T(w, a, 79, b, "lantern[hanging=true]")
    for a in (-2, 2): T(w, a, y, 7, "barrel[facing=up]"); T(w, a, y + 1, 7, "white_candle[candles=4,lit=true]")
    for a in (-1, 0, 1): shelf(w, a, y + 2, 7, "north"); T(w, a, y, 7, "azalea" if a else "flowering_azalea")
    for a in (-1, 0, 1): rugs(w, [(a, 5), (a, 6)], y, "white", "light_gray")


def rim_hall(w):
    y = 133
    # reception between lift and hidden door
    rugs(w, [(a, b) for a in range(-2, 3) for b in (5, 6)], y, "green", "white")
    # hearth on the north side, a safe campfire in a stone surround
    for a in range(-3, 4):
        for k in range(0, 9):
            if abs(a) <= 1 and k in (0, 1, 2): continue
            if abs(a) == 3 and k > 3: continue
            if abs(a) <= 2 or k < 3: T(w, a, y + k, -11, "polished_diorite" if (a + k) % 3 else "calcite") if (a, -11) in D(11) else None
        if abs(a) <= 1: T(w, a, y, -11, "campfire[lit=true]"); T(w, a, y + 1, -11, "air"); T(w, a, y + 2, -11, "air")
    for a in range(-3, 4): T(w, a, y + 3, -10, slab("smooth_quartz", True))
    for a in (-1, 0, 1): T(w, a, y - 1, -10, "polished_diorite"); T(w, a, y - 1, -11, "stone")
    for a, b in ((-3, "white_candle[candles=3,lit=true]"), (3, "white_candle[candles=3,lit=true]"), (0, "potted_white_tulip"), (-1, "lantern"), (1, "lantern")): T(w, a, y + 4, -10, b)
    golem(w, -2, y + 4, -10, "south", "sitting"); golem(w, 2, y + 4, -10, "south", "star")
    for a in (-4, 4): 
        for b in (-9, -8): seat(w, a, y, b, "west" if a < 0 else "east")
    rugs(w, [(a, b) for a in range(-3, 4) for b in (-9, -8, -7)], y, "light_gray", "white")
    table(w, 0, y, -8, "decorated_pot" if False else DF)
    T(w, 0, y + 1, -8, "potted_white_tulip")
    for s in (-1, 1):               # two sitting groups on the diagonals
        cx = 7 * s
        rugs(w, [(cx + i, -7 + j) for i in (-1, 0, 1) for j in (-1, 0, 1)], y, "green", "white")
        T(w, cx, y, -7, "dark_oak_slab[type=top]"); T(w, cx, y + 1, -7, "white_candle[candles=4,lit=true]" if s > 0 else "potted_cherry_sapling")
        seat(w, cx - s, y, -7, "east" if s < 0 else "west", "pale_oak"); seat(w, cx, y, -6, "south", "pale_oak")
    for a in (-8, 8): shelf(w, a, y + 1, 6, "north"); shelf(w, a, y + 2, 6, "north")
    # cloak and trophy walls beside the rim doors
    for s, f in ((-1, "east"), (1, "west")):
        for b in (-4, 4):
            T(w, 10 * s, y, b, "barrel[facing=up]"); T(w, 10 * s, y + 1, b, "potted_white_tulip")
        for b in (-6, 6): golem(w, 9 * s, y, b, f, "running" if b > 0 else "standing", "weathered_")
        for b in (-1, 0, 1): rugs(w, [(s * k, b) for k in range(7, 12)], y, "brown" if b else "white")
        T(w, 8 * s, y, 7 , "dark_oak_fence"); T(w, 8 * s, y + 1, 7, "potted_cherry_sapling")
    for a, b in ((8, 0), (-8, 0), (0, -8)): chandelier(w, a, 141, b, 3)
    for a, b in ((7, 7), (-7, 7)): T(w, a, 141, b, "iron_chain[axis=y]"); T(w, a, 140, b, "lantern[hanging=true]")
    treasury(w)
    for a in (-4, 4): T(w, a, y + 3, 7, "pearlescent_froglight")


def treasury(w):
    """bookcase wall across the south side with a hidden piston door on the lift axis.
    lever -> planks -> wall torch (off when the lever is on) -> two sticky pistons."""
    y = 133
    for a in range(-9, 10):
        if (a, 7) in D(11):
            for k in range(9): T(w, a, y + k, 7, "dark_oak_planks" if k in (4, 8) else "stripped_birch_log[axis=y]" if a in (-6, -2, 2, 6) else books("north", "110111") if (a * 5 + k * 3) % 7 == 0 else "bookshelf")
        if (a, 8) in D(11):
            for k in range(9): T(w, a, y + k, 8, "pale_oak_planks")
    for k in (0, 1): T(w, 0, y + k, 7, "air"); T(w, 0, y + k, 8, "air")
    T(w, 0, y + 2, 7, stair("dark_oak", "south", True))
    # mechanism, all in the plane dz = 8
    T(w, -4, y, 8, "pale_oak_planks"); T(w, -4, y + 1, 8, "pale_oak_planks")
    T(w, -3, y, 8, "redstone_wall_torch[facing=east,lit=true]"); T(w, -3, y + 1, 8, "pale_oak_planks")
    for k in (0, 1):
        T(w, -2, y + k, 8, "sticky_piston[facing=east,extended=false]"); T(w, -1, y + k, 8, "bookshelf")
    # reading nook that hides the lever: an open cell in the bookcase
    T(w, -4, y, 7, "lever[face=wall,facing=north,powered=false]")
    T(w, -4, y, 9, "stone_button[face=wall,facing=south]")          # way out from inside
    # the vault itself
    for a in range(-6, 7):
        for b in (9, 10, 11):
            if (a, b) not in D(11): continue
            for k in range(0, 9):
                if (a, b) == (-4, 9) and k == 0: continue
                T(w, a, y + k, b, "air" if k < 4 else "dark_oak_planks" if k == 4 else "pale_oak_planks")
            T(w, a, y - 1, b, "blue_terracotta" if (a + b) % 2 else "black_concrete")
    for a, b in edge8(D(12)):                      # no window gives it away
        if b >= 9:
            for k in range(0, 9): T(w, a, y + k, b, "pale_oak_planks" if (a, b) not in ringcols(12, 16)[1] else COL + "[axis=y]")
    for a in (-3, 3): T(w, a, y, 10, "gold_block"); T(w, a, y + 1, 10, "amethyst_cluster[facing=up]")
    for a in (-1, 1): T(w, a, y, 11, "barrel[facing=north]"); T(w, a, y + 1, 11, "white_candle[candles=4,lit=true]")
    T(w, 0, y, 11, "chest[facing=north]"); T(w, 5, y, 9, "emerald_block"); T(w, 5, y + 1, 9, "lantern"); T(w, -5, y, 9, "lapis_block"); T(w, -5, y + 1, 9, "lantern")
    for a in (-2, 2): T(w, a, y + 4, 10, "pearlescent_froglight")
    for a in (-3, -2, -1):
        for k in (0, 1): T(w, a, y + k, 9, "dark_oak_planks")       # panelling over the works


def bridge_hall(w):
    y = 143
    # arrival chime: plates on the bridge axis -> dust -> four gold-bell note blocks, two ticks apart
    for a in range(-1, 9):
        if (a, -8) in D(11): T(w, a, 141, -8, "pale_oak_planks"); T(w, a, 140, -8, "pale_oak_planks")
    for a in (-1, 0, 1):
        T(w, a, 142, -8, "dark_oak_planks"); T(w, a, 143, -8, "pale_oak_pressure_plate"); T(w, a, 141, -8, "redstone_wire[east=side,west=side]")
    for i, a in enumerate((2, 4, 6)):
        T(w, a, 141, -8, "repeater[facing=west,delay=2]"); T(w, a + 1, 141, -8, "redstone_wire[east=side,west=side]")
    for a, nt in ((0, 6), (3, 10), (5, 13), (7, 18)):
        T(w, a, 140, -7, f"note_block[instrument=bell,note={nt}]"); T(w, a, 141, -7, "air"); T(w, a, 139, -7, "gold_block"); T(w, a, 138, -7, "lantern[hanging=true]")
    # west: tea corner; east: music corner; south: long window seat
    rugs(w, [(a, b) for a in (-9, -8, -7) for b in range(-3, 4)], y, "light_gray", "white")
    for b in (-3, 3): seat(w, -8, y, b, "north" if b < 0 else "south", "pale_oak")
    for b in (-1, 1): T(w, -8, y, b, "dark_oak_slab[type=top]")
    T(w, -8, y, 0, "dark_oak_slab[type=top]"); T(w, -8, y + 1, 0, "flower_pot"); T(w, -8, y + 1, -1, "white_candle[candles=3,lit=true]"); T(w, -8, y + 1, 1, "cake")
    for b in (-6, 6): T(w, -9, y, b, "barrel[facing=up]"); T(w, -9, y + 1, b, "potted_flowering_azalea_bush")
    T(w, -7, y, 7, "smoker[facing=east]") ; T(w, -8, y, 6, "water_cauldron[level=3]"); shelf(w, -8, y + 2, 7, "east") if False else None
    # grand harp and jukebox
    for k, hgt in enumerate((5, 4, 4, 3, 3)):
        b = -2 + k
        T(w, 9, y, b, "stripped_dark_oak_log[axis=z]")
        for q in range(1, hgt): T(w, 9, y + q, b, "iron_chain[axis=y]" if 0 < k else "stripped_birch_log[axis=y]")
        T(w, 9, y + hgt, b, slab("birch") if k else "gold_block")
    seat(w, 7, y, 0, "west", "pale_oak"); T(w, 9, y, 5, "jukebox"); T(w, 9, y, -5, "note_block"); T(w, 9, y + 1, 5, "lantern"); T(w, 9, y + 1, -5, "potted_allium")
    rugs(w, [(a, b) for a in (7, 8) for b in range(-2, 4) if (a, b) != (7, 0)], y, "light_blue", "white")
    for a in range(-4, 5): 
        if (a, 10) in D(11): T(w, a, y, 10, stair("pale_oak", "south"))
    for a in (-2, 2): table(w, a, y, 8, DF); T(w, a, y + 1, 8, "white_candle[candles=4,lit=true]"); 
    for a in (-5, 5): golem(w, a, y, 9, "north", "sitting", "exposed_")
    for a, b in ((-8, 0), (8, 0), (0, 8)): chandelier(w, a, 151, b, 3)
    for a, b in ((-6, -8), (6, -8), (-7, 7), (7, 7)): T(w, a, 151, b, "iron_chain[axis=y]"); T(w, a, 150, b, "iron_chain[axis=y]"); T(w, a, 149, b, "lantern[hanging=true]")
    for a in (-4, 4): T(w, a, y, -9, "flowering_azalea") if (a, -9) in D(11) else None


def library(w):
    for F in (152, 162, 172):
        y = F + 1
        inner = D(7)
        for a, b in ((7, 0), (-7, 0), (0, 7), (0, -7)):          # hanging lights on four sides
            T(w, a, F + 9, b, "iron_chain[axis=y]"); T(w, a, F + 8, b, "iron_chain[axis=y]"); T(w, a, F + 7, b, "lantern[hanging=true]")
        for a, b in ((5, 5), (-5, 5), (5, -5), (-5, -5)):
            if N(w, a, F + 9, b) == "air": T(w, a, F + 9, b, "lantern[hanging=true]")
    # 152: lending desk; 162: atlas room; 172: quiet study
    y = 153
    T(w, 7, y, 1, "lectern[facing=west]"); T(w, 7, y, -1, "barrel[facing=up]"); T(w, 7, y + 1, -1, "white_candle[candles=4,lit=true]")
    T(w, 1, y, 7, "potted_cherry_sapling"); golem(w, -1, y, 7, "north", "sitting")
    T(w, -7, y, 1, "decorated_pot"); T(w, -1, y, -7, stair("pale_oak", "north")); T(w, 1, y, -7, stair("pale_oak", "north"))
    y = 163
    T(w, 7, y, 0, "cartography_table"); T(w, 7, y, 1, "potted_blue_orchid"); T(w, -7, y, 0, "lodestone"); T(w, -7, y + 1, 0, "lantern")
    golem(w, 0, y, 7, "north", "star", "weathered_"); T(w, 1, y, 7, stair("dark_oak", "south")); T(w, -1, y, 7, stair("dark_oak", "south")); T(w, -1, y, -7, "potted_azalea_bush")
    y = 173
    T(w, 7, y, 0, "enchanting_table"); T(w, 0, y, -7, stair("pale_oak", "north")); T(w, 1, y, -7, stair("pale_oak", "north")); T(w, -1, y, -7, "white_candle[candles=4,lit=true]")
    T(w, -7, y, 0, "lectern[facing=east]"); T(w, -7, y, 1, "white_candle[candles=4,lit=true]"); golem(w, 1, y, 7, "north", "standing", "oxidized_")


def observatory(w):
    y = 183
    # night-sky ceiling: blue vault with constellations
    for p in D(11):
        if p in CORE or p in hole(192) or cheb(p) <= 4: continue
        T(w, p[0], 191, p[1], "pearlescent_froglight" if hsh(p[0], 7, p[1]) < .10 else "blue_concrete" if hsh(p[0], 8, p[1]) < .6 else "black_concrete")
        if hsh(p[0], 9, p[1]) < .07: T(w, p[0], 190, p[1], "end_rod[facing=down]")
        elif hsh(p[0], 9, p[1]) > .96: T(w, p[0], 190, p[1], "amethyst_cluster[facing=down]")
    # great telescope: a copper tube on a tripod, aimed up over the garden
    for a in (6, 7, 8):
        for b in (-7, -6, -5): T(w, a, y, b, "polished_diorite_slab")
    T(w, 7, y, -6, "polished_diorite"); T(w, 7, y + 1, -6, "waxed_copper_block"); T(w, 7, y + 1, -7, DF); T(w, 7, y, -7, DF)
    T(w, 7, y + 1, -4, "waxed_lightning_rod[facing=south]"); T(w, 7, y + 1, -5, "waxed_cut_copper"); T(w, 7, y + 2, -5, stair("waxed_cut_copper", "north"))
    T(w, 7, y + 2, -6, "waxed_cut_copper"); T(w, 7, y + 3, -6, stair("waxed_cut_copper", "north")); T(w, 7, y + 2, -7, stair("waxed_cut_copper", "south", True))
    T(w, 7, y + 3, -7, "waxed_exposed_cut_copper"); T(w, 7, y + 4, -7, stair("waxed_exposed_cut_copper", "north")); T(w, 7, y + 4, -8, "waxed_exposed_copper_grate"); T(w, 7, y + 3, -8, stair("waxed_exposed_cut_copper", "south", True))
    T(w, 5, y, -9, "lectern[facing=south]")
    # orrery on the south-west: a sun with planets on arms
    for k in range(4): T(w, -7, y + k, 7, DF if k else "gold_block")
    T(w, -7, y + 4, 7, "ochre_froglight")
    for (a, b), m in (((-2, 0), "purple_stained_glass"), ((0, -2), "waxed_oxidized_copper"), ((2, 0), "amethyst_block"), ((0, 2), "smooth_quartz")):
        T(w, -7 + a // 2, y + 4, 7 + b // 2, "end_rod[facing=%s]" % ("east" if a > 0 else "west" if a < 0 else "south" if b > 0 else "north"))
        if (-7 + a, 7 + b) in D(11): T(w, -7 + a, y + 4, 7 + b, m)
    # chart desks and couches
    for s in (-1, 1):
        T(w, 9 * s, y, 4, "cartography_table"); T(w, 9 * s, y, 5, "barrel[facing=up]"); T(w, 9 * s, y + 1, 5, "blue_candle[candles=4,lit=true]"); T(w, 9 * s, y, -4, "lectern[facing=%s]" % ("east" if s < 0 else "west"))
    for a in (-4, -3, 3, 4): T(w, a, y, 10, stair("dark_oak", "south")) if (a, 10) in D(11) else None
    golem(w, 8, y, 6, "west", "star", "oxidized_"); golem(w, -8, y, -6, "east", "running", "oxidized_")
    rugs(w, [(a, b) for a in range(-8, -5) for b in range(-2, 3)] + [(a, b) for a in range(6, 9) for b in range(-2, 3)], y, "blue", "light_blue")
    for a, b in ((8, 0), (-8, 0), (0, 8), (0, -8)):
        T(w, a, 190, b, "iron_chain[axis=y]"); T(w, a, 189, b, "iron_chain[axis=y]"); T(w, a, 188, b, "soul_lantern[hanging=true]" if False else "lantern[hanging=true]")


def suite(w):
    y = 193
    # bed under a canopy on the north side, facing the garden and the lodge
    for a in range(-3, 4):
        for b in (-10, -9, -8): T(w, a, y, b, "dark_oak_planks" if abs(a) == 3 or b == -8 else "pale_oak_planks") if (a, b) in D(11) else None
    for a in range(-3, 4): T(w, a, y, -7, stair("pale_oak", "north"))
    for a in (-1, 0):
        T(w, a, y + 1, -10, "white_bed[facing=north,part=head]"); T(w, a, y + 1, -9, "white_bed[facing=north,part=foot]")
    for a in (-2, 1):
        T(w, a, y + 1, -10, "barrel[facing=up]"); T(w, a, y + 2, -10, "white_candle[candles=4,lit=true]")
    for a, b in ((-3, -10), (2, -10), (-3, -8), (2, -8)):
        for k in range(1, 5): T(w, a, y + k, b, PF if b == -8 else "stripped_birch_log[axis=y]")
    for a in range(-3, 3):
        for b in (-10, -9, -8): T(w, a, y + 5, b, slab("pale_oak") if a in (-3, 2) or b == -8 else "white_wool")
    for a in (-2, 1): T(w, a, y + 4, -8, "light_gray_wool_slab[type=top]") 
    T(w, -3, y + 6, -8, "lantern"); T(w, 2, y + 6, -8, "lantern")
    # bath of quartz on the east with a waterfall spout
    for a in range(7, 11):
        for b in range(-3, 4):
            if (a, b) in D(11):
                in_ = a in (8, 9) and abs(b) <= 2
                T(w, a, y, b, "water" if in_ else "smooth_quartz"); T(w, a, y - 1, b, "sea_lantern" if in_ and (a + b) % 3 == 0 else "smooth_quartz") if in_ else None
    for b in (-1, 0, 1): T(w, 6, y, b, stair("smooth_quartz", "east"))
    for b, q in ((-3, "white_candle[candles=4,lit=true]"), (3, "white_candle[candles=4,lit=true]")): T(w, 8, y + 1, b, q); T(w, 9, y + 1, b, "potted_fern" if b < 0 else "potted_white_tulip")
    # dressing and sitting on the west and south
    for b in (-4, -3, 3, 4): T(w, -10, y, b, "stripped_dark_oak_log[axis=y]"); T(w, -10, y + 1, b, "stripped_dark_oak_log[axis=y]"); T(w, -10, y + 2, b, "potted_white_tulip" if abs(b) == 4 else "lantern")
    for b in (-1, 0, 1): T(w, -10, y, b, "dark_oak_slab[type=top]"); T(w, -11, y + 2, b, "glass_pane") if False else None
    T(w, -10, y + 1, 0, "decorated_pot"); T(w, -10, y + 1, -1, "white_candle[candles=4,lit=true]"); T(w, -10, y + 1, 1, "white_candle[candles=4,lit=true]"); seat(w, -8, y, 0, "east", "pale_oak")
    rugs(w, [(a, b) for a in range(-9, -5) for b in range(-2, 3) if (a, b) != (-8, 0)], y, "light_gray", "white")
    for a in range(-4, 5): T(w, a, y, 10, stair("pale_oak", "south")) if (a, 10) in D(11) else None
    for a in (-6, 6): T(w, a, y, 8, "dark_oak_slab[type=top]"); T(w, a, y + 1, 8, "white_candle[candles=4,lit=true]")
    T(w, 0, y, 8, DF); T(w, 0, y + 1, 8, "pale_oak_pressure_plate")
    rugs(w, [(a, b) for a in range(-3, 4) for b in (7, 8, 9) if (a, b) != (0, 8)], y, "light_gray", "white")
    for a in (-7, 7): T(w, a, y, -7, "flowering_azalea"); 
    # crown chandelier: a ring of lights under the dome
    for k in range(3): T(w, 0, 216 - k, 0, "iron_chain[axis=y]")
    T(w, 0, 213, 0, "ochre_froglight")
    for i in range(12):
        a, b = round(4 * math.cos(i * math.pi / 6)), round(4 * math.sin(i * math.pi / 6)); T(w, a, 212, b, DF)
        T(w, a, 211, b, "lantern[hanging=true]"); 
    for k in range(1, 4):
        for f, (a, b) in DIR.items(): T(w, a * k, 212, b * k, DF)
    T(w, 0, 212, 0, DL)
    for a, b in ((8, 7), (-8, 7), (8, -6), (-8, -6)): lampstand(w, a, y, b)
    # planters on the lift housing
    for a in (-2, 0, 2):
        for b in (-2, 0, 2):
            if a or b: T(w, a, 199, b, "potted_flowering_azalea_bush" if (a + b) % 4 else "lantern")


def lampstand(w, a, y, b): T(w, a, y, b, "dark_oak_fence"); T(w, a, y + 1, b, PF); T(w, a, y + 2, b, "lantern")


# --- everything --------------------------------------------------------------------------------------------------
def build(w):
    trunks = []            # trees standing inside the decks: none has to go, two lose a few branches
    m = D(15)
    for a, b in m:
        for y in range(131, 140):
            if N(w, a, y, b).endswith("_log") and (a, b) in D(14) and N(w, a, y - 1, b) in ("dirt", "grass_block"): trunks.append((a, y, b))
    shell(w); core(w); floors(w); lining(w); lancets(w); flights(w)
    deck(w, 12, 14, 142, gate=lambda a, b: b < 0 and abs(a) <= 1)
    deck(w, 12, 15, 182, dusk=True)
    roofs(w); doors(w); porch(w); ribs_and_green(w)
    bridge(w)
    furnish(w)
    for q in SPECIAL["signs"]: w.set(*q["pos"], q["block"])
    for i, (x, z) in enumerate(REPLANT[:0]): 
        g = ground_y(w, x, z); tree_cherry(w, x, g + 1, z, 40 + i)
    build.trunks = trunks


STOPS = {72: "Garden", 132: "Rim hall", 142: "Bridge", 152: "Library", 162: "Atlas room", 172: "Quiet study", 182: "Observatory", 192: "Tower suite"}
SPECIAL = {
    "lifts": [{"id": "retreat-tower", "name": "Grand Tower Lift", "world": "w_07f1ff31", "capture": True, "car_height": 4, "car_from": [186, 72, 261], "car_to": [188, 72, 263],
               "stops": [{"y": y, "name": n, "shaft_door": [187, y + 1, 264 if ntype(y) else 260]} for y, n in STOPS.items()]}],
    "signs": [{"pos": [185, 135, 268], "block": "pale_oak_wall_sign[facing=north]", "front": ["Library 152", "", "", ""]}][:0] + [
        {"pos": [x, y, z], "block": f"pale_oak_wall_sign[facing={f}]", "front": t} for x, y, z, f, t in [
            (188, 135, 265, "south", ["Lift", "Bridge, library", "stars, suite", ""]), (188, 145, 259, "north", ["Lift", "Library, stars", "suite, garden", ""]),
            (188, 75, 265, "south", ["Lift", "Rim, bridge", "library, suite", ""]), (188, 155, 265, "south", ["The Library", "", "", ""]), (188, 165, 259, "north", ["Atlas Room", "", "", ""]),
            (188, 175, 265, "south", ["Quiet Study", "", "", ""]), (188, 185, 259, "north", ["Observatory", "", "", ""]), (188, 195, 265, "south", ["Tower Suite", "", "", ""])]],
    "containers": [{"pos": [187, 133, 273], "items": [{"item": "diamond", "count": 16}, {"item": "gold_ingot", "count": 32}, {"item": "amethyst_shard", "count": 32}, {"item": "enchanted_golden_apple", "count": 1}]}], "entities": []}
MAP = [
    {"kind": "tower", "name": "Grand Tower", "pos": [187, 73, 251], "box": {"from": [172, 72, 247], "to": [202, 242, 277]}, "floors": [{"y": y, "name": n} for y, n in STOPS.items()], "status": "Built",
     "detail": "Garden hall, rim hall, bridge hall, a three-storey library, an observatory and a suite under the dome."},
    {"kind": "road", "name": "Moon Bridge", "points": [[187, 143, 134], [187, 151, 190], [187, 143, 247]], "status": "Built", "detail": "The slender bridge from the lodge to the Grand Tower."},
    {"kind": "control", "name": "Hidden treasury door", "secret": True, "pos": [183, 133, 269], "control": {"group": "Grand Tower", "type": "lever", "reach": "Low gap in the rim hall bookcase", "on": "Bookcase opens", "off": "Bookcase closes", "drives": "Two sticky pistons", "verified": False}},
    {"kind": "control", "name": "Treasury way out", "secret": True, "pos": [183, 133, 271], "control": {"group": "Grand Tower", "type": "button", "reach": "Inside the treasury", "on": "Opens for a second", "off": "Closes", "drives": "Two sticky pistons", "verified": False}}]
NEEDS = ["Create the lift after placement (SPECIAL['lifts'], capture:true; the cabin is parked at y 72).",
         "After placement the treasury bookcase must close by itself (torch lit -> pistons out); flip the lever and check it opens and closes, and press the inside button.",
         "Step on the plates inside the bridge door: four rising bells.",
         "At dusk the 16 lamps on the crown balcony (inverted daylight detectors on top) should light by themselves; dark by day.",
         "Garden path must meet the porch edge at (187,72,248/249); the porch has no steps of its own and the ground there is about y 68.",
         "Rim paths meet the west door at x 174 and the east door at x 200, floor y 132; natural ground is lower on the north-west side."]


if __name__ == "__main__":
    import sys, time
    from walk import *
    w = World(); S = SCRATCH; t = time.time(); build(w); print("trunks", build.trunks); finish(w); print("built", round(time.time() - t, 1), "changed", int((w.g != w.orig).sum()))
    bx = (170, 66, 126, 204, 206, 278)
    seen = reach(w, (187, 73, 251), bx); print("reach", len(seen))
    for n, p in dict(rimW=(176, 133, 262), rimE=(198, 133, 262), bridgeS=(187, 143, 247), bridgeN=(187, 143, 134), f152=(187, 153, 268), f162=(187, 163, 256), f172=(187, 173, 268), f182=(187, 183, 254), balcony=(187, 183, 248), f192=(187, 193, 267), vault=(187, 133, 272), deck142=(173, 143, 262)).items(): print(n, can(seen, *p))
    dk = dark(w, seen, (168, 66, 128, 206, 206, 278)); print("dark", len(dk), dk[:25])
    a = sys.argv[1:] or ["ext"]
    if "ext" in a:
        shot(w, (110, 150, 190), (187, 150, 255), S + "/w1.png", W=1000, H=1200, fov=60)
        shot(w, (160, 74, 180), (190, 125, 250), S + "/w2.png", W=1300, H=900, fov=75)
        shot(w, (187, 152, 150), (187, 160, 262), S + "/w3.png", W=900, H=1000, fov=65)
    if "in" in a:
        for F in FLOORS:
            box = (172, F - 1, 247, 202, F + 10, 277) if F != 192 else (172, F - 1, 247, 202, 216, 277)
            plan(w, box, S + f"/wp{F}.png", px=16, cut_y=F + 3, lit=True)
            r = FLOORS[F] - .6
            if F in (72, 132): e0 = (F + 5.5)
            e, l = ((CX - r * .5, F + 4.5, CZ + (4.6 if F == 132 else r * .6)), (CX + 5, F + 1.5, CZ - 5)) if r > 8 else ((CX - 4.6, F + 4.6, CZ + 4.6), (CX + 6, F + 1.5, CZ - 1))
            shot(w, e, l, S + f"/wi{F}.png", W=900, H=620, fov=95, shadow=False, lit=True, box=box)
            e, l = ((CX + r * .72, F + 5.5, CZ - r * .72), (CX - 5, F + 1.5, CZ + 5)) if r > 8 else ((CX + 5.3, F + 4.6, CZ - 4.6), (CX - 6, F + 1.5, CZ + 1))
            shot(w, e, l, S + f"/wj{F}.png", W=900, H=620, fov=95, shadow=False, lit=True, box=box)
