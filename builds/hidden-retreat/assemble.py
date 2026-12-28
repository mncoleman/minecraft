"""Put every part of the retreat on one canvas, in building order, and report collisions."""
import sys, time, pickle, numpy as np
from world import *
from kit import finish
from flow import flow
import interiors, tower, garden

PARTS = [("lodge", interiors), ("garden", garden), ("tower", tower)]
try:
    import lake; PARTS.append(("lake", lake))
    import outside; PARTS.append(("outside", outside))
    import amph; PARTS.append(("cave", amph))
except Exception as e: print("not ready:", e)
BOWL = (100, 56, 100, 262, 136, 262)


def joins(w):
    """small pieces where two designs meet"""
    from kit import stair, lamp_post
    for x in (186, 187, 188):                       # garden path (floor 70) up to the tower porch (floor 72)
        w.set(x, 71, 247, stair("birch", "south")); w.set(x, 71, 248, "birch_planks"); w.set(x, 72, 248, stair("birch", "south"))
        for y in range(73, 77): w.set(x, y, 247, "air"); w.set(x, y, 248, "air")
        w.set(x, 72, 247, "air")
    for x in (185, 189):
        for z in (247, 248):
            for y in (70, 71, 72): w.set(x, y, z, "pale_oak_planks")
            w.set(x, 73, z, "lantern" if z == 247 else "pale_oak_fence")


def mend(w):
    """anything the real game would drop: give it proper support (found with survive.py)"""
    from kit import is_air
    LOG = {"cherry_leaves": "cherry_log", "birch_leaves": "birch_log", "flowering_azalea_leaves": "oak_log", "azalea_leaves": "oak_log", "pale_oak_leaves": "pale_oak_log"}
    POT = {"azalea": "potted_azalea_bush", "flowering_azalea": "potted_flowering_azalea_bush"}; n = 0
    new = w.g != w.orig; want = [i for i, s in enumerate(w.names) if parse(s)[0] in ("lantern", "soul_lantern", "spore_blossom", "azalea", "flowering_azalea", "lily_pad", "candle", "sand", "gravel", "waxed_oxidized_copper_lantern", "dark_oak_button")]
    for q in np.argwhere(new & np.isin(w.g, want)):
        x, y, z = (int(v) for v in q + [X0, Y0, Z0]); s = w.get(x, y, z); b = parse(s)[0]; up, dn = w.name(x, y + 1, z), w.name(x, y - 1, z)
        if b == "spore_blossom" or "hanging=true" in s:
            if up in LOG: w.set(x, y + 1, z, LOG[up]); n += 1
            elif up.endswith("_trapdoor"): w.set(x, y + 1, z, "dark_oak_fence"); n += 1
            elif "lantern" in up and up != "sea_lantern": w.set(x, y + 1, z, "iron_chain[axis=y]"); n += 1
        elif b.endswith("lantern"):
            d = w.get(x, y - 1, z)
            if dn.endswith("_slab") and "type=bottom" in d: w.set(x, y - 1, z, dn + "[type=double]"); n += 1
        elif b in POT:
            if dn not in ("grass_block", "dirt", "moss_block", "pale_moss_block", "rooted_dirt", "coarse_dirt", "podzol", "farmland", "clay", "mud"): w.set(x, y, z, POT[b]); n += 1
        elif b == "lily_pad":
            if dn != "water": w.set(x, y, z, "air"); n += 1
        elif b in ("candle", "dark_oak_button"):
            if b == "candle" and is_air(dn): w.set(x, y, z, "air"); n += 1
        elif is_air(dn) or dn == "water": w.set(x, y, z, "smooth_sandstone"); n += 1
    return n


