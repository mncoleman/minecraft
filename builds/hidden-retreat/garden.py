"""The moon garden in the small ring, its hot springs and north fall, the south-east cave way and
the two rim walks. build(w) draws it on the canvas; SPECIAL and MAP hold what follows the blocks."""
from kit import *
from flow import flow

SPECIAL = {"signs": [], "containers": [], "entities": []}
MAP = []
C = (167, 197)                      # the white tree
POND_R, ISLE_R = 14, 5.2
RING = (17.4, 20.4)                 # inner and outer radius of the round walk
RY = 64                             # its floor; the pond lies two below
CORE, EDGE = "birch_planks", "pale_oak_planks"
BOWL = (118, 60, 134, 256, 100, 262)


def sign(w, x, y, z, lines, f=None, rot=0, wood="pale_oak"):
    w.set(x, y, z, f"{wood}_wall_sign[facing={f}]" if f else f"{wood}_sign[rotation={rot}]")
    SPECIAL["signs"].append({"pos": [x, y, z], "front": lines, "color": "black", "glowing": True})


# --- walks -----------------------------------------------------------------------------
def obstacles(w, x0, z0, x1, z1, y):
    """trunk and branch cells a walk with floor y must keep clear of"""
    lg = w.mask(lambda n, p: n.endswith(("_log", "bee_nest")))
    a = lg[w.orig[x0 - X0:x1 - X0 + 1, y + 1 - Y0:y + 5 - Y0, z0 - Z0:z1 - Z0 + 1]].any(axis=1)
    return [(i + x0, k + z0) for i, k in np.argwhere(a)]


def curve(pts, step=.5):
    """points along a smooth line through pts"""
    p = [pts[0]] + list(pts) + [pts[-1]]; out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = (np.array(q, float) for q in p[i - 1:i + 3]); n = max(2, int(np.linalg.norm(c - b) / step))
        for t in np.arange(n) / n:
            out.append(tuple(.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (-a + 3 * b - 3 * c + d) * t ** 3)))
    return out + [tuple(map(float, pts[-1]))]


def bend(w, line, y, keep=4.2, hold=6):
    """push a line sideways off any trunk nearer than keep, then smooth it; the ends stay put"""
    P = np.array(line); n = len(P)
    ob = obstacles(w, int(P[:, 0].min()) - 8, int(P[:, 1].min()) - 8, int(P[:, 0].max()) + 8, int(P[:, 1].max()) + 8, y)
    if not ob: return line
    O = np.array(ob, float); fix = P.copy(); m = np.ones(n); m[:hold] = 0; m[-hold:] = 0
    for _ in range(160):
        d = P[:, None, :] - O[None]; r = np.hypot(d[..., 0], d[..., 1]) + 1e-6
        f = (d / r[..., None] * np.clip(keep - r, 0, None)[..., None]).sum(1) * .25
        P = P + f * m[:, None]
        Q = P.copy(); Q[1:-1] = .5 * P[1:-1] + .25 * (P[2:] + P[:-2]); P = np.where(m[:, None] > 0, Q, fix)
    return [tuple(p) for p in P]


def band(line, r):
    out = {}
    n = len(line); e = min(4, n - 1)
    def cut(p, q):                      # square ends: nothing past the plane through the end point
        d = np.array(p) - np.array(q); L = np.hypot(*d) or 1; d = d / L
        return lambda a, b: (a - p[0]) * d[0] + (b - p[1]) * d[1] > .55
    c0, c1 = cut(line[0], line[e]), cut(line[-1], line[-1 - e])
    for i, (x, z) in enumerate(line):
        for a in range(int(x - r - 1), int(x + r + 2)):
            for b in range(int(z - r - 1), int(z + r + 2)):
                q = math.hypot(a - x, b - z)
                if q <= r and (q, i) < out.get((a, b), (9, 0)) and not (i < 8 and c0(a, b)) and not (i > n - 9 and c1(a, b)): out[(a, b)] = (q, i)
    return out


def headroom(w, x, y, z, n=3):
    for k in range(1, n + 1):
        if not w.name(x, y + k, z).endswith("_log"): clear_cell(w, x, y + k, z)
    # no plant may be left hanging without its lower half
    if w.name(x, y + n + 1, z) in ("tall_grass", "large_fern", "sunflower", "lilac", "peony", "rose_bush", "pink_petals", "wildflowers", "short_grass", "leaf_litter"): w.set(x, y + n + 1, z, "air")


def walk(w, m, y, core=CORE, rails=True, post=6, keep=(), lamps=11, skirt=True):
    """a raised boardwalk over the cells m at floor y: pale edging, posts and arches below, rails over drops"""
    m = set(m); e = {p for p in m if any((p[0] + a, p[1] + b) not in m for a, b in DIR.values())}
    keep = set(keep)
    for x, z in m:
        headroom(w, x, y, z)
        w.set(x, y, z, EDGE if (x, z) in e else core(x, z) if callable(core) else core)
    placed = []; railc = set()
    for x, z in sorted(e):
        g = ground_y(w, x, z, y - 1)
        gap = y - 1 - g
        if gap > 0:
            if all(math.hypot(x - a, z - b) >= post for a, b in placed):
                placed.append((x, z)); pillar(w, x, z, y, foot="polished_diorite")
            elif gap == 1 and skirt: w.set(x, y - 1, z, "pale_oak_slab[type=top]")
            else: w.set(x, y - 1, z, "dark_oak_slab[type=top]")
        if (x, z) in keep: continue
        out = [(x + a, z + b) for a, b in DIR.values() if (x + a, z + b) not in m and (x + a, z + b) not in keep]
        if out and rails and max(y - ground_y(w, a, b, y + 2) for a, b in out) >= 3 and w.name(x, y + 1, z) == "air": railc.add((x, z))
    todo = sorted(railc)
    ps = []
    for x, z in todo:
        if lamps and all(math.hypot(x - a, z - b) >= lamps for a, b in ps):
            ps.append((x, z)); w.set(x, y + 1, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 2, z, "lantern")
        else: w.set(x, y + 1, z, "pale_oak_fence")
    return e


def side_lamps(w, line, y, every=16, off=3.6, h=3, start=6):
    """lamp posts beside a walk, taking turns left and right, arms over the boards"""
    acc = 0; nxt = start; s = 1
    for i in range(1, len(line) - 1):
        (x, z), (a, b) = line[i - 1], line[i]; acc += math.hypot(a - x, b - z)
        if acc < nxt: continue
        nxt += every; tx, tz = line[i + 1][0] - x, line[i + 1][1] - z; L = math.hypot(tx, tz) or 1; tx, tz = tx / L, tz / L
        for sg in (s, -s):
            px, pz = round(a - tz * off * sg), round(b + tx * off * sg)
            g = ground_y(w, px, pz, y + 2)
            if abs(g - y) <= 2 and all(is_air(w.name(px, g + k, pz)) for k in range(1, h + 3)):
                dx, dz = tz * sg, -tx * sg
                arm = ("east" if dx > 0 else "west") if abs(dx) > abs(dz) else ("south" if dz > 0 else "north")
                if w.name(px + DIR[arm][0], g + h, pz + DIR[arm][1]) in ("air", "short_grass"): lamp_post(w, px, g + 1, pz, h, arm); s = -s; break


def leg(w, pts, y, lamps=16, keep=(), smooth=True, **k):
    line = bend(w, curve(pts), y) if smooth else curve(pts)
    if y > 120: WALKS.append(line)
    b = band(line, 2.55); walk(w, b, y, keep=keep, **k)
    if lamps: side_lamps(w, line, y, lamps)
    return line, set(b)


JOINTS = []
WALKS = []


def steps(w, x, z, y, f, n, **k):
    """a straight flight of n; y = floor at the foot, the head arrives level on y+n. Returns the next free cell."""
    dx, dz = DIR[f]
    r = flight(w, x, z, y + 1, f, n, 1, under="open", **k)
    # carry it on posts where it stands clear of the ground
    for i in range(0, n, 4):
        for s in (-2, 2):
            a, b = x + dx * i - dz * s, z + dz * i + dx * s
            if ground_y(w, a, b, y + i - 1) < y + i - 1: pillar(w, a, b, y + i, foot="polished_diorite")
    for i in range(n):
        for s in range(-2, 3):
            a, b = x + dx * i - dz * s, z + dz * i + dx * s
            headroom(w, a, y + i + 3, b, 1)
    JOINTS.append((x, z, y, f, n))
    return x + dx * n, z + dz * n


def down(w, x, z, y, f, n, **k):
    """a flight walked downhill towards f from floor y; it is laid as the climb the other way"""
    dx, dz = DIR[f]
    steps(w, x + dx * (n - 1), z + dz * (n - 1), y - n, OPP[f], n, **k)
    return x + dx * n, z + dz * n


# --- garden furniture --------------------------------------------------------------------
def bench(w, x, y, z, f, n=3):
    """a seat n long whose sitter looks towards f"""
    a, b = DIR[CW[f]]
    for i in range(n): w.set(x + a * i, y, z + b * i, stair("pale_oak", OPP[f]))
    for i, d in ((-1, CCW[f]), (n, CW[f])): w.set(x + a * i, y, z + b * i, f"dark_oak_trapdoor[facing={d},open=true,half=bottom]")


