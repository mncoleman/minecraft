"""The Kestrel, a rescue dropship, for BetterModel (Blockbench .bbmodel): our own model, drawn from scratch.

About 12 blocks long, 13 wide, facing -Z: a matte black stealth jet, one flat arrowhead with a wedge nose,
turned-down wing tips, no tail, and two slit engines sunk in its back. The bay is a real room (thin walls with inside
faces), with eight seats and a ramp hinged at the back.

Bones (pivots in pixels, 16 px = 1 block):
  b_body (hitbox) > hull, cockpit, glass, glow_*, gear_*, ramp,
  b_nose / b_tail (more places to click), p_seat (pilot), sp_bay1..sp_bay8 (passengers).
Animations: fly (loop: gear up), ramp_open (stays open), ramp_close (once).
At rest the gear is down and the ramp is closed.

    python3 models/kestrel.py   -> models/kestrel.bbmodel + models/kestrel_preview.png
"""
import base64, io, json, math, os, random, uuid
from PIL import Image

OUT = os.path.dirname(os.path.abspath(__file__))
RNG = random.Random(2012)
U = lambda: str(uuid.UUID(int=RNG.getrandbits(128)))

# --- textures: 32x32 swatches; glass is its own texture so only it is see-through ----------
SW = {
    "hull": (0, 0, (46, 49, 54)), "light": (32, 0, (62, 66, 72)), "dark": (64, 0, (28, 30, 34)), "black": (96, 0, (14, 15, 18)),
    "floor": (0, 32, (40, 42, 45)), "inner": (32, 32, (56, 59, 64)), "seat": (64, 32, (30, 30, 33)), "strap": (96, 32, (96, 82, 58)),
    "blue": (0, 64, (214, 120, 52)), "white": (32, 64, (224, 214, 190)), "red": (64, 64, (190, 52, 34)), "screen": (96, 64, (120, 74, 28)),
    "metal": (0, 96, (84, 88, 94)), "yellow": (32, 96, (20, 21, 24)),
}
tex = Image.new("RGBA", (128, 128), (0, 0, 0, 255))
for name, (sx, sy, c) in SW.items():
    glow = name in ("blue", "white", "red", "screen")
    for i in range(32):
        for j in range(32):
            v = 0 if glow else RNG.randint(-3, 3)
            if name in ("hull", "light", "dark"):          # panel seams with a lit edge, and rivets
                if i % 16 == 0 or j % 16 == 0: v -= 16
                elif i % 16 == 1 or j % 16 == 1: v += 8
                if i % 16 == 3 and j % 4 == 3: v -= 8
            if name == "floor" and (i + j) % 4 == 0: v += 14
            if name == "inner" and i % 8 == 0: v -= 14
            if name == "yellow" and (i + j) % 8 < 4: v += 44
            if name == "screen" and (j % 4 == 0 or (i * 7 + j * 3) % 11 == 0): v += 70
            tex.putpixel((sx + i, sy + j), tuple(max(0, min(255, k + v)) for k in c) + (255,))
glass = Image.new("RGBA", (16, 16), (26, 30, 34, 130))
for i in range(16):
    for j in range(16):
        if (i - j) % 16 in (3, 4, 7): glass.putpixel((i, j), (70, 78, 84, 130))


def src(img):
    b = io.BytesIO(); img.save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


elements = []
FACES = ("north", "east", "south", "west", "up", "down")


def cube(name, a, b, mat, rot=None, origin=None, faces=None):
    lo = [min(a[i], b[i]) for i in range(3)]; hi = [max(a[i], b[i]) for i in range(3)]
    dx, dy, dz = (hi[i] - lo[i] for i in range(3))
    size = {"north": (dx, dy), "south": (dx, dy), "east": (dz, dy), "west": (dz, dy), "up": (dx, dz), "down": (dx, dz)}
    fs = {}
    for f in FACES:
        m = (faces or {}).get(f, mat)
        w, h = size[f]
        if m == "glass":
            fs[f] = {"uv": [0, 0, 16, 16], "texture": 1}
        else:                                               # same panel size on every face: about 2 px of hull per texel
            x, y, _ = SW[m]
            fs[f] = {"uv": [x, y, x + max(1, min(32, w * .75)), y + max(1, min(32, h * .75))], "texture": 0}
    e = {"name": name, "type": "cube", "uuid": U(), "from": lo, "to": hi, "autouv": 0, "box_uv": False, "visibility": True, "export": True,
         "origin": list(origin or [(lo[i] + hi[i]) / 2 for i in range(3)]), "faces": fs}
    if rot: e["rotation"] = list(rot)
    elements.append(e)
    return e["uuid"]


