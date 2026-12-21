"""Shadewing: an original night dragon for BetterModel (Blockbench .bbmodel).

Our own design (not a copy of any film character): sleek and dark slate-blue,
a paler belly, teal eyes, swept-back horn frills, broad bat wings in two
jointed sections, a long tail ending in twin fins, and a riding saddle.

Bones (Blockbench groups), pivots in pixels (16 px = 1 block), facing -Z:
  b_body (hitbox) > p_seat (saddle seat), neck > head > jaw, tail1..tail4,
  leg_fl/fr/bl/br, wing_l > wing_l_outer, wing_r > wing_r_outer, sp_pillion (harness passenger seat).
Animations: idle (auto), walk (auto), fly (wing beats), glide (spread, soaring), sit.

    python3 models/shadewing.py   -> models/shadewing.bbmodel + models/shadewing_preview.png
"""
import base64, io, json, math, os, random, uuid
from PIL import Image, ImageDraw

OUT = os.path.dirname(os.path.abspath(__file__))
RNG = random.Random(7)
U = lambda: str(uuid.UUID(int=RNG.getrandbits(128)))

# --- texture: 64x64 swatches with a scale pattern -----------------------------------
# `python3 models/shadewing.py emberwing` builds the red fire dragon from the same body.
import sys
NAME = sys.argv[1] if len(sys.argv) > 1 else "shadewing"
SW = {  # name: (x, y, base colour)
    "hide": (0, 0, (44, 52, 70)), "belly": (8, 0, (78, 90, 108)), "membrane": (16, 0, (36, 42, 60)),
    "eye": (24, 0, (70, 230, 205)), "horn": (32, 0, (28, 32, 44)), "saddle": (40, 0, (110, 72, 40)),
    "claw": (48, 0, (190, 190, 180)), "mouth": (56, 0, (120, 40, 50)), "fin": (0, 8, (52, 64, 86)),
    "strap": (8, 8, (70, 46, 26)), "spine": (16, 8, (30, 36, 50)),
}
if NAME == "emberwing":  # crimson hide, amber belly, bone horns, gold eyes
    for k, c in {"hide": (140, 34, 26), "belly": (214, 138, 58), "membrane": (110, 26, 22), "eye": (255, 204, 40),
                 "horn": (222, 204, 166), "fin": (196, 72, 30), "spine": (90, 20, 16), "mouth": (255, 120, 30),
                 "saddle": (60, 40, 30)}.items():
        SW[k] = SW[k][:2] + (c,)
tex = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
for name, (sx, sy, c) in SW.items():
    for i in range(8):
        for j in range(8):
            v = RNG.randint(-7, 7)
            if name in ("hide", "fin", "membrane") and (i + 2 * j) % 5 == 0:
                v -= 8                                   # a faint scale pattern
            tex.putpixel((sx + i, sy + j), tuple(max(0, min(255, k + v)) for k in c) + (255,))
buf = io.BytesIO(); tex.save(buf, "PNG")
TEX_SRC = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

elements, outliner = [], []


def uv(name):
    x, y, _ = SW[name]
    return [x + 1, y + 1, x + 7, y + 7]


def cube(name, frm, to, mat, rot=None, origin=None, faces=None):
    e = {"name": name, "type": "cube", "uuid": U(), "from": list(frm), "to": list(to), "autouv": 0,
         "origin": list(origin or [(frm[i] + to[i]) / 2 for i in range(3)]), "box_uv": False,
         "visibility": True, "export": True,
         "faces": {f: {"uv": uv((faces or {}).get(f, mat)), "texture": 0} for f in ("north", "east", "south", "west", "up", "down")}}
    if rot:
        e["rotation"] = list(rot)
    elements.append(e)
    return e["uuid"]


def group(name, origin, children, rot=None):
    g = {"name": name, "uuid": U(), "origin": list(origin), "rotation": list(rot or [0, 0, 0]), "visibility": True, "isOpen": True,
         "children": children}
    return g