def arch_gate(w, x, y, z, across, hw, h, lamp=True, mat="stripped_pale_oak_log", blossom=True):
    """a pointed arch over a walk. across = 'x' or 'z': the way the arch spans. y = first block over the floor"""
    dx, dz = (1, 0) if across == "x" else (0, 1)
    lo, hi = ("west", "east") if across == "x" else ("north", "south")
    for s, f in ((-hw, hi), (hw, lo)):
        for k in range(h): w.set(x + dx * s, y + k, z + dz * s, (BEAM if k == 0 else mat) + "[axis=y]")
    rise = 0
    for s in range(-hw, hw + 1):
        t = hw - abs(s); yy = y + h + min(t, hw) // 1 - (1 if t == 0 else 0); f = hi if s < 0 else lo
        if s == 0:
            w.set(x, y + h + hw - 1, z, "pale_oak_planks"); w.set(x, y + h + hw, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + h + hw + 1, z, "end_rod")
            if lamp: w.set(x, y + h + hw - 2, z, "lantern[hanging=true]")
        else:
            a, b = x + dx * s, z + dz * s
            w.set(a, y + h + t, b, stair("dark_oak", f)); 
            w.set(a, y + h + t - 1, b, stair("pale_oak", OPP[f], True) if t else mat + "[axis=y]")
            if blossom and t and hsh(a, y + t, b) < .55: w.set(a, y + h + t + 1, b, "cherry_leaves[persistent=true]")


def pergola(w, line, y, i0, i1, every=10, off=2, h=4):
    """a blossom roof over part of a walk, curved or straight: paired posts, cross beams, slats and hanging flowers"""
    ps = []
    for i in range(i0, min(i1, len(line) - 1), every):
        x, z = line[i]; a, b = line[min(i + 2, len(line) - 1)]; tx, tz = a - x, b - z; L = math.hypot(tx, tz) or 1
        ps.append([(round(x - tz / L * off * s), round(z + tx / L * off * s)) for s in (-1, 1)] + [(tx / L, tz / L)])
    def lay(p, q, yy, mat):
        n = max(abs(p[0] - q[0]), abs(p[1] - q[1])); ax = "x" if abs(p[0] - q[0]) >= abs(p[1] - q[1]) else "z"
        for t in range(n + 1):
            c = (p[0] + round((q[0] - p[0]) * t / max(n, 1)), yy, p[1] + round((q[1] - p[1]) * t / max(n, 1)))
            if w.name(*c) != "cherry_log": w.set(*c, f"{mat}[axis={ax}]")
    for k, (l, r, _) in enumerate(ps):
        if k + 1 < len(ps):
            for s in (0, 1): lay(ps[k][s], ps[k + 1][s], y + h + 1, "stripped_dark_oak_log")
    for l, r, t in ps:
        for (px, pz) in (l, r):
            for q in range(1, h + 1): w.set(px, y + q, pz, "stripped_pale_oak_log[axis=y]")
        lay(l, r, y + h + 1, "stripped_pale_oak_log")
        mx, mz = round((l[0] + r[0]) / 2), round((l[1] + r[1]) / 2)
        if is_air(w.name(mx, y + h + 1, mz)): w.set(mx, y + h + 1, mz, "stripped_pale_oak_log[axis=x]")
        w.set(mx, y + h, mz, "lantern[hanging=true]")
    if len(ps) < 2: return
    lo, hi = min(p[k][0] for p in ps for k in (0, 1)), max(p[k][0] for p in ps for k in (0, 1))
    b = band(line[i0:i0 + every * (len(ps) - 1) + 1], off + .6)
    for (x, z) in b:
        r = hsh(x, y, z, 5)
        if is_air(w.name(x, y + h + 2, z)):
            if r < .62: w.set(x, y + h + 2, z, "cherry_leaves[persistent=true]" if r < .4 else "flowering_azalea_leaves[persistent=true]" if r < .5 else "pale_oak_leaves[persistent=true]")
            if r < .62 and hsh(x, 9, z) < .3 and is_air(w.name(x, y + h + 3, z)): w.set(x, y + h + 3, z, "cherry_leaves[persistent=true]")
        if w.name(x, y + h + 1, z) == "air" and w.name(x, y + h + 2, z) .endswith("_leaves"):
            q = hsh(x, 1, z, 6)
            if q < .16: w.set(x, y + h + 1, z, "spore_blossom")
            elif q < .5: w.set(x, y + h + 1, z, "cherry_leaves[persistent=true]")


def arcade(w, x, z0, z1, y, hw=2, h=4, bayn=4):
    """covered gallery over a straight north-south walk: pointed arches both sides, slim dark roof"""
    n = (z1 - z0) // bayn * bayn; z1 = z0 + n
    for s in (-hw, hw):
        for z in range(z0, z1 + 1):
            i = (z - z0) % bayn
            if i == 0:
                for q in range(1, h + 1): w.set(x + s, y + q, z, "stripped_birch_log[axis=y]")
            else:
                w.set(x + s, y + h, z, stair("pale_oak", "north" if i == 1 else "south", True) if i in (1, bayn - 1) else "pale_oak_slab[type=top]")
            w.set(x + s, y + h + 1, z, "stripped_dark_oak_log[axis=z]")
    for z in range(z0 - 1, z1 + 2):
        for s in range(-hw - 1, hw + 2):
            k = hw + 1 - abs(s); t = "pale_oak" if k == 0 or z in (z0 - 1, z1 + 1) else "dark_oak"
            yy = y + h + 1 + k
            if not is_air(w.name(x + s, yy, z)) and not w.name(x + s, yy, z).endswith("_leaves"): continue
            if s == 0: w.set(x, yy, z, t + "_slab"); w.set(x, yy - 1, z, t + "_planks")
            else: w.set(x + s, yy, z, stair(t, "west" if s > 0 else "east"));
            if k == 1: pass
        if (z - z0) % bayn == 0 and z0 <= z <= z1:
            for s in range(-hw + 1, hw): w.set(x + s, y + h + 1, z, "stripped_pale_oak_log[axis=x]")
            if (z - z0) % (2 * bayn) == 0: w.set(x, y + h, z, "lantern[hanging=true]")
    for z in (z0, z1):       # pointed gable screens at both ends
        for s in range(-1, 2):
            for q in range(1, hw + 1 - abs(s)): w.set(x + s, y + h + 1 + q, z, "pale_oak_planks")


# --- the white tree ------------------------------------------------------------------------
def limb(w, a, b, r0, r1, mat="stripped_pale_oak_wood"):
    a, b = np.array(a, float), np.array(b, float); n = int(np.linalg.norm(b - a) * 2) + 1
    for i in range(n + 1):
        t = i / n; p = a + (b - a) * t; r = r0 + (r1 - r0) * t; R = int(r + 1)
        for i_ in range(-R, R + 1):
            for j in range(-R, R + 1):
                for k in range(-R, R + 1):
                    if i_ * i_ + j * j + k * k <= r * r + .3: w.set(int(round(p[0])) + i_, int(round(p[1])) + j, int(round(p[2])) + k, mat)