def clickbox(a, b):
    """BetterModel sizes a bone's click box from its single longest cube, so give it one that spans the space, with no faces."""
    k = cube("clickbox", a, b, "dark")
    for face in elements[-1]["faces"].values(): face["uv"] = [0, 0, 0, 0]; face["texture"] = None
    return k


def group(name, origin, children, rot=None):
    return {"name": name, "uuid": U(), "origin": list(origin), "rotation": list(rot or (0, 0, 0)), "visibility": True, "isOpen": True, "children": children}


def both(fn):                                               # build a part on the left (+x) and mirrored on the right
    return [fn(1), fn(-1)]


# --- cabin: floor, walls, chamfers and roof around a hollow bay (x +-26, y 14..50) -----------
core = [clickbox((-26, 11, -41), (26, 53, 60))]
tail = []
hull = [cube("deck", (-26, 11, -40), (26, 14, 60), "hull", faces={"up": "floor"}),
        cube("roof", (-18, 49, -40), (18, 53, 66), "hull", faces={"down": "inner"}),
        cube("belly", (-20, 9, -78), (20, 11, 52), "dark"),
        # two flat engines sunk in the back, behind one low intake
        cube("intake_hood", (-15, 53, -22), (15, 57, 2), "light"), cube("intake", (-13, 53.4, -24), (13, 56, -22), "black"),
        cube("spine", (-3, 53, 2), (3, 58, 72), "dark"),
        cube("roof_lip", (-18, 50, 66), (18, 53, 80), "dark"),
        cube("bay_stripe", (-25, 14, 57), (25, 14.4, 60), "yellow")]
for s in (1, -1):
    inn = {"west" if s > 0 else "east": "inner"}
    tail.append(cube("tail_cheek", (s * 24, 12, 60), (s * 27.5, 36, 67), "hull", faces=inn))
    hull += [cube("wall", (s * 26, 12, -40), (s * 29, 40, 60), "hull", faces=inn),
             cube("chamfer", (s * 21, 38, -40), (s * 24, 52, 62), "light", rot=(0, 0, s * 38.7), origin=(s * 22.5, 45, 0), faces=inn),
             cube("skirt", (s * 25, 8, -36), (s * 31, 13, 54), "dark"),
             cube("tail_cheek2", (s * 23, 34, 60), (s * 26, 46, 74), "hull", faces=inn),
             cube("rib_f", (s * 24.5, 14, -39), (s * 26, 40, -36), "dark"), cube("rib_m", (s * 24.5, 22, 9), (s * 26, 40, 12), "dark"),
             cube("engine", (s * 3, 53, 2), (s * 17, 58, 70), "hull"), cube("engine_plate", (s * 5, 58, 8), (s * 15, 59, 60), "light"), cube("nozzle", (s * 4, 53.5, 70), (s * 16, 57.5, 77), "black"),
             # shoulder plates running the hull out into the wing
             cube("shoulder", (s * 25, 35, -38), (s * 59, 38, 58), "hull", rot=(0, 0, s * -19), origin=(s * 42, 36.5, 10)),
             # wing tips turned down
             cube("tip", (s * 102, 14, 40), (s * 105, 32, 70), "dark", rot=(0, 0, s * 18), origin=(s * 103, 31, 55))]
    for k in range(8):                                      # an arrowhead wing, thinner towards the tip, with a stepped trailing edge
        x0, x1 = 26 + k * 10, 36 + k * 10
        hull.append(cube("wing", (s * x0, 25 + k * .7, -62 + k * 13.5), (s * x1, 33 - k * .25, (62, 66, 58, 54, 58, 62, 66, 70)[k]), "light" if k in (2, 5) else "hull"))
    hull += [cube("edge", (s * 55, 27, -86), (s * 69, 31.4, 46), "dark", rot=(0, s * 36.5, 0), origin=(s * 66.5, 29, -21)),
             cube("under", (s * 29, 21, -30), (s * 52, 26, 50), "dark")]

# --- seats: two rows facing each other --------------------------------------------------------
seats, bay = [], []
for n, z in enumerate((-24, -5, 22, 41)):
    for s in (1, -1):
        seats += [cube("cushion", (s * 15, 17, z - 7), (s * 25, 20, z + 7), "seat"),
                  cube("back", (s * 23.5, 20, z - 7), (s * 25.6, 36, z + 7), "seat"),
                  cube("strap", (s * 23.2, 21, z - 4), (s * 23.6, 35, z - 2.5), "strap"), cube("strap2", (s * 23.2, 21, z + 2.5), (s * 23.6, 35, z + 4), "strap"),
                  cube("leg", (s * 18, 14, z - 5), (s * 24, 17, z + 5), "dark")]
        bay.append(group(f"sp_bay{len(bay) + 1}", (s * 19, 20, z), []))
