"""Echo Hall: the natural dripstone sinkhole north of the lodge, dressed but not reshaped.
A stage on the lowest rock, one straight stair up the slope to a natural window over the lake,
three theatre boxes beside it, a mirror pool, hanging lights, a way in from the lodge tunnel
and a lookout from the cherry grove above."""
from furnish import *
from scipy import ndimage as nd

SPECIAL = {"signs": [], "containers": [], "entities": [], "lifts": []}
MAP = []
SX, SZ, SY = 143, 55, 78                        # stage centre and floor block
BOX = (112, 0, 185, 75)
PO = "stripped_dark_oak_log[axis=y]"


def cave(w):
    x0, z0, x1, z1 = BOX; A = np.array([is_air(n) for n in w.names])
    s = A[w.orig[x0 - X0:x1 - X0 + 1, 60 - Y0:141 - Y0, z0 - Z0:z1 - Z0 + 1]]; lab, _ = nd.label(s); R = lab == lab[151 - x0, 53, 43 - z0]
    fl = np.where(R.any(1), R.argmax(1) + 60, 0); return R, fl


def build(w):
    for v in SPECIAL.values(): v.clear()
    MAP.clear(); R, fl = cave(w); f = lambda x, z: int(fl[x - BOX[0], z - BOX[1]])
    way_in(w); stage(w, f); stair_up(w, f); pool(w, f); window(w, f); lookout(w); lights(w, R, f); mapping()


def sign(w, x, y, z, f, lines): w.set(x, y, z, f"birch_wall_sign[facing={f}]"); SPECIAL["signs"].append(((x, y, z), lines))


def way_in(w):
    """stone stair, three wide, from the under-cliff tunnel (floor 68) up into the bowl (floor 78)"""
    for x in range(129, 131):
        for z in range(61, 66):
            for h in range(0, 5):
                e = z in (61, 65) or h == 4; w.set(x, 68 + h, z, ("birch_planks" if h == 0 else COL + "[axis=y]" if h < 4 else "pale_oak_planks") if e else "birch_planks" if h == 0 else "air")
    for i in range(10):
        x = 131 + i; y = 69 + i
        for z in range(61, 66):
            e = z in (61, 65)
            if e:                                         # rough rock walls: only close holes
                for h in range(-1, 4):
                    if is_air(w.name(x, y + h, z)) and i < 6: w.set(x, y + h, z, "stone")
                continue
            w.set(x, y, z, stair("birch", "east")); w.set(x, y - 1, z, "birch_planks")
            for h in range(1, 5 if i < 9 else 4): w.set(x, y + h, z, "air")
            if i < 5 and is_air(w.name(x, y + 5, z)): w.set(x, y + 5, z, "stone")
        if i in (2, 6): w.set(x, y + 1, 61, "air"); w.set(x, y + 1, 61, "lantern"); w.set(x, y + 2, 61, "air"); w.set(x, y, 61, "stone")
        if i in (4, 8): w.set(x, y + 1, 65, "lantern"); w.set(x, y + 2, 65, "air"); w.set(x, y, 65, "stone")
    for x in range(141, 145):
        for z in range(60, 65):
            if z < 65:
                w.set(x, SY, z, "birch_planks" if 61 < z < 65 or x < 144 else "pale_oak_planks")
                for h in range(1, 5): w.set(x, SY + h, z, "air")
    sign(w, 128, 71, 61, "west", ["", "Echo Hall", "", ""])


def stage(w, f):
    d = disc(SX, SZ, 5)
    for x, z in d:
        if f(x, z) > SY + 1: continue                  # natural rock stays and shapes the edge
        r = math.hypot(x - SX, z - SZ)
        w.set(x, SY, z, "moss_block" if r > 4.6 and hsh(x, z, 1) < .6 else "pale_oak_planks" if r > 3.6 else "stripped_birch_log[axis=x]" if r < 1.2 else "birch_planks")
        for h in range(1, 6): 
            if "dripstone" in w.name(x, SY + h, z): w.set(x, SY + h, z, "air")
    # echo stones: step in from the stair and four chimes answer, each a beat later
    for z in range(52, 60):
        for x in (140, 141, 142): w.set(x, 77, z, "air")
        w.set(141, 76, z, "polished_diorite")
    for x in (140, 141, 142):
        w.set(x, 76, 59, "polished_diorite"); w.set(x, 77, 59, "redstone_wire[east=side,west=side]"); w.set(x, SY, 59, "birch_planks"); w.set(x, SY + 1, 59, "birch_pressure_plate")
    for z in (58, 56, 54): w.set(141, 77, z, "repeater[facing=south,delay=3]"); w.set(141, 77, z - 1, "redstone_wire[north=side,south=side]")
    for z, n in ((59, 6), (57, 13), (55, 18), (53, 10)):
        if z == 59: continue
        w.set(142, 76, z, f"note_block[instrument=chime,note={n}]"); w.set(142, 75, z, "packed_ice")
    # amethyst stones behind the stage
    for x, z, h in ((149, 52, 3), (149, 58, 2), (148, 61, 3), (146, 49, 2)):
        g = f(x, z)
        for k in range(h): w.set(x, g + k, z, "amethyst_block" if k % 2 else "calcite")
        w.set(x, g + h, z, "amethyst_cluster[facing=up]")
        for q, (a, b) in DIR.items():
            if is_air(w.name(x + a, g + h - 1, z + b)) and hsh(x + a, z + b, 8) < .7: w.set(x + a, g + h - 1, z + b, f"large_amethyst_bud[facing={q}]")