def white_tree(w, x, y, z):
    """y = first block over the isle. A pale, silver-crowned tree about 34 tall."""
    rnd = random.Random(616); wood = "stripped_pale_oak_wood"; tips = []
    # roots
    for i in range(9):
        a = i * 2 * math.pi / 9 + .2; L = 4.0 + rnd.random() * 1.3
        limb(w, (x + math.cos(a) * 1.5, y + 3.2, z + math.sin(a) * 1.5), (x + math.cos(a) * L, y - .4, z + math.sin(a) * L), 1.0, .3)
    # trunk: two leaders winding round each other
    P = [(math.cos(t * 2.6 + .4) * (1.3 + t * 1.2) * (1 if s else -1) * (.75), 1 + t * 17, math.sin(t * 2.6 + .4) * (1.3 + t * 1.2) * (1 if s else -1) * .75) for s in (0, 1) for t in np.linspace(0, 1, 9)]
    for s in (0, 1):
        q = P[s * 9:s * 9 + 9]
        for a, b, k in zip(q, q[1:], range(9)): limb(w, (x + a[0], y + a[1] - 1, z + a[2]), (x + b[0], y + b[1] - 1, z + b[2]), 1.9 - k * .1, 1.8 - k * .1)
    limb(w, (x, y, z), (x, y + 8, z), 2.2, 1.4)
    def grow_(p, d, L, r, depth):
        q = p + d * L; limb(w, p, q, r, max(.3, r * .7))
        if depth == 0: tips.append(q); return
        if depth == 1: tips.append(p + d * L * .7)
        for _ in range(3 if depth > 1 else 2):
            e = d + np.array([rnd.uniform(-.75, .75), rnd.uniform(-.12, .5), rnd.uniform(-.75, .75)]); e /= np.linalg.norm(e); grow_(q, e, L * .66, r * .62, depth - 1)
    for s in (0, 1):
        t = P[s * 9 + 8]; base = np.array([x + t[0], y + t[1] - 1, z + t[2]])
        for i in range(4):
            a = i * math.pi / 2 + s * .8 + rnd.uniform(-.2, .2); up = [.32, .62, .4, .9][i]
            d = np.array([math.cos(a), up, math.sin(a)]); d /= np.linalg.norm(d)
            grow_(base - np.array([0, [4, 0, 2.5, 0][i], 0]), d, 6.3, 1.15, 2)
    grow_(np.array([x, y + 16., z]), np.array([.05, 1., -.05]), 7, 1.2, 2)
    # crown: flattened clouds of leaves on every twig, light hidden inside
    n = 0; lamps = []
    for i, t in enumerate(tips):
        r = 3.1 + rnd.random() * 1.0; cx, cy, cz = (int(round(v)) for v in t)
        for a in range(-5, 6):
            for b in range(-3, 4):
                for c in range(-5, 6):
                    q = math.sqrt(a * a + (b * 1.75) ** 2 + c * c)
                    if q <= r + .2 and not (q > r - .8 and hsh(cx + a, cy + b, cz + c) < .3) and w.name(cx + a, cy + b, cz + c) in ("air",):
                        h = hsh((cx + a) // 2, (cy + b) // 2, (cz + c) // 2, 3)
                        o = hsh(cx + a, cy + b, cz + c, 12)
                        w.set(cx + a, cy + b, cz + c, "cherry_leaves[persistent=true]" if h < .10 else "white_wool" if o < .42 and q > r - 1.6 else "pale_oak_leaves[persistent=true]"); n += 1
        if all(math.dist((cx, cy, cz), l) > 5 for l in lamps): lamps.append((cx, cy, cz))
    for i, (a, b, c) in enumerate(lamps): w.set(a, b, c, "pearlescent_froglight" if i % 3 else "ochre_froglight")
    for a in range(x - 20, x + 21):          # blossom lying on the crown, white from above
        for c in range(z - 20, z + 21):
            for b in range(y + 10, y + 42):
                if w.name(a, b, c) in ("pale_oak_leaves", "white_wool") and w.name(a, b + 1, c) == "air" and hsh(a, b, c, 14) < .75: w.set(a, b + 1, c, "white_carpet")
    # hanging moss, drop lanterns and stars under the crown
    for a in range(x - 17, x + 18):
        for c in range(z - 17, z + 18):
            for b in range(y + 38, y + 8, -1):
                if w.name(a, b, c).endswith("_leaves") and w.name(a, b - 1, c) == "air":
                    h = hsh(a, b, c, 8)
                    if h < .13:
                        L = 1 + int(hsh(a, 1, c, 9) * 5)
                        for k in range(1, L + 1):
                            if w.name(a, b - k, c) != "air" or w.name(a, b - k - 1, c) != "air": L = k - 1; break
                        for k in range(1, L + 1): w.set(a, b - k, c, "pale_hanging_moss[tip=%s]" % ("true" if k == L else "false"))
                    elif h < .155 and b > y + 12:
                        L = 2 + int(hsh(a, 2, c, 9) * 4)
                        if all(w.name(a, b - k, c) == "air" for k in range(1, L + 3)):
                            w.set(a, b, c, "stripped_pale_oak_wood")
                            for k in range(1, L): w.set(a, b - k, c, "iron_chain[axis=y]")
                            w.set(a, b - L, c, "lantern[hanging=true]" if hsh(a, 4, c) < .5 else "end_rod[facing=down]")
    # a swing under the south limb is hung by swing()
    top = max(j for j in range(y + 20, y + 48) if any(w.name(x + a, j, z + c).endswith(("_leaves", "_wood")) for a in range(-5, 6) for c in range(-5, 6)))
    return top


# --- water --------------------------------------------------------------------------------
def basin(w, m, y, depth=2, bed="sand", rim="calcite"):
    """a pool: water surface in layer y, bed below, every open side at water level walled"""
    m = set(m)
    for x, z in m:
        for k in range(1, 5):
            if w.name(x, y + k, z) not in ("air", "water"): w.set(x, y + k, z, "air") if not is_tree(w.name(x, y + k, z)) else None
        for k in range(depth): w.set(x, y - k, z, "water")
        w.set(x, y - depth, z, bed(x, z) if callable(bed) else bed)
    for x, z in m:
        for a, b in DIR.values():
            p = (x + a, z + b)
            if p in m: continue
            for k in range(depth + 1):
                n = w.name(p[0], y - k, p[1])
                if is_air(n) or n == "water" and k: w.set(p[0], y - k, p[1], rim(*p) if callable(rim) else rim)


def bedmix(x, z):
    h = hsh(x, 0, z, 4)
    return "calcite" if h < .4 else "sand" if h < .6 else "white_concrete" if h < .72 else "diorite" if h < .93 else "sea_lantern"


STREAM = [((147, 147), (147, 152), 67), ((147, 152), (149, 158), 66), ((149, 158), (151, 165), 64), ((151, 165), (156, 173), 63), ((156, 173), (161, 185), 62)]


def north_fall(w):
    """the lodge's water lands in a rock pool and runs to the pond down five little drops"""
    pool = {(x, z) for x in range(139, 157) for z in range(138, 148) if ((x - 147.5) / 8.4) ** 2 + ((z - 142.5) / 4.8) ** 2 <= 1}
    ch = []
    for (a, b, y) in STREAM:
        ln = curve([a, b]); ch.append((set(band(ln, 1.7)), y))
    taken = set(pool)
    low = {}
    for m, y in ch:
        for p in m: low[p] = min(low.get(p, 999), y)
    for p in list(low):
        if p in pool or math.hypot(p[0] - C[0], p[1] - C[1]) <= POND_R: del low[p]
    for x, z in pool:
        for y in range(68, 100):
            if w.name(x, y, z) not in ("air", "water") and not is_tree(w.name(x, y, z)) and y > 68: w.set(x, y, z, "air")
    basin(w, pool, 68, 3, bedmix, bank)
    # the channel: source water on each level, its lip one cell of the next level's fall
    for y in sorted(set(low.values()), reverse=True):
        m = {p for p, q in low.items() if q == y}
        for x, z in m:
            for k in range(1, 5):
                if w.name(x, y + k, z) != "air": w.set(x, y + k, z, "air")
            w.set(x, y, z, "water"); w.set(x, y - 1, z, bedmix(x, z)); w.set(x, y - 2, z, "stone")
    allw = set(low) | pool | {p for p in disc(*C, POND_R)}
    for (x, z), y in low.items():
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                p = (x + a, z + b)
                if p in allw: continue
                for k in range(-1, 1):
                    if is_air(w.name(p[0], y + k, p[1])): w.set(p[0], y + k, p[1], bank(*p))
                if is_air(w.name(p[0], y, p[1])) or w.name(p[0], y, p[1]) == "water": w.set(p[0], y, p[1], bank(*p))
    # stepping rocks and ferns by the pool
    for x, z in edge(grow(pool, 1)) - pool:
        g = ground_y(w, x, z, 80)
        if g < 72 and hsh(x, 2, z) < .4 and is_air(w.name(x, g + 1, z)) and (x, z) not in low: w.set(x, g + 1, z, ["mossy_cobblestone", "moss_block", "calcite", "fern", "fern"][int(hsh(x, 3, z) * 5)] if w.name(x, g, z) == "grass_block" else "moss_carpet")
    return pool, low


def bank(x, z):
    return ["calcite", "diorite", "moss_block", "mossy_cobblestone", "calcite", "grass_block"][int(hsh(x, 5, z) * 6)]


# --- the pieces ------------------------------------------------------------------------------
def pond_and_ring(w):
    pond = disc(*C, POND_R); isle = {p for p in disc(*C, ISLE_R)}
    for x, z in disc(*C, 24):
        for y in range(63 if math.hypot(x - C[0], z - C[1]) < POND_R + 1.5 else RY + 1, 72):
            n = w.name(x, y, z)
            if n not in ("air",) and math.hypot(x - C[0], z - C[1]) <= RING[1] + .4: w.set(x, y, z, "air")
    basin(w, pond - isle, 62, 3, bedmix, bank)
    # shore between water and boardwalk: moss, reeds and lilies
    for x, z in disc(*C, RING[0]) - pond:
        for y in range(63, 66): w.set(x, y, z, "air")
        w.set(x, 62, z, "grass_block"); w.set(x, 61, z, "dirt")
        h = hsh(x, 7, z)
        w.set(x, 63, z, "firefly_bush" if h < .10 else "fern" if h < .25 else "white_tulip" if h < .42 else "lily_of_the_valley" if h < .62 else "azure_bluet" if h < .75 else "pink_petals[flower_amount=4]" if h < .9 else "moss_carpet")
    for x, z in pond - isle:
        r = math.hypot(x - C[0], z - C[1])
        if r > 9 and hsh(x // 2, 8, z // 2) < .2 and hsh(x, 9, z) < .6 and abs(z - C[1]) > 2 and abs(x - C[0]) > 2: w.set(x, 63, z, "lily_pad")
    # isle
    for x, z in isle:
        r = math.hypot(x - C[0], z - C[1]); t = 65 if r < 3 else 64 if r < 4.6 else 63
        for y in range(58, t): w.set(x, y, z, "dirt" if y > 60 else "stone")
        w.set(x, t, z, "moss_block" if hsh(x, 1, z) < .5 else "grass_block")
    top = white_tree(w, C[0], 65, C[1])
    for x, z in isle:
        g = ground_y(w, x, z, 66)
        if is_air(w.name(x, g + 1, z)) and w.name(x, g, z) in ("moss_block", "grass_block"):
            h = hsh(x, 3, z, 2); w.set(x, g + 1, z, "lily_of_the_valley" if h < .4 else "white_tulip" if h < .6 else "pink_petals[flower_amount=4]" if h < .8 else "open_eyeblossom")
    # the ring itself
    ring = {p for p in disc(*C, RING[1]) if math.hypot(p[0] - C[0], p[1] - C[1]) >= RING[0]}
    return ring, top


def ring_deck(w, ring, gates):
    walk(w, ring, RY, rails=False, post=5, core=lambda x, z: "stripped_birch_log[axis=y]" if abs(math.hypot(x - C[0], z - C[1]) - 18.9) < .55 else CORE)
    # twelve moon lamps: an inverted daylight detector sits on a redstone lamp, so each wakes at dusk
    for i in range(12):
        a = math.radians(15 + 30 * i); x, z = C[0] + round(22 * math.cos(a)), C[1] + round(22 * math.sin(a))
        if any(math.hypot(x - g[0], z - g[1]) < 4 for g in gates): continue
        g = ground_y(w, x, z, 70); base = max(g, RY)
        for y in range(g + 1, base + 1): w.set(x, y, z, "calcite")
        w.set(x, base + 1, z, "polished_diorite"); w.set(x, base + 2, z, "quartz_pillar[axis=y]"); w.set(x, base + 3, z, "quartz_pillar[axis=y]")
        w.set(x, base + 4, z, "redstone_lamp"); w.set(x, base + 5, z, "daylight_detector[inverted=true]")
        for d, (p, q) in DIR.items():
            headroom(w, x + p, base + 3, z + q, 1); w.set(x + p, base + 4, z + q, f"dark_oak_trapdoor[facing={d},half=bottom,open=true]")
            if is_air(w.name(x + p, base + 1, z + q)): w.set(x + p, base + 1, z + q, "air")
    # benches facing the water, each on its own little landing off the ring
    for x0, z0, f in ((158, 217, "north"), (174, 217, "north"), (157, 177, "south"), (175, 177, "south")):
        for x in range(x0 - 1, x0 + 4):
            for z in (z0, z0 - DIR[f][1] * 0):
                if (x, z) in ring: continue
                headroom(w, x, RY, z); w.set(x, RY, z, EDGE)
                for y in range(RY - 1, ground_y(w, x, z, RY - 1), -1): w.set(x, y, z, "pale_oak_planks")
        bench(w, x0 if f == "north" else x0 + 2, RY + 1, z0, f)


def swing(w, x, z):
    """a two-seat swing in a blossom frame, x = middle"""
    g = max(ground_y(w, x + a, z, 80) for a in range(-3, 4))
    for a in range(-3, 4):
        for y in range(g + 1, g + 8):
            for b in (-1, 0, 1): 
                if w.name(x + a, y, z + b) != "air": w.set(x + a, y, z + b, "air")
        for b in (-1, 0, 1):
            for y in range(ground_y(w, x + a, z + b, 80) + 1, g + 1): w.set(x + a, y, z + b, "grass_block")
    for a in (-3, 3):
        for y in range(g + 1, g + 6): w.set(x + a, y, z, "stripped_pale_oak_log[axis=y]")
        w.set(x + a, g + 4, z + 0, "stripped_dark_oak_log[axis=y]")
    for a in range(-4, 5):
        w.set(x + a, g + 6, z, "stripped_dark_oak_log[axis=x]"); w.set(x + a, g + 7, z, "cherry_leaves[persistent=true]" if hsh(a, x, z) < .7 else "flowering_azalea_leaves[persistent=true]")
    for a in (-2, 2): w.set(x + a, g + 5, z, stair("pale_oak", "west" if a < 0 else "east", True))
    for a in (-1, 1):
        for y in range(g + 2, g + 6): w.set(x + a, y, z, "iron_chain[axis=y]")
    for a in (-1, 0, 1): w.set(x + a, g + 1, z, "dark_oak_slab[type=top]")
    w.set(x, g + 5, z, "lantern[hanging=true]")

def singing_steps(w):
    """stepping stones to the tree: each plate strongly powers its stone, and the note blocks beside it chime.
    Packed ice under a note block gives the chime voice; the water stays off because the row stands proud of it."""
    notes = [1, 3, 6, 8, 10, 13, 15, 18, 20]; x0 = C[0] - 17; z = C[1]
    y = 63
    for i, x in enumerate(range(C[0] - 14, C[0] - 5)):
        w.set(x, y - 1, z, "polished_diorite"); w.set(x, y, z, "amethyst_block")
        w.set(x, y + 1, z, "birch_pressure_plate")
        for s, n in ((-1, notes[i]), (1, notes[max(0, i - 2)])):
            w.set(x, y - 1, z + s, "packed_ice"); w.set(x, y, z + s, f"note_block[instrument=chime,note={n}]"); w.set(x, y + 1, z + s, "air"); w.set(x, y + 2, z + s, "air")
        w.set(x, y + 2, z, "air")
    # rounded rows of lanterns on posts either side
    for i, x in enumerate(range(C[0] - 14, C[0] - 5, 4)):
        for s in (-3, 3):
            w.set(x, 61, z + s, "polished_diorite"); w.set(x, 62, z + s, "polished_diorite"); w.set(x, 63, z + s, "stripped_dark_oak_log[axis=y]"); w.set(x, 64, z + s, "lantern")
    # from the ring (64) one half step down to the stones, whose tops are level with 63
    for x in range(C[0] - 17, C[0] - 14):
        for s in (-1, 0, 1):
            w.set(x, 63, z + s, "pale_oak_planks"); w.set(x, 62, z + s, "dirt"); w.set(x, 64, z + s, "air"); w.set(x, 65, z + s, "air")
    for s in (-1, 0, 1): w.set(C[0] - 17, 64, z + s, stair("birch", "west"))
    # isle landing
    for x in range(C[0] - 5, C[0] - 3):
        for s in (-1, 0, 1):
            for q in (64, 65, 66):
                if not w.name(x, q, z + s).endswith("_wood"): w.set(x, q, z + s, "air")
            if not w.name(x, 63, z + s).endswith("_wood"): w.set(x, 63, z + s, "birch_planks")


def tree_bridge(w):
    """a small arched bridge from the east side of the ring to the isle"""
    z = C[1]; xs = list(range(C[0] + 5, C[0] + 18)); H = []
    for i, x in enumerate(xs):       # C+5 .. C+17
        k = i
        # heights (half blocks over 63): climb to a crown and settle on the ring at 64
        h = [0, 1, 2, 3, 4, 5, 5, 5, 5, 4, 3, 2, 2][k]
        for s in range(-2, 3):
            y = 63 + (h + 1) // 2
            b = ("pale_oak" if abs(s) == 2 else "birch") + ("_slab" if h % 2 else "_planks")
            for q in range(1, 4):
                if not w.name(x, y + q, z + s).endswith("_wood"): w.set(x, y + q, z + s, "air")
            w.set(x, y, z + s, b if h % 2 else ("pale_oak" if abs(s) == 2 else "birch") + "_planks")
            if abs(s) == 2:
                w.set(x, y + 1, z + s, "pale_oak_fence")
                if k in (1, 6, 11): w.set(x, y + 1, z + s, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 2, z + s, "lantern")
                if h % 2: w.set(x, y, z + s, "pale_oak_planks")
                if 63 < y - 1: w.set(x, y - 1, z + s, "dark_oak_slab[type=top]") if w.name(x, y - 1, z + s) == "air" else None


def ways(w):
    """all the garden's straight walks; returns the cells covered, for later planting"""
    cov = set()
    def go(pts, y, **k):
        line, b = leg(w, pts, y, smooth=False, **k); cov.update(b); return line
    def st(x, z, y, f, n, dn=False):
        dx, dz = DIR[f]; cov.update({(x + dx * i - dz * s, z + dz * i + dx * s) for i in range(n) for s in range(-2, 3)})
        return (down if dn else steps)(w, x, z, y, f, n)
    # Moon Gate, first court, east to the stream and south to the ring
    go([(131, 148), (131, 150)], 74, lamps=0)
    st(131, 151, 74, "south", 4, True)
    go([(131, 155), (131, 157)], 70, lamps=0)
    court = disc(133, 161, 4); walk(w, court, 70, rails=False, core=lambda x, z: "stripped_birch_log[axis=x]" if (x + z) % 2 else CORE); cov.update(court)
    st(138, 161, 70, "east", 4, True)
    go([(142, 161), (167, 161)], 66, lamps=0)
    turn = disc(167, 161, 3); walk(w, turn, 66, rails=False); cov.update(turn)
    go([(167, 164), (167, 169)], 66, lamps=0)
    st(167, 170, 66, "south", 2, True)
    go([(167, 172), (167, 177)], 64, lamps=0)
    # hot springs
    go([(133, 165), (133, 174)], 70, lamps=0)
    st(133, 175, 70, "south", 3, True)
    st(144, 187, 67, "east", 3, True)
    go([(147, 187), (150, 187)], 64, lamps=0)
    # east way to the moon pavilion, and back down to the long walk
    st(188, 197, 64, "east", 4)
    go([(192, 197), (198, 197)], 68, lamps=0)
    st(199, 197, 68, "east", 2)
    go([(201, 197), (204, 197)], 70, lamps=0)
    go([(209, 203), (209, 221)], 70, lamps=0)
    # the long walk, tower way and cave stair
    go([(167, 217), (167, 221)], 64, lamps=0)
    go([(167, 221), (181, 221)], 64, lamps=0)
    st(182, 221, 64, "east", 3)
    go([(185, 221), (201, 221)], 67, lamps=0)
    st(202, 221, 67, "east", 3)
    go([(205, 221), (230, 221)], 70, lamps=0)
    go([(187, 222), (187, 239)], 67, lamps=0)
    st(187, 240, 67, "south", 3)
    go([(187, 243), (187, 248)], 70, lamps=0)
    st(230, 224, 70, "south", 8)
    go([(230, 232), (230, 234)], 78, lamps=0)
    st(230, 235, 78, "south", 8)
    return cov


def hot_springs(w):
    """white terraces under the west cliff: two high pools spill into a domed bath"""
    bx, bz, by = 136, 187, 67
    dome_m = disc(bx, bz, 8)
    for x, z in grow(dome_m, 1):
        for y in range(by + 1, by + 16):
            if w.name(x, y, z) != "air": w.set(x, y, z, "air")
    # terraces, highest first
    pools = [((125, 183), 4, 73), ((124, 191), 3.4, 71), ((128, 188), 3.4, 69)]
    for (px, pz), r, y in pools:
        for x, z in disc(px, pz, r + 2.2):
            q = math.hypot(x - px, z - pz); lip = y if q <= r + 1.2 else y - 1
            g = ground_y(w, x, z, 110)
            if g > y + 1: 
                if q <= r:
                    for k in range(y, min(g, y + 5) + 1): w.set(x, k, z, "air")
                else: continue
            if (x, z) in dome_m: continue
            for k in range(min(g, 64), lip): w.set(x, k, z, "calcite")
            if q > r: w.set(x, lip, z, ["calcite", "smooth_quartz", "diorite"][int(hsh(x, 6, z) * 3)] if q <= r + 1.2 else ["calcite_x"][0][:7])
        for x, z in disc(px, pz, r):
            w.set(x, y, z, "water"); w.set(x, y - 1, z, "smooth_quartz" if hsh(x, 1, z) < .8 else "sea_lantern"); w.set(x, y - 2, z, "calcite")
            for k in range(1, 5):
                if w.name(x, y + k, z) not in ("air", "water"): w.set(x, y + k, z, "air")
    # spill notches between the pools (one block lower than the lip)
    w.set(bx, by, bz, "air")
    # bath floor and pool under the dome
    for x, z in dome_m:
        q = math.hypot(x - bx, z - bz)
        for y in range(62, by): 
            if is_air(w.name(x, y, z)) or w.name(x, y, z) == "water": w.set(x, y, z, "calcite")
        w.set(x, by, z, "smooth_quartz" if q < 5.5 else "polished_diorite" if q < 6.6 else "birch_planks" if q < 7.6 else "pale_oak_planks")
    for x, z in disc(bx, bz, 4.4):
        q = math.hypot(x - bx, z - bz); w.set(x, by, z, "water")
        w.set(x, by - 1, z, "water" if q < 3.4 else "smooth_quartz"); w.set(x, by - 2, z, "smooth_quartz" if q > 1.2 else "soul_sand")
        if q <= 1.2: w.set(x, by - 1, z, "bubble_column[drag=false]"); w.set(x, by, z, "bubble_column[drag=false]")
        elif 2.4 < q < 3.4 and hsh(x, 2, z) < .5: w.set(x, by - 2, z, "sea_lantern")
    # eight columns, pointed arches, copper dome with an open eye for the steam
    cols = [(bx + dx, bz + dz) for dx, dz in ((7, 3), (3, 7), (-3, 7), (-7, 3), (-7, -3), (-3, -7), (3, -7), (7, -3))]
    ringm = {p for p in disc(bx, bz, 8) if math.hypot(p[0] - bx, p[1] - bz) >= 6.9}
    for x, z in ringm:
        w.set(x, by + 6, z, "stripped_dark_oak_log[axis=%s]" % ("x" if abs(z - bz) > abs(x - bx) else "z")); 
    for x, z in cols:
        for y in range(by + 1, by + 6): w.set(x, y, z, "quartz_pillar[axis=y]" if y > by + 1 else "chiseled_quartz_block")
        for d, (a, b) in DIR.items():
            if (x + a, z + b) in ringm and (x + a, z + b) not in cols: w.set(x + a, by + 5, z + b, stair("pale_oak", OPP[d], True))
    for x, z in edge(disc(bx, bz, 9)): w.set(x, by + 6, z, "pale_oak_slab[type=top]")
    dome(w, bx, bz, 8.3, by + 7, 7)
    for x, z in disc(bx, bz, 1.5):
        for y in range(by + 12, by + 17): w.set(x, y, z, "air")
    for x, z in edge(disc(bx, bz, 2)):
        if w.name(x, by + 14, z) == "air": w.set(x, by + 14, z, "pale_oak_slab")
    for x, z in cols[::2]:                     # hanging lanterns inside
        a, b = bx + round((x - bx) * .72), bz + round((z - bz) * .72)
        w.set(a, by + 7, b, "dark_oak_planks") if w.name(a, by + 7, b) == "air" else None
        for k in (6, 5): w.set(a, by + k, b, "iron_chain[axis=y]")
        w.set(a, by + 4, b, "lantern[hanging=true]")
    # loungers, towels, potted green
    for x, z, f in ((131, 192, "north"), (141, 192, "north"), (141, 182, "south")):
        w.set(x, by + 1, z, stair("birch", OPP[f])); a, b = DIR[f]; w.set(x + a, by + 1, z + b, "birch_slab"); 
    for x, z, p in ((142, 184, "flowering_azalea_bush"), (142, 190, "azalea_bush"), (132, 181, "lily_of_the_valley"), (139, 193, "white_tulip")): w.set(x, by + 1, z, "potted_" + p)
    w.set(131, by + 1, 183, "barrel[facing=up]"); w.set(131, by + 2, 183, "white_candle[candles=3,lit=true]")
    SPECIAL["containers"].append({"pos": [131, by + 1, 183], "items": [{"item": "white_wool", "count": 16}, {"item": "honey_bottle", "count": 8}, {"item": "glow_berries", "count": 32}]})
    # steam: campfires in sealed-off nooks at the back of the pools, where nobody can step on them
    for x, y, z in ((121, 74, 181), (122, 74, 186), (120, 72, 192), (125, 70, 189)):
        g = w.name(x, y, z)
        w.set(x, y - 1, z, "hay_block"); w.set(x, y, z, "campfire[lit=true,signal_fire=true]")
        for k in range(1, 7):
            if w.name(x, y + k, z) not in ("air", "water"): w.set(x, y + k, z, "air")
    # chains of glow berries on the cliff behind
    return dome_m


def pavilion(w):
    """moon pavilion on the east lawn: eight white posts, a crescent of water, a pointed copper roof"""
    x0, z0, y = 209, 197, 70; m = disc(x0, z0, 6)
    walk(w, m, y, rails=False, core=lambda x, z: "pale_oak_planks" if (int(math.hypot(x - x0, z - z0)) % 2) else CORE)
    ps = [(6, 2), (2, 6), (-2, 6), (-6, 2), (-6, -2), (-2, -6), (2, -6), (6, -2)]
    rm = {p for p in disc(x0, z0, 6) if math.hypot(p[0] - x0, p[1] - z0) > 5.3}
    for x, z in rm:
        w.set(x, y + 6, z, "stripped_dark_oak_log[axis=%s]" % ("x" if abs(z - z0) > abs(x - x0) else "z"))
    for a, b in ps:
        for k in range(1, 6): w.set(x0 + a, y + k, z0 + b, "stripped_pale_oak_log[axis=y]")
        for d, (p, q) in DIR.items():
            if (x0 + a + p, z0 + b + q) in rm and (a + p, b + q) not in ps: w.set(x0 + a + p, y + 5, z0 + b + q, stair("pale_oak", OPP[d], True))
    gates = {(x0 - 6, z0 + s) for s in (-1, 0, 1)} | {(x0 + s, z0 + 6) for s in (-1, 0, 1)}
    for x, z in rm - {(x0 + a, z0 + b) for a, b in ps} - gates: 
        if w.name(x, y + 1, z) == "air": w.set(x, y + 1, z, "pale_oak_fence")
    roof(w, disc(x0, z0, 7), y + 7, prof=[1, 2, 3, 5, 8, 12, 17, 22], cheb=False)
    for x, z in disc(x0, z0, 4): 
        for k in (7, 8):
            if w.name(x, y + k, z) != "air" and w.name(x, y + k + 1, z) != "air" and w.name(x, y + k + 2, z) != "air": w.set(x, y + k, z, "air")
    w.set(x0, y + 15, z0, "waxed_oxidized_cut_copper"); 
    t = max(k for k in range(y + 7, y + 30) if w.name(x0, k, z0) != "air")
    spire(w, x0, z0, 2, t + 1, 5)
    for k in range(y + 7, t + 1):
        if w.name(x0, k, z0) == "air": w.set(x0, k, z0, "iron_chain[axis=y]")
    w.set(x0, y + 7, z0, "iron_chain[axis=y]"); w.set(x0, y + 6, z0, "iron_chain[axis=y]"); w.set(x0, y + 5, z0, "waxed_oxidized_copper_lantern[hanging=true]")
    # tea table and seats
    w.set(x0, y + 1, z0, "stripped_dark_oak_log[axis=y]"); w.set(x0, y + 2, z0, "pale_oak_trapdoor[half=bottom]")
    for d, (a, b) in DIR.items(): w.set(x0 + 2 * a, y + 1, z0 + 2 * b, stair("birch", d))
    for a, b in ((4, 4), (-4, -4), (4, -4), (-4, 4)): w.set(x0 + a, y + 1, z0 + b, "potted_flowering_azalea_bush"); w.set(x0 + a, y + 5, z0 + b, "lantern[hanging=true]"); w.set(x0 + a, y + 6, z0 + b, "pale_oak_planks")


def quench(w):
    """a small lava spring runs beside the cave stair; wood next to it would burn, so its source is plugged"""
    for x in range(222, 250):
        for z in range(212, 246):
            for y in range(62, 90):
                if w.name(x, y, z) == "lava": w.set(x, y, z, "stone" if (x, y, z) == (237, 83, 235) else "air")


def cave_way(w):
    """the south-east cave made into a gate road: boards over the cave floor, lamps, arches at both mouths"""
    r = pickle.load(open(SCRATCH + "/caves.pkl", "rb"))[1][::-1]
    pts = [(230, 243), (233, 244), (236, 245)] + [(int(p[0]), int(p[2])) for p in r if 239 <= p[0] <= 293][::5] + [(296, 236), (299, 234)]
    line = curve(pts); L = np.array(line)
    for _ in range(30): L[1:-1] = .5 * L[1:-1] + .25 * (L[2:] + L[:-2])
    line = [tuple(p) for p in L]; Y = 86
    b = band(line, 2.55); core = band(line, 1.6)
    for x, z in b:
        for k in range(1, 5 if (x, z) in core else 4):
            if w.name(x, Y + k, z) != "air": w.set(x, Y + k, z, "air")
    walk(w, b, Y, lamps=0, rails=False)
    # rock ribs every eleven steps with hanging lanterns; glow lichen and amethyst between
    acc = 0; nxt = 5; k_ = 0
    for i in range(1, len(line)):
        (x, z), (a, c) = line[i - 1], line[i]; acc += math.hypot(a - x, c - z)
        if acc < nxt: continue
        nxt += 6; k_ += 1; tx, tz = a - x, c - z; q = math.hypot(tx, tz) or 1
        cx, cz = round(a), round(c); top = next((k for k in range(1, 14) if w.name(cx, Y + k, cz) != "air"), None)
        if top and 4 <= top:
            for k in range(4, top): w.set(cx, Y + k, cz, "iron_chain[axis=y]")
            w.set(cx, Y + (4 if top > 4 else 3), cz, "lantern[hanging=true]") if top >= 4 else None
        else:
            for s in (-1, 1):
                p = (round(a - tz / q * 2.4 * s), round(c + tx / q * 2.4 * s))
                if w.name(p[0], Y + 1, p[1]) == "air": w.set(p[0], Y + 1, p[1], "stripped_dark_oak_log[axis=y]"); w.set(p[0], Y + 2, p[1], "lantern"); break
        for s in (-1, 1):
            p = (round(a - tz / q * 3.4 * s), round(c + tx / q * 3.4 * s)); g = ground_y(w, p[0], p[1], Y + 2)
            if g < Y + 3 and w.name(p[0], g + 1, p[1]) == "air" and w.name(p[0], g, p[1]) in ("stone", "andesite", "diorite", "granite", "calcite", "gravel", "dirt", "tuff"):
                w.set(p[0], g, p[1], "calcite"); w.set(p[0], g + 1, p[1], ["amethyst_cluster", "large_amethyst_bud", "pink_petals", "fern"][int(hsh(*p) * 2)] + "[facing=up]")
    # gates
    for x in range(228, 233): headroom(w, x, Y, 243, 4)
    arch_gate(w, 230, Y + 1, 243, "x", 3, 4)
    # outside: two flights of eight straight east
    go = {(x, z) for x in range(299, 307) for z in range(232, 237)}
    for x, z in go: headroom(w, x, Y, z, 4)
    walk(w, go, Y, rails=False)
    arch_gate(w, 301, Y + 1, 234, "z", 3, 4)
    down(w, 307, 234, Y, "east", 8)
    walk(w, rect(315, 232, 317, 236), 78, rails=True, keep={(315, 233), (315, 234), (315, 235), (317, 233), (317, 234), (317, 235)}, lamps=0)
    down(w, 318, 234, 78, "east", 8)
    walk(w, disc(329, 234, 3), 70, rails=False)
    return line


def rim_west(w):
    # out of the plaza, up eight, along the cliff in a gallery, down eight, round the south-west corner
    keep = {(x, z) for x in range(97, 102) for z in range(121, 127)}
    walk(w, rect(97, 126, 101, 128), 127, rails=False)
    steps(w, 99, 129, 127, "south", 8)
    l1, _ = leg(w, [(99, 137), (100, 141), (105, 146), (106, 150)], 135, lamps=0)
    walk(w, rect(104, 150, 108, 189), 135, rails=True)
    v = rect(109, 162, 109, 170) | {p for p in disc(110, 166, 5) if p[0] >= 109}
    walk(w, v, 135, rails=True, keep={(109, z) for z in range(163, 170)})
    for z in range(163, 170): w.set(108, 136, z, "air") if "fence" in w.name(108, 136, z) or w.name(108, 136, z).endswith("_log") or w.name(108, 136, z) == "lantern" else None; w.set(108, 137, z, "air") if w.name(108, 137, z) == "lantern" else None
    arcade(w, 106, 152, 180, 135); WALKS.append([(106, z) for z in range(130, 199)])
    for z in range(163, 170):            # the gallery's middle arches stay open to the balcony
        if w.name(108, 136, z) == "pale_oak_fence": w.set(108, 136, z, "air")
    bench(w, 111, 136, 163, "east", 1); bench(w, 111, 136, 169, "east", 1)
    down(w, 106, 190, 135, "south", 8)
    l2, _ = leg(w, [(106, 198), (106, 210), (109, 221), (115, 231), (120, 239), (125, 246), (131, 253), (139, 259), (148, 262), (163, 262)], 127, lamps=14)
    pergola(w, l2, 127, 34, 34 + 46)
    pergola(w, l2, 127, 118, 118 + 36)
    steps(w, 164, 262, 127, "east", 5)
    walk(w, rect(169, 260, 175, 264), 132, rails=True, keep={(175, z) for z in range(261, 264)} | {(169, z) for z in range(261, 264)})
    return l2


def rim_east(w):
    walk(w, rect(202, 118, 212, 122), 142, rails=False)
    down(w, 213, 120, 142, "east", 4)
    l1, _ = leg(w, [(217, 120), (223, 124), (234, 129), (243, 135), (252, 143), (259, 150), (264, 157)], 138, lamps=14)
    pergola(w, l1, 138, 40, 40 + 40)
    down(w, 264, 158, 138, "south", 3)
    l2, _ = leg(w, [(264, 161), (266, 168), (271, 178), (274, 186), (275, 196), (275, 226)], 135, lamps=14, post=5)
    down(w, 275, 227, 135, "south", 3)
    l3, _ = leg(w, [(275, 230), (274, 238), (270, 247), (263, 255), (253, 262), (243, 266), (232, 268), (222, 267), (212, 263), (205, 262), (199, 262)], 132, lamps=14)
    arcade(w, 275, 194, 214, 135)
    pergola(w, l3, 132, 96, 96 + 40)
    v = {p for p in disc(270, 204, 5) if p[0] <= 272}
    walk(w, v, 135, keep={(272, z) for z in range(200, 209)})
    for z in range(201, 208):
        for y in (136, 137):
            if w.name(273, y, z) in ("pale_oak_fence", "stripped_dark_oak_log", "lantern"): w.set(273, y, z, "air")
    open_way(w, [(199, z) for z in (261, 262, 263)], 132)
    bench(w, 269, 136, 202, "west", 1); bench(w, 269, 136, 206, "west", 1)
    return l1, l2, l3


def open_way(w, cells, y):
    for x, z in cells:
        for q in (y + 1, y + 2):
            if w.name(x, q, z) in ("pale_oak_fence", "stripped_dark_oak_log", "lantern"): w.set(x, q, z, "air")


def planting(w, cov, water):
    """flower drifts round the ring, blossom arches at its gates, young cherries and birches on the lawns"""
    zones = [["white_tulip", "lily_of_the_valley", "azure_bluet"], ["pink_tulip", "allium", "oxeye_daisy"], ["cornflower", "azure_bluet", "allium"], ["oxeye_daisy", "white_tulip", "pink_tulip"], ["allium", "lily_of_the_valley", "cornflower"], ["pink_tulip", "white_tulip", "poppy"]]
    lamp12 = {(C[0] + round(22 * math.cos(math.radians(15 + 30 * i))) + a, C[1] + round(22 * math.sin(math.radians(15 + 30 * i))) + b) for i in range(12) for a in (-1, 0, 1) for b in (-1, 0, 1)}
    for x, z in disc(*C, 29):
        r = math.hypot(x - C[0], z - C[1]); a = (math.degrees(math.atan2(z - C[1], x - C[0])) + 360) % 360
        if r < RING[1] + .6 or (x, z) in cov or (x, z) in water or (x, z) in lamp12: continue
        g = ground_y(w, x, z, 75)
        if w.name(x, g, z) not in ("grass_block", "dirt") or g > 72: continue
        k = int(a // 60); t = (a % 60)
        if 4 < t < 56 and r < 27.6 + 1.5 * math.sin(a / 7):
            if r < 21.8 and is_air(w.name(x, g + 1, z)): 
                w.set(x, g + 1, z, "flowering_azalea" if hsh(x, 1, z) < .35 else "azalea"); 
                if w.name(x, g + 2, z) != "air": w.set(x, g + 2, z, "air")
            else: flower_bed(w, {(x, z)}, g, zones[k], .86, k)
    # lawns: replanted cherries, white birches
    spots = [(150, 209, "c"), (143, 174, "c"), (187, 178, "c"), (199, 184, "b"), (197, 210, "c"), (214, 180, "c"), (222, 200, "b"), (216, 212, "c"), (178, 156, "c"), (196, 160, "b"), (212, 162, "c"), (155, 236, "c"), (172, 233, "b"), (202, 233, "c"), (218, 232, "b"), (143, 222, "b"), (157, 153, "b"), (228, 186, "c"), (141, 203, "b"), (176, 172, "b")]
    for i, (x, z, k) in enumerate(spots):
        g = ground_y(w, x, z, 80)
        if g > 76 or any((x + a, z + b) in cov for a in range(-2, 3) for b in range(-2, 3)): continue
        w.set(x, g, z, "dirt"); w.set(x, g + 1, z, "air")
        tree_cherry(w, x, g + 1, z, i, 6, 3.6) if k == "c" else birch(w, x, g + 1, z, i)
        for a, b in ((2, 0), (-2, 0), (0, 2), (0, -2)):
            if hsh(x + a, z + b) < .5 and w.name(x + a, g + 1, z + b) == "air": w.set(x + a, ground_y(w, x + a, z + b, 80) + 1, z + b, "pink_petals[flower_amount=3]")
        lantern_in_tree(w, x, g + 1, z)
    # statues: copper dancers on plinths where the walks part
    for x, z, f in ((163, 165, "south"), (171, 165, "south"), (183, 225, "west"), (191, 225, "east"), (163, 225, "north")):
        g = ground_y(w, x, z, 80)
        if (x, z) in cov: continue
        w.set(x, g + 1, z, "polished_diorite"); w.set(x, g + 2, z, "chiseled_quartz_block"); w.set(x, g + 3, z, f"waxed_oxidized_copper_golem_statue[copper_golem_pose=star,facing={f}]")
        for a, b in DIR.values():
            if is_air(w.name(x + a, g + 1, z + b)) and (x + a, z + b) not in cov: w.set(x + a, g + 1, z + b, "candle[candles=4,lit=true]" if hsh(x + a, z + b) < 2 else "air")


def birch(w, x, y, z, seed=0):
    h = 8 + int(hsh(x, z, 0, seed) * 3)
    for k in range(h): w.set(x, y + k, z, "birch_log[axis=y]")
    for k, r in ((h - 5, 1.6), (h - 4, 2.3), (h - 3, 2.6), (h - 2, 2.3), (h - 1, 1.7), (h, 1.2), (h + 1, .5)):
        for a, b in disc(x, z, r):
            if is_air(w.name(a, y + k, b)) and not (math.hypot(a - x, b - z) > r - .6 and hsh(a, y + k, b) < .35): w.set(a, y + k, b, "birch_leaves[persistent=true]")


def lantern_in_tree(w, x, y, z):
    for a, b in ((2, 1), (-2, -1), (1, -2), (-1, 2)):
        for q in range(y + 10, y + 3, -1):
            if w.name(x + a, q, z + b).endswith("_leaves") and w.name(x + a, q - 1, z + b) == "air" and w.name(x + a, q - 2, z + b) == "air":
                w.set(x + a, q - 1, z + b, "lantern[hanging=true]"); break


def gates(w):
    arch_gate(w, 167, 65, 176, "x", 3, 3)
    arch_gate(w, 167, 65, 218, "x", 3, 3)
    arch_gate(w, 193, 69, 197, "z", 3, 3)
    arch_gate(w, 148, 65, 187, "z", 3, 3)
    arch_gate(w, 187, 68, 224, "x", 3, 3)
    arch_gate(w, 187, 71, 245, "x", 3, 3)
    arch_gate(w, 131, 75, 149, "x", 3, 3)
    arch_gate(w, 209, 71, 213, "x", 3, 3)


def rose_walk(w):
    """a wisteria tunnel over the long walk"""
    line = curve([(186, 221), (200, 221)]); pergola(w, line, 67, 6, len(line), 8)
    line = curve([(143, 161), (166, 161)]); pergola(w, line, 66, 22, len(line), 8)
    line = curve([(211, 221), (226, 221)]); pergola(w, line, 70, 2, len(line), 8)


NATURAL = {"grass_block", "dirt", "stone", "andesite", "diorite", "granite", "gravel", "sand", "coal_ore", "iron_ore", "copper_ore", "moss_block", "mossy_cobblestone", "calcite", "tuff", "dripstone_block", "clay", "podzol"}


def dress_light(w, box, fixture, minimum=1, top=96, spacing=9, cells=None):
    """put visible lamps wherever a standable open cell still has no light; greedy, widest dark first"""
    from walk import lightmap
    n = 0; unseen = []
    while True:
        L = lightmap(w, box)
        g = w.g[box[0] - X0:box[3] - X0 + 1, box[1] - Y0:box[4] - Y0 + 1, box[2] - Z0:box[5] - Z0 + 1]
        full_ = np.array([opaque(parse(s)[0]) for s in w.names]); airy = w.mask(lambda n_, p: is_air(n_))
        st = np.zeros(g.shape, bool); st[:, 1:-1, :] = full_[g[:, :-2, :]] & airy[g[:, 1:-1, :]] & airy[g[:, 2:, :]]
        # open to the sky only: caves under the hill are not ours
        sky = np.logical_and.accumulate((airy | w.mask(lambda n_, p: n_.endswith(("_leaves", "_slab", "_fence", "lantern"))))[g][:, ::-1, :], axis=1)[:, ::-1, :]
        D = np.argwhere(st & (L < minimum) & sky)
        roofs = [d for d in D if w.name(d[0] + box[0], d[1] + box[1] - 1, d[2] + box[2]) not in NATURAL]
        for i, j, k in roofs:                 # roofs get an unseen glow instead of a lamp
            if not any(abs(i - a) + abs(j - b) + abs(k - c) < 7 for a, b, c in unseen): unseen.append((i, j, k)); w.set(int(i) + box[0], int(j) + box[1], int(k) + box[2], "light[level=9]")
        if roofs: continue
        if cells is not None: D = np.array([d for d in D if (d[0] + box[0], d[2] + box[2]) in cells])
        if not len(D) or n > 900: return n
        put = []
        order = sorted(map(tuple, D), key=lambda d: hsh(int(d[0]), int(d[1]), int(d[2]), 77))
        for i, j, k in order:
            if all(abs(i - a) + abs(j - b) + abs(k - c) > spacing for a, b, c in put):
                put.append((i, j, k))
                fixture(w, int(i) + box[0], int(j) + box[1], int(k) + box[2]); n += 1


def star(w, x, y, z):
    """cliff light: a small lantern among moss or petals"""
    if w.name(x, y + 1, z) in ("tall_grass", "large_fern", "sunflower", "lilac", "peony", "rose_bush"): w.set(x, y + 1, z, "air")
    w.set(x, y, z, "lantern")


def lawn_lamp(w, x, y, z):
    h = hsh(x, z, 0, 21)
    ok = all(is_air(w.name(x, y + k, z)) for k in range(5))
    if ok and h < .6:
        for k in range(5): w.set(x, y + k, z, "air")
        arm = list(DIR)[int(h * 17) % 4]
        if w.name(x + DIR[arm][0], y + 2, z + DIR[arm][1]) == "air" and is_air(w.name(x + DIR[arm][0], y + 3, z + DIR[arm][1])): lamp_post(w, x, y, z, 3, arm); return
        lamp_post(w, x, y, z, 2); return
    w.set(x, y, z, "stripped_birch_log[axis=y]"); w.set(x, y + 1, z, "lantern")


def fix_plants(w):
    """no half plants or flowers left on boards after all the cutting"""
    tall = ("tall_grass", "large_fern", "sunflower", "lilac", "peony", "rose_bush")
    ch = np.argwhere(w.g != w.orig); seen = set()
    for i, j, k in ch:
        for q in (j - 1, j, j + 1, j + 2):
            if (i, q, k) in seen or not 0 < q < NY - 1: continue
            seen.add((i, q, k)); n, p = parse(w.names[w.g[i, q, k]])
            up = parse(w.names[w.g[i, q + 1, k]]); dn = parse(w.names[w.g[i, q - 1, k]])
            if n in tall and ((p["half"] == "lower" and up[0] != n) or (p["half"] == "upper" and dn[0] != n)): w.g[i, q, k] = w.id("air")
            elif is_air(n) and n not in ("air", "cave_air", "glow_lichen", "vine", "pointed_dripstone", "cobweb", "seagrass", "tall_seagrass") and not (p.get("half") == "upper") and dn[0] not in ("grass_block", "dirt", "moss_block", "podzol", "sand", "rooted_dirt", "coarse_dirt", "mud", "clay"):
                w.g[i, q, k] = w.id("air")


def open_joints(w):
    """rails never cross the foot or the head of a flight"""
    for x, z, y, f, n in JOINTS:
        dx, dz = DIR[f]
        for i0, yy in ((-1, y), (-2, y), (n, y + n), (n + 1, y + n)):
            for s in (-1, 0, 1):
                a, b = x + dx * i0 - dz * s, z + dz * i0 + dx * s
                for q in (1, 2):
                    if w.name(a, yy + q, b) in ("pale_oak_fence", "lantern") or w.name(a, yy + q, b) == "stripped_dark_oak_log": w.set(a, yy + q, b, "air")


def build(w):
    JOINTS.clear(); WALKS.clear()
    for v in SPECIAL.values(): v.clear()
    MAP.clear()
    ring, top = pond_and_ring(w)
    pool, stream = north_fall(w)
    bath = hot_springs(w)
    cov = ways(w)
    gate_pts = [(167, 177), (167, 217), (187, 197), (150, 187), (147, 197)]
    ring_deck(w, ring, gate_pts); cov |= ring | bath
    # the stair heads and walks run into rings and courts: clear what rails stand in the way
    pavilion(w); cov |= disc(209, 197, 7)
    singing_steps(w); tree_bridge(w)
    for m, y in ((rect(166, 172, 168, 178), 64), (rect(166, 216, 168, 222), 64), (rect(132, 164, 134, 166), 70), (rect(130, 156, 133, 159), 70), (rect(166, 162, 168, 169), 66), (rect(204, 196, 206, 198), 70), (rect(208, 202, 210, 220), 70), (rect(146, 186, 151, 188), 64), (rect(229, 222, 231, 223), 70), (rect(186, 219, 188, 224), 67)): open_way(w, m, y)
    rose_walk(w); gates(w); swing(w, 176, 227); swing(w, 197, 205)
    quench(w); cave_way(w); lw = rim_west(w); le = rim_east(w)
    open_joints(w)
    water = set(pool) | set(stream)
    planting(w, cov, water)
    signs_and_map(w, top)
    fix_plants(w)
    return cov


def signs_and_map(w, top):
    def post(x, z, y, lines, rot):
        g = ground_y(w, x, z, y + 2); w.set(x, g + 1, z, "air"); w.set(x, g + 2, z, "air"); sign(w, x, g + 1, z, lines, rot=rot)
    post(128, 165, 70, ["Moon Garden", "", "<- White Tree", "^ Hot Springs"], 8)
    post(192, 224, 67, ["", "<- Cave Gate", "Moon Garden ->", "Tower ->"], 8)
    post(226, 224, 70, ["", "<- Cave Gate", "", ""], 8)
    M = lambda **k: MAP.append(k)
    M(id="moon-garden", kind="area", name="Moon Garden", box={"from": [128, 60, 146], "to": [232, 100, 246]}, pos=[167, 65, 178], detail="A round walk about a pond, with the White Tree on its island. The lamps on the pillars wake at dusk, and the stepping stones from the west chime as you cross.", status="Built")
    M(id="white-tree", kind="place", name="The White Tree", pos=[162, 64, 197], detail="A silver-crowned tree on an island. Cross by the singing stones or the arched bridge.", status="Built")
    M(id="hot-springs", kind="building", name="Hot Springs", box={"from": [119, 62, 177], "to": [145, 84, 197]}, pos=[136, 68, 181], detail="Warm terraces fed by the cliff spring, and a domed bath with a bubbling middle.", status="Built")
    M(id="moon-pavilion", kind="building", name="Moon Pavilion", box={"from": [202, 70, 190], "to": [216, 92, 204]}, pos=[207, 71, 199], detail="An open pavilion on the east lawn with a table for four.", status="Built")
    M(id="cave-gate-road", kind="passage", name="South-east Cave Road", points=[[329, 71, 234], [307, 87, 234], [299, 87, 234], [274, 87, 247], [245, 87, 250], [230, 87, 243], [230, 71, 222]], detail="Stairs from outside the cliffs, through the cave and down to the garden.", status="Built")
    M(id="west-rim-walk", kind="road", name="West Rim Walk", points=[[99, 128, 126], [99, 136, 138], [106, 136, 150], [106, 136, 189], [106, 128, 198], [109, 128, 221], [125, 128, 246], [148, 128, 262], [175, 133, 262]], detail="From the lodge plaza to the tower along the west cliff top, with a covered gallery and a balcony over the garden.", status="Built")
    M(id="east-rim-walk", kind="road", name="East Rim Walk", points=[[202, 143, 120], [217, 139, 120], [243, 139, 135], [264, 139, 157], [274, 136, 186], [275, 136, 226], [270, 133, 247], [243, 133, 266], [199, 133, 262]], detail="From the Moon Turret to the tower along the east cliff top.", status="Built")


BOARDS = ("birch_planks", "stripped_birch_log", "birch_stairs", "pale_oak_planks", "polished_diorite", "smooth_quartz")


def light_walks(w, box, least=7):
    """every board gets at least this much light: lantern posts go up on the edging where it falls short"""
    from walk import lightmap
    n = 0
    for _ in range(12):
        L = lightmap(w, box); s = tuple(slice(box[i] - o, box[i + 3] - o + 1) for i, o in enumerate((X0, Y0, Z0))); g = w.g[s]
        bd = w.mask(lambda q, p: q in BOARDS)[g]; new_ = (g != w.orig[s]); air_ = w.mask(lambda q, p: q == "air")[g]
        low = np.zeros(g.shape, bool); low[:, :-2, :] = bd[:, :-2, :] & new_[:, :-2, :] & air_[:, 1:-1, :] & air_[:, 2:, :] & (L[:, 1:-1, :] < least)
        ed = w.mask(lambda q, p: q == "pale_oak_planks")[g]
        D = [tuple(int(v) for v in d) for d in np.argwhere(low)]; put = []
        if not D: break
        D.sort(key=lambda d: (int(L[d[0], d[1] + 1, d[2]]), hsh(d[0], d[1], d[2], 31)))
        for i, j, k in D:
            if any(abs(i - a) + abs(j - b) + abs(k - c) < 9 for a, b, c in put): continue
            best = None
            for a in range(-3, 4):
                for c in range(-3, 4):
                    p, q = i + a, k + c
                    if not (0 < p < g.shape[0] - 1 and 0 < q < g.shape[2] - 1) or not ed[p, j, q]: continue
                    x, y, z = p + box[0], j + box[1], q + box[2]
                    if w.name(x, y + 1, z) not in ("air", "pale_oak_fence") or w.name(x, y + 2, z) != "air": continue
                    if all(w.name(x + u, y, z + v) in BOARDS for u, v in DIR.values()): continue     # only at the very edge
                    if any(w.name(x + u, y + 1, z + v).endswith("_stairs") or w.name(x + u, y, z + v).endswith("_stairs") for u, v in DIR.values()): continue
                    r = abs(a) + abs(c)
                    if best is None or r < best[0]: best = (r, x, y, z)
            if best:
                _, x, y, z = best; w.set(x, y + 1, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 2, z, "lantern"); put.append((i, j, k)); n += 1
        if not put: break
    return n


def cave_lamps(w):
    """side chambers a walker can reach from the cave road get a lantern too"""
    from walk import reach, dark
    box = (222, 70, 215, 334, 112, 262)
    for _ in range(4):
        D = sorted(dark(w, reach(w, (258, 87, 248), box), box), key=lambda p: hsh(int(p[0]), int(p[1]), int(p[2]), 5)); put = []
        for x, y, z in D:
            y = math.ceil(y - .01)
            if w.name(x, y, z) == "air" and w.name(x, y - 1, z) in NATURAL and all(abs(x - a) + abs(y - b) + abs(z - c) > 13 for a, b, c in put): put.append((x, y, z)); w.set(x, y, z, "lantern")
        if not put: return


def near(lines, r):
    out = set()
    for ln in lines:
        for x, z in ln[::4]: out |= {(int(x) + a, int(z) + b) for a in range(-r, r + 1) for b in range(-r, r + 1)}
    return out


def light_all(w):
    """after everything else in the ring is on the canvas"""
    p = light_walks(w, (96, 58, 124, 240, 100, 262)) + light_walks(w, (96, 100, 124, 334, 145, 274)) + light_walks(w, (225, 64, 215, 336, 99, 262)) + light_walks(w, (202, 138, 112, 240, 150, 126))
    cave_lamps(w)
    a = dress_light(w, (126, 58, 146, 236, 82, 250), lawn_lamp, spacing=17)
    b = dress_light(w, (100, 58, 126, 262, 128, 272), star, spacing=15)
    rims = near(WALKS, 13) - {(x, z) for x in range(90, 206) for z in range(90, 129)} - {(x, z) for x in range(172, 203) for z in range(246, 276)}
    c = dress_light(w, (84, 110, 112, 292, 150, 284), lawn_lamp, spacing=17, cells=rims)
    return p, a, b, c


if __name__ == "__main__":
    import sys, time, lodge
    t = time.time(); w = World(); S = SCRATCH
    lodge.shell(w)
    for x in range(140, 150):
        w.set(x, 131, 123, "calcite"); w.set(x, 132, 123, "water"); w.set(x, 132, 122, "calcite")
    w.set(139, 132, 123, "calcite"); w.set(150, 132, 123, "calcite")
    base = w.g.copy()
    cov = build(w); print("build", round(time.time() - t, 1))
    washed = flow(w, (100, 56, 100, 262, 136, 262), verbose=True); print("washed", len(washed), washed[:12]); print("light", light_all(w), round(time.time() - t, 1))
    finish(w); np.save(S + "/garden_g.npy", w.g); pickle.dump(w.names, open(S + "/garden_n.pkl", "wb"))
    print("changed", int((w.g != base).sum()), round(time.time() - t, 1))
    shot(w, (215, 118, 150), (165, 72, 200), S + "/g1.png", W=1300, H=850)
    shot(w, (167, 70, 232), (167, 80, 195), S + "/g2.png", W=1300, H=850)
    shot(w, (152, 80, 212), (134, 68, 184), S + "/g3.png", W=1300, H=850)
    shot(w, (165, 78, 172), (145, 85, 135), S + "/g4.png", W=1300, H=850)
    plan(w, (100, 40, 110, 335, 170, 290), S + "/g0.png", px=5); label(S + "/g0.png", (100, 40, 110, 335, 170, 290), 5, 20)
    print(round(time.time() - t, 1))
