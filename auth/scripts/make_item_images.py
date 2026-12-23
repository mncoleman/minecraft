"""Draws the pictures on the panel's Items page into auth/public/items/<item id>.png.

    python3 auth/scripts/make_item_images.py

3D gear, suits, the jet and the dragons are rendered from the models the game uses; everything else is
the game's own item picture, read from clients/26/assets.epk. The suits come from mythos-plugin-26/models/skins/,
which is not in the repository, so their pictures are not either (.gitignore).
"""
import base64, gzip, io, json, os, re, struct, sys
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MY = os.path.join(ROOT, "mythos-plugin-26"); OUT = os.path.join(ROOT, "auth/public/items"); PACK = os.path.join(MY, "pack/assets/mythos")
sys.path.insert(0, os.path.join(MY, "models"))
from render import scene
os.makedirs(OUT, exist_ok=True)
SIZE = 256
T = "assets/minecraft/textures/"


def epk(want):
    """The named files out of the client's asset archive (EPK 2: gzip, then type, name, length, checksum, data)."""
    d = open(os.path.join(ROOT, "clients/26/assets.epk"), "rb").read(); o = 8
    for _ in range(2): o += 1 + d[o]
    o += 2 + struct.unpack(">H", d[o:o + 2])[0] + 8 + 4 + 1
    b, p, got = gzip.decompress(d[o:-8]), 0, {}
    while b[p:p + 4] != b"END$" and p < len(b):
        n = b[p + 4]; name = b[p + 5:p + 5 + n].decode(); q = p + 5 + n; size = struct.unpack(">I", b[q:q + 4])[0]
        if name in want: got[name] = b[q + 8:q + 4 + size - 1]
        p = q + 4 + size + 1
    return got


def shot(model, yaw, pitch, name, zoom=.94):
    """Rendered on black and on white, which gives the see-through background; drawn double size and shrunk."""
    a, b = (np.array(scene(model, yaw, pitch, {}, (SIZE * 2, SIZE * 2), bg, zoom), float) for bg in ((0, 0, 0), (255, 255, 255)))
    alpha = np.clip(255 - (b - a).mean(2), 0, 255); rgb = np.where(alpha[..., None] > 0, a * 255 / np.maximum(alpha, 1)[..., None], 0)
    im = Image.fromarray(np.dstack([np.clip(rgb * 1.12, 0, 255), alpha]).astype("uint8")); im = im.crop(im.getbbox())
    side = round(max(im.size) * 1.04); full = Image.new("RGBA", (side, side)); full.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    full.resize((SIZE, SIZE), Image.LANCZOS).save(os.path.join(OUT, name + ".png"), optimize=True)


def model(images, boxes):
    """boxes: (from, to, {face: (image number, uv in pixels)}, origin, rotation)"""
    src = []
    for im in images:
        f = io.BytesIO(); im.save(f, "PNG"); src.append({"source": "data:image/png;base64," + base64.b64encode(f.getvalue()).decode()})
    els = [{"uuid": str(i), "from": a, "to": b, "origin": o, "rotation": r, "faces": {f: ({"uv": fs[f][1], "texture": fs[f][0]} if f in fs else {"uv": [0, 0, 0, 0], "texture": None}) for f in ("north", "south", "east", "west", "up", "down")}} for i, (a, b, fs, o, r) in enumerate(boxes)]
    return {"textures": src, "elements": els, "outliner": [{"name": "all", "origin": [0, 0, 0], "rotation": [0, 0, 0], "children": [e["uuid"] for e in els]}]}


def item_model(name):
    m = json.load(open(os.path.join(PACK, "models/item", name + ".json"))); keys = [k for k in m["textures"] if k != "particle"]
    game = {k: T + m["textures"][k].split(":")[1] + ".png" for k in keys if m["textures"][k].startswith("minecraft:")}; raw = epk(set(game.values())) if game else {}
    ims = [Image.open(io.BytesIO(raw[game[k]]) if k in game else os.path.join(PACK, "textures", m["textures"][k].split(":")[1] + ".png")).convert("RGBA") for k in keys]; boxes = []
    ims = [i.crop((0, 0, i.width, min(i.width, i.height))) for i in ims]
    for e in m["elements"]:
        fs = {}
        for f, v in e["faces"].items():
            i = keys.index(v["texture"][1:]); k = ims[i].width / 16; fs[f] = (i, [u * k for u in v["uv"]])
        r = e.get("rotation"); boxes.append((e["from"], e["to"], fs, r["origin"] if r else [0, 0, 0], [r["angle"] if r and r["axis"] == a else 0 for a in "xyz"]))
    return model(ims, boxes)


