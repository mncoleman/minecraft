"""Turns block-built ships (WorldEdit schematics in models/ships/, not in the repository) into one item model each,
block for block with the game's own block shapes and textures, so the plugin can fly them as a single display.

    python3 models/ship_import.py <folder with assets/minecraft/{blockstates,models}>   -> pack/assets/mythos/.../ship_*
"""
import gzip, io, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(os.path.dirname(HERE), "pack/assets/mythos")
GAME = os.path.join(sys.argv[1], "assets/minecraft") if len(sys.argv) > 1 else ""
FACE = {"up": (0, 1, 0), "down": (0, -1, 0), "north": (0, 0, -1), "south": (0, 0, 1), "west": (-1, 0, 0), "east": (1, 0, 0)}
NAME = {v: k for k, v in FACE.items()}


def nbt(path):
    f = io.BytesIO(gzip.open(path).read()); r = lambda s: struct.unpack(">" + s, f.read(struct.calcsize(s)))[0]
    text = lambda: f.read(r("H")).decode("utf8", "replace")
    def value(t):
        if t in (1, 2, 3, 4, 5, 6): return r(" bhiqfd"[t])
        if t == 7: return f.read(r("i"))
        if t == 8: return text()
        if t == 9: k = r("b"); return [value(k) for _ in range(r("i"))]
        if t == 10:
            d = {}
            while (k := r("b")): n = text(); d[n] = value(k)
            return d
        n = r("i"); return struct.unpack(f">{n}{'iq'[t - 11]}", f.read(n * (4 if t == 11 else 8)))
    t = r("b"); text(); return value(t)


# --- the 2015 file uses block numbers from before 1.13 -----------------------------------------
def legacy(i, d):
    stair = {53: "oak_stairs", 67: "cobblestone_stairs", 114: "nether_brick_stairs", 134: "spruce_stairs"}
    if i in stair: return f"{stair[i]}[facing={('east', 'west', 'south', 'north')[d & 3]},half={'top' if d & 4 else 'bottom'},shape=straight]"
    slab = ["smooth_stone_slab", "sandstone_slab", "petrified_oak_slab", "cobblestone_slab", "brick_slab", "stone_brick_slab", "nether_brick_slab", "quartz_slab"]
    wood = ["oak", "spruce", "birch", "jungle", "acacia", "dark_oak"]; dye = ["white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray", "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black"]
    way = ["down", "up", "north", "south", "west", "east"]
    if i == 44: return f"{slab[d & 7]}[type={'top' if d & 8 else 'bottom'}]"
    if i == 126: return f"{wood[min(d & 7, 5)]}_slab[type={'top' if d & 8 else 'bottom'}]"
    if i == 43: return f"{slab[d & 7]}[type=double]"
    if i == 5: return wood[min(d, 5)] + "_planks"
    if i in (35, 95, 171): return dye[d] + {35: "_wool", 95: "_stained_glass", 171: "_carpet"}[i]
    if i == 23: return f"dispenser[facing={way[(d & 7) % 6]},triggered=false]"
    if i in (69, 143):
        f = d & 7; face, to = ("wall", {1: "east", 2: "west", 3: "south", 4: "north"}[f]) if f in (1, 2, 3, 4) else ("ceiling" if f in (0, 7) else "floor", "north")
        return f"{'lever' if i == 69 else 'oak_button'}[face={face},facing={to},powered=false]"
    return {4: "cobblestone", 20: "glass", 112: "nether_bricks", 139: "cobblestone_wall[up=true]", 188: "spruce_fence"}.get(i)


