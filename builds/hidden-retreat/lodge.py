"""The cliff lodge: Lake Wing (A), round Great Hall (B), Falls Gallery (L), Garden Wing (C), Moon Turret (E)."""
from kit import *

F0, F1, F2, FT = 135, 142, 149, 156
A = rect(118, 58, 134, 94)
BC, BR = (126, 108), 14
B = disc(*BC, BR)
L = rect(137, 114, 150, 122)
C = rect(150, 112, 178, 128)
EC, ER = (187, 120), 8
E = disc(*EC, ER)
ALL = A | B | L | C | E


def deck_masks():
    a = rect(113, 53, 117, 98) | rect(113, 53, 134, 57)
    b = {p for p in disc(*BC, 19) if p[0] <= 146}
    l = rect(130, 123, 152, 128)
    c = rect(146, 129, 180, 133)
    e = disc(*EC, 13)
    main = (a | b | l | c | e | rect(115, 119, 122, 127)) - ALL
    main = {(x, z) for x, z in main if not (x > 134 and z < 104) and not (z < 112 and x > 146)}
    up = (rect(115, 58, 117, 92) | rect(118, 55, 134, 57) | rect(150, 129, 176, 131)) - ALL
    return main, up


def shell(w):
    main, up = deck_masks()
    # clear everything inside the walls and above the decks (terrain and the trees in the footprint)
    for m, lo, hi in ((A, F0 + 1, 178), (B, F0 + 1, 180), (L, F1, 170), (C, F0 + 1, 178), (E, F0 + 1, 178), (main, F1, 160)):
        for x, z in m:
            for y in range(lo, hi):
                if w.name(x, y, z) != "air": w.set(x, y, z, "air")
    trees(w)
    # floors
    for m in (A, C):
        for F in (F0, F1, F2): floor(w, m, F)
    for F in (F0, F1): floor(w, B, F, radial_floor)
    floor(w, E, F0); floor(w, E, F1, parquet()); floor(w, E, F2)
    floor(w, L, F1, lambda x, z: "white_stained_glass" if 140 <= x <= 147 and 116 <= z <= 120 else birch_floor(x, z)); floor(w, L, F2)
    # great hall gallery at the upper level (ring), open in the middle
    ring = B - disc(*BC, 8)
    floor(w, ring, F2, lambda x, z: birch_floor(x, z))
    walls(w)
    decks(w, main, up)
    roofs(w)
    supports(w, main, up)


def radial_floor(x, z):
    r = math.hypot(x - BC[0], z - BC[1]); a = math.degrees(math.atan2(z - BC[1], x - BC[0])) % 45
    if r < 1.5: return "pearlescent_froglight"
    if r < 3.4: return "pale_oak_planks"
    if r < 4.4: return "dark_oak_planks"
    if 10.4 < r < 11.4: return "dark_oak_planks"
    k = min(a, 45 - a)
    if r < 10.4 and k < (10.4 - r) * 2.6: return "pale_oak_planks"
    return "birch_planks"


def trees(w):
    """take out only the trees whose trunk stands in a footprint or deck, crown included"""
    tr = [tuple(int(v) for v in t[:3]) for t in pickle.load(open(SCRATCH + "/trees.pkl", "rb"))]
    foot = ALL | deck_masks()[0]
    near = [t for t in tr if 90 <= t[0] <= 215 and 40 <= t[2] <= 150]
    gone = [t for t in near if (t[0], t[2]) in ALL or ((t[0], t[2]) in foot and t[1] > 133)]
    T = np.array(near)
    for t in gone:
        for x in range(t[0] - 9, t[0] + 10):
            for z in range(t[2] - 9, t[2] + 10):
                for y in range(t[1], t[1] + 18):
                    n = w.name(x, y, z)
                    if is_tree(n) and n.startswith(("cherry", "bee")):
                        d = np.hypot(T[:, 0] - x, T[:, 2] - z) + .3 * abs(T[:, 1] + 6 - y) * 0
                        if near[int(d.argmin())] == t: w.set(x, y, z, "air")
    w.gone = gone


