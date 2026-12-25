"""The Kestrel, a rescue dropship, for BetterModel (Blockbench .bbmodel): our own model, drawn from scratch.

About 13 blocks long and wide, facing -Z, in blue-grey plate: a rounded, drooping nose under one big amber canopy,
gull wings with turned-down tips, and two engine pods on its shoulders, each with a canted fin and a side spike.
The bay is a real room (thin walls with inside faces), with eight seats and a ramp hinged at the back.
The amber, its frame and the nose are only there from the outside, so the pilot looks out through clear air.

Bones (pivots in pixels, 16 px = 1 block):
  b_body (hitbox) > hull, cockpit, glass, glow_*, gear_*, ramp,
  b_nose / b_tail (more places to click), p_seat (pilot), sp_bay1..sp_bay8 (passengers).
Animations: fly (loop: gear up), ramp_open (stays open), ramp_close (once).
At rest the gear is down and the ramp is closed.

    python3 models/kestrel.py   -> models/kestrel.bbmodel + models/kestrel_preview.png
"""
import base64, io, json, math, os, random, uuid
import numpy as np
from PIL import Image

OUT = os.path.dirname(os.path.abspath(__file__))
RNG = random.Random(2012)
U = lambda: str(uuid.UUID(int=RNG.getrandbits(128)))

