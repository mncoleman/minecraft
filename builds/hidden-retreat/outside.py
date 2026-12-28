"""Beyond the figure 8: the west river promenade, the trails that lead into the retreat, the trails
that lead away from it, and the places along them."""
from kit import *

SPECIAL = {"signs": [], "containers": [], "entities": [], "lifts": []}
MAP, LOG = [], []
STEP = 3                                   # every small flight on a trail is three steps
CORE, EDGE, POST = "birch_planks", "pale_oak_planks", "stripped_pale_oak_log[axis=y]"
ENDS = []
DECK, WANT = {}, []                        # every deck cell {(x, z): (y, flat)}; rails and lamps wanted
KEEP = set()                               # cells a trail may not touch (structures)


def sign(x, y, z, lines, f=None, rot=None, wood="pale_oak"):
    SPECIAL["signs"].append({"pos": [x, y, z], "block": f"{wood}_wall_sign[facing={f}]" if f else f"{wood}_sign[rotation={rot}]", "front": lines})


def line(pts):
    """cells of a polyline whose legs are axis-aligned or 45 degrees: [(x, z, dir or None)]"""
    out = []
    for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
        n = max(abs(x1 - x0), abs(z1 - z0))
        assert n and (x1 - x0) % n == 0 and (z1 - z0) % n == 0, ((x0, z0), (x1, z1))
        dx, dz = (x1 - x0) // n, (z1 - z0) // n
        d = next((k for k, v in DIR.items() if v == (dx, dz)), None)
        for i in range(n): out.append((x0 + dx * i, z0 + dz * i, d))
    out.append((*pts[-1], out[-1][2]))
    return out


def base(w, x, z):
    """height a deck block needs here: flush with the ground, or one above water"""
    for y in range(175, Y0, -1):
        n = w.name(x, y, z)
        if n == "water": return y + 1
        if not is_air(n) and not is_tree(n) and n != "light": return y
    return Y0


def levels(L, g, pins, STEP=STEP):
    """deck level along the line: on or just over the ground, changing only in equal flights on straight legs"""
    n = len(L); lo, hi = min(min(g), min(pins.values(), default=999)) - 3, max(max(g), max(pins.values(), default=0)) + 6; INF = 1e9
    C = np.full((n + 1, hi - lo + 1), INF); P = {}

    def cost(i, y):
        if i in pins: return 0 if y == pins[i] else INF
        e = y - g[i]; return e * .9 if e >= 0 else 3.0 * -e + 1

    ok = [i >= 2 and i + STEP + 1 < n and L[i][2] is not None and all(L[j][2] == L[i][2] for j in range(i - 2, i + STEP + 2)) for i in range(n)]
    for y in range(lo, hi + 1): C[0, y - lo] = cost(0, y)
    for i in range(n - 1):
        for y in range(lo, hi + 1):
            c = C[i, y - lo]
            if c >= INF: continue
            q = c + cost(i + 1, y)
            if q < C[i + 1, y - lo]: C[i + 1, y - lo] = q; P[(i + 1, y)] = (i, y, 0)
            j = i + 1 + STEP
            if ok[i + 1] and j < n and not any(k in pins for k in range(i + 1, j)):
                for s in (1, -1):
                    y2 = y + s * STEP
                    if not lo <= y2 <= hi: continue
                    q = c + 4 + sum(abs(y + s * (k + .5) - g[i + 1 + k]) for k in range(STEP)) + cost(j, y2)
                    if q < C[j, y2 - lo]: C[j, y2 - lo] = q; P[(j, y2)] = (i, y, s)
    assert C[n - 1].min() < INF, "no level line"
    y = lo + int(np.argmin(C[n - 1])); lev = [None] * n; fl = [None] * n; i = n - 1; lev[i] = y
    while i > 0:
        a, ya, s = P[(i, y)]
        if s:
            for k in range(STEP): fl[a + 1 + k] = (s, ya + k + 1 if s > 0 else ya - k)
        i, y = a, ya; lev[i] = y
    return lev, fl


def open_above(w, x, y, z, h=3):
    for k in range(1, h + 1):
        n = w.name(x, y + k, z)
        if n in ("air", "light"): continue
        if n.endswith("_log"): LOG.append((x, y + k, z)); continue
        w.set(x, y + k, z, "air")


def post(w, x, y, z):
    w.set(x, y, z, "dark_oak_fence"); w.set(x, y + 1, z, "dark_oak_fence"); w.set(x, y + 2, z, "lantern")


def trail(w, pts, pins=None, wd=1, lamp=9, name="", skip=(), step=STEP):
    """raised boardwalk along pts. wd = core half width. pins {(x, z): deck y}. Returns {(x, z): y} of deck cells."""
    L = line(pts); ENDS.extend((pts[0], pts[-1])); idx = {(x, z): i for i, (x, z, _) in enumerate(L)}; g = []
    for x, z, d in L:
        v = sorted(base(w, x + a, z + b) for a in range(-wd - 1, wd + 2) for b in range(-wd - 1, wd + 2)); g.append(v[int(len(v) * .75)])
    lev, fl = levels(L, g, {idx[k]: v for k, v in (pins or {}).items()}, step)
    R = wd + 1.35; own = {}
    for i, (x, z, d) in enumerate(L):
        if fl[i]: continue
        for a in range(-wd - 1, wd + 2):
            for b in range(-wd - 1, wd + 2):
                r = math.hypot(a, b); k = (x + a, z + b)
                if r <= R and (k not in own or r < own[k][0]): own[k] = (r, i)
    rows = {}
    for i, (x, z, d) in enumerate(L):
        if fl[i]:
            px, pz = -DIR[d][1], DIR[d][0]
            for s in range(-wd - 1, wd + 2): rows[(x + px * s, z + pz * s)] = (i, abs(s) == wd + 1)
    deck = {}
    for k, (r, i) in own.items():
        if k not in rows and k not in KEEP: deck[k] = lev[i]
    for (x, z), (i, e) in rows.items():
        if (x, z) in KEEP: continue
        s, y = fl[i]; f = L[i][2] if s > 0 else OPP[L[i][2]]
        open_above(w, x, y, z, 4); w.set(x, y, z, stair("pale_oak" if e else "birch", f))
        if free(w, x, y - 1, z): w.set(x, y - 1, z, EDGE if e else CORE)
        deck[(x, z)] = y
    rim = {(x, z) for x, z in deck if any((x + a, z + b) not in deck for a in (-1, 0, 1) for b in (-1, 0, 1))}
    for (x, z), y in deck.items():
        if (x, z) in rows: continue
        open_above(w, x, y, z); w.set(x, y, z, CORE)
        if w.name(x, y - 1, z) == "grass_block": w.set(x, y - 1, z, "dirt")
    last = -4; side = 1
    for i, (x, z, d) in enumerate(L):
        if fl[i]: continue
        y = lev[i]
        if d:
            px, pz = -DIR[d][1], DIR[d][0]
            for s in (-1, 1):
                a, b = x + px * s * (wd + 1), z + pz * s * (wd + 1)
                if deck.get((a, b)) != y or (a, b) in KEEP: continue
                if i % 5 == 0:
                    g0 = ground_y(w, a, b, y - 1)
                    if 1 <= y - g0 - 1 <= 14: pillar(w, a, b, y)
                o = (a + px * s, b + pz * s); q = base(w, *o); wet = w.name(o[0], q - 1, o[1]) == "water"
                if (y - q >= 3 or wet and y - q >= 0) and o not in deck: WANT.append(("rail", a, y + 1, b))
        if lamp and i - last >= lamp and i < len(L) - 2 and (x, z) not in skip:
            k = [(abs((a - x) * (DIR[d][0] if d else 1) + (b - z) * (DIR[d][1] if d else 1)), -side * ((a - x) * (-DIR[d][1] if d else 1) + (b - z) * (DIR[d][0] if d else -1)), a, b)
                 for a, b in rim if abs(a - x) + abs(b - z) <= wd + 2 and deck[(a, b)] == y and (a, b) not in rows]
            if k: _, _, a, b = min(k); WANT.append(("lamp", a, y + 1, b)); last = i; side = -side
    for k, v in deck.items(): DECK[k] = (v, k not in rows)
    q = [a - b for a, b in zip(lev, g) if a is not None]
    print(f"  {name}: {len(L)} long, levels {min(v for v in lev if v)}..{max(v for v in lev if v)}, flights {sum(1 for f in fl if f) // step}, above ground max {max(q)}, cut {min(q)}, ends {lev[0]} {lev[-1]}")
    return deck