def walls(w):
    for F in (F0, F1, F2):
        # A
        for x in range(118, 135, 4):
            for z in (58, 94): column(w, x, z, F + 1, F + 6)
        for z in range(58, 95, 4):
            for x in (118, 134): column(w, x, z, F + 1, F + 6)
        for z in range(58, 94, 4):
            k = "tall" if F == F1 else "arcade" if F == F0 and 66 <= z <= 86 else "window"
            bay(w, [(118, z + i) for i in (1, 2, 3)], F, "west", k)
            bay(w, [(134, z + i) for i in (1, 2, 3)], F, "east", "solid" if F == F0 else "window")
        for x in range(118, 134, 4):
            bay(w, [(x + i, 58) for i in (1, 2, 3)], F, "north", "tall" if F != F0 else "window")
            if (x + 1, 94) not in B: bay(w, [(x + i, 94) for i in (1, 2, 3)], F, "south", "window")
        # C
        for x in range(150, 179, 4):
            for z in (112, 128): column(w, x, z, F + 1, F + 6)
        for z in range(112, 129, 4):
            for x in (150, 178): column(w, x, z, F + 1, F + 6)
        for x in range(150, 178, 4):
            bay(w, [(x + i, 128) for i in (1, 2, 3)], F, "south", "tall" if F != F0 else "window")
            bay(w, [(x + i, 112) for i in (1, 2, 3)], F, "north", "solid" if F == F0 else "window")
        for z in range(112, 128, 4):
            bay(w, [(150, z + i) for i in (1, 2, 3)], F, "west", "window")
            bay(w, [(178, z + i) for i in (1, 2, 3)], F, "east", "window")
        beam(w, A, F + 7) if F == F2 else None
    for m in (A, C):
        for F in (F0, F1, F2, FT): beam(w, m, F)
    # L: glass gallery over the falls
    for F in (F1, F2):
        for x in range(138, 151, 4):
            for z in (114, 122): column(w, x, z, F + 1, F + 6)
        for x in range(138, 150, 4):
            for z, o in ((114, "north"), (122, "south")): bay(w, [(x + i, z) for i in (1, 2, 3)], F, o, "tall")
        for z in (114, 122):
            for y in range(F + 1, F + 7): w.set(137, y, z, WALL)
    for F in (F1, F2, FT): beam(w, L, F)
    # rounds
    round_wall(w, BC, BR, 16, ((F0, "tall"), (F1, "tall"), (F2, "tall")))
    round_wall(w, EC, ER, 12, ((F0, "window"), (F1, "tall"), (F2, "tall")))
    openings(w)


def round_wall(w, c, r, n, storeys, phase=0.0):
    e = edge8(disc(*c, r))
    cols = set()
    for i in range(n):
        a = 2 * math.pi * (i + phase) / n
        cols.add(min(e, key=lambda p: math.hypot(p[0] - c[0] - r * math.cos(a), p[1] - c[1] - r * math.sin(a))))
    for F, kind in storeys:
        for x, z in e:
            if (x, z) in cols: column(w, x, z, F + 1, F + 6)
            else:
                for h in range(1, 7):
                    b = WALL if h >= 6 or (h == 1 and kind == "window") else ("air" if kind == "arcade" else GL)
                    if h == 5 and any((x + a, z + b_) in cols for a in (-1, 0, 1) for b_ in (-1, 0, 1)): b = WALL
                    w.set(x, F + h, z, b)
            ew = (x - 1, z) in e and (x + 1, z) in e
            w.set(x, F, z, f"{BEAM}[axis={'x' if ew else 'z'}]"); w.set(x, F + 7, z, f"{BEAM}[axis={'x' if ew else 'z'}]")


def carve(w, x0, z0, x1, z1, F, h=5):
    """an arched opening through a wall"""
    ns = x0 == x1
    n = abs(z1 - z0) if ns else abs(x1 - x0)
    for i in range(n + 1):
        x, z = (x0, z0 + i) if ns else (x0 + i, z0)
        for y in range(F + 1, F + h + 1): w.set(x, y, z, "air")
        w.set(x, F, z, "dark_oak_planks")
        if i in (0, n): w.set(x, F + h, z, stair("pale_oak", ("north" if i == 0 else "south") if ns else ("west" if i == 0 else "east"), True))