seats += [cube("bulk_l", (13, 14, -41), (26, 49, -39.5), "inner"), cube("bulk_r", (-26, 14, -41), (-13, 49, -39.5), "inner")]

# --- cockpit and nose ----------------------------------------------------------------------------
cock = [cube("c_floor", (-24, 11, -84), (24, 14, -40), "hull", faces={"up": "floor"}),
        cube("c_roof", (-18, 49, -58), (18, 52, -40), "hull", faces={"down": "inner"}),
        cube("nose1", (-24, 11, -93), (24, 27, -84), "hull"), cube("nose2", (-22, 11.5, -102), (22, 23, -93), "hull"), cube("nose3", (-19, 12, -110), (19, 19.5, -102), "light"),
        cube("nose4", (-14, 12.5, -116), (14, 16.5, -110), "dark"),
        cube("chin", (-7, 4, -92), (7, 11, -76), "dark"),
        cube("console", (-18, 14, -84), (18, 26, -77), "dark"),
        cube("p_cushion", (-6, 17, -66), (6, 20, -54), "seat"), cube("p_back", (-6, 20, -55), (6, 38, -52), "seat"), cube("p_leg", (-4, 14, -64), (4, 17, -56), "dark"),
        cube("stick", (-1, 14, -73), (1, 24, -71), "black"), cube("yoke", (-5, 23, -73), (5, 25, -71), "black"),
        cube("frame_mid", (-.8, 28.6, -87.5), (.8, 30.4, -54.5), "dark", rot=(-37.6, 0, 0), origin=(0, 40, -71))]
panes = [cube("windshield", (-20, 39.5, -87.4), (20, 40.5, -54.6), "glass", rot=(-37.6, 0, 0), origin=(0, 40, -71))]
cock[-1] = cube("frame_mid", (-.8, 40, -87.4), (.8, 41.4, -54.6), "dark", rot=(-37.6, 0, 0), origin=(0, 40, -71))
for s in (1, -1):
    cock += [cube("c_wall", (s * 23, 12, -84), (s * 26, 30, -40), "hull", faces={"west" if s > 0 else "east": "inner"}),
             cube("post", (s * 19, 40, -87.4), (s * 22, 42, -54.6), "hull", rot=(-37.6, 0, 0), origin=(0, 40, -71)),
             cube("c_chamfer", (s * 21, 44, -58), (s * 24, 51, -40), "light", rot=(0, 0, s * 38.7), origin=(s * 22, 46, 0)),
             cube("gun", (s * 2.5, 6, -106), (s * 4.5, 8, -92), "metal"),
             cube("pod", (s * 58, 20, -6), (s * 66, 27, 26), "dark"), cube("pod_tip", (s * 60, 21.5, -10), (s * 64, 25.5, -6), "metal")]
    panes += [cube("side_glass", (s * 23.6, 30, -60), (s * 24.6, 45, -40), "glass"), cube("side_glass2", (s * 23.6, 30, -72), (s * 24.6, 38, -60), "glass")]

# --- lights (bones named glow_ are full bright) ----------------------------------------------------
glow = [cube("bay_light", (-1.5, 48.2, -34), (1.5, 48.9, 56), "white"),
        cube("screen_m", (-7, 21, -76.8), (7, 28, -76.2), "screen", rot=(-20, 0, 0)),
        cube("screen_l", (8.5, 21, -76.8), (17, 26, -76.2), "screen"), cube("screen_r", (-17, 21, -76.8), (-8.5, 26, -76.2), "screen")]
for s in (1, -1):
    glow += [cube("burner", (s * 5, 54.5, 77), (s * 15, 56.5, 77.6), "blue"), cube("eye", (s * 13, 20, -102.6), (s * 21, 21.2, -102), "white"),
             cube("lift_f", (s * 6, 8.4, -50), (s * 14, 9, -34), "blue"), cube("lift_b", (s * 34, 20.4, 0), (s * 47, 21, 26), "blue"),
             cube("nav", (s * 104.6, 24, 66), (s * 105.6, 25.5, 70.4), "red" if s > 0 else "white")]


def gear(name, x, z):
    return group(name, (x, 11, z), [cube("strut", (x - 1.5, 1.5, z - 1.5), (x + 1.5, 11, z + 1.5), "metal"), cube("foot", (x - 4, 0, z - 6), (x + 4, 2, z + 6), "black")])


