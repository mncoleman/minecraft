"""The big ring: lake walk, dock, falls bridge, three gardens, west cave, grand stair, arrival and rim path."""
from kit import *

SPECIAL = {"signs": [], "containers": [], "entities": []}
MAP = []
LOGS = {}                      # path cells we lay: (x, z, y)
QZ = "smooth_quartz"


def wet(w, x, y, z): return w.name(x, y, z) in ("water", "bubble_column", "lava")


def put(w, x, y, z, s):
    """set, but never on water (the falls and their pool stay exactly as they are)"""
    if not wet(w, x, y, z): w.set(x, y, z, s)


def g0(w, x, z, top=200):
    """natural ground as it was before we started"""
    for y in range(top, Y0, -1):
        n = w.orig_name(x, y, z)
        if not is_air(n) and not is_tree(n) and n not in ("water", "light", "lava"): return y
    return Y0


# --- a network of level walks ---------------------------------------------------------------
class Net:
    def __init__(self, w): self.w, self.c, self.open, self.lamps = w, {}, set(), []

    def add(self, x, z, y, kind, block=None, f=None, style="wood", pr=1, s=0):
        o = self.c.get((x, z))
        if o and o["pr"] > pr: return
        if o and o["pr"] == pr and o["kind"] == "core" and kind == "edge": return
        if o and o["kind"] == "stair" and kind != "stair": return
        self.c[(x, z)] = dict(y=y, kind=kind, block=block, f=f, style=style, pr=pr, s=s)

    def run(self, nodes, y, flights=(), R=10, core=1.55, edge=2.6, style="wood"):
        pts = []; P = [np.array(p, float) for p in nodes]
        cur = P[0]
        for i in range(1, len(P)):
            if i < len(P) - 1:
                a, b, c = P[i - 1], P[i], P[i + 1]; la, lc = np.linalg.norm(b - a), np.linalg.norm(c - b)
                k = min(R, la / 2, lc / 2); e, q = b + (a - b) / la * k, b + (c - b) / lc * k
                for t in np.linspace(0, 1, max(2, int(np.linalg.norm(e - cur) * 4))): pts.append(cur + (e - cur) * t)
                for t in np.linspace(0, 1, 24): pts.append(e * (1 - t) ** 2 + 2 * b * t * (1 - t) + q * t * t)
                cur = q
            else:
                for t in np.linspace(0, 1, max(2, int(np.linalg.norm(P[i] - cur) * 4))): pts.append(cur + (P[i] - cur) * t)
        pts = np.array(pts); S = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        # levels along the run
        ev = []
        for (fx, fz, d, n) in flights:
            dx, dz = DIR[d]
            i0 = int(np.argmin(np.hypot(pts[:, 0] - fx, pts[:, 1] - fz))); i1 = int(np.argmin(np.hypot(pts[:, 0] - fx - dx * (n - 1), pts[:, 1] - fz - dz * (n - 1))))
            ev.append((min(S[i0], S[i1]) - .5, max(S[i0], S[i1]) + .5, n if i1 > i0 else -n, fx, fz, d, n))
        ev.sort()
        def lev(s):
            l = y
            for a, b, dn, *_ in ev:
                if s > (a + b) / 2: l += dn
            return l
        best = {}
        for (px, pz), s in zip(pts, S):
            for x in range(int(px - edge - 1), int(px + edge + 2)):
                for z in range(int(pz - edge - 1), int(pz + edge + 2)):
                    q = math.hypot(x - px, z - pz)
                    if q <= edge and q < best.get((x, z), (9,))[0] - 1e-9: best[(x, z)] = (q, s)
        l = y
        for a, b, dn, fx, fz, d, n in ev:
            base = l if dn > 0 else l + dn
            dx, dz = DIR[d]; px, pz = -dz, dx
            for i in range(n):
                for t in range(-2, 3):
                    self.add(fx + dx * i + px * t, fz + dz * i + pz * t, base + 1 + i, "stair", f=d, block=abs(t) == 2, style=style, pr=3, s=0 if i in (0, n - 1) else 1)
            l += dn
        for (x, z), (q, s) in best.items():
            self.add(x, z, lev(s), "core" if q <= core else "edge", style=style, s=s)
        self.last = l
        return pts, S, lev

    def deck(self, m, y, fn=None, style="wood", pr=2, band=True):
        e = edge8(m)
        for x, z in m: self.add(x, z, y, "edge" if band and (x, z) in e else "core", block=None if band and (x, z) in e else (fn(x, z) if fn else None), style=style, pr=pr, s=.5)

    def lay(self):
        w, c = self.w, self.c
        E = {"wood": ("pale_oak_planks", "dark_oak_slab[type=top]", "stripped_birch_log[axis=y]"), "stone": ("smooth_quartz", "polished_diorite_slab[type=top]", "calcite")}
        for (x, z), d in c.items():
            y, st = d["y"], d["style"]; ed, und, post = E[st]
            for k in range(1, 5):
                n = w.name(x, y + k, z)
                if n in ("air",) or n in ("water", "lava") : continue
                if n.endswith("_log") and n.startswith(("cherry", "oak", "birch")) and not n.startswith("stripped"): continue
                if n.endswith("_leaves") and k > 3: continue
                if d["kind"] == "edge" and any(wet(w, x + a, y + k, z + b) for a, b in DIR.values()): continue   # never open a spring
                w.set(x, y + k, z, "air")
            for k in (5, 6):                         # no flowers left hanging over a cutting
                if is_air(w.name(x, y + k - 1, z)) and w.name(x, y + k, z) != "air" and is_air(w.name(x, y + k, z)) or w.name(x, y + k, z) in ("bush", "firefly_bush", "short_grass", "tall_grass", "fern", "large_fern", "pink_petals", "leaf_litter"):
                    if is_air(w.name(x, y + k - 1, z)): w.set(x, y + k, z, "air")
            if d["kind"] == "stair":
                m = "birch" if st == "wood" else "polished_diorite"
                b = (ed if d["block"] else stair(m, d["f"]))
            elif d["kind"] == "edge": b = ed
            else: b = d["block"] or (("stripped_birch_log[axis=x]" if int(d["s"]) % 9 == 4 else "birch_planks") if st == "wood" else ("calcite" if hsh(x, z, 5) < .4 else "polished_diorite"))
            put(w, x, y, z, b)
            if is_air(w.name(x, y - 1, z)) and (d["kind"] != "core"): put(w, x, y - 1, z, und if d["kind"] == "edge" else ed)
        # posts under the edges
        posts = []
        rim = [p for p, d in c.items() if any((p[0] + a, p[1] + b) not in c for a, b in DIR.values())]
        for (x, z) in sorted(rim, key=lambda p: (c[p]["s"], p)):
            y = c[(x, z)]["y"]; g = g0(w, x, z, y - 1)
            if y - g < 2 or any(math.hypot(x - a, z - b) < 5.5 for a, b in posts): continue
            q = y - 1; ok = True
            depth = sum(wet(w, x, k, z) for k in range(g + 1, y))
            if depth > 14 and w.orig_name(x, y - 1, z) != "water" and depth > 24: continue
            posts.append((x, z))
            for k in range(g, y): w.set(x, k, z, E[c[(x, z)]["style"]][2])
        # rails where there is a drop, lamp posts where there is none
        rails = set(); flat = []
        for (x, z) in rim:
            d = c[(x, z)]; y = d["y"]; dr = 0; up = False
            for a, b in DIR.values():
                p = (x + a, z + b)
                if p in c: continue
                if p in self.open: dr = -99; break
                gg = ground_y(w, p[0], p[1], y + 3)
                dr = max(dr, y - gg)
                if gg > y: up = True
            if dr >= 3 or (dr >= 1 and d["kind"] == "stair"): rails.add((x, z))
            elif dr > -9: flat.append((x, z))
        lit = []
        for (x, z) in sorted(rails, key=lambda p: (c[p]["s"], p)):
            d = c[(x, z)]; y = d["y"]
            if not is_air(w.name(x, y + 1, z)): continue
            if all(math.hypot(x - a, z - b) >= 7.5 for a, b in lit) and is_air(w.name(x, y + 2, z)):
                w.set(x, y + 1, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 2, z, "lantern"); lit.append((x, z))
            else: w.set(x, y + 1, z, "pale_oak_fence")
        for (x, z) in sorted(flat, key=lambda p: (c[p]["s"], p)):
            if any(math.hypot(x - a, z - b) < 8.5 for a, b in lit): continue
            for a, b in DIR.values():
                p = (x + a, z + b)
                if p in c or p in self.open: continue
                g = ground_y(w, p[0], p[1], c[(x, z)]["y"] + 3)
                if -2 <= g - c[(x, z)]["y"] <= 3 and all(is_air(w.name(p[0], g + k, p[1])) for k in range(1, 6)) and not wet(w, p[0], g + 1, p[1]):
                    lamp_post(w, p[0], g + 1, p[1], h=3 + max(0, c[(x, z)]["y"] - g), arm=next(k for k, v in DIR.items() if v == (-a, -b))); lit.append((x, z)); break