def openings(w):
    for F in (F0, F1, F2):
        # A <-> B: everything of B's rim north of z 95 and between x 122..130 is a wide arch
        for z in (94, 95):
            carve(w, 123, z, 129, z, F, 6 if z == 94 else 6)
        for x in (122, 130):
            for z in (94, 95): column(w, x, z, F + 1, F + 6, BEAM)
    for F in (F1, F2):
        for x in (136, 137, 138, 139, 140): 
            for z in range(115, 122):
                if w.name(x, F + 1, z) in ("glass_pane", "stripped_birch_log", "pale_oak_planks") and (x, z) in edge8(B):
                    for y in range(F + 1, F + 6): w.set(x, y, z, "air")
        carve(w, 150, 116, 150, 120, F, 5)
        for x in (178, 179):
            carve(w, x, 118, x, 122, F, 5)
    carve(w, 178, 118, 178, 122, F0, 5); carve(w, 179, 118, 179, 122, F0, 5)


def doorway(w, x, z, F, out, wood="dark_oak", double=True):
    """double glazed-look doors set in a bay centre"""
    a = {"north": "east", "south": "west", "east": "south", "west": "north"}[out]
    dx, dz = DIR[a]
    f = OPP[out]
    for i, h in ((0, "right"), (1, "left")) if double else ((0, "left"),):
        for q in ("lower", "upper"):
            w.set(x + dx * i, F + (1 if q == "lower" else 2), z + dz * i, f"{wood}_door[facing={f},half={q},hinge={h}]")


def decks(w, main, up):
    for m, y in ((main, F1), (up, F2)):
        e = edge({p for p in m} | ALL) if y == F1 else edge(m | ALL)
        rim = {p for p in m if any((p[0] + a, p[1] + b) not in m and (p[0] + a, p[1] + b) not in ALL for a, b in DIR.values())}
        for x, z in m:
            ew = (x - 1, z) in rim and (x + 1, z) in rim
            w.set(x, y, z, f"{BEAM}[axis={'x' if ew else 'z'}]" if (x, z) in rim else birch_floor(x, z))
        land = {(x, z) for x, z in rim if y == F1 and any(ground_y(w, x + a * 2, z + b * 2, 150) >= F1 - 1 and (x + a, z + b) not in m for a, b in DIR.values())}
        gate = rect(186, 133, 188, 134) | rect(199, 119, 201, 121) | rect(115, 119, 115, 127) if y == F1 else set()
        rail(w, rim - land - gate, y + 1)


def rail(w, rim, y, lamp=9):
    """balustrade that follows an edge in order, a lantern post every lamp cells"""
    todo = set(rim)
    while todo:
        p = min(todo); run = [p]; todo.discard(p)
        while True:
            q = next(((p[0] + a, p[1] + b) for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1)) if (p[0] + a, p[1] + b) in todo), None)
            if q is None: break
            run.append(q); todo.discard(q); p = q
        for i, (x, z) in enumerate(run):
            if i % lamp == lamp // 2: w.set(x, y, z, "stripped_dark_oak_log[axis=y]"); w.set(x, y + 1, z, "lantern")
            else: w.set(x, y, z, "pale_oak_fence")