def free(w, x, y, z):
    n = w.name(x, y, z); return is_air(n) or n in ("water", "light") or n.endswith("_leaves")


def arch_under(w, x, y, z, k, e):
    """underside of a stair: a beam, and on the two edges round arches on slender piers every 8"""
    if not free(w, x, y, z): return
    if not e: w.set(x, y, z, "stripped_dark_oak_log[axis=y]"); return
    m = k % 8
    for q in range({0: 99, 1: 3, 7: 3, 2: 2, 6: 2}.get(m, 1)):
        if not free(w, x, y - q, z): break
        w.set(x, y - q, z, POST if m == 0 else EDGE)


def grand(w, x, z, y, f, n, count, landing, wd=1):
    """count equal flights of n steps with landings, climbing towards f from a deck at y, carried on arches. (x, z) = first step."""
    dx, dz = DIR[f]; px, pz = -dz, dx; k = 0; deck = y
    for c in range(count):
        for i in range(n):
            for s in range(-wd - 1, wd + 2):
                a, b = x + dx * k + px * s, z + dz * k + pz * s; e = abs(s) > wd
                open_above(w, a, deck + 1, b, 4); arch_under(w, a, deck, b, k, e)
                w.set(a, deck + 1, b, EDGE if e else stair("birch", f))
                if e: w.set(a, deck + 2, b, "pale_oak_fence")
                if e and i in (0, n - 1): post(w, a, deck + 2, b)
            deck += 1; k += 1
        if c < count - 1:
            for i in range(landing):
                for s in range(-wd - 1, wd + 2):
                    a, b = x + dx * k + px * s, z + dz * k + pz * s; e = abs(s) > wd
                    open_above(w, a, deck, b); arch_under(w, a, deck - 1, b, k, e); w.set(a, deck, b, EDGE if e else CORE)
                    if e: w.set(a, deck + 1, b, "pale_oak_fence")
                k += 1
    return x + dx * k, z + dz * k, deck


def arch_bridge(w, a, b, c, axis, y, rise, wd=1, chime=()):
    """slender arch along axis from a to b at cross position c, deck block y at both ends, climbing in half steps.
    chime = notes: each tripwire across the walk rings the bells on both sides."""
    n = b - a
    H = [min(round(rise * 2 * max(0.0, math.sin(math.pi * i / n)) ** .8), i, n - i) for i in range(n + 1)]
    P = lambda i, s: (a + i, c + s) if axis == "x" else (c + s, a + i)
    for i in range(n + 1):
        h = H[i]; top = y + (h + 1) // 2
        for s in range(-wd - 1, wd + 2):
            x, z = P(i, s); e = abs(s) > wd
            open_above(w, x, top, z, 4); w.set(x, top, z, EDGE if e else (slab("birch") if h % 2 else CORE))
            if h % 2 and not e: w.set(x, top - 1, z, CORE)
            d = int(round(abs(2 * i / n - 1) ** 4 * (rise + 1)))
            if e:
                for q in range(1, d + 2):
                    if free(w, x, top - q, z): w.set(x, top - q, z, EDGE if q < d + 1 else slab("pale_oak", True))
                w.set(x, top + 1, z, "pale_oak_fence")
                if i % 6 == 3 or i in (1, n - 1): post(w, x, top + 1, z)
    spots = []                                  # full-height cells two or more apart, spread over the span
    for i in range(5, n - 4):
        if H[i] % 2 == 0 and i % 6 != 3 and (not spots or i - spots[-1] >= 2): spots.append(i)
    for i, note in zip(spots, chime):
        top = y + H[i] // 2
        ax = ("north", "south") if axis == "x" else ("west", "east")
        for s in range(-wd, wd + 1): w.set(P(i, s)[0], top + 1, P(i, s)[1], f"tripwire[attached=true,{ax[0]}=true,{ax[1]}=true]")
        for g in (-1, 1):                      # hook on the rail line, bell note block on a small corbel outside it
            x, z = P(i, g * (wd + 1)); w.set(x, top + 1, z, f"tripwire_hook[attached=true,facing={ax[0] if g > 0 else ax[1]}]")
            x, z = P(i, g * (wd + 2)); w.set(x, top, z, "gold_block"); w.set(x, top + 1, z, f"note_block[instrument=bell,note={note}]"); w.set(x, top + 2, z, "air")
            w.set(x, top - 1, z, stair("pale_oak", ax[0] if g > 0 else ax[1], True))
            x, z = P(i, g * (wd + 3)); w.set(x, top, z, f"pale_oak_trapdoor[facing={ax[1] if g > 0 else ax[0]},open=true,half=bottom]")   # hides the gold
    return H