# The ramp is modelled lying flat behind its hinge, then turned up 65 degrees: closed is the rest pose.
RAMP_UP, RAMP_DOWN = -65, 15.5
ramp = group("ramp", (0, 12, 60), [
    cube("ramp_slab", (-23, 10, 60), (23, 12.5, 101), "hull", faces={"up": "floor"}),
    cube("ramp_edge_l", (21, 12.5, 61), (23, 13.2, 101), "yellow"), cube("ramp_edge_r", (-23, 12.5, 61), (-21, 13.2, 101), "yellow"),
    cube("ramp_lip", (-23, 10.4, 101), (23, 12, 103), "yellow")], rot=(RAMP_UP, 0, 0))

body = group("b_body", (0, 11, 0), core + [
    group("hull", (0, 30, 0), hull), group("seats", (0, 20, 8), seats), group("cockpit", (0, 30, -70), cock), group("glass", (0, 40, -66), panes),
    group("glow_lights", (0, 40, 0), glow), ramp,
    gear("gear_f", 0, -72), gear("gear_l", 22, 34), gear("gear_r", -22, 34),
    group("b_nose", (0, 11, -84), [clickbox((-23, 11, -98), (23, 48, -52))]),
    group("b_tail", (0, 11, 74), tail + [clickbox((-18, 12, 58), (18, 53, 84))]),
    group("p_seat", (0, 20, -60), [])] + bay)


# --- animations. Blockbench 4 files flip the x and y of animated turns against static ones: keys here use the
#     static sense (right-handed), and are flipped on the way out.
def kf(channel, t, v, interp="linear"):
    x, y, z = (-v[0], -v[1], v[2]) if channel == "rotation" else (-v[0], v[1], v[2])
    return {"channel": channel, "data_points": [{"x": str(x), "y": str(y), "z": str(z)}], "uuid": U(), "time": t, "color": -1, "interpolation": interp}


def find(name, node):
    for g in node["children"]:
        if isinstance(g, dict):
            if g["name"] == name: return g
            r = find(name, g)
            if r: return r


def anim(name, length, loop, tracks):
    return {"uuid": U(), "name": name, "loop": loop, "override": False, "length": length, "snapping": 20,
            "animators": {find(b, body)["uuid"]: {"name": b, "type": "bone", "keyframes": k} for b, k in tracks.items()}}


hold = lambda v: [kf("rotation", 0, v), kf("rotation", 1.2, v)]
OPEN = RAMP_DOWN - RAMP_UP
animations = [
    anim("fly", 1.2, "loop", {"gear_f": hold((-88, 0, 0)), "gear_l": hold((88, 0, 0)), "gear_r": hold((88, 0, 0))}),
    anim("ramp_open", 1.6, "hold", {"ramp": [kf("rotation", 0, (0, 0, 0)), kf("rotation", 1.5, (OPEN, 0, 0)), kf("rotation", 1.6, (OPEN, 0, 0))]}),
    anim("ramp_close", 1.5, "once", {"ramp": [kf("rotation", 0, (OPEN, 0, 0)), kf("rotation", 1.5, (0, 0, 0))]}),
]
T = lambda n, i, img: {"name": n + ".png", "id": str(i), "uuid": U(), "width": img.width, "height": img.height, "uv_width": img.width, "uv_height": img.height,
                       "render_mode": "default", "frame_time": 1, "frame_interpolate": False, "source": src(img)}
model = {"meta": {"format_version": "4.10", "model_format": "free", "box_uv": False}, "name": "kestrel", "model_identifier": "kestrel", "visible_box": [14, 6, 2],
         "resolution": {"width": 128, "height": 128}, "elements": elements, "outliner": [body],
         "textures": [T("kestrel", 0, tex), T("kestrel_glass", 1, glass)], "animations": animations}

if __name__ == "__main__":
    json.dump(model, open(os.path.join(OUT, "kestrel.bbmodel"), "w"))
    import render
    views = [render.scene(model, yaw=215, pitch=22, pose={}), render.scene(model, yaw=35, pitch=20, pose={"ramp": (OPEN, 0, 0)}),
             render.scene(model, yaw=0, pitch=8, pose={"ramp": (OPEN, 0, 0)}), render.scene(model, yaw=180, pitch=88, pose={})]
    w, h = views[0].size
    sheet = Image.new("RGB", (w * 2, h * 2))
    for i, v in enumerate(views): sheet.paste(v, ((i % 2) * w, (i // 2) * h))
    sheet.save(os.path.join(OUT, "kestrel_preview.png"))
    print(len(elements), "cubes,", len(animations), "animations")
