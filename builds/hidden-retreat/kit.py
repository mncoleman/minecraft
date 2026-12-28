"""Elven building kit for Hidden Retreat: walls, arches, roofs, stairs, railings, paths."""
import math, random
import numpy as np
from scipy import ndimage as nd
from world import *

DIR = {"north": (0, -1), "south": (0, 1), "west": (-1, 0), "east": (1, 0)}
OPP = {"north": "south", "south": "north", "east": "west", "west": "east"}
CW = {"north": "east", "east": "south", "south": "west", "west": "north"}
CCW = {v: k for k, v in CW.items()}
PALE, BIRCH, DARK = "pale_oak", "birch", "dark_oak"
WALL, COL, BEAM = "pale_oak_planks", "stripped_birch_log", "stripped_dark_oak_log"


def hsh(x, y, z=0, s=0):
    n = (x * 374761393 + y * 668265263 + z * 2147483647 + s * 1274126177) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65536


def stair(m, f, top=False, **k):
    return f"{m}_stairs[facing={f},half={'top' if top else 'bottom'}]"


def slab(m, top=False):
    return f"{m}_slab[type={'top' if top else 'bottom'}]"


def disc(cx, cz, r):
    return {(x, z) for x in range(int(cx - r - 1), int(cx + r + 2)) for z in range(int(cz - r - 1), int(cz + r + 2)) if math.hypot(x - cx, z - cz) <= r + 0.35}


def rect(x0, z0, x1, z1):
    return {(x, z) for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)}


def edge(m):
    return {(x, z) for (x, z) in m if any((x + a, z + b) not in m for a, b in DIR.values())}


def edge8(m):
    return {(x, z) for (x, z) in m if any((x + a, z + b) not in m for a in (-1, 0, 1) for b in (-1, 0, 1))}


def grow(m, k=1, round_=True):
    out = set(m)
    for (x, z) in edge8(m):
        for a in range(-k, k + 1):
            for b in range(-k, k + 1):
                if not round_ or math.hypot(a, b) <= k + 0.35:
                    out.add((x + a, z + b))
    return out


def dist(m, cheb):
    xs = [p[0] for p in m]; zs = [p[1] for p in m]
    x0, z0 = min(xs) - 1, min(zs) - 1
    a = np.zeros((max(xs) - x0 + 2, max(zs) - z0 + 2), bool)
    for x, z in m: a[x - x0, z - z0] = True
    d = nd.distance_transform_cdt(a, "chessboard") if cheb else np.maximum(1, np.floor(nd.distance_transform_edt(a) + .35)).astype(int)
    return {(x, z): int(d[x - x0, z - z0]) for x, z in m}


# default roof: flared eave, then 1:1, then steeper to the ridge (heights in half blocks)
FLARE = [1, 2, 3, 5, 7, 9, 11, 13, 15, 18, 21, 24, 27, 30, 33, 36, 39, 42, 45, 48]