def waymark(w, x, y, z, f, lines, back=None, h=6, wd=2):
    """elven gate across a path heading f. y = deck block. Slender pillars, a pointed arch, hanging lanterns."""
    dx, dz = DIR[f]; px, pz = -dz, dx; hw = wd + 1
    lf = next(k for k, v in DIR.items() if v == (px, pz))
    for s in (-hw, hw):
        a, b = x + px * s, z + pz * s; g = ground_y(w, a, b, y)
        for q in range(g + 1, y + 1): w.set(a, q, b, "polished_diorite")
        for q in range(1, h): w.set(a, y + q, b, "stripped_birch_log[axis=y]" if q > 1 else "chiseled_quartz_block")
        w.set(a, y + h, b, EDGE); w.set(a, y + h + 1, b, stair("dark_oak", OPP[lf] if s > 0 else lf)); w.set(a, y + h - 2, b, "stripped_dark_oak_log[axis=y]")
    for k in range(hw):
        for s in {-hw + 1 + k, hw - 1 - k}:
            a, b = x + px * s, z + pz * s; o = OPP[lf] if s < 0 else lf; yy = y + h - 1 + k
            if s: w.set(a, yy, b, stair("pale_oak", o, True)); w.set(a, yy + 1, b, EDGE); w.set(a, yy + 2, b, stair("dark_oak", OPP[o]))
            else:
                w.set(a, yy, b, EDGE); w.set(a, yy + 1, b, EDGE); w.set(a, yy + 2, b, "waxed_oxidized_cut_copper"); w.set(a, yy + 3, b, "pale_oak_fence"); w.set(a, yy + 4, b, "end_rod")
                w.set(a, yy - 1, b, "iron_chain[axis=y]"); w.set(a, yy - 2, b, "lantern[hanging=true]")
    for face, tx, s in ((OPP[f], lines, hw), (f, back or lines, -hw)):
        a, b = x + px * s + DIR[face][0], z + pz * s + DIR[face][1]
        w.set(a, y + 3, b, f"pale_oak_wall_sign[facing={face}]"); sign(a, y + 3, b, tx, face)
        w.set(a, y + 4, b, "air")
        c, e = x + px * s - DIR[face][0], z + pz * s - DIR[face][1]


def finalize(w):
    """edging, rails and lamps once every trail is down, so junctions stay open"""
    for (x, z), (y, flat) in DECK.items():
        if flat and any((x + a, z + b) not in DECK and (x + a, z + b) not in KEEP for a in (-1, 0, 1) for b in (-1, 0, 1)): w.set(x, y, z, EDGE)
    for kind, x, y, z in sorted(WANT, key=lambda q: q[0] == "lamp"):
        if w.name(x, y - 1, z) != EDGE or (x, z) in KEEP: continue
        if kind == "rail": w.set(x, y, z, "pale_oak_fence")
        else: post(w, x, y, z)


def light_up(w, want=6):
    """extra lamps on the edge of any stretch of trail that is still dim"""
    from walk import lightmap
    n = 0; todo = set(DECK)
    for bx in range(-240, 384, 80):
        for bz in range(-180, 384, 80):
            C = {k: v for k, v in DECK.items() if bx <= k[0] < bx + 80 and bz <= k[1] < bz + 80 and k in todo}
            if not C: continue
            ys = [v[0] for v in C.values()]
            box = (max(X0, bx - 14), min(ys) - 3, max(Z0, bz - 14), min(383, bx + 94), max(ys) + 14, min(383, bz + 94)); L = lightmap(w, box)
            dim = {k: int(L[k[0] - box[0], v[0] + 1 - box[1], k[1] - box[2]]) for k, v in C.items()}
            dim = {k for k, v in dim.items() if v < want}
            while dim:
                x, z = min(dim, key=lambda k: (k[1], k[0])); best = None
                for (a, b), (y, flat) in DECK.items():
                    d = abs(a - x) + abs(b - z)
                    if d > 7 or not flat or w.name(a, y, b) != EDGE or not all(w.name(a, y + q, b) in ("air", "light", "pale_oak_fence") for q in (1, 2, 3)): continue
                    if any(math.hypot(a - p, b - q) < 2.5 for p, q in ENDS): continue
                    if any((a + i, b + j) in KEEP for i, j in DIR.values()): continue
                    k = (-sum(abs(a - p) + abs(b - q) <= 7 for p, q in dim), d, a, b)
                    if best is None or k < best[0]: best = (k, a, y, b)
                if best is None: dim.discard((x, z)); continue
                _, a, y, b = best; post(w, a, y + 1, b); n += 1
                dim = {(p, q) for p, q in dim if abs(a - p) + abs(b - q) + abs(DECK[(p, q)][0] - y) > 7} - {(x, z)}
    print("  extra lamps", n)


def dusk_lamp(w, x, z, h=2):
    """a lamp that lights itself at nightfall: an inverted daylight detector sits on, and powers, a redstone lamp"""
    y = ground_y(w, x, z) + 1
    if any(w.name(x, q, z) != "air" for q in range(y + h, y + 40)): return      # the sensor needs open sky
    w.set(x, y, z, "chiseled_quartz_block")
    for k in range(1, h): w.set(x, y + k, z, "stripped_birch_log[axis=y]")
    w.set(x, y + h, z, "redstone_lamp"); w.set(x, y + h + 1, z, "daylight_detector[inverted=true]")
    for f, (a, b) in DIR.items(): w.set(x + a, y + h, z + b, f"dark_oak_trapdoor[facing={f},open=true,half=bottom]")