def figure(path, wings=None):
    """A player wearing the skin, facing north."""
    skin = Image.open(path).convert("RGBA"); old = skin.height * 2 == skin.width; k = skin.width / 64; ims, boxes = [skin], []
    def box(a, size, u, v, grow=0.0, mirror=False):
        w, h, d = size
        uv = {"east": (u, v + d, u + d, v + d + h), "north": (u + d, v + d, u + d + w, v + d + h), "west": (u + d + w, v + d, u + 2 * d + w, v + d + h), "south": (u + 2 * d + w, v + d, u + 2 * d + 2 * w, v + d + h),
              "up": (u + d + w, v + d, u + d, v), "down": (u + d + 2 * w, v, u + d + w, v + d)}
        if mirror: uv["east"], uv["west"] = uv["west"], uv["east"]; uv = {f: (x1, y0, x0, y1) for f, (x0, y0, x1, y1) in uv.items()}
        boxes.append(([c - grow for c in a], [c + s + grow for c, s in zip(a, size)], {f: (0, [c * k for c in q]) for f, q in uv.items()}, [0, 0, 0], [0, 0, 0]))
    A, L = (4, 12, 4), (4, 12, 4)
    box((-4, 24, -4), (8, 8, 8), 0, 0); box((-4, 12, -2), (8, 12, 4), 16, 16)
    box((4, 12, -2), A, 40, 16); box((0, 0, -2), L, 0, 16)
    if old: box((-8, 12, -2), A, 40, 16, 0, True); box((-4, 0, -2), L, 0, 16, 0, True)
    else: box((-8, 12, -2), A, 32, 48); box((-4, 0, -2), L, 16, 48)
    box((-4, 24, -4), (8, 8, 8), 32, 0, .5)
    if not old: box((-4, 12, -2), (8, 12, 4), 16, 32, .25); box((4, 12, -2), A, 40, 32, .25); box((-8, 12, -2), A, 48, 48, .25); box((0, 0, -2), L, 0, 32, .25); box((-4, 0, -2), L, 0, 48, .25)
    if wings:                                                             # opened out behind the shoulders
        t = Image.open(wings).convert("RGBA"); ims.append(t)
        for side in (1, -1):
            x = sorted((side * 1, side * 13)); q = [48, 4, 68, 44] if side < 0 else [68, 4, 48, 44]
            boxes.append(([x[0], -2, 2.6], [x[1], 24, 2.8], {"north": (1, q), "south": (1, [q[2], q[1], q[0], q[3]])}, [side * 1, 23, 2.6], [0, 0, side * 34]))
    return model(ims, boxes)


for n in ("stormmaul",): shot(item_model(n), 40, 18, n)
shot(item_model("comet_shield"), 155, 8, "comet_shield")
load = lambda n: json.load(open(os.path.join(MY, "models", n + ".bbmodel")))
shot(load("kestrel"), 145, 24, "kestrel"); shot(load("shadewing"), 145, 18, "shadewing_egg"); shot(load("emberwing"), 145, 18, "emberwing_egg")
for n in ("skywright", "vanguard", "tempest", "gecko", "duskfox", "falcon", "antman", "vader", "palpatine", "jedi", "stormtrooper", "hansolo", "chewbacca", "xwing_pilot", "tie_pilot"):
    p = os.path.join(MY, "models/skins", n + ".png")
    if os.path.exists(p): shot(figure(p, os.path.join(PACK, "textures/entity/equipment/wings/falcon.png") if n == "falcon" else None), 155, 10, "suit_" + n)

# Star Wars gear and ships: made from other people's work that is not in the repository, so drawn only where it exists
for n in sorted(f[:-5] for f in os.listdir(os.path.join(PACK, "models/item")) if f.startswith(("sw_", "ship_"))):
    if n != "ship_xwing_open": shot(item_model(n), *((325, 22) if n.startswith("ship_") else (90, 0) if "saber" in n else (110, 12)), n)

FLAT = {"sw_bowcaster": "crossbow_arrow", "metal_vial_case": "bundle", "coin": "iron_nugget", "lerasium_bead": "gold_nugget", "sting": "iron_sword", "anduril": "netherite_sword", "glamdring": "diamond_sword", "mithril_shirt": "chainmail_chestplate",
        "phial": "experience_bottle", "palantir": "heart_of_the_sea", "one_ring": "gold_nugget", "lembas": "bread", "dwarven_pickaxe": "diamond_pickaxe", "elven_bow": "bow", "blockships": "oak_boat", "windfarer": "elytra"}
paths = {k: f"{T}item/{v}.png" for k, v in FLAT.items()} | {"athelas": T + "block/fern.png"}
extra = [T + f"item/{n}.png" for n in ("potion", "potion_overlay", "leather_chestplate", "leather_chestplate_overlay")]
got = {k: Image.open(io.BytesIO(v)).convert("RGBA") for k, v in epk(set(paths.values()) | set(extra)).items()}


def tint(im, rgb):
    a = np.array(im, float); a[..., :3] *= np.array([rgb >> 16, rgb >> 8 & 255, rgb & 255]) / 255; return Image.fromarray(a.astype("uint8"))


def flat(name, im): im.resize((128, 128), Image.NEAREST).save(os.path.join(OUT, name + ".png"), optimize=True)
def layered(low, high): im = low.copy(); im.alpha_composite(high); return im


for k, p in paths.items(): flat(k, tint(got[p], 0x79C05A) if k == "athelas" else got[p])
potion = lambda rgb: layered(tint(got[extra[1]], rgb), got[extra[0]])
java = open(os.path.join(MY, "src/main/java/com/mncoleman/mc/mythos/allomancy/Metal.java")).read()
for n, rgb in re.findall(r'^\s+([A-Z]+)\([^\n]*?0x([0-9A-Fa-f]{6})', java, re.M): flat("vial_" + n.lower(), potion(int(rgb, 16)))
flat("miruvor", potion(0xF2D16B)); flat("elven_cloak", layered(tint(got[extra[2]], 0x4E5B3A), got[extra[3]]))
for n in ("grapple", "jet_remover"): flat(n, Image.open(os.path.join(PACK, f"textures/item/{n}.png")).convert("RGBA"))
print(len(os.listdir(OUT)), "pictures")