def read(path):
    """{(x, y, z): "id[state]"}"""
    d = nbt(path); d = d.get("Schematic", d); W, L = d["Width"], d["Length"]; out = {}
    if "Palette" in d:
        name = {v: k.replace("minecraft:", "") for k, v in d["Palette"].items()}; b = d["BlockData"]; i = p = 0
        while p < len(b):
            v = s = 0
            while True:
                c = b[p]; p += 1; v |= (c & 127) << s; s += 7
                if c < 128: break
            if name[v] != "air": out[i % W, i // (W * L), i // W % L] = name[v]
            i += 1
        return out
    odd = set()
    for i, v in enumerate(d["Blocks"]):
        if not v: continue
        n = legacy(v, d["Data"][i] & 15)
        if n: out[i % W, i // (W * L), i // W % L] = n
        else: odd.add((v, d["Data"][i]))
    if odd: print("left out", odd)
    joins = lambda n: n and not n.endswith("carpet") and "button" not in n and "lever" not in n
    for (x, y, z), n in list(out.items()):                     # walls and fences: which sides join was not saved then
        if "_wall" in n or "_fence" in n:
            s = {k: joins(out.get((x + v[0], y, z + v[2]))) for k, v in FACE.items() if v[1] == 0}
            wall = "_wall" in n
            out[x, y, z] = n.split("[")[0] + "[" + ",".join(f"{k}={('low' if v else 'none') if wall else str(bool(v)).lower()}" for k, v in s.items()) + (f",up={str(not (s['north'] and s['south'] and not s['east'] and not s['west'])).lower()}" if wall else "") + "]"
    return out


# --- block shapes, from the game's blockstates and models --------------------------------------
def game(rel):
    with open(os.path.join(GAME, rel + ".json")) as f: return json.load(f)


def model(name):
    m = game("models/" + name.replace("minecraft:", "")); tex, el = m.get("textures", {}), m.get("elements")
    if m.get("parent") and "builtin" not in m["parent"]:
        t2, e2 = model(m["parent"]); tex = {**t2, **tex}; el = el or e2
    return tex, el


def turn(p, x, y):                                             # a blockstate's x and y turns, in quarter steps, about the middle
    a, b, c = (v - 8 for v in p)
    for _ in range(x // 90 % 4): b, c = c, -b
    for _ in range(y // 90 % 4): a, c = -c, a
    return a + 8, b + 8, c + 8


def when_ok(cond, st):
    if "OR" in cond: return any(when_ok(c, st) for c in cond["OR"])
    if "AND" in cond: return all(when_ok(c, st) for c in cond["AND"])
    return all(st.get(k, "false") in str(v).lower().split("|") for k, v in cond.items())


def shape(full):
    """[(model, x, y)] for a block state; [] for what the game draws another way (signs, banners)."""
    n, _, rest = full.partition("["); st = dict(kv.split("=") for kv in rest.rstrip("]").split(",") if kv)
    if n.endswith("_wall"): st = {k: {"true": "low", "false": "none"}.get(v, v) if k != "up" else v for k, v in st.items()}
    try: b = game("blockstates/" + n)
    except FileNotFoundError: return []
    one = lambda a: a[0] if isinstance(a, list) else a
    if "multipart" in b: hit = [one(p["apply"]) for p in b["multipart"] if when_ok(p.get("when", {}), st)]
    else: hit = [one(v) for k, v in b["variants"].items() if all(st.get(a, c) == c for a, c in (kv.split("=") for kv in k.split(",") if kv))][:1]
    return [(h["model"], h.get("x", 0), h.get("y", 0)) for h in hit]


def flat_panel(full):
    """Signs and banners on a side of a block: a thin board with the matching planks or wool."""
    n, _, rest = full.partition("["); f = dict(kv.split("=") for kv in rest.rstrip("]").split(",") if kv).get("facing", "north")
    if n.endswith("_wall_sign"): lo, hi, tex = [0, 4.5, 14.25], [16, 12.5, 15.75], n[:-10] + "_planks"
    elif n.endswith("_wall_banner"): lo, hi, tex = [1, -16, 14], [15, 13, 15], n[:-12] + "_wool"
    else: return None
    q = {"north": 0, "east": 90, "south": 180, "west": 270}[f]; a, b = turn(lo, 0, q), turn(hi, 0, q)
    return [min(p) for p in zip(a, b)], [max(p) for p in zip(a, b)], "minecraft:block/" + tex


def convert(blocks, name, front):
    """front: the side the nose is on. The nose ends up south (+z), the way an entity with yaw 0 looks."""
    q = {"south": 0, "west": 270, "north": 180, "east": 90}[front]
    lo = [min(p[i] for p in blocks) for i in range(3)]; hi = [max(p[i] for p in blocks) + 1 for i in range(3)]; mid = [(a + b) / 2 for a, b in zip(lo, hi)]
    k = 46 / max(b - a for a, b in zip(lo, hi)); keys, els, skipped = {}, [], set()
    solid = lambda p: (n := blocks.get(p)) and ("[" not in n or "type=double" in n) and "glass" not in n and "carpet" not in n

    def place(p, v):                                           # block pixels to model units
        w = [p[i] + v[i] / 16 - mid[i] for i in range(3)]
        for _ in range(q // 90): w = [-w[2], w[1], w[0]]
        return [round(c * k + 8, 3) for c in w]

    def spin(f):
        v = FACE[f]
        for _ in range(q // 90): v = (-v[2], v[1], v[0])
        return NAME[v]

    def add(p, a, b, faces):
        faces = {f: t for f, t in faces.items() if not solid(tuple(p[i] + FACE[f][i] for i in range(3))) or not flush(a, b, f)}
        if not faces: return
        u, v = place(p, a), place(p, b)
        out = {}
        for f, (tex, uv) in faces.items(): out[spin(f)] = {"uv": [round(c, 2) for c in uv], "texture": "#" + keys.setdefault(tex, f"t{len(keys)}")}
        els.append({"from": [min(c) for c in zip(u, v)], "to": [max(c) for c in zip(u, v)], "faces": out})

    for p, full in blocks.items():
        board = flat_panel(full)
        if board:
            a, b, tex = board; add(p, a, b, {f: (tex, (0, 0, 16, 16)) for f in FACE}); continue
        parts = shape(full)
        if not parts: skipped.add(full)
        for m, rx, ry in parts:
            tex, el = model(m)
            def look(t):
                while t.startswith("#"): t = tex[t[1:]] if isinstance(tex[t[1:]], str) else tex[t[1:]]["sprite"]
                return t if ":" in t else "minecraft:" + t
            for e in el or []:
                a, b = turn(e["from"], rx, ry), turn(e["to"], rx, ry); a, b = [min(c) for c in zip(a, b)], [max(c) for c in zip(a, b)]; faces = {}
                for f, d in e["faces"].items():
                    x0, y0, z0 = e["from"]; x1, y1, z1 = e["to"]
                    uv = d.get("uv") or {"up": (x0, z0, x1, z1), "down": (x0, 16 - z1, x1, 16 - z0), "north": (16 - x1, 16 - y1, 16 - x0, 16 - y0), "south": (x0, 16 - y1, x1, 16 - y0),
                                         "west": (z0, 16 - y1, z1, 16 - y0), "east": (16 - z1, 16 - y1, 16 - z0, 16 - y0)}[f]
                    v = turn([8 + c for c in FACE[f]], rx, ry); faces[NAME[tuple(round(c - 8) for c in v)]] = (look(d["texture"]), uv)
                add(p, a, b, faces)
    tex = {v: k2 for k2, v in keys.items()}; tex["particle"] = next(iter(keys))
    for rel, obj in ((f"models/item/ship_{name}", {"textures": tex, "elements": els, "display": {"gui": {"rotation": [25, 215, 0], "scale": [.34, .34, .34]}, "ground": {"scale": [.25, .25, .25]}, "firstperson_righthand": {"rotation": [0, 160, 0], "scale": [.2, .2, .2]}, "thirdperson_righthand": {"rotation": [0, 180, 0], "translation": [0, 3, 0], "scale": [.25, .25, .25]}}}),
                     (f"items/ship_{name}", {"model": {"type": "minecraft:model", "model": f"mythos:item/ship_{name}"}})):
        with open(os.path.join(OUT, rel + ".json"), "w") as f: json.dump(obj, f, separators=(",", ":"))
    print(name, "blocks", len(blocks), "size", [b - a for a, b in zip(lo, hi)], "elements", len(els), "units a block", round(k, 3), "not drawn", sorted(skipped)[:5])


def flush(a, b, f):
    i = [n for n, c in enumerate(FACE[f]) if c][0]
    return (b[i] >= 16) if sum(FACE[f]) > 0 else (a[i] <= 0)


if __name__ == "__main__":
    x = read(os.path.join(HERE, "ships/xwing.schem")); t = read(os.path.join(HERE, "ships/tie_pack.schematic"))
    convert({p: n for p, n in x.items() if p[0] < 27}, "xwing_open", "north")
    convert({p: n for p, n in x.items() if p[0] >= 27}, "xwing", "north")
    convert({p: n for p, n in t.items() if p[2] >= 50}, "tie", "east")
    convert({p: n for p, n in t.items() if p[2] < 28}, "tie_interceptor", "east")