def rotunda(w, cx, cz, r, y, n=8, h=5, gates=(), dome_h=None, glass=False, rail=True, field=None):
    """round pavilion: floor disc, ring of columns with arches, flared eave and copper dome"""
    m = disc(cx, cz, r); e = edge8(m); KEEP.update(m)
    for x, z in m:
        open_above(w, x, y, z, h + 2)
        w.set(x, y, z, "dark_oak_planks" if (x, z) in e else (field(x, z, math.hypot(x - cx, z - cz)) if field else birch_floor(x, z)))
    cols = {min(e, key=lambda p: math.hypot(p[0] - cx - r * math.cos(a), p[1] - cz - r * math.sin(a))) for a in [2 * math.pi * (i + .5) / n for i in range(n)]}
    for x, z in cols:
        pillar(w, x, z, y); column(w, x, z, y + 1, y + h)
        w.set(x, y + 1, z, "chiseled_quartz_block")
    for x, z in e - cols:
        near = min(abs(x - a) + abs(z - b) for a, b in cols); f = max(DIR, key=lambda d: -min(abs(x + DIR[d][0] - a) + abs(z + DIR[d][1] - b) for a, b in cols))
        w.set(x, y + h, z, EDGE)
        if near == 1: w.set(x, y + h - 1, z, stair("pale_oak", f, True))
        elif near >= 2 and (x == cx or z == cz or abs(abs(x - cx) - abs(z - cz)) <= 1 and (x + z) % 2 == 0): w.set(x, y + h - 1, z, "lantern[hanging=true]")
        gate = any(abs(x - cx - DIR[g][0] * r) + abs(z - cz - DIR[g][1] * r) <= 2 for g in gates)
        if rail and not gate: w.set(x, y + 1, z, "pale_oak_fence")
    # flared eave in pale oak, a dark oak band, then a pointed copper dome
    H = dome_h or r + 2; t0 = y + h + 1
    for x, z in disc(cx, cz, r + 1):
        q = math.hypot(x - cx, z - cz)
        if (x, z) not in m: w.set(x, t0, z, slab("pale_oak"))
        elif q > r - 1.6: w.set(x, t0, z, EDGE)
        if r - 1.6 < q <= r + .35: w.set(x, t0 + 1, z, slab("dark_oak") if (x, z) in e else "dark_oak_planks")
    # sweeping, concave roof: wide at the eave, drawn up to a slender point, with a lit lantern storey
    R0 = r - .4; prof = [R0, R0 - .9, R0 - 1.7]; lan = max(1.5, R0 - 3.0)
    k = 0; y0 = t0 + 2
    ring = lambda a, b: disc(cx, cz, a) - (disc(cx, cz, b) if b > .5 else set())
    for a, b in zip(prof, prof[1:] + [lan]):
        for x, z in ring(a, b - 1.0): w.set(x, y0 + k, z, "waxed_oxidized_cut_copper")
        k += 1
    drum = edge(disc(cx, cz, lan))
    for q in range(2):
        for x, z in drum: w.set(x, y0 + k + q, z, POST if (x == cx or z == cz) or lan < 2 else "white_stained_glass")
    k += 2
    for x, z in disc(cx, cz, lan + 1): w.set(x, y0 + k, z, "dark_oak_slab[type=bottom]" if (x, z) not in disc(cx, cz, lan) else EDGE if (x, z) in drum else "pearlescent_froglight" if (x, z) == (cx, cz) else EDGE)
    k += 1; a = lan
    while a >= 1.0:
        for x, z in disc(cx, cz, a): w.set(x, y0 + k, z, "waxed_oxidized_cut_copper")
        k += 1; a -= .9
    t = y0 + k
    for q in range(2): w.set(cx, t + q, cz, "waxed_oxidized_cut_copper")
    t += 2; w.set(cx, t, cz, "pale_oak_fence"); w.set(cx, t + 1, cz, "end_rod")
    return m, cols, t


def hang(w, x, y, z, n, what="lantern[hanging=true]"):
    """something on a chain; y = the solid block it hangs from"""
    for k in range(1, n + 1): w.set(x, y - k, z, "iron_chain[axis=y]")
    w.set(x, y - n - 1, z, what)


def chandelier(w, cx, y, cz):
    """a ring of candles on trapdoors round a hanging froglight. y = height of the light"""
    w.set(cx, y, cz, "ochre_froglight")
    for f, (a, b) in DIR.items():
        w.set(cx + a, y, cz + b, stair("dark_oak", OPP[f], True)); w.set(cx + a, y + 1, cz + b, "white_candle[candles=3,lit=true]")
    q = y + 1
    while q < y + 14 and w.name(cx, q, cz) in ("air", "light", "iron_chain"): w.set(cx, q, cz, "iron_chain[axis=y]"); q += 1


def seat(w, x, y, z, f, mat="dark_oak"):
    """armchair looking towards f"""
    w.set(x, y, z, stair(mat, OPP[f]))
    for s in (CW[f], CCW[f]):
        a, b = DIR[s]
        if is_air(w.name(x + a, y, z + b)): w.set(x + a, y, z + b, f"{mat}_trapdoor[facing={s},open=true,half=bottom]")


def tea_house(w):
    """Riverside tea house with a landing on the river"""
    cx, cz, r, y = -131, -20, 6, 65
    rotunda(w, cx, cz, r, y, 8, 5, ("east", "west"), 5, field=lambda x, z, q: "pale_oak_planks" if q < 1.6 else "dark_oak_planks" if q < 2.6 else birch_floor(x, z))
    chandelier(w, cx, y + 7, cz)
    # low tea table with four seats and a tea set
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            w.set(cx + a, y + 1, cz + b, slab("dark_oak", False) if a or b else "chiseled_quartz_block")
    w.set(cx, y + 2, cz, "decorated_pot"); w.set(cx - 1, y + 1, cz - 1, "dark_oak_slab[type=bottom]")
    for f, (a, b) in DIR.items():
        if f in ("north", "south"): seat(w, cx + a * 3, y + 1, cz + b * 3, OPP[f], "pale_oak")
    for a, b in ((-4, -3), (-4, 3), (4, -3), (4, 3)):
        w.set(cx + a, y + 1, cz + b, "barrel[facing=up]" if a > 0 else "stripped_birch_log[axis=y]")
        w.set(cx + a, y + 2, cz + b, "potted_cherry_sapling" if a > 0 else "potted_white_tulip")
    w.set(cx + 3, y + 1, cz - 4, "cauldron"); w.set(cx + 2, y + 1, cz - 5, "pale_oak_shelf[facing=south]")
    # landing: steps out to a T-shaped pier
    pier = rect(-141, -21, -138, -19) | rect(-143, -26, -141, -14)
    for x, z in pier:
        open_above(w, x, 64, z, 4); w.set(x, 64, z, EDGE if (x, z) in edge(pier) and x < -140 else CORE)
    for z in (-21, -20, -19): w.set(-138, 65, z, stair("birch", "east")); w.set(-138, 64, z, CORE)
    for x, z in ((-143, -26), (-141, -26), (-143, -14), (-141, -14), (-143, -20)): pillar(w, x, z, 64, "stripped_dark_oak_log[axis=y]"); post(w, x, 65, z)
    KEEP.update(pier)
    for x, z, k in ((-139.5, -24.5, "pale_oak_boat"), (-139.5, -16, "cherry_boat"), (-145, -28.5, "birch_boat")): SPECIAL["entities"].append({"type": k, "pos": [x, 63, z]})
    waymark_small(w, -124, 65, -18, ["River", "Tea House"], "east")
    MAP.append(dict(kind="building", name="River Tea House", pos=[cx - 3, y + 1, cz], box=dict(**{"from": [-143, 62, -27], "to": [-125, 78, -13]}), detail="Copper-domed tea house over the west river, with a landing and three boats."))


