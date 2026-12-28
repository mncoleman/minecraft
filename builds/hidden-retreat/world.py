"""Local copy of Hidden Retreat to design against: a voxel canvas, a preview
renderer that uses the real block models, and the diff that gets built.

The heavy files (terrain copy, block assets, state list) stay in SCRATCH, not in git.
Coordinates everywhere are absolute world coordinates.
"""
import ctypes, json, math, os, pickle, sys
import numpy as np
from PIL import Image

SCRATCH = os.environ.get("HR_SCRATCH", "/private/tmp/claude-501/s/071889072140/scratchpad")
AS = SCRATCH + "/assets/assets/minecraft/"
X0, Y0, Z0, NX, NY, NZ = -256, 40, -256, 640, 240, 640
_rep = SCRATCH + "/rep/out/reports/blocks.json"
REPORT = json.load(open(_rep)) if os.path.exists(_rep) else None


def parse(s):
    s = s.replace("minecraft:", "")
    if "[" not in s:
        return s, {}
    n, p = s[:-1].split("[")
    return n, dict(q.split("=") for q in p.split(","))


_defaults = {}


def defaults(n):
    if n not in _defaults:
        d = {}
        if REPORT:
            b = REPORT.get("minecraft:" + n)
            if b is None:
                raise KeyError(f"no such block: {n}")
            d = dict(next(s for s in b["states"] if s.get("default")).get("properties", {}))
        _defaults[n] = d
    return _defaults[n]


def norm(s):
    """Full state string with defaults filled in; raises on bad names or values."""
    n, p = parse(s)
    d = dict(defaults(n))
    if REPORT:
        props = REPORT["minecraft:" + n].get("properties", {})
        for k, v in p.items():
            if k not in props or v not in props[k]:
                raise ValueError(f"bad state {s}: {k}={v}")
    d.update(p)
    return n + ("[" + ",".join(f"{k}={d[k]}" for k in sorted(d)) + "]" if d else "")


class World:
    def __init__(self):
        A = np.load(SCRATCH + "/A.npy")
        names = pickle.load(open(SCRATCH + "/names.pkl", "rb"))
        self.names, self.ix = [], {}
        remap = np.zeros(len(names), np.uint16)
        for i, n in enumerate(names):
            remap[i] = self.id(n)
        self.g = np.zeros((NX, NY, NZ), np.uint16)
        self.g[:, :A.shape[1], :] = remap[A]
        self.orig = self.g.copy()
        self._cache = {}

    def id(self, s):
        if s in self.ix:
            return self.ix[s]
        f = norm(s)
        if f not in self.ix:
            self.ix[f] = len(self.names)
            self.names.append(f)
        self.ix[s] = self.ix[f]
        return self.ix[f]

    def inside(self, x, y, z):
        return X0 <= x < X0 + NX and Y0 <= y < Y0 + NY and Z0 <= z < Z0 + NZ

    def set(self, x, y, z, s):
        assert self.inside(x, y, z), (x, y, z)
        self.g[x - X0, y - Y0, z - Z0] = self.id(s)

    def get(self, x, y, z):
        return self.names[self.g[x - X0, y - Y0, z - Z0]]

    def name(self, x, y, z):
        return self.get(x, y, z).split("[")[0]

    def orig_name(self, x, y, z):
        return self.names[self.orig[x - X0, y - Y0, z - Z0]].split("[")[0]

    def fill(self, a, b, s, only=None):
        x0, x1 = sorted((a[0], b[0])); y0, y1 = sorted((a[1], b[1])); z0, z1 = sorted((a[2], b[2]))
        i = self.id(s)
        self.g[x0 - X0:x1 - X0 + 1, y0 - Y0:y1 - Y0 + 1, z0 - Z0:z1 - Z0 + 1] = i

    def mask(self, pred):
        """bool table over state ids, for vectorised tests"""
        return np.array([bool(pred(*parse(n))) for n in self.names])