def supports(w, main, up):
    """slender columns with pointed arches carry the decks and floors down to the rock"""
    rim = {p for p in main if any((p[0] + a, p[1] + b) not in main and (p[0] + a, p[1] + b) not in ALL for a, b in DIR.values())}
    posts = set()
    for x, z in sorted(rim):
        if all(max(abs(x - a), abs(z - b)) >= 6 for a, b in posts): posts.add((x, z))
    under = F1 - 1
    for x, z in rim:
        if ground_y(w, x, z, under) >= under - 1: continue
        ew = (x - 1, z) in rim or (x + 1, z) in rim
        w.set(x, under, z, f"{BEAM}[axis={'x' if ew else 'z'}]") if False else None
        dn = [(abs(x - a) + abs(z - b), a, b) for a, b in posts]; d, a, b = min(dn)
        if d == 0: continue
        f = ("east" if a > x else "west") if abs(a - x) >= abs(b - z) else ("south" if b > z else "north")
        if d == 1: w.set(x, under, z, "pale_oak_planks"); w.set(x, under - 1, z, stair("pale_oak", f, True))
        elif d == 2: w.set(x, under, z, stair("pale_oak", f, True))
        else: w.set(x, under, z, slab("pale_oak", True))
    feet = {}
    for x, z in posts:
        if ground_y(w, x, z, under) < under: feet[(x, z)] = pillar(w, x, z, F1)
    # tall piers are tied by lower tiers of arches, like a viaduct
    for (x, z), g in feet.items():
        for (a, b), g2 in feet.items():
            if (a, b) <= (x, z) or not (5 <= math.hypot(a - x, b - z) <= 9): continue
            for lv in (F1 - 17, F1 - 33, F1 - 49):
                if max(g, g2) > lv - 7: break
                n = max(abs(a - x), abs(b - z)); f = ("east" if a > x else "west") if abs(a - x) >= abs(b - z) else ("south" if b > z else "north")
                for i in range(1, n):
                    p, q = x + round((a - x) * i / n), z + round((b - z) * i / n)
                    if ground_y(w, p, q, lv) >= lv - 2: continue
                    k = min(i, n - i); back = OPP[f] if i <= n / 2 else f
                    w.set(p, lv, q, "pale_oak_planks"); w.set(p, lv + 1, q, slab("dark_oak"))
                    if k == 1: w.set(p, lv - 1, q, "pale_oak_planks"); w.set(p, lv - 2, q, stair("pale_oak", back, True))
                    elif k == 2: w.set(p, lv - 1, q, stair("pale_oak", back, True))
                    if ground_y(w, p, q, lv - 1) > lv - 9: pass
    # walls of the wings go down to the rock as pale stone piers with arches between
    for m, y0 in ((A, F0), (B, F0), (C, F0), (E, F0), (L, F1)):
        e = edge8(m)
        for x, z in e:
            g = ground_y(w, x, z, y0 - 1)
            if g >= y0 - 1: continue
            if m is A or m is C: pier = (x - (118 if m is A else 150)) % 4 == 0 and (z - (58 if m is A else 112)) % 4 == 0
            else: pier = hsh(x, z) < 0
            if m in (B, E) or m is B or m is E:
                c, r, n = (BC, BR, 16) if m is B else (EC, ER, 12)
                a = (math.atan2(z - c[1], x - c[0]) / (2 * math.pi) * n) % 1; pier = min(a, 1 - a) * 2 * math.pi * r / n < .75
            if m is L: pier = (x in (138, 142, 146, 150) and z in (114, 122))
            if pier:
                for y in range(g, y0): w.set(x, y, z, "polished_diorite" if y < g + 2 else "calcite")
            else:
                w.set(x, y0 - 1, z, "calcite" if m is not L else slab("pale_oak", True))
                if m is not L and ground_y(w, x, z, y0 - 2) < y0 - 2 and any((x + a, z + b) in e and w.name(x + a, y0 - 3, z + b) in ("calcite", "polished_diorite") for a, b in DIR.values()):
                    w.set(x, y0 - 2, z, "calcite")


def gable(w, cx, cz, f, hw, y, depth, out=2, mat="dark_oak", front=True):
    """Steep pointed gable (dormer) looking towards f. (cx,cz) = middle of its front wall; roof runs back `depth`."""
    dx, dz = DIR[f]; px, pz = -dz, dx
    side = {(-1): None}
    lf = next(k for k, v in DIR.items() if v == (px, pz))
    H = [0, 2, 4, 6, 8, 10, 12, 14, 16]     # steep: two up for one in
    for i in range(-out, depth + 1):
        bx, bz = cx - dx * i, cz - dz * i
        for s in range(-hw - 1, hw + 2):
            if abs(s) == hw + 1 and i >= 0: continue      # the main eave already runs here
            k = hw + 1 - abs(s); yy = y - 1 + H[k] if k else y - 1
            x, z = bx + px * s, bz + pz * s
            up = OPP[lf] if s > 0 else lf
            if s == 0:
                w.set(x, yy - 1, z, mat + "_planks"); w.set(x, yy, z, ("pale_oak" if i == -out else mat) + "_slab")
            else:
                m = "pale_oak" if i == -out else mat
                w.set(x, yy, z, m + "_planks"); w.set(x, yy + 1, z, stair(m, up))
            if i == 0 and front and abs(s) <= hw:
                for q in range(y, yy): w.set(x, q, z, GL if abs(s) < hw and q < yy - 1 and q > y else "pale_oak_planks")
            elif i > 0:
                for q in range(y + 1, yy):
                    if abs(s) <= hw: w.set(x, q, z, "air")
    tip = y - 1 + H[hw + 1]
    x, z = cx + dx * out, cz + dz * out
    w.set(x, tip + 1, z, "pale_oak_fence"); w.set(x, tip + 2, z, "end_rod")
    return tip