def waymark_post(w, x, z):
    y = ground_y(w, x, z) + 1
    open_above(w, x, y - 1, z, 4); post(w, x, y, z)


def waymark_small(w, x, y, z, lines, f):
    """a sign on a slender post, facing f. y = first block above the ground"""
    y = ground_y(w, x, z) + 1 if y is None else y
    w.set(x, y, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 1, z, "stripped_birch_log[axis=y]"); w.set(x, y + 2, z, "lantern")
    a, b = DIR[f]; w.set(x + a, y + 1, z + b, f"pale_oak_wall_sign[facing={f}]"); sign(x + a, y + 1, z + b, lines, f)


def river_house(w):
    """Guest cottage on stilts, half over the river, with a waterwheel on its north side"""
    x0, z0, x1, z1, F = -158, -26, -148, -16, 65
    m = rect(x0, z0, x1, z1); terr = rect(-147, -26, -145, -16); porch = rect(-158, -15, -148, -13) | rect(-160, -23, -159, -19)
    al = m | terr | porch; KEEP.update(al)
    for x, z in al:
        for q in range(1, 9): 
            if w.name(x, F + q, z) != "air": w.set(x, F + q, z, "air")
    floor(w, m, F, lambda x, z: herring(x, z)); floor(w, terr | porch, F, None, "pale_oak_planks")
    for x in range(x0, x1 + 4, 3 if False else 5):
        for z in (z0, -21, z1):
            if (x, z) in al: pillar(w, x, z, F, "stripped_dark_oak_log[axis=y]")
    for z in (-26, -21, -16): pillar(w, -145, z, F, "stripped_dark_oak_log[axis=y]")
    H = 5
    for x in (x0, -153, x1):
        for z in (z0, z1): column(w, x, z, F + 1, F + H)
    for z in (-21,):
        for x in (x0, x1): column(w, x, z, F + 1, F + H)
    seg = lambda a, b, c, ax: [(i, c) if ax == "x" else (c, i) for i in range(a, b + 1)]
    for a, b in ((-157, -154), (-152, -149)):
        for c, o in ((z0, "north"), (z1, "south")): wall4(w, seg(a, b, c, "x"), F, H)
    for a, b in ((-25, -22), (-20, -17)):
        for c, o in ((x0, "west"), (x1, "east")): wall4(w, seg(a, b, c, "z"), F, H, tall=c == x1)
    beam(w, m, F + H + 1)
    roof(w, grow(m, 1, False), F + H + 2, prof=[1, 2, 3, 5, 7, 10, 13])
    for x, z in m - edge(m):
        for q in range(F + H + 1, F + H + 3): w.set(x, q, z, "air")
    from lodge import gable
    gable(w, x1, -21, "east", 3, F + H + 2, 4); gable(w, x0, -21, "west", 3, F + H + 2, 4)
    # doors: path side (west) and terrace (east)
    for x, f in ((x0, "east"), (x1, "west")):
        for z, hg in ((-21, "left" if f == "east" else "right"),):
            for q in (1, 2, 3): w.set(x, F + q, z, "air")
            w.set(x, F + 1, z, f"dark_oak_door[facing={f},half=lower,hinge={hg}]"); w.set(x, F + 2, z, f"dark_oak_door[facing={f},half=upper,hinge={hg}]"); w.set(x, F + 3, z, EDGE)
    for x, z in terr | porch:
        if any((x + a, z + b) not in al for a, b in DIR.values()) and not (x == -160 and z in (-22, -21, -20)): w.set(x, F + 1, z, "pale_oak_fence")
    for x, z in ((-145, -26), (-145, -16), (-145, -21), (-148, -13), (-158, -13), (-153, -13)): post(w, x, F + 1, z)
    # path side steps meet the trail deck
    y = F + 1
    # hearth on the south wall: campfire in a quartz surround, chimney breast to the roof
    for x in (-154, -153, -152):
        for q in range(1, H + 2): w.set(x, F + q, -17, "polished_diorite" if x != -153 or q > 2 else "air")
        w.set(x, F + 3, -18, stair("smooth_quartz", "south", True))
    w.set(-153, F + 1, -17, "campfire[facing=north]"); w.set(-153, F + 2, -17, "air"); w.set(-154, F + 4, -18, "white_candle[candles=3,lit=true]"); w.set(-152, F + 4, -18, "potted_pink_tulip"); w.set(-153, F + 4, -18, "waxed_copper_golem_statue[facing=north,copper_golem_pose=sitting]")
    rug(w, -155, -20, -151, -19, y, "white"); seat(w, -156, y, -19, "east", "dark_oak"); seat(w, -150, y, -19, "west", "dark_oak")
    w.set(-153, y, -20, "pale_oak_slab[type=top]"); w.set(-153, y + 1, -20, "potted_white_tulip")
    # bed alcove, north-east, behind a shelf screen
    for x, c in ((-150, 0), (-149, 1)):
        w.set(x, y, -25, "white_bed[facing=north,part=head]"); w.set(x, y, -24, "white_bed[facing=north,part=foot]")
    for z in (-25, -24, -23): w.set(-151, y, z, "chiseled_bookshelf[facing=west,slot_0_occupied=true,slot_2_occupied=true,slot_3_occupied=true,slot_5_occupied=true]"); w.set(-151, y + 1, z, "pale_oak_shelf[facing=west]") if z != -24 else w.set(-151, y + 1, z, "lantern")
    for x in (-151, -150, -149): w.set(x, F + 4, -25, "pink_stained_glass_pane" if False else "pale_oak_trapdoor[facing=south,half=top]")
    for z in (-24, -23): w.set(-151, F + 4, z, "pale_oak_trapdoor[facing=west,half=top]")
    w.set(-151, F + 3, -25, "cherry_leaves[persistent=true]"); w.set(-149, y, -22, "barrel[facing=up]"); w.set(-149, y + 1, -22, "potted_allium")
    # kitchen, north-west
    w.set(-157, y, -25, "barrel[facing=south]"); w.set(-156, y, -25, "smoker[facing=south]"); w.set(-155, y, -25, "water_cauldron[level=3]"); w.set(-154, y, -25, "crafting_table"); w.set(-157, y, -24, "chest[facing=east]")
    for x in (-157, -156, -155, -154): w.set(x, y + 2, -25, "dark_oak_shelf[facing=south]")
    w.set(-153, y, -25, "potted_azalea_bush"); w.set(-157, y, -18, "loom[facing=east]"); w.set(-157, y, -17, "bookshelf"); w.set(-157, y + 1, -17, "lantern"); w.set(-149, y, -17, "bookshelf"); w.set(-149, y + 1, -17, "bookshelf"); w.set(-149, y + 2, -17, "lantern")
    SPECIAL["containers"].append({"pos": [-157, y, -24], "items": [{"item": "bread", "count": 16}, {"item": "honey_bottle", "count": 8}, {"item": "glow_berries", "count": 32}, {"item": "white_wool", "count": 16}]})
    SPECIAL["containers"].append({"pos": [-157, y, -25], "items": [{"item": "salmon", "count": 16}, {"item": "sweet_berries", "count": 32}]})
    for x in (-153,):
        for z in (-21,): w.set(x, F + 9, z, "stripped_dark_oak_log[axis=x]"); hang(w, x, F + 9, z, 1, "air"); chandelier(w, x, F + 7, z)
    for x in range(-157, -148): w.set(x, F + 9, -21, "stripped_dark_oak_log[axis=x]") if is_air(w.name(x, F + 9, -21)) else None
    # flower boxes on the porch, a daybed on the terrace
    for x in (-157, -155, -151, -149): w.set(x, y, -15, "pale_oak_trapdoor[facing=south,open=true,half=bottom]") if False else w.set(x, y, -15, "potted_flowering_azalea_bush")
    w.set(-146, y, -18, stair("pale_oak", "east")); w.set(-146, y, -24, stair("pale_oak", "east")); w.set(-147, y, -17, "potted_pink_tulip")
    wheel(w, -153, 66, -29, 4)
    pillar(w, -153, -31, 67, "stripped_dark_oak_log[axis=y]"); w.set(-153, 67, -31, slab("dark_oak"))
    sign(-159, F + 3, -21, ["River House", "Rest here"], "west"); w.set(-159, F + 3, -21, "pale_oak_wall_sign[facing=west]")
    MAP.append(dict(kind="building", name="River House", pos=[-155, y, -21], box={"from": [-160, 60, -31], "to": [-145, 82, -13]}, floors=[dict(y=F, name="Guest cottage")], detail="Furnished guest cottage on stilts over the river, with a waterwheel and a terrace."))