# --- block models ---------------------------------------------------------------------
class El(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_float * 3), ("hi", ctypes.c_float * 3), ("m", ctypes.c_float * 9), ("t", ctypes.c_float * 3),
                ("uv", (ctypes.c_float * 4) * 6), ("tex", ctypes.c_int * 6), ("rot", ctypes.c_int * 6), ("tint", ctypes.c_int * 6),
                ("shade", ctypes.c_int)]


FACES = ["west", "east", "down", "up", "north", "south"]
TEX, TEXA, _mc, _bs = {}, [], {}, {}


def tex(n):
    n = n.replace("minecraft:", "")
    if n not in TEX:
        p = AS + "textures/" + n + ".png"
        if not os.path.exists(p):
            a = np.zeros((16, 16, 4), np.uint8); a[...] = (255, 0, 255, 255)
        else:
            im = Image.open(p).convert("RGBA"); w = im.width
            a = np.array(im.crop((0, 0, w, min(w, im.height))).resize((16, 16), 0))
        TEX[n] = len(TEXA); TEXA.append(a)
    return TEX[n]


def model(n):
    n = n.replace("minecraft:", "")
    if n in _mc:
        return _mc[n]
    p = AS + "models/" + n + ".json"
    if not os.path.exists(p):
        r = ({}, [])
    else:
        j = json.load(open(p))
        t, e = model(j["parent"]) if "parent" in j else ({}, [])
        t = {**t, **{k: (v["sprite"] if isinstance(v, dict) else v) for k, v in j.get("textures", {}).items()}}
        r = (t, j.get("elements", e))
    _mc[n] = r
    return r