def gazebo(w, cx, cz, r, y, n=8, h=5, roof_="dome", mat="waxed_oxidized_cut_copper", floor_=True, seats=True, gaps=("north", "south", "east", "west"), tip=3):
    """open pavilion standing on deck level y: slim columns, pointed arches, shallow copper dome"""
    e = edge8(disc(cx, cz, r)); cols = []
    for i in range(n):
        a = 2 * math.pi * (i + .5) / n
        p = min(e, key=lambda q: math.hypot(q[0] - cx - r * math.cos(a), q[1] - cz - r * math.sin(a)))
        cols.append(p)
        for k in range(1, h + 1): put(w, p[0], y + k, p[1], "stripped_pale_oak_log[axis=y]" if k > 1 else "stripped_dark_oak_log[axis=y]")
    for x, z in e:
        w.set(x, y + h + 1, z, "stripped_dark_oak_log[axis=%s]" % ("x" if (x - 1, z) in e or (x + 1, z) in e else "z"))
        if (x, z) in cols: continue
        near = min(cols, key=lambda q: math.hypot(q[0] - x, q[1] - z)); dd = max(abs(near[0] - x), abs(near[1] - z))
        if dd == 1:
            f = ("east" if near[0] > x else "west") if abs(near[0] - x) >= abs(near[1] - z) else ("south" if near[1] > z else "north")
            w.set(x, y + h, z, stair("pale_oak", f, True))
        elif seats:
            d = max(((abs(x - cx), "x"), (abs(z - cz), "z")))[1]
            side = ("west" if x < cx else "east") if d == "x" else ("north" if z < cz else "south")
            if side not in gaps: w.set(x, y + 1, z, stair("birch", side))
    out = disc(cx, cz, r + 1)
    for x, z in out:
        q = math.hypot(x - cx, z - cz)
        if q > r - .6: w.set(x, y + h + 2, z, slab("pale_oak"))
    H = r + 3
    top = swoop(w, cx, cz, r + 1, y + h + 2, H)
    w.set(cx, top, cz, "gold_block")
    for k in range(1, tip): w.set(cx, top + k, cz, "pale_oak_fence" if k < tip - 1 else "end_rod")
    w.set(cx, y + h - 1, cz, "lantern[hanging=true]")
    for k in range(y + h, top):
        if not is_air(w.name(cx, k, cz)): break
        w.set(cx, k, cz, "iron_chain[axis=y]")