def wall4(w, cells, F, H, tall=False):
    for i, (x, z) in enumerate(cells):
        for h in range(1, H + 1):
            e = i in (0, len(cells) - 1); ax = "x" if cells[0][1] == cells[-1][1] else "z"
            b = WALL if h == H or (h == 1 and not tall) else GL
            if e and h == H - 1: b = stair("pale_oak", {("x", 0): "west", ("x", 1): "east", ("z", 0): "north", ("z", 1): "south"}[(ax, 0 if i == 0 else 1)], True)
            w.set(x, F + h, z, b)


def wheel(w, cx, cy, cz, r):
    """waterwheel in the x-y plane, two blocks thick, dipping into the river"""
    for dz in (0, 1):
        for a in range(-r, r + 1):
            for b in range(-r, r + 1):
                q = math.hypot(a, b)
                if r - .75 < q <= r + .4: s = "dark_oak_planks" if dz else "stripped_dark_oak_log[axis=z]"
                elif dz == 0 and q <= r and (a == 0 or b == 0): s = "stripped_pale_oak_log[axis=%s]" % ("y" if a == 0 else "x")
                else: continue
                if cy + b <= 62 and w.name(cx + a, cy + b, cz + dz) != "water" and not free(w, cx + a, cy + b, cz + dz): continue
                w.set(cx + a, cy + b, cz + dz, s)
    for dz in range(-2, 4): 
        if free(w, cx, cy, cz + dz) or dz in (0, 1): w.set(cx, cy, cz + dz, "stripped_dark_oak_log[axis=z]")
    for k in range(8):                          # paddles
        a, b = round((r + 1) * math.cos(k * math.pi / 4)), round((r + 1) * math.sin(k * math.pi / 4))
        for dz in (0, 1):
            if free(w, cx + a, cy + b, cz + dz): w.set(cx + a, cy + b, cz + dz, slab("pale_oak", b < 0))


def island_spa(w):
    """Bathing pavilion on the river island: a warm pool that bubbles, daybeds, a wisteria pergola"""
    cx, cz, y = -143, 64, 65
    m = {(x, z) for x in range(-150, -135) for z in range(52, 77) if ((x - cx) / 5.6) ** 2 + ((z - cz) / 11.0) ** 2 <= 1.02}
    link = rect(-138, 62, -136, 66); KEEP.update(m | link); e = edge8(m)
    for x, z in m | link:
        open_above(w, x, y, z, 6); w.set(x, y, z, "pale_oak_planks" if (x, z) in e else birch_floor(x, z))
        g = ground_y(w, x, z, y - 1)
        if (x, z) in e and g < y - 1:
            for q in range(max(g + 1, y - 4), y): w.set(x, q, z, "calcite")
    pool = {(x, z) for x, z in m if ((x - cx) / 3.2) ** 2 + ((z - cz) / 5.0) ** 2 <= 1.0}
    for x, z in grow(pool, 1):
        for q in range(y - 3, y): w.set(x, q, z, "calcite")
        w.set(x, y, z, "smooth_quartz")
    for x, z in pool:
        w.set(x, y, z, "water"); w.set(x, y - 1, z, "water" if (x, z) not in edge(pool) else "smooth_quartz_slab[type=bottom,waterlogged=true]"); w.set(x, y - 2, z, "pearlescent_froglight" if (x + z) % 4 == 0 else "calcite")
    for x, z in ((cx, cz), (cx, cz - 2), (cx, cz + 2)):
        w.set(x, y - 2, z, "soul_sand"); w.set(x, y - 1, z, "bubble_column[drag=false]"); w.set(x, y, z, "bubble_column[drag=false]")
    # pergola: eight posts, a ring beam and hanging blossom
    P = [(cx + round(4.6 * math.cos(a)), cz + round(7.4 * math.sin(a))) for a in [math.pi * (i + .5) / 4 for i in range(8)]]
    for x, z in P: column(w, x, z, y + 1, y + 5, "stripped_birch_log"); w.set(x, y + 1, z, "chiseled_quartz_block")
    ring = {(x, z) for x, z in m if .66 < ((x - cx) / 5.4) ** 2 + ((z - cz) / 8.8) ** 2 <= 1.12}
    for x, z in ring:
        w.set(x, y + 6, z, "pale_oak_planks" if hsh(x, z) > .35 else "cherry_leaves[persistent=true]")
        r = hsh(x, z, 5)
        if (x, z) not in P and r < .45:
            w.set(x, y + 5, z, "cherry_leaves[persistent=true]")
        elif (x, z) not in P and r > .86: w.set(x, y + 5, z, "lantern[hanging=true]")
    for x in range(cx - 4, cx + 5):
        for z in (cz - 4, cz, cz + 4):
            if w.name(x, y + 6, z) == "air": w.set(x, y + 6, z, "stripped_dark_oak_log[axis=x]")
    hang(w, cx, y + 6, cz, 0); hang(w, cx, y + 6, cz - 4, 0); hang(w, cx, y + 6, cz + 4, 0)
    for z, f in ((55, "south"), (73, "north")):         # daybeds
        for x in (cx - 1, cx, cx + 1): w.set(x, y + 1, z, stair("pale_oak", OPP[f])); 
        w.set(cx - 2, y + 1, z, "barrel[facing=up]"); w.set(cx - 2, y + 2, z, "white_candle[candles=4,lit=true]"); w.set(cx + 2, y + 1, z, "potted_flowering_azalea_bush")
    for x, z in ((cx - 4, cz - 3), (cx - 4, cz + 3)): w.set(x, y + 1, z, "decorated_pot")
    SPECIAL["containers"].append({"pos": [cx - 2, y + 1, 55], "items": [{"item": "white_wool", "count": 16}, {"item": "honey_bottle", "count": 4}]})
    for z in (62, 66):
        for x in (-137, -136): w.set(x, y + 1, z, "pale_oak_fence")
    MAP.append(dict(kind="building", name="Island Spa", pos=[-139, y + 1, 64], box={"from": [-149, 61, 53], "to": [-136, 72, 75]}, detail="A bubbling warm pool under a blossom pergola, on the island in the west river."))