# --- the body --------------------------------------------------------------------------
belly = {"down": "belly"}
torso = [
    cube("torso", (-6, 13, -12), (6, 25, 14), "hide", faces=belly),
    cube("chest", (-5, 14, -18), (5, 24, -12), "hide", faces=belly),
    cube("hips", (-5, 14, 14), (5, 22, 18), "hide", faces=belly),
    cube("saddle", (-4.5, 25, -6), (4.5, 26.5, 4), "saddle"),
    cube("saddle_back", (-3.5, 26.5, 3), (3.5, 28, 4.5), "saddle"),
    cube("strap", (-6.2, 15, -2), (6.2, 25.2, 0), "strap"),
]
for k, z in enumerate(range(-16, 14, 5)):                    # dorsal spines down the back
    if -7 <= z <= 5:
        continue                                            # leave room for the saddle
    torso.append(cube(f"spine_{k}", (-0.5, 25, z), (0.5, 27.5 - (k % 2), z + 2), "spine"))

seat = group("p_seat", (0, 27, -1), [])

# neck, head and jaw (the head looks forward and a little down)
jaw = group("jaw", (0, 23, -31), [
    cube("jaw", (-3, 20, -43), (3, 23, -31), "hide", faces={"up": "mouth"}),
    cube("teeth_l", (2.4, 22.5, -42), (2.9, 23.5, -34), "claw"), cube("teeth_r", (-2.9, 22.5, -42), (-2.4, 23.5, -34), "claw"),
])
head = group("head", (0, 25, -28), [
    cube("skull", (-5, 22.5, -38), (5, 31, -27), "hide"),
    cube("brow", (-5.5, 29, -37), (5.5, 31.5, -32), "horn"),
    cube("snout", (-3.5, 23, -45), (3.5, 28, -38), "hide", faces={"down": "mouth"}),
    cube("nostril_l", (1, 27, -45.2), (2.5, 27.6, -44), "horn"), cube("nostril_r", (-2.5, 27, -45.2), (-1, 27.6, -44), "horn"),
    cube("eye_l", (4.9, 27, -36), (5.4, 29, -33), "eye"), cube("eye_r", (-5.4, 27, -36), (-4.9, 29, -33), "eye"),
    cube("frill_l", (3, 29.5, -30), (4.2, 30.7, -20), "horn", rot=(18, 14, 0), origin=(3.5, 30, -28)),
    cube("frill_r", (-4.2, 29.5, -30), (-3, 30.7, -20), "horn", rot=(18, -14, 0), origin=(-3.5, 30, -28)),
    cube("frill_l2", (4.6, 26, -30), (5.4, 27, -23), "horn", rot=(10, 22, 0), origin=(5, 26.5, -29)),
    cube("frill_r2", (-5.4, 26, -30), (-4.6, 27, -23), "horn", rot=(10, -22, 0), origin=(-5, 26.5, -29)),
    jaw,
], rot=(-8, 0, 0))
neck = group("neck", (0, 21, -17), [
    cube("neck", (-3.5, 18, -29), (3.5, 26, -16), "hide", faces=belly),
    cube("neck_spine", (-0.5, 26, -26), (0.5, 27.5, -19), "spine"),
    head,
], rot=(12, 0, 0))

# tail: four segments, twin fins at the end
fins = [cube("fin_l", (1, 16.6, 50), (11, 17.4, 60), "fin", rot=(0, -18, 0), origin=(1, 17, 52)),
        cube("fin_r", (-11, 16.6, 50), (-1, 17.4, 60), "fin", rot=(0, 18, 0), origin=(-1, 17, 52)),
        cube("fin_tip", (-0.4, 17, 54), (0.4, 21, 60), "fin")]
tail4 = group("tail4", (0, 17, 48), [cube("tail4", (-1.2, 16, 48), (1.2, 18.4, 61), "hide")] + fins)
tail3 = group("tail3", (0, 18, 37), [cube("tail3", (-2, 16, 37), (2, 19.5, 49), "hide", faces=belly),
                                    cube("tspine3", (-0.4, 19.5, 40), (0.4, 21, 46), "spine"), tail4])
tail2 = group("tail2", (0, 19, 26), [cube("tail2", (-3, 16, 26), (3, 21, 38), "hide", faces=belly),
                                    cube("side_fin_l", (3, 18, 30), (7, 18.6, 36), "fin"), cube("side_fin_r", (-7, 18, 30), (-3, 18.6, 36), "fin"),
                                    tail3])