def stair_up(w, f):
    """seventeen even steps up the slope, with three boxes hung on its south side"""
    for i in range(17):
        x = 138 - i; y = 79 + i
        for z in range(48, 53):
            m = 48 < z < 52; q = y - 1
            w.set(x, y, z, stair("birch", "west") if m else "pale_oak_planks")
            for h in range(1, 4 if m else 3): w.set(x, y + h, z, "air")
            while is_air(w.name(x, q, z)) and q > y - 3: w.set(x, q, z, "pale_oak_planks" if q > y - 2 else stair("pale_oak", "west", True)); q -= 1
            if not m: w.set(x, y + 1, z, PO if i % 5 == 0 else "pale_oak_fence"); w.set(x, y + 2, z, "lantern" if i % 5 == 0 else "air")
    for x in (139, 140):
        for z in range(49, 52):
            if f(x, z) <= SY + 1: w.set(x, SY, z, "birch_planks")
            else:
                w.set(x, SY, z, "birch_planks")
                for h in range(1, 4): w.set(x, SY + h, z, "air")
    for n, i in enumerate((4, 9, 14)):
        sx, y = 138 - i, 79 + i
        for x in range(sx, sx + 4):
            for z in range(52, 57):
                e = z == 56 or x == sx + 3
                if z > 52 or x == sx:
                    w.set(x, y, z, "pale_oak_planks" if e or z == 52 else "birch_planks")
                    for h in range(1, 4): w.set(x, y + h, z, "air")
                if z > 52 and e: w.set(x, y + 1, z, "pale_oak_fence")
        w.set(sx, y + 1, 52, "air")
        for x, z in ((sx + 3, 56), (sx + 3, 53)): w.set(x, y + 1, z, PO); w.set(x, y + 2, z, "lantern")
        for z in (54, 55): w.set(sx, y + 1, z, stair("birch", "west"))
        w.set(sx, y + 1, 56, "moss_block"); w.set(sx, y + 2, 56, ["azalea", "flowering_azalea", "fern"][n])
        for x, z in ((sx, 56), (sx + 3, 56), (sx + 3, 53)):
            q = y - 1
            while is_air(w.name(x, q, z)) and q > 70: w.set(x, q, z, "stripped_pale_oak_log[axis=y]"); q -= 1


def window(w, f):
    """the natural opening above the lake: a landing, a bench and a rail"""
    for x in range(116, 122):
        for z in range(48, 53):
            y = 95
            w.set(x, y, z, "pale_oak_planks" if z in (48, 52) or x == 116 else "birch_planks")
            for h in range(1, 4): w.set(x, y + h, z, "air")
            q = y - 1
            while is_air(w.name(x, q, z)): w.set(x, q, z, "pale_oak_planks"); q -= 1
    for z in range(48, 53): w.set(116, 96, z, "pale_oak_fence")
    for z in (48, 52): w.set(116, 96, z, PO); w.set(116, 97, z, "lantern")
    for z in (49, 50, 51): w.set(119, 96, z, stair("birch", "east")) if z != 50 else None
    for z, p in ((48, "flowering_azalea"), (52, "azalea")): w.set(119, 96, z, "moss_block"); w.set(119, 97, z, p)
    sign(w, 121, 97, 47, "south", ["", "Lake Window", "", ""]) if not is_air(w.name(121, 97, 46)) and is_air(w.name(121, 97, 47)) else None


def pool(w, f):
    m = {(x, z) for x in range(149, 160) for z in range(41, 48) if 0 < f(x, z) <= 81 and "dripstone" not in w.name(x, f(x, z), z)}
    for x, z in m:
        for a, b in DIR.values():
            p = (x + a, z + b)
            if p not in m and f(*p) and f(*p) <= 81:
                for y in range(f(*p), 82): w.set(p[0], y, p[1], "mossy_cobblestone" if hsh(*p, 3) < .4 else "moss_block")
    for x, z in m:
        for y in range(f(x, z), 82): w.set(x, y, z, "water")
        w.set(x, f(x, z) - 1, z, "verdant_froglight" if (x + 2 * z) % 7 == 0 else "stone" if hsh(x, z, 2) < .5 else "moss_block")
        if hsh(x, z, 5) < .16: w.set(x, 82, z, "lily_pad")