def mesa_lookout(w):
    """Stargazing pavilion on the edge of the west mesa"""
    cx, cz, r = -213, 12, 6; y = 122
    rotunda(w, cx, cz, r, y, 8, 5, ("west",), 6, field=lambda x, z, q: "waxed_oxidized_cut_copper" if q < 1.5 else "dark_oak_planks" if 3.4 < q < 4.4 else birch_floor(x, z))
    # glass quarters in the dome for the stars
    for x, z in disc(cx, cz, r - 1):
        for q in range(y + 8, y + 15):
            if w.name(x, q, z) == "waxed_oxidized_cut_copper" and q in (y + 9, y + 10) and x != cx and z != cz: w.set(x, q, z, "light_blue_stained_glass")
    # telescope looking east over the river
    w.set(cx, y + 1, cz, "chiseled_quartz_block"); w.set(cx, y + 2, cz, "waxed_lightning_rod[facing=up]"); w.set(cx, y + 3, cz, "waxed_copper_block")
    w.set(cx + 1, y + 3, cz, "waxed_copper_grate"); w.set(cx + 2, y + 3, cz, "waxed_lightning_rod[facing=east]"); w.set(cx - 1, y + 3, cz, "dark_oak_button[face=wall,facing=west]")
    for z, f in ((cz - 4, "south"), (cz + 4, "north")): seat(w, cx, y + 1, z, f, "pale_oak")
    w.set(cx - 3, y + 1, cz - 3, "cartography_table"); w.set(cx - 3, y + 1, cz + 3, "lectern[facing=west]"); w.set(cx + 3, y + 1, cz - 3, "bookshelf"); w.set(cx + 3, y + 1, cz + 3, "bookshelf")
    for a in (-3, 3): w.set(cx + 3, y + 2, cz + a, "white_candle[candles=4,lit=true]")
    w.set(cx - 3, y + 2, cz - 3, "lantern")
    MAP.append(dict(kind="tower", name="Mesa Lookout", pos=[cx - 4, y + 1, cz], detail="Star pavilion on the mesa edge, looking back over the river to the retreat."))


def lagoon_lounge(w):
    """Floating lounge in the north lagoon"""
    cx, cz, r, y = -88, -131, 7, 65
    rotunda(w, cx, cz, r, y, 8, 5, ("south",), 5, field=lambda x, z, q: "light_blue_stained_glass" if q < 2.6 else "dark_oak_planks" if q < 3.6 else birch_floor(x, z))
    for x, z in ((cx - 1, cz - 1), (cx + 1, cz + 1), (cx + 1, cz - 1), (cx - 1, cz + 1)): w.set(x, 61, z, "sea_lantern")
    chandelier(w, cx, y + 7, cz)
    # curved couch round the north side, cushions of carpet
    for a in range(-4, 5):
        x, z = cx + a, cz - round(math.sqrt(max(0, 5.0 ** 2 - a * a)))
        if (x, z) in disc(cx, cz, 5.6): w.set(x, y + 1, z, stair("dark_oak", "north"))
    for a in (-5, 5): w.set(cx + a, y + 1, cz, "barrel[facing=up]"); w.set(cx + a, y + 2, cz, "white_candle[candles=4,lit=true]")
    for a in (-4, 4): w.set(cx + a, y + 1, cz + 3, "potted_flowering_azalea_bush")
    # lily pads and lantern floats
    for x in range(cx - 14, cx + 15):
        for z in range(cz - 12, cz + 14):
            if w.name(x, 62, z) == "water" and w.name(x, 63, z) == "air" and w.name(x, 64, z) == "air" and math.hypot(x - cx, z - cz) > 8:
                q = hsh(x, z, 9)
                if q < .055: w.set(x, 63, z, "lily_pad")
                elif q > .985: w.set(x, 62, z, "sea_lantern"); w.set(x, 63, z, "lily_pad")
    SPECIAL["entities"].append({"type": "cherry_boat", "pos": [cx + 9.5, 63, cz + 1]})
    MAP.append(dict(kind="building", name="Lagoon Lounge", pos=[cx, y + 1, cz + 4], detail="A glass-floored lounge floating on the north lagoon."))


def moon_view(w):
    """Moon-viewing pavilion on the south bank"""
    cx, cz, r, y = -58, 352, 5, 65
    rotunda(w, cx, cz, r, y, 8, 5, ("north",), 4)
    chandelier(w, cx, y + 6, cz)
    for a in (-2, 2): seat(w, cx + a, y + 1, cz + 3, "north", "dark_oak")
    w.set(cx, y + 1, cz + 3, "barrel[facing=up]"); w.set(cx, y + 2, cz + 3, "potted_open_eyeblossom")
    MAP.append(dict(kind="place", name="South River Pavilion", pos=[cx, y + 1, cz - 2], detail="Quiet pavilion across the south river bridge."))