def swoop(w, cx, cz, R, y, H, mat="waxed_oxidized_cut_copper", power=1.75):
    """elven roof: low wide eaves sweeping up to a slender point, laid in half-block steps"""
    m = disc(cx, cz, R); hh = {p: int(round(2 * H * max(0, 1 - math.hypot(p[0] - cx, p[1] - cz) / (R + .3)) ** power)) for p in m}
    e = edge8(m)
    for (x, z), h in hh.items():
        if (x, z) in e: w.set(x, y, z, slab("pale_oak")); continue
        h = max(h, 1); lo = min([hh.get((x + a, z + b), 0) for a, b in DIR.values()] + [h]) // 2
        for q in range(lo, h // 2): w.set(x, y + q, z, mat)
        if h % 2: w.set(x, y + h // 2, z, slab(mat))
    return y + max(hh.values()) // 2


def bench(w, x, y, z, f, n=3, m="birch"):
    """bench whose sitter looks towards f, n long, with dark arm rests"""
    px, pz = -DIR[f][1], DIR[f][0]
    for i in range(n): w.set(x + px * i, y, z + pz * i, stair(m, OPP[f]))
    for i, s in ((-1, 0), (n, 0)): w.set(x + px * i, y, z + pz * i, "dark_oak_trapdoor[facing=%s,half=bottom,open=true]" % (next(k for k, v in DIR.items() if v == ((-px, -pz) if i < 0 else (px, pz)))))


def arbour(w, x, z, y, axis, hw=2, h=4, leaf="flowering_azalea_leaves"):
    """flower-hung arch over a path. axis = direction the path runs ('x' or 'z')"""
    px, pz = (0, 1) if axis == "x" else (1, 0)
    for s in (-hw - 1, hw + 1):
        a, b = x + px * s, z + pz * s; g = ground_y(w, a, b, y + 1)
        for k in range(g + 1, y + h + 1): put(w, a, k, b, "stripped_dark_oak_log[axis=y]" if k <= y + 1 else "pale_oak_fence")
    for s in range(-hw - 1, hw + 2):
        a, b = x + px * s, z + pz * s; up = {0: 2, 1: 2, 2: 1, 3: 0}[min(3, abs(s))]
        w.set(a, y + h + up, b, leaf + "[persistent=true]"); 
        if abs(s) >= 1 and hsh(a, b, 7) < .8 and is_air(w.name(a, y + h + up + 1, b)) and abs(s) > 1: w.set(a, y + h + up + 1, b, "azalea_leaves[persistent=true]")
    w.set(x, y + h + 1, z, "lantern[hanging=true]")


def gate(w, x, z, y, axis, hw=2, h=6, stone=True):
    """elven gate: two tapering pylons and a pointed arch across a path running along axis"""
    px, pz = (0, 1) if axis == "x" else (1, 0); m, st = ("calcite", "smooth_quartz") if stone else ("stripped_pale_oak_log[axis=y]", "pale_oak")
    lo, hi = (("north", "south") if axis == "x" else ("west", "east"))
    for s in (-hw - 1, hw + 1, -hw - 2, hw + 2):
        a, b = x + px * s, z + pz * s; g = ground_y(w, a, b, y + 1); top = y + h if abs(s) == hw + 1 else y + h - 3
        for k in range(g + 1, top + 1): put(w, a, k, b, "polished_diorite" if k <= y + 1 else m)
        w.set(a, top + 1, b, "lantern" if abs(s) == hw + 2 else stair(st, hi if s < 0 else lo))
    prof = {hw: h, hw - 1: h + 1, 0: h + 2}
    for s in range(-hw, hw + 1):
        a, b = x + px * s, z + pz * s; t = prof[abs(s)] if abs(s) in prof else h + 1
        if s: w.set(a, y + t, b, stair(st, lo if s < 0 else hi, True)); w.set(a, y + t + 1, b, stair(st, hi if s < 0 else lo))
        else: w.set(a, y + t, b, QZ if stone else "pale_oak_planks"); w.set(a, y + t + 1, b, "gold_block"); w.set(a, y + t + 2, b, "end_rod"); w.set(a, y + t - 1, b, "lantern[hanging=true]")


def sign(w, x, y, z, face, lines, wood="pale_oak"):
    r = {"south": 0, "west": 4, "north": 8, "east": 12}[face]
    w.set(x, y, z, f"{wood}_sign[rotation={r}]"); SPECIAL["signs"].append(dict(pos=[x, y, z], front=lines, color="black", glowing=True))


def lotus(w, x, z, mat="cherry"):
    """lotus lantern: a lamp floating at lake level that its own lid (an inverted daylight sensor) lights at dusk"""
    if w.name(x, 62, z) != "water" or any(w.name(x + a, 63, z + b) != "air" for a in (-1, 0, 1) for b in (-1, 0, 1)): return False
    w.set(x, 62, z, "redstone_lamp"); w.set(x, 63, z, "daylight_detector[inverted=true]")
    for f, (a, b) in DIR.items(): w.set(x + a, 63, z + b, f"{mat}_trapdoor[facing={f},half=bottom,open=false]")
    return True


# --- the pieces ----------------------------------------------------------------------------
RING = [(80, 30), (82, 14), (82, 0), (99, -12), (99, -32), (106, -48), (99, -66), (84, -80), (66, -84), (56, -78), (24, -78), (12, -64), (5, -46), (-9, -38), (-9, 24), (-5, 38), (2, 55), (54, 55), (72, 47), (80, 30)]


def ring(n):
    n.run(RING, 66, [(82, 12, "north", 3), (99, -27, "south", 3), (-9, -33, "south", 3), (-9, -6, "north", 5), (34, 55, "east", 2)], R=13)


def falls_bridge(w, n):
    """grand arch in front of the falls pool, along z = -95"""
    zc = -95; X = (8, 53)
    # approach from the west lake walk
    n.run([(10, -62), (5, -70), (5, -94)], 66, [(5, -78, "north", 4)], R=8)
    n.deck(disc(4, -94, 4), 70)
    H = {}
    lv = 70
    for x in range(X[0], X[1] + 1):
        k = min(x - X[0], X[1] - x)
        H[x] = 70 + (k + 1 if k < 4 else 4 if k < 8 else k - 3 if k < 12 else 8)
    mid = {(x, z) for x, z in disc(30.5, zc, 4.6)}
    n.open |= {(x, zc + s) for x in H for s in range(-2, 3)}
    # arch rib and open spandrels
    def rib(x): return 66 + 10.4 * (1 - ((x - 30.5) / 24.5) ** 2)
    for x in range(6, 56):
        for s in (-2, 2):
            r = rib(x); a, b = int(math.floor(rib(x) - 1.6)), int(math.floor(r))
            if x in (6, 7, 54, 55): a = g0(w, x, zc + s, 72)
            slope = max(1, int(abs(rib(x) - rib(x + (1 if x > 30 else -1))) + 1))
            for y in range(a - slope + 1, b + 1):
                put(w, x, y, zc + s, "stripped_pale_oak_log[axis=y]" if (x - 6) % 6 < 1 else "pale_oak_planks")
            top = H.get(x, 70)
            if (x - 6) % 6 == 0:
                for y in range(b + 1, top): put(w, x, y, zc + s, "pale_oak_fence")
        for s in (-1, 0, 1):
            if (x - 6) % 6 == 0: put(w, x, int(rib(x)), zc + s, "stripped_dark_oak_log[axis=z]")
    for x, y in H.items():
        k = min(x - X[0], X[1] - x); st = k < 4 or 8 <= k < 12; f = "east" if x < 30 else "west"
        for s in range(-2, 3):
            z = zc + s
            for q in range(1, 5): 
                if not wet(w, x, y + q, z): w.set(x, y + q, z, "air")
            put(w, x, y, z, "pale_oak_planks" if abs(s) == 2 else stair("birch", f) if st else ("stripped_birch_log[axis=z]" if (x - 8) % 5 == 4 else "birch_planks"))
            put(w, x, y - 1, z, "dark_oak_slab[type=top]" if abs(s) == 2 and not st else "pale_oak_planks" if st else "dark_oak_slab[type=top]")
            if abs(s) == 2:
                if (x, z) in mid: continue
                post = k in (0, 3, 7, 12) or k == 16
                w.set(x, y + 1, z, "stripped_dark_oak_log[axis=y]" if post else "pale_oak_fence")
                if post: w.set(x, y + 2, z, "lantern")
    # falls pavilion on the crown
    for x, z in mid:
        put(w, x, 78, z, "pale_oak_planks" if (x, z) in edge8(mid) else parquet()(x, z)); put(w, x, 77, z, stair("dark_oak", "south" if z < zc - 2 else "north", True) if abs(z - zc) > 3 else "dark_oak_planks")
    for x, z in edge8(mid):
        if abs(z - zc) > 1: w.set(x, 79, z, "pale_oak_fence")
    gazebo(w, 30, zc, 4, 78, n=8, h=5, seats=False, tip=4)
    gazebo_fix = [(x, zc + s) for x in (26, 27, 34, 35) for s in (-1, 0, 1)]
    for x, z in gazebo_fix:
        for k in (79, 80, 81): w.set(x, k, z, "air")
    # east end, down to the lake walk and up to the star lawn
    n.deck(disc(57, zc, 3), 70)
    n.run([(57, -94), (57, -78)], 70, [(57, -88, "north", 4)], R=4)
    MAP.append(dict(name="Falls Bridge", kind="building", box={"from": [4, 66, -98], "to": [57, 95, -91]}, detail="High arched bridge with a copper-domed pavilion facing the great waterfall."))


def star_lawn(w, n):
    """stargazing lawn: an eight-pointed star of light in the grass with day beds round it"""
    cx, cz, y = 86, -110, 66
    n.run([(66, -84), (67, -98), (76, -106)], 66, R=8)
    m = disc(cx, cz, 11)
    for x, z in grow(m, 1):
        g = ground_y(w, x, z, y + 5)
        for q in range(y + 1, y + 6):
            if not is_tree(w.name(x, q, z)): w.set(x, q, z, "air")
        for q in range(min(g, y) - 1, y): w.set(x, q, z, "dirt") if is_air(w.name(x, q, z)) else None
        w.set(x, y, z, "grass_block")
    n.open |= grow(m, 2)
    for x, z in m:
        dx, dz = x - cx, z - cz; r = math.hypot(dx, dz); a = math.degrees(math.atan2(dz, dx)); i = round(a / 45); k = math.radians(a - 45 * i)
        R, inn = (9.4, 3.4) if i % 2 == 0 else (7.4, 3.0); u, v = r * math.cos(k), abs(r * math.sin(k)); ui, vi = inn * math.cos(math.pi / 8), inn * math.sin(math.pi / 8)
        if r > 10.2: b = "pale_oak_planks"
        elif r > 9.2: b = "birch_planks"
        elif r < 1.2: b = "pearlescent_froglight"
        elif v <= vi * (R - u) / (R - ui) + .25: b = "smooth_quartz" if i % 2 == 0 else "waxed_oxidized_cut_copper"
        else: b = None
        if b: w.set(x, y, z, b)
        elif hsh(x, z, 9) < .28: w.set(x, y + 1, z, "azure_bluet" if hsh(x, z, 2) < .5 else "lily_of_the_valley")
        elif hsh(x, z, 8) < .1: w.set(x, y, z, "verdant_froglight"); w.set(x, y + 1, z, "moss_carpet")
    for i in range(8):
        a = i * math.pi / 4; R = 9.5 if i % 2 == 0 else 8.1
        x, z = cx + round((R - 1) * math.cos(a)), cz + round((R - 1) * math.sin(a)); w.set(x, y, z, "pearlescent_froglight"); 
        if not is_air(w.name(x, y + 1, z)): w.set(x, y + 1, z, "air")
    # day beds facing the star, low lamps between them
    for f, (a, b) in DIR.items():
        if f == "west": continue
        px, pz = -b, a
        for s in (-3, 2):
            for u in (0, 1):
                x0, z0 = cx + a * 12 + px * (s + u), cz + b * 12 + pz * (s + u)
                x1, z1 = cx + a * 13 + px * (s + u), cz + b * 13 + pz * (s + u)
                for (p, q) in ((x0, z0), (x1, z1)):
                    g = ground_y(w, p, q, y + 6)
                    for t in range(min(g, y), y): w.set(p, t, q, "dirt")
                    w.set(p, y, q, "pale_oak_planks")
                    for t in range(1, 5): w.set(p, y + t, q, "air") if not w.name(p, y + t, q).endswith("_log") else None
                w.set(x0, y + 1, z0, "birch_slab"); w.set(x1, y + 1, z1, stair("birch", f))
        x, z = cx + a * 12, cz + b * 12; g = ground_y(w, x, z, y + 6)
        for t in range(g + 1, y + 1): w.set(x, t, z, "pale_oak_planks")
        w.set(x, y + 1, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 2, z, "lantern")
    # brass telescope on a tripod, off centre
    tx, tz = cx + 7, cz + 4
    w.set(tx, y, tz, "birch_planks"); w.set(tx, y + 1, tz, "dark_oak_fence"); w.set(tx, y + 2, tz, "grindstone[face=floor,facing=east]"); w.set(tx + 1, y + 2, tz, "waxed_lightning_rod[facing=east]"); w.set(tx - 1, y + 2, tz, "waxed_lightning_rod[facing=west]")
    MAP.append(dict(name="Star Lawn", kind="area", box={"from": [73, 64, -123], "to": [99, 74, -97]}, detail="Stargazing lawn: a glowing eight-pointed star with day beds."))


def rose_garden(w, n):
    """Rose and lilac terrace: a round knot garden with a gazebo in the middle"""
    cx, cz, y = -26, -22, 69
    R = 13; m = disc(cx, cz, R)
    for x, z in m:
        g = ground_y(w, x, z, y + 6)
        for q in range(y + 1, y + 7):
            if w.name(x, q, z) != "air": w.set(x, q, z, "air")
        for q in range(g, y): w.set(x, q, z, "dirt")
        w.set(x, y, z, "grass_block")
    # retaining kerb where the terrace stands above the lawn
    for x, z in grow(m, 1) - m:
        g = ground_y(w, x, z, y + 4)
        for q in range(g + 1 if g < y else y, y + 1): w.set(x, q, z, "calcite" if q < y else "pale_oak_planks")
    n.open |= grow(m, 2)
    for x, z in m:
        dx, dz = x - cx, z - cz; r = math.hypot(dx, dz); axis = min(abs(dx), abs(dz)); ring_ = 4.6 < r <= 5.7 or 9.4 < r <= 10.6
        if r <= 3.6: continue
        if axis <= 1 or ring_:
            w.set(x, y, z, "birch_planks" if axis == 0 or ring_ else "pale_oak_planks"); continue
        if r > R - .8: w.set(x, y + 1, z, "azalea_leaves[persistent=true]" if hsh(x, z) < .7 else "flowering_azalea_leaves[persistent=true]"); continue
        inner = r < 9.4; q = (dx > 0) + 2 * (dz > 0)
        edge_ = r < 6.4 or 8.6 < r < 9.5 or 10.6 < r < 11.4 or axis == 2
        if inner and edge_: w.set(x, y + 1, z, "azalea_leaves[persistent=true]"); continue
        if inner: tall, mix = (("rose_bush",), ["poppy", "red_tulip"]) if q in (0, 3) else (("lilac",), ["allium", "pink_tulip"])
        else: tall, mix = ("peony",), ["white_tulip", "lily_of_the_valley", "oxeye_daisy"]
        t = tall[0]
        if hsh(x, z, 4) < (.6 if inner else .3): w.set(x, y + 1, z, t + "[half=lower]"); w.set(x, y + 2, z, t + "[half=upper]")
        else: w.set(x, y + 1, z, mix[int(hsh(x, z, 5) * len(mix))])
    for x, z in disc(cx, cz, 4): w.set(x, y, z, "pale_oak_planks" if math.hypot(x - cx, z - cz) > 3.4 else radial(x - cx, z - cz)); [w.set(x, y + k, z, "air") for k in (1, 2, 3)]
    gazebo(w, cx, cz, 4, y, n=8, h=5, seats=False, tip=4)
    w.set(cx, y, cz, "pearlescent_froglight")
    # lamp standards where the ring paths cross the axes, arbours over the four ways in
    for a, b in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        for d in (4, 7):
            x, z = cx + a * d, cz + b * d; w.set(x, y, z, "pale_oak_planks"); [w.set(x, y + k, z, "air") for k in (1, 2)]; lamp_post(w, x, y + 1, z, h=2)
    for f, (a, b) in DIR.items():
        x, z = cx + a * 12, cz + b * 12
        for s in range(-3, 4):
            p, q = x + (0 if a else s), z + (0 if b else s)
            for k in range(1, 8): w.set(p, y + k, q, "air")
        arbour(w, x, z, y, "x" if a else "z", hw=1, h=4)
        for t in (13, 14):
            for s in (-1, 0, 1): w.set(cx + a * t + (0 if a else s), y, cz + b * t + (0 if b else s), "birch_planks" if s == 0 else "pale_oak_planks")
    n.run([(cx + 14, cz), (-9, cz)], y, R=2)
    for f, (a, b) in (("south", (0, 1)), ("west", (-1, 0))):       # steps from the terrace to the lawn
        for i in range(1, 6):
            yy = y - i + 1
            c = [(cx + a * (14 + i) + (0 if a else s), cz + b * (14 + i) + (0 if b else s)) for s in (-1, 0, 1)]
            if ground_y(w, c[1][0], c[1][1], y + 3) >= yy: break
            for x, z in c: w.set(x, yy, z, stair("birch", OPP[f])); [w.set(x, q, z, "pale_oak_planks") for q in range(ground_y(w, x, z, yy - 1) + 1, yy)]
    MAP.append(dict(name="Rose and Lilac Garden", kind="area", box={"from": [cx - 13, y, cz - 13], "to": [cx + 13, y + 14, cz + 13]}, detail="Round knot garden of roses, lilacs and peonies with a copper-domed gazebo."))


def radial(dx, dz):
    a = math.degrees(math.atan2(dz, dx)) % 45
    return "dark_oak_planks" if min(a, 45 - a) * math.pi / 180 * math.hypot(dx, dz) < .5 else "birch_planks"


def lily_garden(w, n):
    """reflection garden round the natural pond in the south-west"""
    cx, cz, y = -15, 42, 64
    for x, z in disc(cx, cz, 11) - disc(cx, cz, 7): n.add(x, z, y, "core" if 8.6 < math.hypot(x - cx, z - cz) < 10.3 else "edge", block=("stripped_birch_log[axis=y]" if hsh(x, z, 6) < .1 else "birch_planks") if 8.6 < math.hypot(x - cx, z - cz) < 10.3 else None, pr=2, s=math.degrees(math.atan2(z - cz, x - cx)) / 6 + 40)
    for x, z in disc(cx, cz, 7):                     # open the pond out to the boardwalk, still water in a moss bowl
        for q in range(63, 72):
            if w.name(x, q, z) != "air": w.set(x, q, z, "air")
        if w.name(x, 62, z) != "water":
            w.set(x, 62, z, "water"); w.set(x, 61, z, "moss_block" if hsh(x, z, 13) < .6 else "clay")
        if hsh(x, z, 14) < .07: w.set(x, 61, z, "sea_lantern")
    for x, z in grow(disc(cx, cz, 7), 1) - disc(cx, cz, 7):
        if is_air(w.name(x, 62, z)) or is_tree(w.name(x, 62, z)): w.set(x, 62, z, "moss_block")
    pond = disc(cx, cz, 7)
    # bridge of the reflection: across the pond, west to east, slightly raised
    path = {(x, z) for x in range(cx - 8, cx + 9) for z in (cz - 1, cz, cz + 1)}
    n.deck(path | disc(cx, cz, 3), y, pr=2, band=False, fn=lambda x, z: "birch_planks" if abs(z - cz) < 1 else "pale_oak_planks")
    for x, z in pond:
        if w.name(x, 63, z) == "air" and (x, z) not in n.c:
            r = hsh(x, z, 11)
            if r < .3: w.set(x, 63, z, "lily_pad")
    n.after.append(lambda: lily_after(w, cx, cz, y))
    MAP.append(dict(name="Lily Garden", kind="area", box={"from": [cx - 11, 61, cz - 11], "to": [cx + 11, 72, cz + 11]}, detail="Quiet water garden with lilies and a tea pavilion over the pond."))


def lily_after(w, cx, cz, y):
    gazebo(w, cx, cz, 3, y, n=4, h=4, seats=False, tip=3)
    for x, z in ((cx - 5, cz - 4), (cx + 5, cz + 4), (cx + 4, cz - 4), (cx - 4, cz + 4)):
        w.set(x, 62, z, "sea_lantern"); w.set(x, 63, z, "moss_carpet")
        for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            if w.name(x + a, 62, z + b) == "water" and is_air(w.name(x + a, 63, z + b)): w.set(x + a, 63, z + b, "lily_pad")


def dock(w, n):
    zc, y = 22, 63
    n.run([(82, zc), (72, zc)], 66, [(74, zc, "east", 3)], R=2)
    m = rect(42, zc - 2, 73, zc + 2) | rect(38, zc - 9, 43, zc + 9)
    m |= disc(40, zc, 6) | rect(52, zc - 8, 55, zc - 3) | rect(52, zc + 3, 55, zc + 8)
    n.deck(m, y, pr=2)
    n.after.append(lambda: dock_after(w, zc, y))


def dock_after(w, zc, y):
    # rails only on the T head's far side; the rest is open so boats can be boarded
    for x in range(33, 75):
        for z in range(zc - 10, zc + 11):
            if w.name(x, y + 1, z) == "pale_oak_fence": w.set(x, y + 1, z, "air")
    gazebo(w, 40, zc, 5, y, n=8, h=6, seats=False, tip=5)
    # curved sofa and low table inside the boathouse pavilion
    for z in (zc - 2, zc - 1, zc, zc + 1, zc + 2): w.set(36, y + 1, z, stair("birch", "west"))
    for z in (zc - 1, zc, zc + 1): w.set(38, y + 1, z, "dark_oak_slab[type=top]" if z == zc else "pale_oak_slab[type=top]")
    w.set(38, y + 2, zc, "candle[candles=3,lit=true]"); w.set(38, y + 2, zc - 1, "potted_pink_tulip"); w.set(38, y + 2, zc + 1, "flower_pot")
    # canoe racks and mooring posts
    for x, z in ((52, zc - 9), (55, zc - 9), (52, zc + 9), (55, zc + 9), (38, zc - 10), (43, zc - 10), (38, zc + 10), (43, zc + 10), (47, zc - 3), (47, zc + 3), (62, zc - 3), (62, zc + 3)):
        for k in range(ground_y(w, x, z, y), y + 1): w.set(x, k, z, "stripped_dark_oak_log[axis=y]")
        w.set(x, y + 1, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 2, z, "pale_oak_slab"); w.set(x, y + 3, z, "lantern")
    # fishing nook at the north arm
    w.set(39, y + 1, zc - 8, "barrel[facing=up]"); w.set(42, y + 1, zc - 8, stair("birch", "south")); w.set(40, y + 1, zc - 8, stair("birch", "south")); w.set(41, y + 1, zc - 8, stair("birch", "south"))
    SPECIAL["containers"].append(dict(pos=[39, y + 1, zc - 8], items=[dict(item="fishing_rod", count=1)] * 3 + [dict(item="oak_boat", count=1), dict(item="cherry_boat", count=1), dict(item="birch_boat", count=1), dict(item="cooked_salmon", count=16)]))
    # hammocks on the south arm: a cloth slung between posts
    for z in (zc + 7,):
        for x in (38, 43): 
            for k in (1, 2): w.set(x, y + k, z, "stripped_dark_oak_log[axis=y]")
            w.set(x, y + 3, z, "lantern")
        for x, b in ((39, "white_wool_slab[type=top]"), (40, "white_wool_slab"), (41, "white_wool_slab"), (42, "white_wool_slab[type=top]")): w.set(x, y + 1, z, b)
    # day beds on the slips
    for z, f in ((zc - 7, "north"), (zc + 7, "south")):
        for x in (53, 54): w.set(x, y + 1, z, stair("birch", f)); w.set(x, y + 1, z + (1 if f == "north" else -1), "birch_slab")
    for i, (x, z, t, yaw) in enumerate(((49, zc - 5, "cherry_boat", 90), (49, zc + 5, "birch_boat", 90), (58, zc - 5, "pale_oak_boat", 90), (58, zc + 5, "cherry_boat", 90), (46, zc - 8, "pale_oak_chest_boat", 0), (46, zc + 8, "birch_boat", 0))):
        SPECIAL["entities"].append(dict(type=t, pos=[x + .5, 63.0, z + .5], yaw=yaw, tag="hr_boat"))
    sign(w, 71, y + 1, zc + 2, "east", ["Boat Dock"]) 
    MAP.append(dict(name="Boat Dock", kind="building", box={"from": [34, 62, 12], "to": [73, 82, 32]}, detail="Dock with a domed boathouse, six boats, a fishing nook and hammock."))


def neck_chimes(w):
    """step on a plate and the bridge rings: plate -> plank -> the two note blocks beside it (packed ice below = chime)"""
    notes = [6, 8, 10, 13, 15, 18, 20, 22]; y = 66; z = -78
    for i, nt in enumerate(notes):
        x = 30 + 2 * i
        w.set(x, y, z, "birch_planks"); w.set(x, y + 1, z, "pale_oak_pressure_plate")
        for s, k in ((-1, 0), (1, 12 if nt + 12 <= 24 else 0)):
            w.set(x, y, z + s, f"note_block[note={nt + k if nt + k <= 24 else nt},instrument=chime]"); w.set(x, y - 1, z + s, "packed_ice")
            w.set(x, y + 1, z + s, "air")


def grand_stair(w, n):
    """five straight flights from the lodge plaza to the lake court, x 96..102, over pointed arches"""
    xs = range(96, 103); prof = {}; f = []
    z, y = 32, 66
    for i, k in enumerate((12, 12, 12, 12, 13)):
        f.append((z, y, k))
        for j in range(k): prof[z + j] = (y + 1 + j, "stair", min(j, k - 1 - j))
        z += k; y += k
        if i < 4:
            for j in range(4): prof[z + j] = (y, "land", j)
            z += 4
    for zz in range(z, 119): prof[zz] = (y, "land", 9)
    for zz, (yy, kd, j) in prof.items():
        for x in xs:
            side = x in (96, 102)
            for q in range(1, 6):
                nm = w.name(x, yy + q, zz)
                if nm != "air" and not nm.endswith("_log"): w.set(x, yy + q, zz, "air")
            if kd == "stair": b = "smooth_quartz" if side else stair("birch", "south")
            else: b = "smooth_quartz" if side else birch_floor(x, zz) if j == 9 else parquet()(x, zz)
            w.set(x, yy, zz, b)
            g = ground_y(w, x, zz, yy - 1)
            if kd == "land": lo = g + 1
            else:
                lo = yy - [9, 7, 5, 4, 3, 3, 3][min(j, 6)]
                if g >= lo - 3: lo = g + 1
            for q in range(lo, yy):
                if side and kd == "stair" and (zz % 6) and q < yy - (4 if zz % 6 in (1, 5) else 3): continue      # blind arcade
                w.set(x, q, zz, "smooth_quartz" if side and q > yy - 3 else "stripped_pale_oak_log[axis=y]" if side and zz % 6 == 0 else "quartz_bricks" if side else "calcite")
            if side:
                gg = ground_y(w, x + (1 if x == 102 else -1), zz, yy + 1)
                if yy - gg >= 2 or kd == "stair":
                    post = (kd == "stair" and j in (0, 5)) or (kd == "land" and zz % 8 == 0 and j == 9)
                    w.set(x, yy + 1, zz, "stripped_dark_oak_log[axis=y]" if post else "pale_oak_fence")
                    if post: w.set(x, yy + 2, zz, "lantern")
    # quatrefoil lamps set in the landings, urns with flowers at their corners
    for (z0, y0, k) in f[1:]:
        zz = z0 - 4
        for x in (98, 100): w.set(x, y0, zz + 1, "pearlescent_froglight")
        w.set(99, y0, zz + 2, "dark_oak_planks")
        for x in (97, 101): w.set(x, y0 + 1, zz + 1, "decorated_pot") if x == 97 else w.set(x, y0 + 1, zz + 1, "potted_flowering_azalea_bush")
    # join to the plaza (the lodge lays z 121..125)
    for x in xs:
        for zz in (119, 120): w.set(x, 127, zz, "smooth_quartz" if x in (96, 102) else birch_floor(x, zz)); [w.set(x, 127 + q, zz, "air") for q in range(1, 5) if not w.name(x, 127 + q, zz).endswith("_log")]
    # lake court with the bubbling fountain
    c = (99, 24); m = disc(*c, 7)
    n.deck(m, 66, lambda x, z: radial((x - c[0]), (z - c[1])) if math.hypot(x - c[0], z - c[1]) < 5.5 else "birch_planks")
    n.open |= {(x, zz) for x in xs for zz in range(31, 34)}
    n.run([(93, 24), (80, 24)], 66, R=2)
    n.after.append(lambda: fountain(w, *c, 66))
    # lake gate: tunnel mouth at x=101, straight through the arch below the stair
    for x in range(93, 101):
        for zz in range(57, 60):
            w.set(x, 68, zz, "birch_planks" if zz == 58 else "pale_oak_planks")
            for q in range(1, 5): w.set(x, 68 + q, zz, "air")
            for q in range(ground_y(w, x, zz, 67) + 1, 68): w.set(x, q, zz, "pale_oak_planks")
    for zz in (56, 60):
        g = ground_y(w, 94, zz, 75); lamp_post(w, 94, g + 1, zz, 3)
    n.run([(92, 58), (90, 58), (90, 24)], 68, [(90, 45, "south", 2)], R=5)
    n.open |= {(93, zz) for zz in range(56, 61)}
    MAP.append(dict(name="Grand Stair", kind="road", points=[[99, 128, 112], [99, 67, 30]], detail="Five straight flights over arches, from the lodge plaza to the lake court."))


def fountain(w, cx, cz, y):
    """still pool with a glass column where soul sand sends bubbles up"""
    for x, z in disc(cx, cz, 3):
        r = math.hypot(x - cx, z - cz); rim = (x, z) in edge8(disc(cx, cz, 3))
        w.set(x, y - 1, z, "smooth_quartz"); w.set(x, y, z, "smooth_quartz" if rim else "sea_lantern" if r < 1.6 and r > .5 else "smooth_quartz")
        w.set(x, y + 1, z, "smooth_quartz" if rim else "water")
    w.set(cx, y, cz, "soul_sand")
    for k in range(1, 5): w.set(cx, y + k, cz, "water")
    for k in range(2, 5):
        for a, b in DIR.values(): w.set(cx + a, y + k, cz + b, "glass")
        for a in (-1, 1):
            for b in (-1, 1): w.set(cx + a, y + k, cz + b, "pale_oak_fence")
    top = swoop(w, cx, cz, 2.3, y + 5, 4)
    w.set(cx, y + 5, cz, "sea_lantern"); w.set(cx, top, cz, "end_rod")
    for a in (-1, 1):
        for b in (-1, 1): w.set(cx + a, y + 1, cz + b, "pale_oak_fence[waterlogged=true]")
    for a, b, f in ((-5, -1, "east"), (5, -1, "west")): 
        for i in range(3): w.set(cx + a, y + 1, cz + b + i, stair("birch", OPP[f]))


def west_cave(w, n):
    z = -50
    w.set(-40, 76, -52, "calcite")                   # a spring hidden in the rock right beside the walk
    n.run([(-111, z), (-40, z), (-40, -36), (-30, -30), (-26, -36)][:3], 67, [(-105, z, "east", 5), (-75, z, "east", 3), (-40, -42, "north", 6)], R=3, style="stone")
    n.run([(-40, -36), (-26, -36)], 69, R=2, style="wood")
    n.after.append(lambda: cave_after(w, z))
    MAP.append(dict(name="West Cave", kind="passage", points=[[-111, 68, z], [-40, 76, z], [-40, 70, -36]], detail="Lit stone path through the dripstone cave, from outside the cliffs to the lake."))


def cave_after(w, z):
    gate(w, -108, z, 67, "x"); gate(w, -40, -38, 69, "z")
    # light the cavern beyond the rails
    lit = []
    for x in range(-98, -38, 2):
        for zz in range(-62, -36, 2):
            if any(math.hypot(x - a, zz - b) < 8 for a, b in lit) or abs(zz - z) < 4: continue
            for y in range(82, 64, -1):
                if is_air(w.name(x, y, zz)) and is_air(w.name(x, y + 1, zz)) and w.name(x, y - 1, zz) in ("stone", "dripstone_block", "dirt", "granite", "andesite", "diorite", "gravel", "grass_block") and w.orig_name(x, y + 12, zz) != "air":
                    k = hsh(x, zz, 3)
                    if k < .45: w.set(x, y - 1, zz, "amethyst_block"); w.set(x, y, zz, "amethyst_cluster[facing=up]"); w.set(x + 1, y - 1, zz, "pearlescent_froglight") if not is_air(w.name(x + 1, y - 1, zz)) and not wet(w, x + 1, y - 1, zz) else None
                    else: w.set(x, y, zz, "diorite_wall"); w.set(x, y + 1, zz, "lantern")
                    lit.append((x, zz)); break


RIM = [(-47, 64), (-47, 101), (-14, 101), (-14, 121), (90, 121)]


def arrival(w, n):
    # rosette on the spawn cell itself (floor at the natural height) and a belvedere looking over the lake
    m = disc(-48, 64, 4) - {(-46, 61), (-46, 60)}
    n.deck(m, 119, lambda x, z: "pearlescent_froglight" if (x, z) in ((-48, 62), (-48, 66), (-50, 64), (-46, 64)) else radial(x + 48, z - 64))
    n.deck(disc(-37, 66, 4) | rect(-45, 65, -38, 67), 119)
    n.run(RIM, 119, [(-47, 69, "south", 5), (-47, 92, "north", 4), (-25, 101, "east", 6), (51, 121, "east", 7)], R=5)
    # down to the lodge plaza
    for i in range(6):
        x = 91 + i; y = 133 - i
        for t in range(-2, 3): n.add(x, 121 + t, y, "stair", f="west", block=abs(t) == 2, pr=3, s=0 if i in (0, 5) else 1)
    n.open |= {(97, z) for z in range(118, 125)}
    n.after.append(lambda: arrival_after(w))
    MAP.append(dict(name="Arrival Belvedere", kind="place", pos=[-48, 120, 64], detail="Where you arrive. Follow the rim path to the lodge."))
    MAP.append(dict(name="Rim Path", kind="road", points=[[-47, 120, 64], [-47, 121, 101], [-14, 127, 101], [-14, 127, 121], [90, 134, 121], [97, 128, 121]], detail="Cherry-lined walk from the arrival point to the lodge."))


def arrival_after(w):
    for x, y in ((96, 128), (91, 133), (57, 133), (51, 127)):          # lanterns at both ends of the two rim flights
        for z in (119, 123):
            if is_air(w.name(x, y + 1, z)) or w.name(x, y + 1, z) == "pale_oak_fence": w.set(x, y + 1, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 2, z, "lantern")
    for i in range(3): w.set(-34, 120, 65 + i, stair("birch", "east"))
    w.set(-39, 120, 69, stair("birch", "south")); w.set(-38, 120, 69, stair("birch", "south"))


def signposts(w, n):
    def post(x, z, face, lines, y=None):
        g = ground_y(w, x, z, y or 140)
        if is_air(w.name(x, g + 1, z)): sign(w, x, g + 1, z, face, lines)
    post(70, -88, "south", ["Star Lawn"], 74)
    post(-50, 68, "north", ["Lodge", "straight on"], 124)
    post(-12, -26, "east", ["<-- Rose Garden", "<-- West Cave"], 72)
    post(77, 28, "east", ["Boat Dock -->"], 70)
    post(8, -74, "south", ["<--", "Falls Bridge"], 72)
    post(94, 31, "north", ["<-- Lodge", "Lake Gate -->"], 72)
    post(-37, -34, "south", ["<-- West Cave"], 74)


def lawn_lights(w, n):
    """lamps, glowing moss stones and firefly bushes over the whole bowl floor"""
    G = np.load(SCRATCH + "/ground.npy"); low = G < 74
    lab, _ = nd.label(low); big = lab[60 - X0, 20 - Z0]
    pts = []; c = n.c
    cand = [(x, z) for x in range(-46, 128) for z in range(-134, 82) if lab[x - X0, z - Z0] == big]
    cand.sort(key=lambda p: hsh(p[0], p[1], 21))
    from scipy.spatial import cKDTree
    grid = {}
    def near(x, z, r):
        k = int(r) + 1
        return any(math.hypot(a - x, b - z) < r for i in range((x - k) // 16, (x + k) // 16 + 1) for j in range((z - k) // 16, (z + k) // 16 + 1) for a, b in grid.get((i, j), ()))
    for x, z in cand:
        if any((x + a, z + b) in c for a in (-1, 0, 1) for b in (-1, 0, 1)) or (x, z) in n.open: continue
        if x > 122 and -68 < z < -40: continue
        g = ground_y(w, x, z, 90)
        if w.name(x, g, z) != "grass_block" or not all(is_air(w.name(x, g + k, z)) for k in range(1, 6)): continue
        if near(x, z, 7.5): continue
        grid.setdefault((x // 16, z // 16), []).append((x, z)); r = hsh(x, z, 22)
        if r < .28: lamp_post(w, x, g + 1, z, h=2)
        elif r < .8: w.set(x, g, z, "verdant_froglight" if r < .6 else "ochre_froglight"); w.set(x, g + 1, z, "moss_carpet")
        else:
            w.set(x, g, z, "pearlescent_froglight"); w.set(x, g + 1, z, "pale_moss_carpet")
        if w.name(x, g + 2, z) not in ("air", "pale_oak_fence", "stripped_birch_log", "stripped_dark_oak_log"): w.set(x, g + 2, z, "air")
        for a, b in ((2, 1), (-1, 2), (1, -2)):
            if hsh(x + a, z + b, 23) < .5 and (x + a, z + b) not in c:
                q = ground_y(w, x + a, z + b, 90)
                if w.name(x + a, q, z + b) == "grass_block" and is_air(w.name(x + a, q + 1, z + b)) and is_air(w.name(x + a, q + 2, z + b)): w.set(x + a, q + 2, z + b, "air"); w.set(x + a, q + 1, z + b, "firefly_bush")


def lotuses(w):
    k = 0
    for x in range(4, 94):
        for z in range(-72, 38):
            if hsh(x, z, 31) < .012 and all(w.name(x + a, 62, z + b) == "water" for a in (-3, 0, 3) for b in (-3, 0, 3)) and not (30 < x < 66 and 8 < z < 36):
                k += lotus(w, x, z, "pale_oak")
    return k


def glow(w, n):
    """last pass: any path cell still dim gets a froglight set flush in the boards"""
    import walk
    B = (-125, 55, -140, 140, 150, 140); L = walk.lightmap(w, B); done = []
    for (x, z), d in sorted(n.c.items()):
        y = d["y"]
        if d["kind"] != "core" or not is_air(w.name(x, y + 1, z)) or L[x - B[0], y + 1 - B[1], z - B[2]] >= 7 or any(math.hypot(x - a, z - b) < 5 for a, b in done): continue
        w.set(x, y, z, "pearlescent_froglight"); done.append((x, z))


def groves(w, n):
    """a few new cherries on the lawns, clear of the walks"""
    for i, (x, z) in enumerate(((112, -20), (116, 2), (110, 14), (112, -34), (-30, 8), (-24, 20), (40, 68), (56, 66), (8, 72), (62, -100), (108, -84), (-20, -58))):
        if any((x + a, z + b) in n.c for a in range(-3, 4) for b in range(-3, 4)): continue
        g = ground_y(w, x, z, 90)
        if w.name(x, g, z) == "grass_block": w.set(x, g, z, "dirt"); tree_cherry(w, x, g + 1, z, i)


def build(w):
    for k in SPECIAL.values(): k.clear()
    MAP.clear()
    n = Net(w); n.after = []
    rose_garden(w, n); star_lawn(w, n)
    ring(n); falls_bridge(w, n); lily_garden(w, n); dock(w, n); grand_stair(w, n); west_cave(w, n); arrival(w, n)
    n.lay()
    for f in n.after: f()
    neck_chimes(w); groves(w, n); signposts(w, n); lawn_lights(w, n); lotuses(w); glow(w, n)
    small = {"short_grass", "tall_grass", "fern", "large_fern", "pink_petals", "bush", "leaf_litter"}      # wild plants cannot stand on our boards
    for i in [i for i, s in enumerate(w.names) if parse(s)[0] in small]:
        for a, b, c in np.argwhere((w.g == i) & (w.g == w.orig)):
            x, y, z = int(a) + X0, int(b) + Y0, int(c) + Z0
            if w.name(x, y - 1, z) != w.orig_name(x, y - 1, z) and w.name(x, y - 1, z) not in small | {"grass_block", "dirt", "moss_block"}: w.set(x, y, z, "air")
    MAP.append(dict(name="Lake Walk", kind="road", points=[[x, 67, z] for x, z in RING], detail="Boardwalk all the way round the lake."))
    return n


if __name__ == "__main__":
    import time, lodge
    t = time.time(); w = World(); S = SCRATCH
    lodge.shell(w); base = w.g.copy(); n = build(w); finish(w)
    print("cells changed", int((w.g != base).sum()), time.time() - t)
    pickle.dump(w.g, open(S + "/lk_g.pkl", "wb")); pickle.dump((w.names, w.ix), open(S + "/lk_n.pkl", "wb"))