# --- textures: 32x32 swatches; glass is its own texture so only it is see-through ----------
SW = {
    "hull": (0, 0, (80, 87, 97)), "light": (32, 0, (100, 108, 119)), "dark": (64, 0, (47, 51, 58)), "black": (96, 0, (14, 15, 18)),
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
glass = Image.new("RGBA", (16, 16), (232, 138, 30, 205))
for i in range(16):
    for j in range(16):
        if (i - j) % 16 in (3, 4, 7): glass.putpixel((i, j), (255, 186, 84, 205))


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
    e = {"name": name, "type": "cube", "uuid": U(), "from": [float(v) for v in lo], "to": [float(v) for v in hi], "autouv": 0, "box_uv": False, "visibility": True, "export": True,
         "origin": [float(v) for v in origin] if origin is not None else list([(lo[i] + hi[i]) / 2 for i in range(3)]), "faces": fs}
    if rot: e["rotation"] = list(rot)
    elements.append(e)
    return e["uuid"]


def slab(name, a, b, c, d, t, mat, oneway=False, grow=.6):
    """A plate t thick whose outer face is the four-sided patch a b c d (a-b across, a-d along), as one turned cube.
    grow: how far it runs over its edges, so that neighbours meet."""
    a, b, c, d = (np.array(v, float) for v in (a, b, c, d))
    u = (b - a) + (c - d); v = (d - a) + (c - b)
    w, l = np.linalg.norm(u) / 2, np.linalg.norm(v) / 2
    v /= np.linalg.norm(v); u -= v * (u @ v); u /= np.linalg.norm(u); n = np.cross(v, u)              # x across, y out, z along
    R = np.array([u, n, v]).T; m = (a + b + c + d) / 4 - n * t / 2
    r = [math.degrees(k) for k in (math.atan2(R[2, 1], R[2, 2]), -math.asin(max(-1, min(1, R[2, 0]))), math.atan2(R[1, 0], R[0, 0]))]
    h = (w / 2 + grow, t / 2, l / 2 + grow)
    k = cube(name, m - h, m + h, mat, rot=r, origin=m)
    if oneway or mat == "glass":                            # there from outside only
        for f, face in elements[-1]["faces"].items():
            if f != "up": face["uv"] = [0, 0, 0, 0]; face["texture"] = None
    return k


def clickbox(a, b):
    """BetterModel sizes a bone's click box from its single longest cube, so give it one that spans the space, with no faces."""
    k = cube("clickbox", a, b, "dark")
    for face in elements[-1]["faces"].values(): face["uv"] = [0, 0, 0, 0]; face["texture"] = None
    return k


def blind(k, *faces):
    """Takes faces off a finished cube: the pilot would only see them in the way."""
    e = next(e for e in elements if e["uuid"] == k)
    for f in faces: e["faces"][f].update(uv=[0, 0, 0, 0], texture=None)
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
        cube("spine", (-5, 53, -36), (5, 54.6, 66), "light"),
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
                          ]
    # louvres behind the cockpit
    hull.append(cube("vent", (s * 28.6, 20, -37), (s * 29.6, 37, -22), "black"))
    hull += [cube("slat", (s * 29, 21 + k * 3.4, -37.5), (s * 30.4, 22.4 + k * 3.4, -21.5), "light", rot=(0, 0, s * -20)) for k in range(5)]
    # the wing: sections (x, y of its top, front, back, thickness), out along a gull curve, then the turned-down tip
    P = [(20, 52, -30, 62, 9), (31, 47, -26, 64, 10), (42, 42.5, -16, 66, 9), (53, 39, -4, 68, 7.5), (64, 36, 9, 71, 6.5), (75, 33, 22, 74, 5.5), (86, 29.5, 34, 78, 4.5), (97, 25, 45, 82, 4), (107, 9, 57, 87, 2.6)]
    for k, ((x0, y0, f0, b0, t0), (x1, y1, f1, b1, t1)) in enumerate(zip(P, P[1:])):
        x0, x1 = s * x0, s * x1; f, b = max(f0, f1), min(b0, b1); mid = f + (b - f) * .55; t = (t0 + t1) / 2
        q = lambda za, zb, zc, zd, m, th, up=0: hull.append(slab("wing", *([(x0, y0 + up, za), (x1, y1 + up, zb), (x1, y1 + up, zc), (x0, y0 + up, zd)] if s > 0 else [(x1, y1 + up, zb), (x0, y0 + up, za), (x0, y0 + up, zd), (x1, y1 + up, zc)]), th, m, grow=.3))
        q(f, f, mid, mid, "light" if k == 3 else "hull", t); q(mid, mid, b, b, "light" if k in (1, 5) else "hull", t * .8, -.3)
        # its slanting edges, each one bar along the slope
        for za, zb, wd, m, th in () if k == 0 else ((f0, f1, 9, "dark" if k == 7 else "light", t * .75), (b0, b1, -6, "dark", t * .5)):
            A, B = np.array((x0, y0 - .6, za)), np.array((x1, y1 - .6, zb)); w = np.array((0, 0, wd * 1.25))
            pts = (A, A + w, B + w, B) if (s > 0) == (wd > 0) else (A + w, A, B, B + w)
            hull.append(slab("edge", *pts, th, m, grow=.5))
    hull.append(cube("under", (s * 29, 24, -20), (s * 44, 34, 54), "dark"))
    # an engine pod: eight-sided rings (z, radius) round (24, 57), squashed a little, slats in its mouth, a nozzle behind
    cx, cy = s * 24, 57
    ring = lambda z, r: [(cx + r * math.cos(math.radians(22.5 + 45 * i)), cy + .88 * r * math.sin(math.radians(22.5 + 45 * i)), z) for i in range(8)]
    Z = [(-6, 10), (6, 13), (22, 14), (40, 13.6), (56, 12), (70, 9.5)]
    for k, ((z0, r0), (z1, r1)) in enumerate(zip(Z, Z[1:])):
        A, B = ring(z0, r0), ring(z1, r1)
        for i in range(8):
            j = (i + 1) % 8
            hull.append(slab("pod", A[j], A[i], B[i], B[j], 2.4, "dark" if k == 4 else "light" if (k + i) % 5 == 0 else "hull", grow=.4))
    hull += [cube("mouth", (cx - 8.5, cy - 7.5, -5), (cx + 8.5, cy + 7.5, -3), "black"), cube("nozzle", (cx - 6.5, cy - 6, 69), (cx + 6.5, cy + 6, 75), "black"),
             cube("nozzle2", (cx - 5, cy - 7.4, 69), (cx + 5, cy + 7.4, 74), "dark"), cube("nozzle3", (cx - 8, cy - 4.4, 69), (cx + 8, cy + 4.4, 74), "dark"),
             cube("saddle", (s * 14, 44, 0), (s * 34, 52, 64), "dark")]
    hull += [cube("slat", (cx - 9, cy - 6.4 + k * 4, -7.4), (cx + 9, cy - 5 + k * 4, -4), "light", rot=(25, 0, 0)) for k in range(4)]
    # the fin: one blade canted out and swept back, its foot sunk in the pod, with a darker front edge and a stepped tip
    up = np.array((s * .5, .78, .5)); up /= np.linalg.norm(up)
    ch = np.array((0, 0, 1.0)) - up * up[2]; ch /= np.linalg.norm(ch)
    foot = np.array((s * 28, 62, 50.0))
    def blade(name, lo, hi, front, back, t, mat):
        A = [foot + up * lo + ch * front, foot + up * hi + ch * front, foot + up * hi + ch * back, foot + up * lo + ch * back]
        hull.append(slab(name, *(A if s > 0 else (A[1], A[0], A[3], A[2])), t, mat, grow=0))
    blade("fin", 0, 40, -9, 10, 2.6, "hull"); blade("fin_edge", 0, 38, -12, -9, 3, "dark"); blade("fin_foot", 0, 13, -14, 12, 4, "light"); blade("fin_tip", 40, 43, -7, 10, 2.6, "dark")
    # the side spike
    hull += [cube("spike", (s * 35, 55, 48), (s * 48, 57.4, 64), "hull"), cube("spike2", (s * 48, 55.4, 53), (s * 59, 57, 64), "dark"), cube("spike3", (s * 59, 55.6, 58), (s * 67, 56.8, 64), "metal")]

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
        blind(cube("chin", (-7, 4, -92), (7, 11, -76), "dark"), "up", "south"),
        cube("console", (-18, 14, -84), (18, 18, -77), "dark"),
        cube("p_cushion", (-6, 17, -66), (6, 20, -54), "seat"), cube("p_back", (-6, 20, -55), (6, 38, -52), "seat"), cube("p_leg", (-4, 14, -64), (4, 17, -56), "dark"),
        cube("stick", (-1, 14, -73), (1, 19, -71), "black"), cube("yoke", (-5, 18, -73), (5, 20, -71), "black"),
        ]