tail1 = group("tail1", (0, 20, 16), [cube("tail1", (-4, 16, 16), (4, 22, 27), "hide", faces=belly), tail2], rot=(-4, 0, 0))


def leg(name, x, z, thick, front):
    s = 1 if x > 0 else -1
    x0, x1 = sorted((x - s * thick / 2, x + s * thick / 2))
    return group(name, (x, 16, z), [
        cube(name + "_upper", (x0, 6, z - 2.5), (x1, 17, z + 2.5), "hide"),
        cube(name + "_foot", (x0 - 0.5, 0, z - 4.5), (x1 + 0.5, 3, z + 2.5), "hide"),
        cube(name + "_shin", (x0 + 0.3, 2.5, z - 2), (x1 - 0.3, 7, z + 1.5), "hide"),
        cube(name + "_claws", (x0 - 0.3, 0, z - 5.5), (x1 + 0.3, 1.2, z - 4.4), "claw"),
    ])


legs = [leg("leg_fl", 5, -9, 3.5, True), leg("leg_fr", -5, -9, 3.5, True), leg("leg_bl", 5.5, 11, 4.5, False), leg("leg_br", -5.5, 11, 4.5, False)]


def wing(side):
    s = 1 if side == "l" else -1
    X = lambda a, b: tuple(sorted((s * a, s * b)))
    def c(n, a, b, y0, y1, z0, z1, mat):
        xa, xb = X(a, b)
        return cube(f"wing_{side}_{n}", (xa, y0, z0), (xb, y1, z1), mat)
    outer = group(f"wing_{side}_outer", (s * 24, 24, -4), [
        c("forearm", 24, 46, 23, 24.6, -5.5, -3.5, "horn"),
        c("mem_o1", 24, 36, 23.6, 24.2, -3.5, 12, "membrane"),
        c("mem_o2", 36, 44, 23.6, 24.2, -3.5, 7, "membrane"),
        c("mem_o3", 44, 48, 23.6, 24.2, -4, 1, "membrane"),
        c("finger1", 30, 31, 23.4, 24.4, -3.5, 12, "horn"),
        c("finger2", 39, 40, 23.4, 24.4, -3.5, 7, "horn"),
        c("claw", 46, 48, 23, 24.8, -6.5, -4.5, "claw"),
    ])
    return group(f"wing_{side}", (s * 6, 24, -4), [
        c("arm", 6, 24, 23, 25, -6, -3, "horn"),
        c("mem_i", 6, 24, 23.6, 24.2, -3, 14, "membrane"),
        c("finger0", 15, 16, 23.4, 24.4, -3, 14, "horn"),
        outer,
    ])


body = group("b_body", (0, 16, 0), torso + [seat, neck, tail1] + legs + [wing("l"), wing("r")])
outliner = [body]

# --- animations ----------------------------------------------------------------------------
def kf(channel, t, x, y, z, interp="catmullrom"):
    return {"channel": channel, "data_points": [{"x": str(x), "y": str(y), "z": str(z)}], "uuid": U(), "time": t,
            "color": -1, "interpolation": interp}


def anim(name, length, tracks):
    animators = {}
    for bone, keys in tracks.items():
        g = find(bone)
        animators[g["uuid"]] = {"name": bone, "type": "bone", "keyframes": keys}
    return {"uuid": U(), "name": name, "loop": "loop", "override": False, "length": length, "snapping": 24, "animators": animators}


def find(name, node=None):
    for g in ([body] if node is None else node["children"]):
        if isinstance(g, dict):
            if g["name"] == name:
                return g
            r = find(name, g)
            if r:
                return r
    return None


def cyc(channel, length, axis_vals, n=8):
    """A smooth loop: axis_vals(phase) -> (x, y, z) sampled n times over the length."""
    return [kf(channel, round(length * i / n, 4), *axis_vals(2 * math.pi * i / n)) for i in range(n + 1)]