def rmat(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array({"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]], "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])


LEAF = {"oak": 0x77AB2F, "birch": 0x80A755, "spruce": 0x619961, "dark_oak": 0x59AE30, "jungle": 0x59AE30, "acacia": 0x59AE30, "mangrove": 0x59AE30}


def tintof(n):
    if n.endswith("_leaves"):
        return LEAF.get(n[:-7], 0xFFFFFF)
    if "water" in n: return 0x3F76E4
    if n == "lily_pad": return 0x208030
    if n == "redstone_wire": return 0xE01010
    return 0x9CCB58


def boxel(lo, hi, texs, R=np.eye(3), tint=0, shade=1):
    """element from 0..16 box; texs: name or 6 names"""
    if isinstance(texs, str): texs = [texs] * 6
    x0, y0, z0 = lo; x1, y1, z1 = hi
    uv = [[z0, 16 - y1, z1, 16 - y0], [16 - z1, 16 - y1, 16 - z0, 16 - y0], [x0, 16 - z1, x1, 16 - z0], [x0, z0, x1, z1], [16 - x1, 16 - y1, 16 - x0, 16 - y0], [x0, 16 - y1, x1, 16 - y0]]
    return mk(lo, hi, uv, [tex(t) if t else -1 for t in texs], [0] * 6, [tint] * 6, R, None, shade)


def mk(lo, hi, uv, tx, rot, tint, R, er, shade):
    """R: variant rotation local->world about the centre; er: element rotation (matrix, origin/16)"""
    c = np.array([.5, .5, .5])
    M = R.T; t = c - M @ c
    if er is not None:
        E, o = er
        M2 = E.T; t = M2 @ t + (o - M2 @ o); M = M2 @ M
    e = El()
    for i in range(3):
        e.lo[i] = lo[i] / 16; e.hi[i] = hi[i] / 16; e.t[i] = t[i]
        for k in range(3): e.m[i * 3 + k] = M[i, k]
    for f in range(6):
        for k in range(4): e.uv[f][k] = uv[f][k]
        e.tex[f] = tx[f]; e.rot[f] = rot[f]; e.tint[f] = tint[f]
    e.shade = shade
    return e


YR = {"north": 0, "east": 90, "south": 180, "west": 270}


def yrot(d): return rmat("y", -d)


def manual(n, p):
    R = yrot(YR.get(p.get("facing", "north"), 0))
    if n == "water" or n == "bubble_column":
        l = int(p.get("level", 0)); h = 16 if l >= 8 else 14 - l * 1.7
        return [boxel((0, 0, 0), (16, h, 16), "block/water_still", tint=0x3F76E4)]
    if n == "lava": return [boxel((0, 0, 0), (16, 14, 16), "block/lava_still")]
    if n.endswith("_bed"):
        c = "hay_block_top" if n == "straw_bed" else n[:-4] + "_wool"
        r = [boxel((0, 3, 0), (16, 9, 16), "block/" + c, R), boxel((0, 2.9, 0), (16, 5, 16), "block/oak_planks", R)]
        if p.get("part") == "head": r.append(boxel((1, 9, 0.5), (15, 10, 7), "block/white_wool", R))
        return r
    if n.endswith("chest"):
        b = "block/oak_planks" if "copper" not in n else "block/copper_block"
        return [boxel((1, 0, 1), (15, 14, 15), b, R), boxel((7, 7, 0), (9, 11, 1), "block/iron_block", R)]
    if n.endswith("_wall_hanging_sign") or n.endswith("_hanging_sign"):
        w = n.replace("_wall", "").replace("_hanging_sign", "")
        R = R if "facing" in p else yrot(int(p.get("rotation", 0)) * 22.5)
        return [boxel((1, 0, 7), (15, 10, 9), f"block/{w}_planks", R), boxel((0, 14, 6), (16, 16, 10), f"block/{w}_planks", R)]
    if n.endswith("_wall_sign"): return [boxel((0, 4.5, 14), (16, 12.5, 16), f"block/{n[:-10]}_planks", R)]
    if n.endswith("_sign"):
        R = yrot(int(p.get("rotation", 0)) * 22.5)
        return [boxel((0, 8, 7), (16, 16, 9), f"block/{n[:-5]}_planks", R), boxel((7, 0, 7), (9, 8, 9), f"block/{n[:-5]}_planks", R)]
    if n.endswith("_wall_banner"): return [boxel((1, -14, 14), (15, 15, 15), f"block/{n[:-12]}_wool", R)]
    if n.endswith("_banner"): return [boxel((1, 1, 7.5), (15, 28, 8.5), f"block/{n[:-7]}_wool", yrot(int(p.get("rotation", 0)) * 22.5))]
    if n.endswith("shulker_box"): return [boxel((0, 0, 0), (16, 16, 16), "block/" + n)]
    if n == "decorated_pot": return [boxel((1, 0, 1), (15, 16, 15), "block/terracotta"), boxel((4, 16, 4), (12, 20, 12), "block/terracotta")]
    if n.endswith(("_head", "_skull")): return [boxel((4, 0, 4), (12, 8, 12), "block/bone_block_side")]
    if n.endswith("golem_statue"): return [boxel((4, 0, 4), (12, 14, 12), "block/copper_block", R)]
    if n == "conduit": return [boxel((5, 5, 5), (11, 11, 11), "block/conduit")]
    if n == "bell": return [boxel((5, 4, 5), (11, 13, 11), "block/gold_block")]
    if n == "end_gateway": return [boxel((0, 0, 0), (16, 16, 16), "block/obsidian")]
    return None


def when(w, p):
    if "OR" in w: return any(when(q, p) for q in w["OR"])
    if "AND" in w: return all(when(q, p) for q in w["AND"])
    return all(str(p.get(k)) in str(v).lower().split("|") for k, v in w.items())


SKIP = {"air", "cave_air", "void_air", "light", "barrier", "structure_void", "moving_piston"}


def elements(state):
    n, p = parse(state)
    if n in SKIP: return []
    m = manual(n, p)
    if m is not None: return m
    if n not in _bs: _bs[n] = json.load(open(AS + "blockstates/" + n + ".json"))
    j = _bs[n]; ap = []
    if "variants" in j:
        for k, v in j["variants"].items():
            if k == "" or all(p.get(q.split("=")[0]) == q.split("=")[1] for q in k.split(",")):
                ap.append(v[0] if isinstance(v, list) else v); break
    else:
        for q in j["multipart"]:
            if "when" not in q or when(q["when"], p):
                a = q["apply"]; ap.append(a[0] if isinstance(a, list) else a)
    out = []
    for a in ap:
        t, els = model(a["model"])
        R = rmat("y", -a.get("y", 0)) @ rmat("x", -a.get("x", 0))
        for e in els:
            lo, hi = e["from"], e["to"]
            b = boxel(lo, hi, [None] * 6)
            uv = [list(b.uv[f]) for f in range(6)]; tx = [-1] * 6; rot = [0] * 6; tn = [0] * 6
            for f, fn in enumerate(FACES):
                q = e.get("faces", {}).get(fn)
                if not q: continue
                r = q["texture"]
                for _ in range(8):
                    if r.lstrip("#") in t and (r.startswith("#") or r in t): r = t[r.lstrip("#")]
                    else: break
                tx[f] = tex(r)
                if "uv" in q: uv[f] = q["uv"]
                rot[f] = q.get("rotation", 0) // 90
                if "tintindex" in q: tn[f] = tintof(n)
            er = None
            if "rotation" in e:
                r = e["rotation"]; o = np.array(r["origin"]) / 16
                if "axis" in r: E = rmat(r["axis"], r["angle"])
                else: E = rmat("z", r.get("z", 0)) @ rmat("y", r.get("y", 0)) @ rmat("x", r.get("x", 0))
                er = (E, o)
            sh = 0 if (er is not None and not n.endswith(("lantern", "chain"))) or not e.get("shade", True) else 1
            out.append(mk(lo, hi, uv, tx, rot, tn, R, er, sh))
    return out


EMIT = {"lantern": 15, "sea_lantern": 15, "glowstone": 15, "shroomlight": 15, "ochre_froglight": 15, "verdant_froglight": 15, "pearlescent_froglight": 15,
        "torch": 14, "wall_torch": 14, "soul_lantern": 10, "soul_torch": 10, "end_rod": 14, "lava": 15, "fire": 15, "copper_lantern": 15, "waxed_copper_lantern": 15,
        "conduit": 15, "beacon": 15, "jack_o_lantern": 15, "glow_lichen": 7, "crying_obsidian": 10, "copper_torch": 14, "copper_wall_torch": 14, "enchanting_table": 7,
        "amethyst_cluster": 5, "firefly_bush": 2, "magma_block": 3}


def emit(n, p):
    if n == "light": return int(p.get("level", 15))
    if n.endswith("lantern") and "jack" not in n and n != "soul_lantern": return 15
    if n in ("campfire", "soul_campfire"): return (15 if n == "campfire" else 10) if p.get("lit") == "true" else 0
    if n.endswith("candle"): return 3 * int(p.get("candles", 1)) if p.get("lit") == "true" else 0
    if n.endswith("copper_bulb"): return ({"o": 4, "w": 8, "e": 12}.get(n.replace("waxed_", "")[0], 15)) if p.get("lit") == "true" else 0
    if n == "redstone_lamp": return 15 if p.get("lit") == "true" else 0
    if n == "respawn_anchor": return [0, 3, 7, 11, 15][int(p.get("charges", 0))]
    if n == "sea_pickle": return 3 + 3 * int(p.get("pickles", 1)) if p.get("waterlogged") == "true" else 0
    if n == "cave_vines" or n == "cave_vines_plant": return 14 if p.get("berries") == "true" else 0
    if n in ("furnace", "smoker", "blast_furnace"): return 13 if p.get("lit") == "true" else 0
    return EMIT.get(n, 0)


NOTFULL = ("_stairs", "_slab", "_fence", "_wall", "_pane", "_door", "_trapdoor", "_gate", "_leaves", "_carpet", "_sign", "_banner", "_bed", "lantern", "chain", "candle", "_button", "_plate", "_rod",
           "_shelf", "_petals", "_bars", "glass", "chest", "_head", "torch", "_sapling", "_bush", "_statue", "_cluster", "_bud", "_grate", "_tulip", "_moss", "vine", "_fern", "_grass", "_wire", "_anvil", "_rail")


def opaque(n):
    if n in SKIP or n in ("water", "lava") or n.startswith("potted_"): return False
    if n in ("sea_lantern", "redstone_lamp", "smooth_stone", "bookshelf", "chiseled_bookshelf"): return True
    if n.endswith(NOTFULL): return False
    els = elements(norm(n))
    return len(els) == 1 and list(els[0].lo) == [0, 0, 0] and list(els[0].hi) == [1, 1, 1] or n in ("grass_block",) or n.endswith(("_log", "_wood", "_planks"))


_lib = ctypes.CDLL(SCRATCH + "/render.dylib")
assert _lib.elsize() == ctypes.sizeof(El)
_tab = {}


def tables(w):
    if _tab.get("n") == len(w.names): return _tab
    els, start, full = [], [0], []
    for s in w.names:
        n, p = parse(s)
        try: e = elements(s)
        except Exception as ex:
            print("model?", s, ex); e = []
        els += e; start.append(len(els))
        f = 0
        if n in ("water", "light") or "glass" in n: f = 2
        elif emit(n, p) >= 10 and n not in ("campfire", "soul_campfire", "beacon"): f = 3
        full.append(f)
    _tab.update(n=len(w.names), el=(El * len(els))(*els), start=np.array(start, np.int32), full=np.array(full, np.int32),
                emit=np.array([emit(*parse(s)) for s in w.names], np.uint8), op=np.array([opaque(parse(s)[0]) for s in w.names], np.uint8))
    return _tab


def _p(a): return a.ctypes.data_as(ctypes.c_void_p)


def shot(w, eye, look, path, W=1100, H=720, fov=75, shadow=True, lit=False, ortho=0, box=None, cut_y=None):
    """Render from eye towards look (absolute coordinates). box=(x0,y0,z0,x1,y1,z1) crops the grid
    (needed with lit=True, which floods block light); cut_y hides everything above a level."""
    t = tables(w)
    if box is None: box = (X0, Y0, Z0, X0 + NX - 1, Y0 + NY - 1, Z0 + NZ - 1)
    g = np.ascontiguousarray(w.g[box[0] - X0:box[3] - X0 + 1, box[1] - Y0:box[4] - Y0 + 1, box[2] - Z0:box[5] - Z0 + 1])
    if cut_y is not None:
        g = g.copy(); g[:, cut_y - box[1] + 1:, :] = 0
    o = np.array(eye, float) - np.array(box[:3]); f = np.array(look, float) - np.array(eye, float); f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0]); r = r / np.linalg.norm(r) if np.linalg.norm(r) > 1e-6 else np.array([1., 0, 0]); u = np.cross(r, f)
    if ortho and abs(f[1]) > .999: r = np.array([1., 0, 0]); u = np.array([0, 0, -1.])
    cam = np.concatenate([o, f, r, u]).astype(np.float32)
    L = None
    if lit:
        L = np.zeros(g.shape, np.uint8); _lib.light(_p(g), *g.shape, _p(t["emit"]), _p(t["op"]), _p(L))
    tx = np.array(TEXA, np.uint8); out = np.zeros((H, W, 3), np.uint8)
    _lib.render(_p(g), *g.shape, t["el"], _p(t["start"]), _p(t["full"]), _p(tx), W, H, _p(cam), ctypes.c_float(math.tan(math.radians(fov / 2))), 1 if ortho else 0, ctypes.c_float(ortho or 1), int(shadow), _p(L) if lit else None, _p(out))
    Image.fromarray(out).save(path)
    return path


def plan(w, box, path, px=8, cut_y=None, lit=False):
    """Straight-down picture of a box, north up."""
    x0, y0, z0, x1, y1, z1 = box
    cx, cz = (x0 + x1 + 1) / 2, (z0 + z1 + 1) / 2
    return shot(w, (cx, y1 + 0.99, cz), (cx, y0, cz), path, W=(x1 - x0 + 1) * px, H=(z1 - z0 + 1) * px, ortho=(x1 - x0 + 1) / 2, shadow=not lit, lit=lit, box=box, cut_y=cut_y)