def riverside_garden(w):
    """beds, birches and self-lighting lamps between the promenade and the river"""
    beds = [(-141, 84, 3.2), (-143, 92, 3.0), (-140, 100, 3.4), (-127, 78, 3.0), (-126, 90, 3.4), (-127, 102, 2.8), (-116, -24, 2.6), (-114, -14, 3.0)]
    for i, (x, z, r) in enumerate(beds):
        m = {p for p in disc(x, z, r) if p not in DECK and p not in KEEP and w.name(p[0], ground_y(w, *p), p[1]) in ("grass_block", "dirt") and w.name(p[0], ground_y(w, *p) + 1, p[1]) != "water"}
        flower_bed(w, m, seed=i, dens=.85)
        if i % 2 == 0: tree_cherry(w, x, ground_y(w, x, z) + 1, z, seed=i, h=6, r=4)
    for x, z in ((-138, 80), (-138, 88), (-138, 96), (-138, 104), (-128, 84), (-128, 96), (-117, -10), (-117, -20), (-117, -28)):
        if (x, z) not in DECK: dusk_lamp(w, x, z)


def build(w):
    for c in (DECK, KEEP): c.clear()
    for c in (ENDS, WANT, MAP, LOG, *SPECIAL.values()): c.clear()
    # floors that trails must join
    KEEP.update(disc(-131, -20, 6) | disc(-213, 12, 6) | disc(-88, -131, 7) | disc(-58, 352, 5) | rect(-160, -26, -145, -13) | rect(-138, 62, -136, 66))
    T = lambda name, pts, pins=None, **k: trail(w, pts, pins, name=name, **k)
    # 1. river -> west cave, over the chime bridge
    T("west trail", [(-126, -33), (-121, -33), (-121, -50), (-113, -50)], {(-126, -33): 65, (-121, -33): 65, (-121, -41): 65, (-121, -50): 65, (-113, -50): 67}, step=2)
    T("far bank", [(-152, -33), (-161, -33), (-161, 41), (-172, 41)], {(-152, -33): 65, (-161, -21): 65, (-172, 41): 77})
    T("river house walk", [(-161, -21), (-160, -21)], {(-161, -21): 65}) if False else None
    T("promenade", [(-121, -33), (-121, -8), (-133, 4), (-133, 108), (-121, 120), (-121, 153), (-109, 165), (-58, 165)], {(-121, -33): 65, (-121, -20): 65, (-133, 64): 65, (-58, 165): 80})
    T("tea walk", [(-121, -20), (-125, -20)], {(-121, -20): 65, (-125, -20): 65}, lamp=0)
    T("lagoon trail", [(-121, -50), (-121, -60), (-112, -69), (-112, -82), (-103, -91), (-103, -104), (-97, -110), (-88, -110), (-88, -123)], {(-121, -50): 65, (-88, -123): 65})
    T("south trail", [(-58, 165), (-58, 319)], {(-58, 165): 80, (-58, 319): 65})
    T("south bank", [(-58, 345), (-58, 347)], {(-58, 345): 65}, lamp=0)
    T("east trail", [(329, 234), (340, 234)], {(329, 234): 70, (340, 234): 64})
    T("east bank", [(358, 234), (377, 234)], {(358, 234): 64})
    T("mesa top", [(-217, 41), (-223, 41), (-223, 12), (-219, 12)], {(-217, 41): 113, (-219, 12): 122, (-221, 12): 122})
    T("ridge", [(-58, 108), (-58, 99), (-50, 99)], {(-58, 108): 120, (-50, 99): 120}, lamp=6)
    finalize(w)
    grand(w, -173, 41, 77, "west", 12, 3, 4)
    for z in (161, 162):
        for x in range(-60, -55):
            open_above(w, x, 80, z); w.set(x, 80, z, EDGE if abs(x + 58) == 2 else CORE)
            if abs(x + 58) == 2: w.set(x, 81, z, "pale_oak_fence")
    grand(w, -58, 160, 80, "north", 10, 4, 4)
    H = arch_bridge(w, -152, -126, -33, "x", 65, 4, chime=(6, 8, 10, 13, 15, 18, 20, 22))
    arch_bridge(w, 319, 345, -58, "z", 65, 4); arch_bridge(w, 340, 358, 234, "x", 64, 4)
    river_house(w); tea_house(w); island_spa(w); mesa_lookout(w); lagoon_lounge(w); moon_view(w); riverside_garden(w)
    waymark(w, -124, 65, -33, "east", ["This way to", "the Lake"], ["This way to", "the River"])
    waymark(w, -58, 80, 163, "north", ["This way to", "the Lodge"], ["This way to", "River Bridge"])
    waymark(w, 361, DECK[(361, 234)][0], 234, "west", ["This way to", "Moon Garden"], ["Eastern", "Plains"])
    waymark(w, -168, DECK[(-168, 41)][0], 41, "west", ["This way to", "Mesa Lookout"], ["This way to", "the River"])
    for x, z in ((-91, -107), (-86, -107)):      # the corner above the lagoon pier
        if (x, z) not in DECK: waymark_post(w, x, z)
    light_up(w); light_up(w)
    MAP.extend([dict(kind="road", name="River Promenade", points=[[-121, -33], [-121, -8], [-133, 4], [-133, 108], [-121, 120], [-121, 153], [-109, 165], [-58, 165]], detail="Lamplit boardwalk along the west river."),
                dict(kind="road", name="West Trail", points=[[-161, 41], [-161, -33], [-121, -33], [-121, -50], [-111, -50]], detail="Over the Chime Bridge to the west cave and the lake."),
                dict(kind="road", name="Mesa Trail", points=[[-161, 41], [-223, 41], [-223, 12], [-213, 12]], detail="Up the mesa to the star lookout."),
                dict(kind="road", name="Lagoon Trail", points=[[-121, -50], [-121, -60], [-112, -69], [-112, -82], [-103, -91], [-103, -104], [-97, -110], [-88, -110], [-88, -131]], detail="North to the Lagoon Lounge."),
                dict(kind="road", name="South Trail", points=[[-58, 352], [-58, 99], [-49, 99]], detail="From the south river up the Ridge Stair to spawn."),
                dict(kind="road", name="East Trail", points=[[377, 234], [329, 234]], detail="From the eastern plains to the south-east cave and the Moon Garden."),
                dict(kind="place", name="Chime Bridge", pos=[-139, 70, -33], detail="Bells ring as you cross: every step along plays the next note.")])