fold = lambda s: (lambda p: (0, s * 25, s * (62 + 3 * math.sin(p))))          # wings folded along the sides
fold_o = lambda s: (lambda p: (0, s * -150, 0))
animations = [
    anim("idle", 3.0, {
        "b_body": cyc("position", 3.0, lambda p: (0, 0.35 * math.sin(p), 0)),
        "neck": cyc("rotation", 3.0, lambda p: (3 * math.sin(p + 1), 4 * math.sin(p / 2), 0)),
        "tail1": cyc("rotation", 3.0, lambda p: (0, 8 * math.sin(p), 0)),
        "tail2": cyc("rotation", 3.0, lambda p: (0, 10 * math.sin(p - 0.8), 0)),
        "tail3": cyc("rotation", 3.0, lambda p: (0, 12 * math.sin(p - 1.6), 0)),
        "wing_l": cyc("rotation", 3.0, fold(1)), "wing_r": cyc("rotation", 3.0, fold(-1)),
        "wing_l_outer": cyc("rotation", 3.0, fold_o(1)), "wing_r_outer": cyc("rotation", 3.0, fold_o(-1)),
    }),
    anim("walk", 1.0, {
        "leg_fl": cyc("rotation", 1.0, lambda p: (28 * math.sin(p), 0, 0)), "leg_br": cyc("rotation", 1.0, lambda p: (28 * math.sin(p), 0, 0)),
        "leg_fr": cyc("rotation", 1.0, lambda p: (-28 * math.sin(p), 0, 0)), "leg_bl": cyc("rotation", 1.0, lambda p: (-28 * math.sin(p), 0, 0)),
        "b_body": cyc("position", 1.0, lambda p: (0, 0.5 * abs(math.sin(p)), 0)),
        "neck": cyc("rotation", 1.0, lambda p: (4 * math.sin(2 * p), 0, 0)),
        "tail1": cyc("rotation", 1.0, lambda p: (0, 10 * math.sin(p), 0)), "tail2": cyc("rotation", 1.0, lambda p: (0, 12 * math.sin(p - 1), 0)),
        "wing_l": cyc("rotation", 1.0, fold(1)), "wing_r": cyc("rotation", 1.0, fold(-1)),
        "wing_l_outer": cyc("rotation", 1.0, fold_o(1)), "wing_r_outer": cyc("rotation", 1.0, fold_o(-1)),
    }),
    anim("fly", 0.9, {
        # a full wing beat: the inner wing sweeps down then up, the outer section trails it
        "wing_l": cyc("rotation", 0.9, lambda p: (0, 0, 38 * math.sin(p)), 12),
        "wing_r": cyc("rotation", 0.9, lambda p: (0, 0, -38 * math.sin(p)), 12),
        "wing_l_outer": cyc("rotation", 0.9, lambda p: (0, 0, 26 * math.sin(p - 0.9)), 12),
        "wing_r_outer": cyc("rotation", 0.9, lambda p: (0, 0, -26 * math.sin(p - 0.9)), 12),
        "b_body": cyc("position", 0.9, lambda p: (0, -1.2 * math.sin(p), 0), 12),
        "leg_fl": cyc("rotation", 0.9, lambda p: (55, 0, 0), 2), "leg_fr": cyc("rotation", 0.9, lambda p: (55, 0, 0), 2),
        "leg_bl": cyc("rotation", 0.9, lambda p: (65, 0, 0), 2), "leg_br": cyc("rotation", 0.9, lambda p: (65, 0, 0), 2),
        "tail1": cyc("rotation", 0.9, lambda p: (4 * math.sin(p), 0, 0), 12), "tail2": cyc("rotation", 0.9, lambda p: (5 * math.sin(p - 0.8), 0, 0), 12),
        "tail3": cyc("rotation", 0.9, lambda p: (6 * math.sin(p - 1.6), 0, 0), 12),
        "neck": cyc("rotation", 0.9, lambda p: (-6, 0, 0), 2),
    }),
    anim("glide", 2.4, {
        "wing_l": cyc("rotation", 2.4, lambda p: (0, 0, 4 + 3 * math.sin(p))), "wing_r": cyc("rotation", 2.4, lambda p: (0, 0, -4 - 3 * math.sin(p))),
        "wing_l_outer": cyc("rotation", 2.4, lambda p: (0, 0, -6 + 2 * math.sin(p - 1))), "wing_r_outer": cyc("rotation", 2.4, lambda p: (0, 0, 6 - 2 * math.sin(p - 1))),
        "leg_fl": cyc("rotation", 2.4, lambda p: (55, 0, 0), 2), "leg_fr": cyc("rotation", 2.4, lambda p: (55, 0, 0), 2),
        "leg_bl": cyc("rotation", 2.4, lambda p: (65, 0, 0), 2), "leg_br": cyc("rotation", 2.4, lambda p: (65, 0, 0), 2),
        "tail2": cyc("rotation", 2.4, lambda p: (0, 6 * math.sin(p), 0)), "tail3": cyc("rotation", 2.4, lambda p: (0, 9 * math.sin(p - 1), 0)),
        "neck": cyc("rotation", 2.4, lambda p: (-6, 3 * math.sin(p / 2), 0), 4),
    }),
]