def shine(w, own):
    """invisible light on every built surface a monster could stand on in the dark: roofs, ledges, attics"""
    from walk import lightmap
    from kit import is_air
    box = (X0, 56, Z0, X0 + w.g.shape[0] - 1, 250, Z0 + w.g.shape[2] - 1); s = (slice(None), slice(box[1] - Y0, box[4] - Y0 + 1), slice(None)); tot = 0
    full = w.mask(lambda n, p: not is_air(n) and n.endswith(("_planks", "_log", "_wood", "copper", "quartz", "diorite", "calcite", "_concrete", "_wool", "bricks", "prismarine", "stone", "dirt", "grass_block", "moss_block", "bookshelf", "terracotta", "sandstone", "_block")) or (n.endswith("_slab") and p["type"] != "bottom") or (n.endswith("_stairs") and p["half"] == "top"))
    air = w.mask(lambda n, p: n in ("air", "cave_air")); 
    for _ in range(14):
        g = w.g[s]; L = lightmap(w, box); ok = np.zeros(g.shape, bool); near = (own[s] > 0)
        ok[:, 1:-1] = full[g[:, :-2]] & near[:, :-2] & air[g[:, 1:-1]] & air[g[:, 2:]] & (L[:, 1:-1] == 0)
        D = np.argwhere(ok)
        if not len(D): break
        rng = np.random.default_rng(1); rng.shuffle(D); put = []; grid = {}
        for d in D:
            k = tuple(d // 8)
            if any(np.abs(np.array(e) - d).sum() < 9 for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) for e in grid.get((k[0] + a, k[1] + b, k[2] + c), ())): continue
            grid.setdefault(k, []).append(tuple(d)); x, y, z = int(d[0]) + X0, int(d[1]) + 56, int(d[2]) + Z0; w.set(x, y, z, "light[level=12]"); tot += 1
    # the build tool takes no invisible lights: small finials in the open, lanterns under a roof, nothing on wild trees
    for d in np.argwhere(np.isin(w.g, [i for i, n in enumerate(w.names) if parse(n)[0] == "light"])):
        x, y, z = (int(v) for v in d + [X0, Y0, Z0]); b = w.name(x, y - 1, z)
        sky = all(is_air(n) for n in (w.name(x, q, z) for q in range(y + 1, 278)))
        w.set(x, y, z, "air" if b == "cherry_log" or is_air(b) else "end_rod[facing=up]" if sky else "lantern")
    return tot, len(D)


def assemble(only=None, water=True, log=print):
    w = World(); own = np.zeros(w.g.shape, np.uint8); t = time.time(); clash = {}
    for i, (n, m) in enumerate(PARTS, 1):
        if only and n not in only: continue
        b = w.g.copy(); m.build(w); ch = w.g != b
        o = ch & (own > 0)
        if o.any():
            for q in np.argwhere(o):
                clash.setdefault((PARTS[own[tuple(q)] - 1][0], n), []).append((int(q[0]) + X0, int(q[1]) + Y0, int(q[2]) + Z0, w.names[b[tuple(q)]], w.names[w.g[tuple(q)]]))
        own[ch] = i; log(n, int(ch.sum()), round(time.time() - t, 1))
    joins(w)
    if water:
        washed = flow(w, BOWL); log("washed", len(washed), washed[:8])
    log("light", garden.light_all(w)); log("mended", mend(w)); log("hidden lights", shine(w, own)); finish(w)
    new = (w.g != w.orig) & (own == 0); own[new] = 9
    log("done", int((w.g != w.orig).sum()), round(time.time() - t, 1))
    return w, own, clash


def save(w, own): np.save(SCRATCH + "/all_g.npy", w.g); np.save(SCRATCH + "/all_own.npy", own); pickle.dump(w.names, open(SCRATCH + "/all_n.pkl", "wb"))


def load():
    w = World(); w.g = np.load(SCRATCH + "/all_g.npy"); w.names = pickle.load(open(SCRATCH + "/all_n.pkl", "rb")); w.ix = {n: i for i, n in enumerate(w.names)}; w._cache = {}
    return w, np.load(SCRATCH + "/all_own.npy")


if __name__ == "__main__":
    from collections import Counter
    w, own, clash = assemble(only=sys.argv[1].split(",") if len(sys.argv) > 1 else None)
    for k, v in clash.items():
        a = np.array([q[:3] for q in v]); print(k, len(v), a.min(0), a.max(0), Counter((q[3].split("[")[0], q[4].split("[")[0]) for q in v).most_common(8))
    save(w, own)