def roofs(w):
    ra, rc = grow(A, 2, False), grow(C, 2, False)
    roof(w, ra - {p for p in ra if p in disc(*BC, 13)}, FT + 1)
    roof(w, rc, FT + 1)
    # gallery link roof: glass vault
    for x in range(137, 151):
        for s in range(-5, 6):
            h = [5, 5, 4, 4, 3, 1][abs(s)]
            for y in range(FT + 1, FT + 1 + h + 1):
                top = y == FT + 1 + h
                if top or abs(s) == 5: w.set(x, y if top else y, 118 + s, "dark_oak_planks" if (x - 138) % 4 == 0 else "white_stained_glass" if abs(s) < 5 else "pale_oak_planks")
    # great hall: flared skirt, clerestory drum, copper dome with a lantern
    roof(w, disc(*BC, 17) , FT + 1, prof=[1, 2, 3, 4, 6, 8, 10, 12], cheb=False, cap=8)
    for x, z in disc(*BC, 9):
        for y in range(FT + 1, FT + 14): w.set(x, y, z, "air")
    dr = edge8(disc(*BC, 10))
    for x, z in dr:
        a = (math.atan2(z - BC[1], x - BC[0]) / (2 * math.pi) * 16) % 1
        for y in range(FT + 4, FT + 11):
            w.set(x, y, z, COL + "[axis=y]" if min(a, 1 - a) < .14 else ("pale_oak_planks" if y in (FT + 4, FT + 5, FT + 10) else GL))
    for x, z in edge8(disc(*BC, 11)): w.set(x, FT + 11, z, slab("pale_oak"))
    dome(w, *BC, 10.4, FT + 11, 10)
    for x, z in disc(*BC, 2): w.set(x, FT + 21, z, "stripped_pale_oak_log[axis=y]"); w.set(x, FT + 20, z, "air")
    for i in range(8):
        x, z = BC[0] + round(2 * math.cos(i * math.pi / 4)), BC[1] + round(2 * math.sin(i * math.pi / 4))
        for y in range(FT + 22, FT + 25): w.set(x, y, z, "pale_oak_fence")
    w.set(BC[0], FT + 22, BC[1], "ochre_froglight")
    spire(w, *BC, 3, FT + 25, 9, curve=1.8)
    # moon turret: tall pointed copper cone over a flared eave
    roof(w, disc(*EC, 10), FT + 1, prof=[1, 2, 3, 5], cheb=False, cap=4)
    for x, z in disc(*EC, 6): w.set(x, FT + 2, z, "air"); w.set(x, FT + 1, z, "birch_planks")
    spire(w, *EC, 7.4, FT + 3, 20, curve=1.35)
    # dormers and gables
    for z in (68, 84): gable(w, 118, z, "west", 3, FT + 1, 8)
    gable(w, 126, 58, "north", 4, FT + 1, 9)
    for z in (76,): gable(w, 134, z, "east", 3, FT + 1, 8)
    gable(w, 118, 76, "west", 4, FT + 1, 8)
    for x in (156, 172): gable(w, x, 128, "south", 3, FT + 1, 8)
    gable(w, 164, 128, "south", 4, FT + 1, 8)
    gable(w, 164, 112, "north", 3, FT + 1, 8)


if __name__ == "__main__":
    w = World(); S = SCRATCH
    shell(w); finish(w)
    shot(w, (60, 125, 60), (128, 142, 92), S + "/l1.png", W=1300, H=850, fov=70)
    shot(w, (165, 120, 200), (155, 140, 115), S + "/l2.png", W=1300, H=850, fov=70)
    shot(w, (185, 185, 50), (140, 142, 105), S + "/l3.png", W=1300, H=850, fov=70)
