"""A small z-buffer renderer for .bbmodel data, to look at a model without the game.

scene(model, yaw, pitch, pose={bone: (rx, ry, rz)}): the camera looks along yaw (0 = from the
south, looking north) and down by pitch. Poses are added to the bone's rest rotation.
"""
import base64, io, math
import numpy as np
from PIL import Image


def rot(r):
    x, y, z = (math.radians(v) for v in r)
    X = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    Y = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    Z = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return Z @ Y @ X


# corners in texture order: top-left, top-right, bottom-right, bottom-left, seen from outside
QUADS = {"north": [(1, 1, 0), (0, 1, 0), (0, 0, 0), (1, 0, 0)], "south": [(0, 1, 1), (1, 1, 1), (1, 0, 1), (0, 0, 1)],
         "east": [(1, 1, 1), (1, 1, 0), (1, 0, 0), (1, 0, 1)], "west": [(0, 1, 0), (0, 1, 1), (0, 0, 1), (0, 0, 0)],
         "up": [(0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1)], "down": [(0, 0, 1), (1, 0, 1), (1, 0, 0), (0, 0, 0)]}


def quads(model, pose):
    el = {e["uuid"]: e for e in model["elements"]}
    out = []

    def walk(node, M, t, glow):
        o = np.array(node["origin"], float)
        R = rot(np.add(node["rotation"], pose.get(node["name"], (0, 0, 0))))
        M2, t2 = M @ R, M @ (o - R @ o) + t
        g = glow or node["name"].startswith("glow_")
        for ch in node["children"]:
            if isinstance(ch, dict): walk(ch, M2, t2, g); continue
            e = el[ch]
            lo, hi = np.array(e["from"], float), np.array(e["to"], float)
            eo, eR = np.array(e["origin"], float), rot(e.get("rotation", (0, 0, 0)))
            for f, cs in QUADS.items():
                P = np.array([[hi[i] if c[i] else lo[i] for i in range(3)] for c in cs])
                P = (P - eo) @ eR.T + eo
                out.append((P @ M2.T + t2, e["faces"][f], g))
    for n in model["outliner"]: walk(n, np.eye(3), np.zeros(3), False)
    return out


def scene(model, yaw, pitch, pose, size=(900, 620), bg=(150, 190, 225), zoom=.93):
    tx = [np.array(Image.open(io.BytesIO(base64.b64decode(t["source"].split(",")[1]))).convert("RGBA"), float) for t in model["textures"]]
    V = rot((pitch, 0, 0)) @ rot((0, -yaw, 0))
    qs = [(q @ V.T, f, g, q) for q, f, g in quads(model, pose) if f["texture"] is not None]
    allp = np.concatenate([q[0] for q in qs])
    lo, hi = allp.min(0), allp.max(0)
    W, H = size
    s = zoom * min(W / (hi[0] - lo[0]), H / (hi[1] - lo[1]))
    cx, cy = (lo + hi)[:2] / 2
    img = np.ones((H, W, 3)) * bg
    zb = np.full((H, W), -1e9)
    qs.sort(key=lambda q: tx[q[1]["texture"]][0, 0, 3] < 255)              # see-through faces last
    for q, f, glow, world in qs:
        n = np.cross(q[1] - q[0], q[3] - q[0]); n = -n
        L = np.linalg.norm(n)
        if L < 1e-9 or n[2] <= 0: continue
        wn = -np.cross(world[1] - world[0], world[3] - world[0]); wn /= np.linalg.norm(wn)
        shade = 1.15 if glow else .62 + .3 * max(0, wn[1]) + .12 * abs(wn[0]) + .1 * abs(wn[2])
        p = np.column_stack([(q[:, 0] - cx) * s + W / 2, H / 2 - (q[:, 1] - cy) * s])
        e1, e2 = p[1] - p[0], p[3] - p[0]
        det = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(det) < 1e-6: continue
        x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + 1, (W, H))
        if x0 >= x1 or y0 >= y1: continue
        X, Y = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        a = ((X - p[0, 0]) * e2[1] - (Y - p[0, 1]) * e2[0]) / det
        b = ((Y - p[0, 1]) * e1[0] - (X - p[0, 0]) * e1[1]) / det
        z = q[0, 2] + a * (q[1, 2] - q[0, 2]) + b * (q[3, 2] - q[0, 2])
        ok = (a >= 0) & (a <= 1) & (b >= 0) & (b <= 1) & (z > zb[y0:y1, x0:x1])
        if not ok.any(): continue
        T = tx[f["texture"]]; u0, v0, u1, v1 = f["uv"]
        ui = np.clip((u0 + a * (u1 - u0)).astype(int), 0, T.shape[1] - 1); vi = np.clip((v0 + b * (v1 - v0)).astype(int), 0, T.shape[0] - 1)
        c = T[vi, ui]; al = c[..., 3:] / 255
        ok &= c[..., 3] > 10
        sub = img[y0:y1, x0:x1]
        sub[ok] = (np.clip(c[..., :3] * shade, 0, 255) * al + sub * (1 - al))[ok]
        opaque = ok & (c[..., 3] > 250)
        zb[y0:y1, x0:x1][opaque] = z[opaque]
    return Image.fromarray(img.astype("uint8"))
