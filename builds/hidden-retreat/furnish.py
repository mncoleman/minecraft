"""Furniture and decoration built from ordinary blocks. y is always the first block above the floor.
f = the way the piece faces (where its user looks / where you stand to use it)."""
from kit import *

CARP = "_carpet"


def off(f, a, s):
    """a steps forward (towards f), s steps to the right of f"""
    dx, dz = DIR[f]; rx, rz = DIR[CW[f]]
    return dx * a + rx * s, dz * a + rz * s


def put(w, x, y, z, f, a, s, b, h=0):
    dx, dz = off(f, a, s); w.set(x + dx, y + h, z + dz, b)


def sofa(w, x, y, z, f, n=3, mat="white_wool", arm="dark_oak"):
    """n seats wide, centred on x,z; stairs of wool with trapdoor arms"""
    lo = -(n // 2)
    for s in range(lo, lo + n): put(w, x, y, z, f, 0, s, stair(mat, OPP[f]))
    for s, d in ((lo - 1, CCW[f]), (lo + n, CW[f])): put(w, x, y, z, f, 0, s, f"{arm}_trapdoor[facing={d},half=bottom,open=true]")


def armchair(w, x, y, z, f, mat="pale_oak"):
    w.set(x, y, z, stair(mat, OPP[f]))
    put(w, x, y, z, f, 0, -1, f"dark_oak_trapdoor[facing={CCW[f]},half=bottom,open=true]"); put(w, x, y, z, f, 0, 1, f"dark_oak_trapdoor[facing={CW[f]},half=bottom,open=true]")


def chair(w, x, y, z, f, mat="dark_oak"): w.set(x, y, z, stair(mat, OPP[f]))


def coffee(w, cells, y, top="dark_oak_trapdoor[half=top,open=false]", deco=("candle[candles=3,lit=true]", "potted_white_tulip")):
    for i, (x, z) in enumerate(cells):
        w.set(x, y, z, top if "trapdoor" in top else top)
        if deco and i < len(deco) and deco[i]: w.set(x, y + 1, z, deco[i])


def dining(w, x0, x1, z, y, mat="pale_oak", cloth="white"):
    """long table along x, two deep (z, z+1), chairs both sides, candles and settings"""
    for x in range(x0, x1 + 1):
        for k in (0, 1):
            w.set(x, y, z + k, slab(mat, True) if x not in (x0 + 1, x1 - 1) else "stripped_dark_oak_log[axis=y]")
            q = (x - x0) % 4
            b = {0: "decorated_pot" if False else "candle[candles=2,lit=true]", 1: "air", 2: "potted_lily_of_the_valley" if k else "white_candle[candles=4,lit=true]", 3: "air"}[q]
            w.set(x, y + 1, z + k, b if (k + x) % 2 == 0 or q == 2 else "air")
        if x % 2 == x0 % 2:
            w.set(x, y, z - 1, stair("dark_oak", "north")); w.set(x, y, z + 2, stair("dark_oak", "south"))
    w.set(x0 - 1, y, z, stair("dark_oak", "west")); w.set(x0 - 1, y, z + 1, stair("dark_oak", "west"))
    w.set(x1 + 1, y, z, stair("dark_oak", "east")); w.set(x1 + 1, y, z + 1, stair("dark_oak", "east"))


def bed(w, x, y, z, f, color="white", drape="white", post="stripped_birch_log[axis=y]", H=4):
    """Double canopy bed: head against the wall behind. (x,z) = left head cell seen from the foot... f = towards the foot."""
    for s in (0, 1):
        put(w, x, y, z, f, 0, s, f"{color}_bed[part=head,facing={OPP[f]}]"); put(w, x, y, z, f, 1, s, f"{color}_bed[part=foot,facing={OPP[f]}]")
    for a in (0, 2):
        for s in (-1, 2):
            for h in range(H - 1): put(w, x, y, z, f, a, s, post if a == 0 else "pale_oak_fence", h)
    for a in range(0, 3):
        for s in range(-1, 3):
            e = a == 2 or s in (-1, 2)
            put(w, x, y, z, f, a, s, f"{drape}_wool_slab[type=bottom]" if e else f"{drape}_wool_slab[type=top]", H - 1)
    put(w, x, y, z, f, 2, 0, "pale_oak_slab[type=top]"); put(w, x, y, z, f, 2, 1, "pale_oak_slab[type=top]")   # bench at the foot
    for s in (-1, 2): put(w, x, y, z, f, 0, s, post)
    for s in (-2, 3):                                               # bedside tables
        put(w, x, y, z, f, 0, s, f"barrel[facing=up]"); put(w, x, y, z, f, 0, s, "lantern", 1)


def hearth(w, x, y, z, f, top, wide=3, stone="polished_diorite", trim="smooth_quartz"):
    """Fireplace against a wall: (x,z) = back centre cell. f = into the room. chimney up to `top`."""
    for s in range(-wide, wide + 1):
        for a in (0, 1):
            for h in range(0, 4):
                if abs(s) <= wide - 2 and h < 2 and a == 1: b = "air"
                elif abs(s) <= wide - 2 and h < 2: b = "campfire[lit=true,facing=%s]" % f if h == 0 else "air"
                elif abs(s) == wide and h == 3: b = None
                else: b = stone if h != 3 else trim
                if b: put(w, x, y, z, f, a, s, b, h)
    for s in range(-(wide - 2), wide - 1):
        put(w, x, y, z, f, 0, s, "campfire[lit=true,facing=%s]" % f); put(w, x, y - 1, z, f, 0, s, "hay_block[axis=y]" if False else stone)
        put(w, x, y, z, f, 1, s, "iron_bars" if False else "air")
        put(w, x, y, z, f, 2, s, "polished_diorite_slab[type=bottom]" if False else "air")
    for s in range(-wide, wide + 1): put(w, x, y, z, f, 2, s, stair("smooth_quartz", OPP[f], True) if abs(s) <= wide - 1 else "air", 3) if abs(s) < wide else None
    for i, s in enumerate(range(-wide + 1, wide)):
        put(w, x, y, z, f, 1, s, ["candle[candles=3,lit=true]", "potted_azalea_bush", "clock"][i % 2] if s else "decorated_pot", 4)
    for h in range(4, top - y):
        for s in (-1, 0, 1):
            put(w, x, y, z, f, 0, s, stone if s else "stripped_dark_oak_log[axis=y]" if False else stone, h)


def chandelier(w, x, y, z, r=2, drop=2, lit="lantern[hanging=true]", ring="dark_oak"):
    """y = ceiling block; hangs down"""
    for k in range(1, drop + 1): w.set(x, y - k, z, "iron_chain[axis=y]" if k < drop else "stripped_pale_oak_log[axis=y]")
    c = y - drop
    for f, (dx, dz) in DIR.items():
        for i in range(1, r + 1):
            w.set(x + dx * i, c, z + dz * i, f"{ring}_fence")
        w.set(x + dx * r, c - 1, z + dz * r, lit)
        w.set(x + dx * r, c + 1, z + dz * r, "candle[candles=3,lit=true]")
    w.set(x, c - 1, z, "pearlescent_froglight")
    if r >= 3:
        for a in (-1, 1):
            for b in (-1, 1):
                p, q = x + a * (r - 1), z + b * (r - 1); w.set(p, c, q, f"{ring}_fence"); w.set(p, c - 1, q, lit)
                w.set(x + a * r, c, z + b * (r - 1), f"{ring}_fence"); w.set(x + a * (r - 1), c, z + b * r, f"{ring}_fence")
                for i in range(1, r - 1): w.set(x + a * r, c, z + b * i, f"{ring}_fence"); w.set(x + a * i, c, z + b * r, f"{ring}_fence")


def hang(w, x, y, z, n=1, b="lantern"):
    """lantern on a chain under ceiling block y"""
    for k in range(1, n): w.set(x, y - k, z, "iron_chain[axis=y]")
    w.set(x, y - n, z, b + "[hanging=true]")


def books(w, cells, y, h, f, seed=0):
    """bookcase wall with uprights, a few chiseled shelves and ornaments"""
    for i, (x, z) in enumerate(cells):
        for k in range(h):
            r = hsh(x, y + k, z, seed)
            if i % 4 == 0: b = "stripped_dark_oak_log[axis=y]"
            elif r < .22: b = f"chiseled_bookshelf[facing={f}," + ",".join(f"slot_{q}_occupied={'true' if hsh(x + q, y + k, z, 5) < .7 else 'false'}" for q in range(6)) + "]"
            else: b = "bookshelf"
            w.set(x, y + k, z, b)


def planter(w, x, y, z, plant="flowering_azalea", box="pale_oak_trapdoor"):
    w.set(x, y, z, "moss_block"); w.set(x, y + 1, z, plant)
    for f, (dx, dz) in DIR.items():
        if is_air(w.name(x + dx, y, z + dz)): w.set(x + dx, y, z + dz, f"{box}[facing={f},half=bottom,open=true]")


def desk(w, x, y, z, f, n=3):
    """desk against a wall, chair on the f side"""
    for s in range(n): put(w, x, y, z, f, 0, s, slab("dark_oak", True) if 0 < s < n - 1 or n < 3 else f"barrel[facing={f}]")
    put(w, x, y, z, f, 0, 0, "candle[candles=3,lit=true]", 1); put(w, x, y, z, f, 0, n - 1, "potted_blue_orchid", 1)
    put(w, x, y, z, f, 1, n // 2, stair("birch", f))


def wardrobe(w, x, y, z, f, n=2, wood="dark_oak"):
    for s in range(n):
        for h in (0, 1, 2):
            put(w, x, y, z, f, 0, s, f"barrel[facing={f}]" if h < 2 else "stripped_birch_log[axis=y]", h)
        for h in (0, 1): put(w, x, y, z, f, 1, s, f"{wood}_trapdoor[facing={f},half=bottom,open=true]", h)


def tub(w, x, y, z, f="south", n=3):
    """free-standing tub n long towards f, 2 deep: quartz stairs round still water"""
    for a in range(-1, n + 1):
        for s in (-1, 0, 1, 2):
            e = a in (-1, n) or s in (-1, 2); c = a in (-1, n) and s in (-1, 2)
            if c: b = "smooth_quartz"
            elif a == -1: b = "smooth_quartz_stairs[facing=%s,half=top]" % f
            elif a == n: b = "smooth_quartz_stairs[facing=%s,half=top]" % OPP[f]
            elif s == -1: b = "smooth_quartz_stairs[facing=%s,half=top]" % CW[f]
            elif s == 2: b = "smooth_quartz_stairs[facing=%s,half=top]" % CCW[f]
            else: b = "water"
            put(w, x, y, z, f, a, s, b)
    put(w, x, y, z, f, -1, 0, "tripwire_hook[facing=%s]" % f, 1) if False else None
    for s in (-1, 2): put(w, x, y, z, f, -1, s, "candle[candles=4,lit=true]", 1)


def vanity(w, x, y, z, f, n=3):
    for s in range(n):
        put(w, x, y, z, f, 0, s, "water_cauldron[level=3]" if s == n // 2 else "smooth_quartz")
        put(w, x, y, z, f, 0, s, {0: "candle[candles=3,lit=true]"}.get(s, "potted_white_tulip") if s != n // 2 else "air", 1)


def curtain(w, x, y, z, f, h=3, color="white"):
    w.set(x, y + h - 1, z, f"{color}_wall_banner[facing={f}]")


def easel(w, x, y, z, f): w.set(x, y, z, "pale_oak_fence"); w.set(x, y + 1, z, f"loom[facing={f}]")


def statue(w, x, y, z, f, pose="star", base="chiseled_quartz_block", mat="waxed_oxidized_copper"):
    w.set(x, y, z, base); w.set(x, y + 1, z, f"{mat}_golem_statue[copper_golem_pose={pose},facing={f}]")


def partition(w, cells, F, kind="pale_oak_planks", h=6, doors=(), arch=()):
    """interior wall with dark posts at its ends, a wainscot and a band under the ceiling"""
    n = len(cells); ew = cells[0][1] == cells[-1][1]
    for i, (x, z) in enumerate(cells):
        for k in range(1, h + 1):
            if (x, z) in arch and k <= 4 or (x, z) in doors and k <= 2: b = "air"
            elif (x, z) in arch and k == 5: b = slab("dark_oak", True)
            elif k == 1: b = "dark_oak_planks"
            elif k == h: b = f"{BEAM}[axis={'x' if ew else 'z'}]"
            else: b = kind if i % 4 else COL + "[axis=y]"
            w.set(x, F + k, z, b)
    ar = sorted(arch)
    if ar:
        a, b = ar[0], ar[-1]
        w.set(a[0], F + 5, a[1], stair("pale_oak", "west" if ew else "north", True)); w.set(b[0], F + 5, b[1], stair("pale_oak", "east" if ew else "south", True))


def door(w, x, y, z, f, wood="birch", hinge="left", open_=False):
    """f = the way you face when walking in"""
    for q, h in (("lower", 0), ("upper", 1)): w.set(x, y + h, z, f"{wood}_door[facing={f},half={q},hinge={hinge},open={'true' if open_ else 'false'}]")


def aquarium(w, m, y0, y1, seed=0):
    """glass tank filled with coral, kelp and light; returns water cells for fish"""
    e = edge8(m); wat = []
    for x, z in m:
        w.set(x, y0 - 1, z, "sand" if False else "prismarine_bricks"); w.set(x, y1 + 1, z, "dark_oak_planks")
        for y in range(y0, y1 + 1):
            if (x, z) in e: w.set(x, y, z, "glass"); continue
            r = hsh(x, y, z, seed); b = "water"
            if y == y0:
                b = ["tube_coral", "brain_coral", "bubble_coral", "fire_coral", "horn_coral"][int(r * 5)] + "[waterlogged=true]" if r < .8 else "sea_pickle[pickles=4,waterlogged=true]"
                w.set(x, y0 - 1, z, "sea_lantern" if (x + z) % 3 == 0 else "smooth_sandstone")
            elif y == y0 + 1 and hsh(x, y0, z, seed) < 0: b = "water"
            w.set(x, y, z, b)
            if b == "water": wat.append((x, y, z))
        if (x, z) not in e and hsh(x, 1, z, seed) < .3:
            for y in range(y0, y1): w.set(x, y, z, "kelp_plant" if y < y1 - 1 else "kelp[age=25]")
    return wat