model = {
    "meta": {"format_version": "4.10", "model_format": "free", "box_uv": False},
    "name": NAME, "model_identifier": NAME, "visible_box": [4, 3, 1],
    "resolution": {"width": 64, "height": 64},
    "elements": elements, "outliner": outliner,
    "textures": [{"name": NAME + ".png", "id": "0", "uuid": U(), "width": 64, "height": 64, "uv_width": 64, "uv_height": 64,
                  "render_mode": "default", "frame_time": 1, "frame_interpolate": False, "source": TEX_SRC}],
    "animations": animations,
}
# Added later, and made last so every earlier uuid (and so the built pack) stays the same:
# a harness seat behind the saddle (BetterModel sub-seat: a passenger rides along, no steering),
# and a sit pose (body down 4 px, legs folded so the feet stay on the ground, tail curled).
body["children"].append(group("sp_pillion", (0, 26.5, 10), []))
animations.append(anim("sit", 2.0, {
    "b_body": cyc("position", 2.0, lambda p: (0, -4 + 0.2 * math.sin(p), 0)),
    "leg_fl": cyc("rotation", 2.0, lambda p: (-42, 0, 0), 2), "leg_fr": cyc("rotation", 2.0, lambda p: (-42, 0, 0), 2),
    "leg_bl": cyc("rotation", 2.0, lambda p: (42, 0, 0), 2), "leg_br": cyc("rotation", 2.0, lambda p: (42, 0, 0), 2),
    "neck": cyc("rotation", 2.0, lambda p: (6 + 2 * math.sin(p), 0, 0)),
    "tail1": cyc("rotation", 2.0, lambda p: (0, 18, 0), 2), "tail2": cyc("rotation", 2.0, lambda p: (0, 24, 0), 2),
    "tail3": cyc("rotation", 2.0, lambda p: (0, 26 + 3 * math.sin(p), 0)),
    "wing_l": cyc("rotation", 2.0, fold(1)), "wing_r": cyc("rotation", 2.0, fold(-1)),
    "wing_l_outer": cyc("rotation", 2.0, fold_o(1)), "wing_r_outer": cyc("rotation", 2.0, fold_o(-1)),
}))

json.dump(model, open(os.path.join(OUT, NAME + ".bbmodel"), "w"))

# --- preview: top and side silhouettes of the rest pose, for a sanity check ----------------
def boxes(node, acc):
    for ch in node["children"]:
        if isinstance(ch, str):
            acc.append(next(e for e in elements if e["uuid"] == ch))
        else:
            boxes(ch, acc)
    return acc
S = 4
img = Image.new("RGB", (2 * 110 * S, 80 * S), (235, 235, 240))
d = ImageDraw.Draw(img)
for e in boxes(body, []):
    col = tuple(SW[[k for k in SW if uv(k) == e["faces"]["north"]["uv"]][0]][2])
    f, t = e["from"], e["to"]
    d.rectangle([(55 + f[0]) * S, (75 + f[2] - 30) * S, (55 + t[0]) * S, (75 + t[2] - 30) * S], fill=col)          # top view (x, z)
    d.rectangle([(110 + 50 + f[2]) * S, (70 - t[1]) * S, (110 + 50 + t[2]) * S, (70 - f[1]) * S], fill=col)       # side view (z, y)
img.save(os.path.join(OUT, NAME + "_preview.png"))
print(len(elements), "cubes,", len(animations), "animations")