panes = []


def section(z):
    """The nose at z: right-hand corners from the top round to the belly. It narrows and droops towards the tip."""
    t = (-z - 40) / 80; W = 8 + 21 * (1 - t ** 2.3); T = 17 + 36 * (1 - t ** 1.75); B = 8 + 3.5 * t ** 3; h = T - B
    return [(0, T + .6, z), (W * .6, T, z), (W, T - h * .3, z), (W, B + h * .14, z), (W * .84, B, z), (0, B, z)]


NZ = [-40, -50, -60, -69, -78, -86, -94, -101, -107, -113, -118]
for s in (1, -1):
    for k, (z0, z1) in enumerate(zip(NZ, NZ[1:])):
        A, B = section(z0), section(z1)
        for i in range(5):
            a, b, c, d = ([s * p[0], p[1], p[2]] for p in (B[i], B[i + 1], A[i + 1], A[i]))
            see = 1 <= k <= 6 and i < 2
            q = (a, b, c, d) if s > 0 else (b, a, d, c)
            (panes if see else cock).append(slab("pane" if see else "nose", *q, 1 if see else 2.4, "glass" if see else ("dark" if i == 4 or k == 9 else "light" if (k, i) in ((0, 1), (3, 2), (7, 0)) else "hull"), oneway=k >= 5 or k >= 1 and i < 4, grow=.15 if see else .5))
        if 1 <= k <= 6:                                     # the canopy's ribs: along its lower edge and down the corner
            for i, w in ((1, 1.1), (2, 1.6)):
                a, d = (np.array([s * p[i][0], p[i][1] + .5, p[i][2]]) for p in (B, A)); e = np.array([w, 0, 0])
                cock.append(slab("rib", a - e, a + e, d + e, d - e, 1.8, "dark", oneway=True, grow=.3))
    for z in (-50, -69, -86, -107):                         # and its hoops
        R = section(z)
        for i in range(2):
            a, b = (np.array([s * p[0], p[1] + .5, p[2]]) for p in (R[i], R[i + 1]))
            e = np.array([0, section(z + 1)[1][1] - section(z)[1][1], 1.0]); e *= 1.2 / np.linalg.norm(e)          # lying along the nose's slope
            q = (a - e, b - e, b + e, a + e) if s > 0 else (b - e, a - e, a + e, b + e)
            cock.append(slab("hoop", *q, 1.8, "dark", oneway=True, grow=.5))
    cock += [blind(cube("gun", (s * 2.5, 6, -106), (s * 4.5, 8, -92), "metal"), "up", "south", "west" if s > 0 else "east"),
             cube("cheek", (s * 26, 12, -66), (s * 30, 21, -40), "dark"), cube("cheek2", (s * 24, 11, -78), (s * 27, 18, -66), "dark"),
             cube("pod", (s * 58, 26, 14), (s * 64, 31, 44), "dark"), cube("pod_tip", (s * 59.5, 27, 9), (s * 62.5, 30, 14), "metal")]
