"""Water-flow simulator for the design canvas, following the game's own rules (Java Edition):
falling, seven-level spread, steering to the nearest drop within four blocks, two sources over a
solid floor making a third, decay when the supply goes. Only sources need placing; flow(w, box)
works out the rest, so a preview shows real water and a flood shows up before it is built.
"""
from collections import deque
from kit import *

H4 = ((0, -1), (0, 1), (-1, 0), (1, 0))
SOLID_THIN = ("_door", "_sign", "ladder", "sugar_cane", "bubble_column", "_portal", "structure_void")


def washable(n):
    """can flowing water take this cell?"""
    if n in ("air", "cave_air", "void_air", "light"): return True
    if n in ("seagrass", "tall_seagrass", "sugar_cane", "ladder", "pointed_dripstone", "glow_lichen", "cobweb"): return False
    return is_air(n) or n.endswith(("_carpet", "torch", "_button", "_rail", "_sapling", "_wire", "_petals", "_head", "_skull")) or n in ("rail", "lever", "tripwire", "repeater", "comparator", "end_rod", "snow", "spore_blossom", "cave_vines", "cave_vines_plant", "hanging_roots", "pale_hanging_moss") or n.startswith("potted_")


def flow(w, box, max_ticks=400_000, clear=False, verbose=False):
    """Run the water in box to rest. box = (x0,y0,z0,x1,y1,z1); its border behaves like a wall.
    clear=True first drops the flowing (non-source) water, keeping the sources. Returns the washed-away cells."""
    x0, y0, z0, x1, y1, z1 = box
    sl = (slice(x0 - X0, x1 - X0 + 1), slice(y0 - Y0, y1 - Y0 + 1), slice(z0 - Z0, z1 - Z0 + 1))
    ids = [w.id("water[level=%d]" % i) for i in range(16)]
    P = [parse(n) for n in w.names]
    # 0 open, 1 blocked; amount 1..7 flowing, 8 source, 9 falling
    blk = np.array([0 if (n == "water" or washable(n)) else 1 for n, _ in P], np.int8)
    amt = np.zeros(len(P), np.int8)
    for i, (n, p) in enumerate(P):
        if n == "water": l = int(p["level"]); amt[i] = 8 if l == 0 else 9 if l >= 8 else 8 - l
        elif p.get("waterlogged") == "true": amt[i] = 8
    g = w.g[sl]; B = blk[g].astype(np.int8); M = amt[g].astype(np.int8)
    if clear: M[(M != 8)] = 0
    start = M.copy()
    nx, ny, nz = M.shape
    inb = lambda i, j, k: 0 <= i < nx and 0 <= j < ny and 0 <= k < nz
    open_ = lambda i, j, k: inb(i, j, k) and B[i, j, k] == 0
    real = lambda m: 8 if m >= 8 else m
    q = deque(); inq = set()

    def push(i, j, k):
        if inb(i, j, k) and M[i, j, k] and (i, j, k) not in inq: inq.add((i, j, k)); q.append((i, j, k))

    def wake(i, j, k):
        push(i, j, k); push(i, j + 1, k); push(i, j - 1, k)
        for a, b in H4: push(i + a, j, k + b)

    def new(i, j, k):
        """what the water in this cell should be, from its neighbours"""
        best = src = 0
        for a, b in H4:
            if inb(i + a, j, k + b):
                m = M[i + a, j, k + b]
                if m == 8: src += 1
                if m: best = max(best, real(m))
        if src >= 2:
            if not inb(i, j - 1, k) or B[i, j - 1, k] or M[i, j - 1, k] == 8: return 8
        if inb(i, j + 1, k) and M[i, j + 1, k]: return 9
        return max(0, best - 1)

    def hole(i, j, k):   # can this cell drain into the one below
        return inb(i, j - 1, k) and (M[i, j - 1, k] > 0 or B[i, j - 1, k] == 0)

    def slope(i, j, k, d, frm):
        best = 1000
        for a, b in H4:
            if (a, b) == frm: continue
            p, r = i + a, k + b
            if open_(p, j, r) and M[p, j, r] != 8:
                if hole(p, j, r): return d
                if d < 4: best = min(best, slope(p, j, r, d + 1, (-a, -b)))
        return best

    def sides(i, j, k):
        n = 7 if M[i, j, k] == 9 else M[i, j, k] - 1
        if n <= 0: return
        best = 1000; out = []
        for a, b in H4:
            p, r = i + a, k + b
            if not open_(p, j, r) or M[p, j, r] == 8: continue
            d = 0 if hole(p, j, r) else slope(p, j, r, 1, (-a, -b))
            if d < best: out = []; best = d
            if d <= best: out.append((p, j, r))
        for c in out:
            if M[c] == 0:
                v = new(*c)
                if v: M[c] = v; wake(*c)

    for i, j, k in np.argwhere(M > 0):
        # sources deep inside standing water have nothing to do
        if M[i, j, k] == 8 and all(not open_(i + a, j, k + b) or M[i + a, j, k + b] == 8 for a, b in H4) and not (open_(i, j - 1, k) and M[i, j - 1, k] != 8): continue
        push(int(i), int(j), int(k))
    t = 0
    while q and t < max_ticks:
        t += 1; c = q.popleft(); inq.discard(c); i, j, k = c
        if not M[c]: continue
        if M[c] != 8:
            v = new(i, j, k)
            if v != M[c]:
                M[c] = v; wake(i, j, k)
                if not v: continue
        if open_(i, j - 1, k) and M[i, j - 1, k] == 0:
            M[i, j - 1, k] = 9; wake(i, j - 1, k)
            if sum(1 for a, b in H4 if inb(i + a, j, k + b) and M[i + a, j, k + b] == 8) >= 3: sides(i, j, k)
        elif M[c] == 8 or not hole(i, j, k): sides(i, j, k)
    if verbose: print("water ticks", t, "left", len(q))
    lv = {8: 0, 9: 8}; washed = []
    air = w.id("air")
    for i, j, k in np.argwhere(M != start if not clear else (M != amt[g])):
        x, y, z = int(i) + x0, int(j) + y0, int(k) + z0
        n = w.name(x, y, z); m = int(M[i, j, k])
        if m == 0: w.g[x - X0, y - Y0, z - Z0] = air; continue
        if B[i, j, k]: continue            # waterlogged blocks keep their own state
        if n not in ("air", "cave_air", "water", "light"): washed.append((x, y, z, n))
        w.g[x - X0, y - Y0, z - Z0] = ids[lv.get(m, 8 - m)]
    return washed


if __name__ == "__main__":
    import time
    for name, box in (("notch", (120, 60, 98, 170, 135, 160)), ("west spring", (100, 60, 165, 150, 125, 210)), ("lake fall", (-5, 62, -125, 60, 130, -80))):
        w = World(); t = time.time(); flow(w, box, clear=True, verbose=True)
        s = (slice(box[0] - X0, box[3] - X0 + 1), slice(box[1] - Y0, box[4] - Y0 + 1), slice(box[2] - Z0, box[5] - Z0 + 1))
        wt = w.mask(lambda n, p: n == "water")
        a, b = wt[w.g[s]], wt[w.orig[s]]
        print(name, "real", int(b.sum()), "simulated", int(a.sum()), "same", int((a & b).sum()), "exact level", int(((w.g[s] == w.orig[s]) & b).sum()), round(time.time() - t, 2), "s")
