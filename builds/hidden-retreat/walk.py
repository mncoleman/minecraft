"""Walkability: which floor cells can a player reach on foot without jumping, and where are the
bad steps? Uses the same rule as the game: 0.6 is the tallest step, stairs count from their low side."""
from collections import deque
from kit import *

_h = {}


def shape(w, i):
    """(solid height 0..1.5 of the block in a cell, stair facing or None, passable for the body)"""
    if i in _h: return _h[i]
    n, p = parse(w.names[i]); r = (1.0, None, False)
    if n in ("air", "cave_air", "light", "water", "bubble_column") or is_air(n) or n.endswith(("_sign", "_banner", "torch", "_button", "_plate", "_rail", "_wire", "_sapling", "_head", "_skull")) or n in ("lever", "rail", "tripwire", "repeater", "comparator", "ladder", "end_rod", "spore_blossom", "glow_berries", "cave_vines", "cave_vines_plant", "string", "pale_hanging_moss", "hanging_roots", "red_shrub", "dead_bush"): r = (0.0, None, True)
    if n in ("repeater", "comparator"): r = (.125, None, True)
    elif n in ("end_rod",): r = (1.0, None, False)
    elif n.endswith("_carpet"): r = (.0625, None, True)
    elif n.endswith("_door"): r = (0.0, None, True)
    elif n.endswith("_fence_gate"): r = (0.0, None, True)
    elif n.endswith("_slab"): r = {"bottom": (.5, None, False), "top": (1.0, None, False), "double": (1.0, None, False)}[p["type"]]
    elif n.endswith("_stairs"): r = (1.0, p["facing"] if p["half"] == "bottom" else None, False)
    elif n.endswith("_trapdoor"): r = (0.0, None, True) if p["open"] == "true" else ((.1875, None, False) if p["half"] == "bottom" else (1.0, None, False))
    elif n.endswith(("_fence", "_wall")): r = (1.5, None, False)
    elif n in ("lily_pad",): r = (.09, None, True)
    elif n in ("lantern", "soul_lantern") or n.endswith(("candle", "_lantern")): r = (.6, None, False)
    elif n == "dirt_path": r = (.9375, None, False)
    elif n.endswith("_bed"): r = (.5625, None, False)
    _h[i] = r
    return r


def surfaces(w, x, z, y0, y1):
    """[(feet height, stair facing)] for one column"""
    out = []; col = w.g[x - X0, :, z - Z0]
    for y in range(y0, y1):
        j = y - Y0; h, f, pas = shape(w, int(col[j]))
        if h > 1.0: continue
        if pas and h == 0:
            continue
        feet = y + h
        # the body needs 1.8 free above the feet
        ok = True
        for q in range(y + 1, int(math.ceil(feet + 1.8))):
            hh, _, pp = shape(w, int(col[q - Y0]))
            n, p = parse(w.names[col[q - Y0]])
            if pp: continue
            if n.endswith("_slab") and p["type"] == "top" and q + .5 >= feet + 1.8: continue
            if n.endswith("_trapdoor") and p["half"] == "top" and q + .8 >= feet + 1.8: continue
            ok = False; break
        if ok: out.append((feet, f))
    return out


def reach(w, start, box, limit=2_000_000):
    """flood from (x, feet y, z); returns {(x, z, feet)}"""
    x0, y0, z0, x1, y1, z1 = box; S = {}
    def col(x, z):
        if (x, z) not in S: S[(x, z)] = surfaces(w, x, z, y0, y1)
        return S[(x, z)]
    s = min(col(start[0], start[2]), key=lambda q: abs(q[0] - start[1])); seen = {(start[0], start[2], s[0])}; q = deque([(start[0], start[2], s)])
    while q and len(seen) < limit:
        x, z, (h, f) = q.popleft()
        for d, (dx, dz) in DIR.items():
            a, b = x + dx, z + dz
            if not (x0 <= a <= x1 and z0 <= b <= z1): continue
            for hh, ff in col(a, b):
                if (a, b, hh) in seen: continue
                df = hh - h
                ok = abs(df) <= .6 or (0 < df <= 1.0 and ff == d) or (-1.0 <= df < 0 and f == OPP[d])
                if ok: seen.add((a, b, hh)); q.append((a, b, (hh, ff)))
    return seen


def can(seen, x, y, z, r=1, dy=1.1):
    return any((x + a, z + b, h) in seen for a in range(-r, r + 1) for b in range(-r, r + 1) for h in [v for v in np.arange(math.floor(y - dy) , y + dy + .01, .0625)])


def lightmap(w, box):
    """block light in a box, for spotting places where monsters could spawn (light 0)"""
    t = tables(w); g = np.ascontiguousarray(w.g[box[0] - X0:box[3] - X0 + 1, box[1] - Y0:box[4] - Y0 + 1, box[2] - Z0:box[5] - Z0 + 1])
    L = np.zeros(g.shape, np.uint8)
    import world
    world._lib.light(world._p(g), *g.shape, world._p(t["emit"]), world._p(t["op"]), world._p(L))
    return L


def dark(w, cells, box):
    """of the standable cells (x, z, feet) return those whose block light is 0"""
    L = lightmap(w, box)
    return [(x, h, z) for x, z, h in cells if box[0] <= x <= box[3] and box[2] <= z <= box[5] and box[1] <= math.ceil(h - .01) <= box[4] and L[x - box[0], math.ceil(h - .01) - box[1], z - box[2]] == 0]