def lookout(w):
    """a straight walk north from the forecourt through the old cherries to a rail over the sinkhole"""
    def hit(x0): return sum(w.name(x, y, z).endswith("_log") for x in range(x0 - 2, x0 + 3) for z in range(24, 70) for y in range(143, 147))
    X = min(range(146, 154), key=lambda x: (hit(x), abs(x - 150))); lookout.x = X; lookout.hit = hit(X)
    H = lambda z: 142 if z > 61 else 143
    for z in range(20, 71):
        wd = 4 if z < 27 else 2
        for x in range(X - wd, X + wd + 1):
            e = abs(x - X) == wd; y = H(z); n = w.name(x, y + 1, z)
            if z == 70 and not is_air(w.name(x, 142, z)) and "planks" in w.name(x, 142, z): continue
            if n.endswith("_log"): continue
            w.set(x, y, z, "pale_oak_planks" if e or z == 20 or (z == 26 and abs(x - X) > 2) else "birch_planks")
            for h in range(1, 4):
                if not is_tree(w.name(x, y + h, z)) or h < 4 and not w.name(x, y + h, z).endswith("_log"): clear_cell(w, x, y + h, z)
            q = y - 1; k = 0
            while is_air(w.name(x, q, z)) and k < 4: w.set(x, q, z, "pale_oak_planks" if z > 27 or k == 0 and e else "dark_oak_planks" if k == 0 else "air"); q -= 1; k += 1
            if z == 62 and not e: w.set(x, 143, z, stair("birch", "north"))
            if z < 27 and (e or z == 20 or (z == 26 and abs(x - X) > 2)): w.set(x, y + 1, z, "pale_oak_fence")
    for x, z in [(X - 4, 20), (X + 4, 20), (X - 4, 26), (X + 4, 26)] + [(X + s * 2, z) for i, z in enumerate(range(30, 70, 8)) for s in ((-1) ** i,)]:
        w.set(x, H(z) + 1, z, PO); w.set(x, H(z) + 2, z, "lantern")
    for x in (X - 2, X - 1, X + 1, X + 2): w.set(x, 144, 25, stair("birch", "south")) if abs(x - X) > 1 else None


def lights(w, R, f):
    from walk import lightmap
    x0, z0, x1, z1 = BOX
    # a drift of lanterns on long chains above the stage
    pts = [(143, 55), (139, 58), (147, 58), (140, 49), (148, 50), (135, 59), (152, 47), (144, 44), (133, 46), (156, 43), (138, 42), (150, 38), (129, 60), (160, 36)]
    for i, (x, z) in enumerate(pts):
        c = np.flatnonzero(R[x - x0, :, z - z0]); top = int(c[-1]) + 60; low = max(f(x, z) + 9 + (i * 5) % 9, top - 34)
        if top >= 140 or is_air(w.name(x, top + 1, z)) or "pointed" in w.name(x, top, z) or low >= top - 1: continue
        for y in range(low + 1, top + 1): w.set(x, y, z, "iron_chain[axis=y]")
        w.set(x, low, z, "lantern[hanging=true]" if i % 3 else "soul_lantern[hanging=true]")
    STONE = ("stone", "dripstone_block", "andesite", "granite", "diorite", "dirt", "tuff", "gravel", "copper_ore", "coal_ore", "iron_ore")
    F = [(x, f(x, z), z) for x in range(x0 + 3, x1) for z in range(z0 + 4, z1) if 70 < f(x, z) < 137]
    # moss gathers round the pool and stage
    for x, y, z in F:
        d = min(math.hypot(x - SX, z - SZ) - 5, math.hypot(x - 153, z - 44) - 4)
        if 0 < d < 9 and w.name(x, y - 1, z) in STONE and is_air(w.name(x, y, z)) and hsh(x // 2, z // 2, 6) < .55 - d * .05:
            w.set(x, y - 1, z, "moss_block"); r = hsh(x, z, 7)
            if r < .4: w.set(x, y, z, "moss_carpet")
            elif r < .5: w.set(x, y, z, "fern")
            elif r < .53: w.set(x, y, z, "azalea")
    n = 0
    for _ in range(12):
        L = lightmap(w, (x0 - 4, 62, z0 - 4, x1 + 4, 150, z1 + 6)); D = []
        for x, y, z in F:
            if is_air(w.name(x, y, z)) and is_air(w.name(x, y + 1, z)) and w.name(x, y - 1, z) in STONE + ("moss_block",) and L[x - x0 + 4, y - 62, z - z0 + 4] == 0: D.append((x, y, z))
        if not D: break
        D.sort(key=lambda p: hsh(*p, 3)); put = []
        for p in D:
            if all(sum(abs(a - b) for a, b in zip(p, q)) > 13 for q in put):
                put.append(p); x, y, z = p; w.set(x, y - 1, z, "ochre_froglight"); w.set(x, y, z, "moss_carpet"); n += 1
    lights.n = n


def mapping():
    MAP.append(dict(kind="area", name="Echo Hall", pos=[143, 79, 55], box={"from": [114, 70, 20], "to": [170, 130, 70]}, underground=True, status="Built", detail="A natural cavern with a small stage, theatre boxes and a mirror pool. The stair from the lodge tunnel leads in."))
    MAP.append(dict(kind="place", name="Lake Window", pos=[118, 96, 50], status="Built", detail="A natural opening high in the cliff with a view over the lake."))
    MAP.append(dict(kind="road", name="Cherry Lookout Walk", points=[[lookout.x, 143, 70], [lookout.x, 144, 21]], status="Built", detail="Through the cherries to a lookout above the Echo Hall."))