def roof(w, m, y, mat="dark_oak", trim="pale_oak", prof=FLARE, cheb=True, full=None, cap=99, hollow=True):
    """Hip roof over any footprint. y = the block layer of the eave. Returns {cell: top y}."""
    full = full or mat + "_planks"
    d = dist(m, cheb); tops = {}
    for (x, z), k in d.items():
        k = min(k, cap); h = prof[min(k, len(prof)) - 1]; p = prof[k - 2] if k > 1 else 0
        if k == cap and all(min(d.get((x + a, z + b), 0), cap) >= cap for a, b in DIR.values()): p = h - 1 if h % 2 else h - 2
        mm = trim if k == 1 else mat; fl = (trim + "_planks") if k == 1 else full
        inc = h - p; top = (h - 1) // 2          # layer holding the surface
        # solid below the surface block down to the outer neighbour's surface
        lo = max(0, (p - 1) // 2 if p else 0)
        for q in range(lo, top): w.set(x, y + q, z, fl)
        up = None
        best = k
        for f, (a, b) in DIR.items():
            q = d.get((x + a, z + b), 0)
            if q > best: best, up = q, f
        if up is None and k > 1:
            for f, (a, b) in DIR.items():        # diagonal corner of a hip: face along either downhill side
                if d.get((x - a, z - b), 0) < k and d.get((x - a, z - b), 0) > 0: up = f; break
        if h % 2:                                # surface ends on a half block
            w.set(x, y + top, z, slab(mm))
        elif inc >= 2 and up and mat and cheb:
            w.set(x, y + top, z, stair(mm, up))
        else:
            w.set(x, y + top, z, slab(mm, True) if inc == 1 else fl)
        tops[(x, z)] = y + top
    return tops


def dome(w, cx, cz, r, y, h, mat="waxed_oxidized_cut_copper", rib="stripped_pale_oak_log", ribs=8, power=2.0, thick=1.25, glass_every=None):
    """Shell dome of radius r and height h with straight ribs."""
    for dy in range(h + 1):
        t = dy / h
        ro = r * (1 - t ** power) ** (1 / 2) if t < 1 else 0
        tn = (dy + 1) / h
        ri = r * max(0, 1 - tn ** power) ** .5 if tn < 1 else -1
        for x, z in disc(cx, cz, ro):
            q = math.hypot(x - cx, z - cz)
            if q > min(ri, ro - thick) - .1:
                a = (math.degrees(math.atan2(z - cz, x - cx)) + 360) % 360
                near = min(abs((a - i * 360 / ribs + 180) % 360 - 180) for i in range(ribs))
                w.set(x, y + dy, z, rib if near * math.pi / 180 * max(q, 1) < .72 else mat)


def spire(w, cx, cz, r, y, h, mat="waxed_oxidized_cut_copper", curve=1.6, tip=5):
    for dy in range(h):
        q = r * (1 - dy / h) ** curve
        for x, z in disc(cx, cz, max(q - .2, 0)):
            w.set(x, y + dy, z, mat)
    for i in range(tip): w.set(cx, y + h + i, cz, "end_rod" if i == tip - 1 else "pale_oak_fence" if i else "gold_block")


def floor(w, m, y, field=None, border="dark_oak_planks", under=None):
    e = edge8(m)
    for x, z in m:
        if (x, z) in e and border: b = border
        else: b = field(x, z) if callable(field) else (field or birch_floor(x, z))
        w.set(x, y, z, b)
        if under: w.set(x, y - 1, z, under)


def birch_floor(x, z):
    k = (x + 2 * (z // 2)) % 8
    return "stripped_birch_log[axis=z]" if k in (0,) else "birch_planks"


def parquet(a="birch_planks", b="pale_oak_planks", n=2):
    return lambda x, z: a if ((x // n) + (z // n)) % 2 else b


def herring(x, z):
    return ("stripped_birch_log[axis=x]" if ((x + z) // 2) % 2 else "stripped_birch_log[axis=z]")


def rug(w, x0, z0, x1, z1, y, a, b=None, c=None):
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            k = min(x - x0, x1 - x, z - z0, z1 - z)
            w.set(x, y, z, (a if k == 0 or b is None else b if k == 1 or c is None else c) + "_carpet")


GL = "glass_pane"


def bay(w, cells, F, out, kind="window", H=6, wall=WALL, frame=DARK, arch=PALE, box=True):
    """One wall bay between columns: cells = list of (x,z) left to right (3 or 5 wide), F = floor block y,
    out = outward direction. kinds: window, tall, arcade, door, solid."""
    n = len(cells); L = None
    (ax, az), (bx, bz) = cells[0], cells[-1]
    along = "east" if bx > ax else "west" if bx < ax else ("south" if bz > az else "north")
    ox, oz = DIR[out]
    for i, (x, z) in enumerate(cells):
        e = 0 if i == 0 else 1 if i == n - 1 else None
        for h in range(1, H + 1):
            y = F + h
            if kind == "solid": b = wall
            elif h == H: b = wall
            elif h == H - 1 and e is not None: b = stair(arch, OPP[along] if e == 0 else along, True)
            elif h == H - 1 and n == 5 and i in (1, 3): b = slab(arch, True)
            elif kind in ("arcade", "door"): b = "air"
            elif h == 1 and kind == "window": b = wall
            else: b = GL
            w.set(x, y, z, b)
        if box and kind == "window" and w.name(x + ox, F + 1, z + oz) in ("air", "cave_air"):
            pass


def column(w, x, z, y0, y1, mat=COL, cap=True):
    for y in range(y0, y1 + 1): w.set(x, y, z, mat + "[axis=y]")


def beam(w, m, y, mat=BEAM):
    """horizontal band around a footprint edge, logs laid along the wall"""
    e = edge(m)
    for x, z in e:
        ew = (x - 1, z) in e or (x + 1, z) in e
        w.set(x, y, z, f"{mat}[axis={'x' if ew else 'z'}]")


def is_air(n):
    return n in ("air", "cave_air", "short_grass", "tall_grass", "fern", "large_fern", "bush", "leaf_litter", "pink_petals", "wildflowers", "sunflower", "lilac", "peony", "rose_bush", "dandelion", "poppy", "allium",
                 "azure_bluet", "cornflower", "oxeye_daisy", "lily_of_the_valley", "firefly_bush", "glow_lichen", "vine", "orange_tulip", "pink_tulip", "red_tulip", "white_tulip", "brown_mushroom", "red_mushroom", "pointed_dripstone", "cobweb", "seagrass", "tall_seagrass", "sugar_cane")


def is_tree(n):
    return n.endswith(("_leaves", "_log", "_wood")) or n == "bee_nest"


def ground_y(w, x, z, top=200):
    """highest solid natural-ish block at or below top (skips plants, trees and water)"""
    for y in range(top, Y0, -1):
        n = w.name(x, y, z)
        if not is_air(n) and not is_tree(n) and n not in ("water", "light"): return y
    return Y0


def pillar(w, x, z, y, mat="stripped_pale_oak_log[axis=y]", foot="polished_diorite", mx=90):
    """post from just under y down into the ground"""
    for k in range(1, mx):
        n = w.name(x, y - k, z)
        if not is_air(n) and n not in ("water", "light") and not is_tree(n):
            w.set(x, y - k, z, foot); return y - k
        w.set(x, y - k, z, mat)


def railing(w, cells, y, mat="pale_oak_fence", post="stripped_dark_oak_log[axis=y]", lamp=8, gate=()):
    """balustrade standing on y-1; every lamp-th cell (measured round the run) is a post with a lantern"""
    cells = list(cells)
    for x, z in cells:
        if (x, z) in gate: continue
        w.set(x, y, z, mat)
    if lamp:
        for i, (x, z) in enumerate(sorted(cells, key=lambda c: (math.atan2(c[1] - sum(q[1] for q in cells) / len(cells), c[0] - sum(q[0] for q in cells) / len(cells))))):
            if i % lamp == 0 and (x, z) not in gate:
                w.set(x, y, z, post); w.set(x, y + 1, z, "lantern")


def lamp_post(w, x, y, z, h=3, arm=None):
    """slender elven lamp: post, curled arm, hanging lantern. y = first block above the ground"""
    for k in range(h): w.set(x, y + k, z, "pale_oak_fence" if k else "stripped_dark_oak_log[axis=y]")
    w.set(x, y + h, z, "pale_oak_slab" if arm else "stripped_birch_log[axis=y]")
    if arm:
        dx, dz = DIR[arm]
        w.set(x + dx, y + h, z + dz, "pale_oak_slab[type=bottom]"); w.set(x + dx, y + h - 1, z + dz, "lantern[hanging=true]")
    else: w.set(x, y + h + 1, z, "lantern")


def flight(w, x, z, y, f, n, wd, mat="birch", side="pale_oak", rail=True, under="solid", fill="pale_oak_planks", clear=4):
    """Straight flight of n steps climbing towards f. (x, z) = centre of the first step, whose block
    layer is y (its top is y+1). wd = half width of the treads; a stringer runs each side."""
    dx, dz = DIR[f]; px, pz = -dz, dx
    for i in range(n):
        cx, cz, cy = x + dx * i, z + dz * i, y + i
        for s in range(-wd - 1, wd + 2):
            a, b = cx + px * s, cz + pz * s
            if abs(s) <= wd:
                w.set(a, cy, b, stair(mat, f)); 
                w.set(a, cy - 1, b, stair("dark_oak", OPP[f], True) if under == "open" else fill)
                for k in range(1, clear + 1): clear_cell(w, a, cy + k, b)
            else:
                w.set(a, cy, b, side + "_planks"); w.set(a, cy - 1, b, stair("dark_oak", OPP[f], True) if under == "open" else fill)
                for k in range(1, clear + 1): clear_cell(w, a, cy + k, b)
                if rail:
                    w.set(a, cy + 1, b, "pale_oak_fence")
                    if i in (0, n - 1): w.set(a, cy + 1, b, "stripped_dark_oak_log[axis=y]"); w.set(a, cy + 2, b, "lantern")
            if under == "solid":
                q = cy - 2
                while q > Y0 and (is_air(w.name(a, q, b)) or w.name(a, q, b) == "water"):
                    w.set(a, q, b, fill if abs(s) > wd else "stripped_pale_oak_log[axis=y]"); q -= 1
    return x + dx * n, z + dz * n, y + n - 1


def clear_cell(w, x, y, z):
    n = w.name(x, y, z)
    if n not in ("air", "light") : w.set(x, y, z, "air")


def pot(w, x, y, z, plant): w.set(x, y, z, "potted_" + plant)


def tree_cherry(w, x, y, z, seed=0, h=6, r=4, log="cherry_log", leaf="cherry_leaves"):
    """a natural-looking cherry with two arching limbs, for replanting"""
    rnd = random.Random(seed * 7919 + x * 31 + z)
    for k in range(h): w.set(x, y + k, z, log + "[axis=y]")
    heads = []
    a = rnd.choice(list(DIR))
    for f, up, ln in ((a, h - 2, 3), (OPP[a], h - 3, 2 + rnd.randint(0, 1))):
        dx, dz = DIR[f]; ax = "x" if dx else "z"
        for i in range(1, ln + 1): w.set(x + dx * i, y + up, z + dz * i, f"{log}[axis={ax}]")
        for k in range(1, 3): w.set(x + dx * ln, y + up + k, z + dz * ln, log + "[axis=y]")
        heads.append((x + dx * ln, y + up + 3, z + dz * ln))
    heads.append((x, y + h, z))
    for hx, hy, hz in heads:
        for dy, rr in ((0, r - .4), (1, r), (2, r - 1), (3, r - 2.4)):
            for a_, b_ in disc(hx, hz, rr):
                if is_air(w.name(a_, hy + dy - 1, b_)) and not (math.hypot(a_ - hx, b_ - hz) > rr - .8 and hsh(a_, hy + dy, b_) < .25):
                    w.set(a_, hy + dy - 1, b_, leaf + "[persistent=true]")
        for a_, b_ in edge(disc(hx, hz, r - .4)):
            if hsh(a_, 3, b_) < .4 and is_air(w.name(a_, hy - 2, b_)): w.set(a_, hy - 2, b_, leaf + "[persistent=true]")


FLOWERS = ["white_tulip", "pink_tulip", "lily_of_the_valley", "allium", "azure_bluet", "oxeye_daisy", "cornflower"]


def flower_bed(w, m, y=None, mix=FLOWERS, dens=.7, seed=0, tall=("lilac", "peony", "rose_bush")):
    for x, z in m:
        g = ground_y(w, x, z) if y is None else y
        if w.name(x, g, z) not in ("grass_block", "dirt", "moss_block", "podzol"): w.set(x, g, z, "grass_block")
        if not is_air(w.name(x, g + 1, z)) or not is_air(w.name(x, g + 2, z)): continue
        w.set(x, g + 2, z, "air") if w.name(x, g + 2, z) != "air" else None
        r = hsh(x, z, 0, seed)
        if r < dens * .16 and tall:
            t = tall[int(hsh(x, z, 1, seed) * len(tall))]; w.set(x, g + 1, z, t + "[half=lower]"); w.set(x, g + 2, z, t + "[half=upper]")
        elif r < dens: w.set(x, g + 1, z, mix[int(hsh(x // 2, z // 2, 2, seed) * len(mix))])
        else: w.set(x, g + 1, z, "pink_petals[flower_amount=%d]" % (1 + int(hsh(x, z, 3) * 4)))


# --- finishing: the game works these out from the neighbours; do the same so previews and the diff match ----------
def finish(w):
    ch = np.argwhere(w.g != w.orig)
    near = np.zeros(w.g.shape, bool); near[tuple(ch.T)] = True
    near = nd.binary_dilation(near, iterations=1)
    P = [parse(n) for n in w.names]
    conn = np.array([n.endswith(("_fence", "_pane", "_bars", "_stairs")) or n.endswith("_wall") for n, _ in P])
    for i, j, k in np.argwhere(near & conn[w.g]):
        x, y, z = i + X0, j + Y0, k + Z0
        n, p = parse(w.names[w.g[i, j, k]]); p = dict(p)
        if n.endswith("_stairs"):
            f = p["facing"]; sh = "straight"
            def st(d):
                q, r = parse(w.get(x + DIR[d][0], y, z + DIR[d][1])); return r if q.endswith("_stairs") and r["half"] == p["half"] else None
            def diff(d):
                r = st(d); return not r or r["facing"] != f
            a = st(f)
            if a and a["facing"] in (CW[f], CCW[f]) and diff(OPP[a["facing"]]): sh = "outer_left" if a["facing"] == CCW[f] else "outer_right"
            else:
                a = st(OPP[f])
                if a and a["facing"] in (CW[f], CCW[f]) and diff(a["facing"]): sh = "inner_left" if a["facing"] == CCW[f] else "inner_right"
            p["shape"] = sh
        else:
            for d, (dx, dz) in DIR.items():
                q, r = parse(w.get(x + dx, y, z + dz)); c = False
                if n.endswith("_fence"): c = q.endswith("_fence") and ((q == "nether_brick_fence") == (n == "nether_brick_fence")) or full(q, r, OPP[d]) or (q.endswith("_fence_gate") and r["facing"] in (CW[d], CCW[d]))
                elif n.endswith("_wall"): c = q.endswith(("_wall", "_pane", "_bars")) or full(q, r, OPP[d]) or (q.endswith("_fence_gate") and r["facing"] in (CW[d], CCW[d]))
                else: c = q.endswith(("_pane", "_bars", "_wall")) or q == "glass" or full(q, r, OPP[d])
                p[d] = ("low" if c else "none") if n.endswith("_wall") else ("true" if c else "false")
            if n.endswith("_wall"):
                line = (p["north"] != "none") == (p["south"] != "none") and (p["east"] != "none") == (p["west"] != "none") and (p["north"] != "none") != (p["east"] != "none")
                p["up"] = "false" if line and is_air(w.name(x, y + 1, z)) else "true"
        w.g[i, j, k] = w.id(n + "[" + ",".join(f"{a}={b}" for a, b in p.items()) + "]")


_full = {}


def full(n, p, side):
    """does this block offer a full face on that side (for fence/pane connections)?"""
    if n.endswith("_stairs"): return p.get("facing") == side and False or p.get("facing") == side
    if n.endswith("_slab"): return p.get("type") == "double"
    if n not in _full:
        _full[n] = False if n.endswith(("_leaves", "shulker_box")) or n in ("melon", "pumpkin", "carved_pumpkin", "jack_o_lantern") else (bool(opaque(n)) or n in ("glass", "sea_lantern", "glowstone") or n.endswith(("_stained_glass", "_log", "_wood", "froglight")))
    return _full[n]


def label(path, box, px, step=10):
    from PIL import ImageDraw
    im = Image.open(path); d = ImageDraw.Draw(im)
    for x in range(box[0] - box[0] % step + step, box[3], step): d.line([((x - box[0]) * px, 0), ((x - box[0]) * px, 9)], fill="yellow"); d.text(((x - box[0]) * px + 2, 0), str(x), fill="yellow")
    for z in range(box[2] - box[2] % step + step, box[5], step): d.line([(0, (z - box[2]) * px), (9, (z - box[2]) * px)], fill="yellow"); d.text((0, (z - box[2]) * px + 1), str(z), fill="yellow")
    im.save(path)