cock.append(blind(cube("tip", (-8, 11.6, -120), (8, 16.4, -117), "dark"), "south", "up"))
cock.append(slab("cap", (-8, 11.8, -120.4), (8, 11.8, -120.4), (8, 17.2, -117.6), (-8, 17.2, -117.6), 1, "dark", oneway=True, grow=.4))

# --- lights (bones named glow_ are full bright) ----------------------------------------------------
glow = [cube("bay_light", (-1.5, 48.2, -34), (1.5, 48.9, 56), "white"),
        cube("screen_m", (-7, 14.6, -76.8), (7, 17.6, -76.2), "screen"),
        cube("screen_l", (8.5, 14.6, -76.8), (17, 17.6, -76.2), "screen"), cube("screen_r", (-17, 14.6, -76.8), (-8.5, 17.6, -76.2), "screen")]
for s in (1, -1):
    glow += [cube("burner", (s * 24 - 4.5, 53, 75), (s * 24 + 4.5, 61, 75.6), "blue"), blind(cube("eye", (s * 9, 12.6, -114.6), (s * 13.5, 13.8, -112), "white", rot=(0, s * -38, 0)), "up", "south", "west" if s > 0 else "east"),
             cube("lift_f", (s * 6, 8.4, -50), (s * 14, 9, -34), "blue"), cube("lift_b", (s * 32, 23.4, 4), (s * 41, 24, 30), "blue"),
             cube("nav", (s * 106.6, 9, 78), (s * 108, 10.6, 84), "red" if s > 0 else "white")]


def wheel(x, z, r, w):                                       # a cube and the same cube turned 45 degrees
    k = r * .83
    return [cube("tyre", (x - w, r - k, z - k), (x + w, r + k, z + k), "black"), cube("tyre45", (x - w + .1, r - k, z - k), (x + w - .1, r + k, z + k), "black", rot=(45, 0, 0)),
            cube("hub", (x - w - .3, r - 1.3, z - 1.3), (x + w + .3, r + 1.3, z + 1.3), "metal")]


def gear(name, x, z):
    r = 3 if name == "gear_f" else 3.6; rows = (0,) if name == "gear_f" else (-4.4, 4.4)
    parts = [cube("strut", (x - 1.6, r, z - 1.6), (x + 1.6, 12, z + 1.6), "metal"), cube("axle", (x - 3, r - .8, z - (1 if len(rows) == 1 else 5)), (x + 3, r + .8, z + (1 if len(rows) == 1 else 5)), "dark")]
    for dz in rows:
        for dx in (-3.6, 3.6): parts += wheel(x + dx, z + dz, r, 1.5)
    return group(name, (x, 11, z), parts)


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
