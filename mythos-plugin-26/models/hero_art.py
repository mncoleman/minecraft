"""Draws the hero gear for the server pack, all our own designs: five suits (worn textures and
suit-case icons), the Stormmaul, the Comet Shield, the grapple launcher, a missile and the Kestrel's icon.

    python3 models/hero_art.py   -> pack/assets/mythos/... + models/hero_preview.png
"""
import json, math, os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
A = os.path.join(os.path.dirname(HERE), "pack/assets/mythos")


def save(img, rel):
    p = os.path.join(A, "textures", rel + ".png"); os.makedirs(os.path.dirname(p), exist_ok=True); img.save(p)


def dump(obj, rel):
    p = os.path.join(A, rel + ".json"); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f: json.dump(obj, f, indent=1)


# --- worn suits: the 64x32 armour layout, painted at twice the detail (128x64) ----------------
S = 2
REG = {  # part: face: (x, y, w, h)
    "head": {"top": (8, 0, 8, 8), "bottom": (16, 0, 8, 8), "right": (0, 8, 8, 8), "front": (8, 8, 8, 8), "left": (16, 8, 8, 8), "back": (24, 8, 8, 8)},
    "body": {"top": (20, 16, 8, 4), "bottom": (28, 16, 8, 4), "right": (16, 20, 4, 12), "front": (20, 20, 8, 12), "left": (28, 20, 4, 12), "back": (32, 20, 8, 12)},
    "arm": {"top": (44, 16, 4, 4), "bottom": (48, 16, 4, 4), "right": (40, 20, 4, 12), "front": (44, 20, 4, 12), "left": (48, 20, 4, 12), "back": (52, 20, 4, 12)},
    "leg": {"top": (4, 16, 4, 4), "bottom": (8, 16, 4, 4), "right": (0, 20, 4, 12), "front": (4, 20, 4, 12), "left": (8, 20, 4, 12), "back": (12, 20, 4, 12)},
}
SIDES = ("right", "front", "left", "back")


class Suit:
    def __init__(self): self.img = Image.new("RGBA", (64 * S, 32 * S)); self.d = ImageDraw.Draw(self.img)

    def fill(self, part, col, y0=0, y1=99, faces=None):
        for f, (x, y, w, h) in REG[part].items():
            if faces and f not in faces: continue
            if f in ("top", "bottom"):
                if (f == "top" and y0 > 0) or (f == "bottom" and y1 < 12): continue
                a, b = 0, h
            else: a, b = y0, min(h, y1)
            for i in range(x * S, (x + w) * S):
                for j in range(int((y + a) * S), int((y + b) * S)):
                    k = ((i * 13 + j * 7) % 5) - 2
                    self.img.putpixel((i, j), tuple(max(0, min(255, c + k * 2)) for c in col) + (255,))

    def rect(self, part, face, x0, y0, x1, y1, col):         # in armour pixels, halves allowed
        x, y, _, _ = REG[part][face]
        l, t = round((x + x0) * S), round((y + y0) * S)
        self.d.rectangle([l, t, max(l, round((x + x1) * S) - 1), max(t, round((y + y1) * S) - 1)], fill=col + (255,))

    def ring(self, part, y0, y1, col):
        for f in SIDES: self.rect(part, f, 0, y0, REG[part][f][2], y1, col)

    def poly(self, part, face, pts, col):
        x, y, _, _ = REG[part][face]
        self.d.polygon([((x + a) * S, (y + b) * S) for a, b in pts], fill=col + (255,))

    def disc(self, part, face, cx, cy, r, col):
        x, y, _, _ = REG[part][face]
        self.d.ellipse([(x + cx - r) * S, (y + cy - r) * S, (x + cx + r) * S - 1, (y + cy + r) * S - 1], fill=col + (255,))

    def clear(self, part, face, x0, y0, x1, y1):
        x, y, _, _ = REG[part][face]
        l, t = round((x + x0) * S), round((y + y0) * S)
        self.d.rectangle([l, t, max(l, round((x + x1) * S) - 1), max(t, round((y + y1) * S) - 1)], fill=(0, 0, 0, 0))


def bolt(x, y, k): return [(x + 1 * k, y), (x - 1.2 * k, y + 2.6 * k), (x, y + 2.6 * k), (x - .8 * k, y + 5 * k), (x + 1.5 * k, y + 1.8 * k), (x + .3 * k, y + 1.8 * k)]


def skywright():
    """A flying smith: slate plate, copper ribs, a round porthole visor and furnace vents."""
    slate, dark, copper, dcop, fire = (70, 88, 104), (44, 56, 68), (196, 120, 70), (138, 80, 46), (255, 184, 92)
    a, b = Suit(), Suit()
    a.fill("head", slate); a.disc("head", "front", 4, 4, 3, copper); a.disc("head", "front", 4, 4, 2.2, dark); a.rect("head", "front", 2, 3.5, 6, 4.5, fire)
    a.rect("head", "front", 2.5, 7, 5.5, 8, dcop)
    for f in ("left", "right"): a.rect("head", f, 2, 2, 3, 7, copper); a.rect("head", f, 5, 2, 6, 7, copper)
    a.rect("head", "top", 3, 0, 5, 8, copper); a.rect("head", "back", 3, 0, 5, 8, copper)
    a.fill("body", slate); a.ring("body", 0, 1.5, copper)
    for y in (3, 5, 7): a.rect("body", "front", 1.5, y, 6.5, y + 1, dark); a.rect("body", "front", 2, y + .5, 6, y + 1, fire)
    a.rect("body", "back", 1, 1.5, 3.4, 10, copper); a.rect("body", "back", 4.6, 1.5, 7, 10, copper); a.rect("body", "back", 1.5, 9, 3, 10, fire); a.rect("body", "back", 5, 9, 6.5, 10, fire)
    a.ring("body", 10.5, 12, dcop)
    a.fill("arm", slate); a.ring("arm", 0, 2, copper); a.ring("arm", 7, 11, dark); a.ring("arm", 8.5, 9, fire); a.rect("arm", "bottom", 1, 1, 3, 3, fire)
    a.fill("leg", dark, 7); a.ring("leg", 7, 8, copper); a.ring("leg", 11, 12, dcop); a.rect("leg", "bottom", 1, 1, 3, 3, fire)
    b.fill("body", slate, 8); b.fill("leg", slate, 0, 9); b.rect("leg", "front", 1, 4, 3, 6.5, copper); b.rect("leg", "right", 1.5, 0, 2.5, 7, dcop)
    return a, b


def vanguard():
    """A field guard: forest green coat, cream chevrons, brass buttons, an open helm with a crest."""
    green, dgreen, cream, brass, hide = (52, 98, 66), (34, 66, 46), (232, 222, 190), (204, 164, 78), (104, 72, 46)
    a, b = Suit(), Suit()
    a.fill("head", dgreen); a.clear("head", "front", 1.5, 3.5, 6.5, 8); a.rect("head", "front", 0, 2.5, 8, 3.5, brass); a.rect("head", "top", 3, 0, 5, 8, cream); a.rect("head", "back", 3, 0, 5, 6, cream)
    for f in ("left", "right"): a.rect("head", f, 0, 2.5, 8, 3.5, brass)
    a.fill("body", green)
    for f in ("front", "back"):
        for y in (1, 3.4): a.poly("body", f, [(0, y), (4, y + 3), (8, y), (8, y + 1.3), (4, y + 4.3), (0, y + 1.3)], cream)
    for y in (8.4, 9.8): a.rect("body", "front", 3.5, y, 4.5, y + .8, brass)
    a.ring("body", 11, 12, hide)
    a.fill("arm", green); a.ring("arm", 0, 2, dgreen); a.ring("arm", 2, 2.6, brass); a.ring("arm", 8, 12, hide); a.ring("arm", 8, 8.6, cream)
    a.fill("leg", hide, 6.5); a.ring("leg", 6.5, 7.3, brass)
    b.fill("body", dgreen, 8); b.fill("leg", cream, 0, 9); b.rect("leg", "left", 1.5, 0, 2.5, 9, green); b.rect("leg", "right", 1.5, 0, 2.5, 9, green)
    return a, b


def tempest():
    """A storm caller: indigo robe-armour, yellow bolts, a hood with cloud-white eyes."""
    indigo, deep, volt, cloud = (66, 58, 128), (40, 34, 84), (246, 216, 84), (222, 230, 240)
    a, b = Suit(), Suit()
    a.fill("head", indigo); a.rect("head", "front", 1, 2, 7, 8, deep); a.rect("head", "front", 1.8, 4, 3.4, 4.8, cloud); a.rect("head", "front", 4.6, 4, 6.2, 4.8, cloud); a.poly("head", "front", [(2.5, 0), (5.5, 0), (4, 2.4)], volt)
    for f in ("left", "right"): a.poly("head", f, bolt(4, 1.5, 1), volt)
    a.fill("body", indigo); a.rect("body", "front", 0, 0, 8, 1.5, cloud); a.rect("body", "back", 0, 0, 8, 1.5, cloud)
    a.poly("body", "front", bolt(4, 2.4, 1.6), volt); a.poly("body", "back", bolt(4, 2.4, 1.6), volt); a.ring("body", 10.8, 12, deep)
    a.fill("arm", indigo); a.ring("arm", 0, 1.5, cloud); a.ring("arm", 7, 12, deep)
    for f in ("front", "right", "back"): a.poly("arm", f, bolt(2, 7, .8), volt)
    a.fill("leg", deep, 6.5); a.ring("leg", 6.5, 7, volt); a.ring("leg", 11, 12, cloud)
    b.fill("body", indigo, 7); b.fill("leg", indigo, 0, 9); b.poly("leg", "front", bolt(2, 2, .9), volt)
    return a, b


def gecko():
    """A wall climber: leaf green with sandy belly, orange spots and big round yellow eyes."""
    leaf, dleaf, sand, spot, eye, black = (92, 170, 72), (58, 118, 52), (230, 214, 156), (236, 128, 52), (250, 222, 90), (24, 28, 24)
    a, b = Suit(), Suit()
    a.fill("head", leaf); a.rect("head", "front", 0, 6, 8, 8, sand)
    for x in (1.8, 6.2): a.disc("head", "front", x, 3.4, 1.7, eye); a.rect("head", "front", x - .25, 2.2, x + .25, 4.6, black)
    for f, pts in (("top", ((2, 2), (5.5, 4), (3, 6.5))), ("back", ((2, 2), (5.5, 4.5))), ("left", ((4, 2.5), (6, 5))), ("right", ((4, 2.5), (2, 5)))):
        for x, y in pts: a.disc("head", f, x, y, .8, spot)
    a.fill("body", leaf); a.rect("body", "front", 2, 1, 6, 12, sand)
    for y in (3, 5, 7, 9): a.rect("body", "front", 2, y, 6, y + .5, (206, 188, 130))
    a.rect("body", "back", 3.5, 0, 4.5, 12, dleaf)
    for x, y in ((1.8, 2.5), (6.2, 4), (1.8, 6.5), (6.2, 8.5)): a.disc("body", "back", x, y, .9, spot)
    a.fill("arm", leaf); a.disc("arm", "right", 2, 3, .8, spot); a.disc("arm", "right", 2, 6, .8, spot); a.ring("arm", 10, 12, sand); a.rect("arm", "bottom", 0, 0, 4, 4, spot)
    a.fill("leg", leaf, 7); a.ring("leg", 10.5, 12, sand); a.rect("leg", "bottom", 0, 0, 4, 4, spot)
    b.fill("body", leaf, 7); b.fill("leg", dleaf, 0, 9); b.disc("leg", "right", 2, 3, .8, spot); b.disc("leg", "front", 2, 5, .8, spot)
    return a, b


def duskfox():
    """A night runner: plum cloth, a white and russet fox face, russet cuffs with white tips."""
    plum, dplum, rust, white, amber, nose = (74, 48, 84), (50, 32, 60), (190, 96, 50), (238, 228, 216), (250, 200, 80), (34, 26, 32)
    a, b = Suit(), Suit()
    a.fill("head", rust); a.poly("head", "front", [(0, 4.5), (3, 5.5), (4, 7), (5, 5.5), (8, 4.5), (8, 8), (0, 8)], white); a.rect("head", "front", 3.4, 6, 4.6, 7, nose)
    a.rect("head", "front", 1.2, 3.2, 3, 4.2, amber); a.rect("head", "front", 5, 3.2, 6.8, 4.2, amber); a.poly("head", "front", [(0, 0), (2.4, 0), (.6, 2)], nose); a.poly("head", "front", [(8, 0), (5.6, 0), (7.4, 2)], nose)
    a.rect("head", "back", 0, 5, 8, 8, plum)
    a.fill("body", plum); a.poly("body", "front", [(1, 0), (7, 0), (4, 5)], white); a.poly("body", "front", [(0, 5), (8, 9), (8, 10.2), (0, 6.2)], dplum); a.ring("body", 10.6, 12, rust)
    a.poly("body", "back", [(4, 3), (6.4, 7), (4, 11), (1.6, 7)], rust); a.poly("body", "back", [(4, 8), (5.2, 9), (4, 11), (2.8, 9)], white)
    a.fill("arm", plum); a.ring("arm", 7, 10.5, rust); a.ring("arm", 10.5, 12, white)
    a.fill("leg", rust, 7); a.ring("leg", 10.5, 12, white)
    b.fill("body", dplum, 8); b.fill("leg", plum, 0, 9); b.ring("leg", 4, 4.6, dplum)
    return a, b


SUITS = {"skywright": skywright(), "vanguard": vanguard(), "tempest": tempest(), "gecko": gecko(), "duskfox": duskfox()}
for n, (a, b) in SUITS.items():
    save(a.img, f"entity/equipment/humanoid/{n}"); save(b.img, f"entity/equipment/humanoid_leggings/{n}")
    dump({"layers": {"humanoid": [{"texture": f"mythos:{n}"}], "humanoid_leggings": [{"texture": f"mythos:{n}"}]}}, f"equipment/{n}")


# --- icons: 16x16, flat ----------------------------------------------------------------------
def flat(name, img, parent="minecraft:item/generated"):
    save(img, f"item/{name}"); dump({"parent": parent, "textures": {"layer0": f"mythos:item/{name}"}}, f"models/item/{name}")
    dump({"model": {"type": "minecraft:model", "model": f"mythos:item/{name}"}}, f"items/{name}")


def crop(sheet, part, face):
    x, y, w, h = REG[part][face]
    return sheet.crop((x * S, y * S, (x + w) * S, (y + h) * S))


def piece_icon(n, slot):                                     # the worn texture itself, seen from the front
    a, b = (s.img for s in SUITS[n])
    im = Image.new("RGBA", (16, 16)); half = lambda t: t.resize((max(1, t.width // 2), max(1, t.height // 2)), Image.NEAREST)
    if slot == "helmet": im.paste(crop(a, "head", "front").resize((12, 12), Image.NEAREST), (2, 2))
    elif slot == "chestplate":
        im.paste(half(crop(a, "body", "front")), (4, 2)); arm = half(crop(a, "arm", "front")); im.paste(arm, (0, 2)); im.paste(arm.transpose(Image.FLIP_LEFT_RIGHT), (12, 2))
    else:
        leg = half(crop(b if slot == "leggings" else a, "leg", "front")); im.paste(leg, (4, 2)); im.paste(leg.transpose(Image.FLIP_LEFT_RIGHT), (8, 2))
    return im


for n in SUITS:
    for slot in ("helmet", "chestplate", "leggings", "boots"): flat(f"{n}_{slot}", piece_icon(n, slot))
    im = Image.new("RGBA", (16, 16)); d = ImageDraw.Draw(im)       # a suit case with the mask on it
    d.rectangle([1, 4, 14, 14], fill=(52, 56, 64, 255)); d.rectangle([1, 4, 14, 5], fill=(92, 98, 108, 255)); d.rectangle([5, 1, 10, 3], outline=(120, 126, 136, 255))
    im.paste(crop(SUITS[n][0].img, "head", "front").resize((8, 8), Image.NEAREST), (4, 6), crop(SUITS[n][0].img, "head", "front").resize((8, 8), Image.NEAREST))
    flat(f"suit_{n}", im)

im = Image.new("RGBA", (16, 16)); d = ImageDraw.Draw(im)       # a wooden stock with a coil and a three-pronged brass hook
d.line([(2, 14), (9, 7)], fill=(110, 74, 46, 255), width=3); d.ellipse([3, 7, 8, 12], fill=(74, 82, 88, 255)); d.ellipse([5, 9, 6, 10], fill=(222, 196, 140, 255))
d.line([(9, 7), (13, 3)], fill=(204, 164, 78, 255)); d.line([(10, 2), (13, 2)], fill=(236, 200, 110, 255)); d.line([(13, 2), (13, 6)], fill=(236, 200, 110, 255)); d.point([(14, 1), (9, 3), (12, 7)], fill=(236, 200, 110, 255))
flat("grapple", im)
im = Image.new("RGBA", (16, 16)); d = ImageDraw.Draw(im)
d.polygon([(7, 1), (8, 1), (15, 12), (15, 14), (10, 12), (8, 14), (7, 14), (5, 12), (0, 14), (0, 12)], fill=(58, 62, 68, 255)); d.rectangle([6, 3, 9, 11], fill=(34, 36, 41, 255))
d.rectangle([7, 4, 8, 5], fill=(112, 122, 130, 255)); d.point([(6, 12), (9, 12)], fill=(236, 140, 62, 255))
flat("kestrel", im)


# --- 3D items ----------------------------------------------------------------------------------
def el(a, b, tex, uv=None, rot=None, faces=None):
    e = {"from": a, "to": b, "faces": {f: {"uv": (faces or {}).get(f, (uv or [0, 0, 16, 16], tex))[0], "texture": (faces or {}).get(f, (None, tex))[1]} for f in ("north", "east", "south", "west", "up", "down")}}
    if rot: e["rotation"] = rot
    return e


def noise(c, size=16, amp=5, edge=0):
    im = Image.new("RGBA", (size, size))
    for i in range(size):
        for j in range(size):
            v = ((i * 7 + j * 13 + i * j) % (2 * amp + 1)) - amp
            if edge and (i in (0, size - 1) or j in (0, size - 1)): v -= edge
            im.putpixel((i, j), tuple(max(0, min(255, k + v)) for k in c) + (255,))
    return im


m = noise((58, 60, 70), 32, 5); d = ImageDraw.Draw(m)
for pts in ([(2, 4), (9, 11), (7, 18), (15, 27)], [(28, 2), (20, 9), (23, 17)], [(18, 30), (24, 23)]): d.line(pts, fill=(250, 184, 74, 255)); 
save(m, "item/stormmaul_head"); save(noise((244, 176, 70), 16, 10, 40), "item/stormmaul_amber")
g = noise((86, 112, 104), 16, 6); d = ImageDraw.Draw(g)
for j in range(0, 16, 4): d.line([(0, j), (15, j)], fill=(52, 72, 68, 255))
save(g, "item/stormmaul_grip"); save(noise((176, 122, 66), 16, 6, 24), "item/stormmaul_trim")
HAND = {"thirdperson_righthand": {"rotation": [0, -90, 0], "translation": [0, 5, 0.5], "scale": [1, 1, 1]}, "thirdperson_lefthand": {"rotation": [0, 90, 0], "translation": [0, 5, 0.5], "scale": [1, 1, 1]},
        "firstperson_righthand": {"rotation": [0, -90, -15], "translation": [1.1, 1.6, -.6], "scale": [.5, .5, .5]}, "firstperson_lefthand": {"rotation": [0, 90, 15], "translation": [1.1, 1.6, -.6], "scale": [.5, .5, .5]},
        "gui": {"rotation": [20, 35, -40], "translation": [0, 0, 0], "scale": [.95, .95, .95]}, "ground": {"translation": [0, 2, 0], "scale": [.6, .6, .6]}, "fixed": {"rotation": [0, 90, 0], "scale": [1, 1, 1]}}
turned = lambda a: {"origin": [8, 14, 8], "axis": "z", "angle": a}
drum = [el([4.6, 12, 4], [11.4, 16, 12], "#head", rot=turned(a)) for a in (-45, 0, 45)] + [el([6, 10.6, 4], [10, 17.4, 12], "#head")]
caps = [el([6, 12, z], [10, 16, z + 1.4], "#amber", rot=turned(a)) for z in (2.6, 12) for a in (0, 45)]
dump({"textures": {"head": "mythos:item/stormmaul_head", "amber": "mythos:item/stormmaul_amber", "grip": "mythos:item/stormmaul_grip", "trim": "mythos:item/stormmaul_trim", "particle": "mythos:item/stormmaul_head"}, "display": HAND,
      "elements": drum + caps + [el([7.2, -8, 7.2], [8.8, 10.6, 8.8], "#grip", [0, 0, 3, 16]), el([6.7, 9.4, 6.7], [9.3, 10.6, 9.3], "#trim"), el([6.9, 1, 6.9], [9.1, 2, 9.1], "#trim"),
                                 el([6.8, -9.6, 6.8], [9.2, -8, 9.2], "#amber"), el([7.3, 17.4, 7.3], [8.7, 19.5, 8.7], "#trim")]}, "models/item/stormmaul")
dump({"model": {"type": "minecraft:model", "model": "mythos:item/stormmaul"}}, "items/stormmaul")

N = 64
HEX = [(32, 0), (57, 12), (57, 44), (32, 63), (6, 44), (6, 12)]
inset = lambda k: [(32 + (x - 32) * k, 32 + (y - 32) * k) for x, y in HEX]
front = Image.new("RGBA", (N, N)); d = ImageDraw.Draw(front)
d.polygon(HEX, fill=(196, 150, 72, 255)); d.polygon(inset(.86), fill=(26, 78, 84, 255)); d.polygon(inset(.78), fill=(36, 104, 108, 255))
for w, c in ((9, (232, 148, 60)), (5, (250, 204, 110))): d.polygon([(41 - w * .5, 20 - w * .5), (41 + w * .5, 20 + w * .5), (15, 50)], fill=c + (255,))      # the tail
d.ellipse([35, 13, 48, 26], fill=(255, 238, 190, 255))
for x, y in ((18, 18), (24, 26), (46, 38), (38, 46), (45, 47)): d.point([(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)], fill=(210, 232, 224, 255))
back = Image.new("RGBA", (N, N)); d = ImageDraw.Draw(back); d.polygon(HEX, fill=(120, 86, 56, 255)); d.polygon(inset(.86), fill=(146, 108, 72, 255)); d.rectangle([14, 24, 20, 40], fill=(70, 50, 36, 255)); d.rectangle([43, 24, 49, 40], fill=(70, 50, 36, 255))
save(front, "item/comet_shield_front"); save(back, "item/comet_shield_back"); save(noise((196, 150, 72), 16, 6), "item/comet_shield_edge")
face = lambda z0, z1: {"from": [0, 0, z0], "to": [16, 16, z1], "faces": {"north": {"uv": [0, 0, 16, 16], "texture": "#front"}, "south": {"uv": [0, 0, 16, 16], "texture": "#back"}}}
# (bottom, left, right) of each step of the edge, from the bottom point up
rows = [(0, 6.6, 9.4), (1, 5, 11), (2.4, 3.2, 12.8), (3.8, 1.6, 14.4), (5, 1.5, 14.25), (13, 3.4, 12.4), (14, 5.4, 10.4), (15, 7, 9)]
rim = [{"from": [x0 + .12, y + .1, 7.55], "to": [x1 - .12, (rows[i + 1][0] if i + 1 < len(rows) else 16) - .1, 8.45],
        "faces": {f: {"uv": [0, 0, 16, 2], "texture": "#edge"} for f in ("east", "west", "up", "down")}} for i, (y, x0, x1) in enumerate(rows)]
boss = [el([6.5, 6, 8.5], [9.5, 10, 9.3], "#back", [3, 6, 5, 10])]


def shield(disp): return {"textures": {"front": "mythos:item/comet_shield_front", "back": "mythos:item/comet_shield_back", "edge": "mythos:item/comet_shield_edge", "particle": "mythos:item/comet_shield_front"},
                          "gui_light": "front", "display": disp, "elements": [face(7.5, 8.5)] + rim + boss}


base = {"gui": {"rotation": [0, 180, 0], "scale": [.95, .95, .95]}, "ground": {"translation": [0, 2, 0], "scale": [.6, .6, .6]}, "fixed": {"rotation": [0, 180, 0], "scale": [1, 1, 1]}}
carry = dict(base, thirdperson_righthand={"rotation": [0, 90, 0], "translation": [2.2, 2, 1], "scale": [1.05, 1.05, 1.05]}, thirdperson_lefthand={"rotation": [0, -90, 0], "translation": [2.2, 2, 1], "scale": [1.05, 1.05, 1.05]},
             firstperson_righthand={"rotation": [0, 12, 8], "translation": [2, 0, -1], "scale": [.6, .6, .6]}, firstperson_lefthand={"rotation": [0, -12, -8], "translation": [2, 0, -1], "scale": [.6, .6, .6]})
block = dict(base, thirdperson_righthand={"rotation": [45, 0, 0], "translation": [2, 3, -1], "scale": [1.05, 1.05, 1.05]}, thirdperson_lefthand={"rotation": [45, 0, 0], "translation": [2, 3, -1], "scale": [1.05, 1.05, 1.05]},
             firstperson_righthand={"rotation": [0, 5, 0], "translation": [-4, 1, -2], "scale": [.7, .7, .7]}, firstperson_lefthand={"rotation": [0, -5, 0], "translation": [-4, 1, -2], "scale": [.7, .7, .7]})
dump(shield(carry), "models/item/comet_shield"); dump(shield(block), "models/item/comet_shield_blocking")
dump({"model": {"type": "minecraft:condition", "property": "minecraft:using_item", "on_true": {"type": "minecraft:model", "model": "mythos:item/comet_shield_blocking"},
                "on_false": {"type": "minecraft:model", "model": "mythos:item/comet_shield"}}}, "items/comet_shield")
save(noise((66, 70, 76), 16, 4), "item/missile_body"); save(noise((226, 116, 40), 16, 4), "item/missile_band")
dump({"textures": {"b": "mythos:item/missile_body", "r": "mythos:item/missile_band", "particle": "mythos:item/missile_body"}, "elements": [
    el([7, 7, 1], [9, 9, 14], "#b"), el([7.4, 7.4, -1], [8.6, 8.6, 1], "#r"), el([5, 7.8, 11], [11, 8.2, 14], "#r"), el([7.8, 5, 11], [8.2, 11, 14], "#r")]}, "models/item/missile")
dump({"model": {"type": "minecraft:model", "model": "mythos:item/missile"}}, "items/missile")

# --- preview: each suit from the front and back, then the icons ------------------------------------
sheet = Image.new("RGB", (5 * 200, 620), (150, 190, 225))
for k, (n, (a, b)) in enumerate(SUITS.items()):
    for v, (f, ox) in enumerate((("front", 0), ("back", 100))):
        man = Image.new("RGBA", (32, 64))
        def put(t, x, y): man.paste(t, (x, y), t)
        skin = Image.new("RGBA", (16, 16), (214, 168, 134, 255)); put(skin, 8, 0)
        leg = lambda sh: crop(sh.img, "leg", f)
        for sh in (b, a): put(leg(sh), 8, 40); put(leg(sh).transpose(Image.FLIP_LEFT_RIGHT), 16, 40)
        put(crop(b.img, "body", f), 8, 16); put(crop(a.img, "body", f), 8, 16); arm = crop(a.img, "arm", f); put(arm, 0, 16); put(arm.transpose(Image.FLIP_LEFT_RIGHT), 24, 16); put(crop(a.img, "head", f), 8, 0)
        man = man.resize((96, 192), Image.NEAREST); sheet.paste(man, (k * 200 + ox + 2, 10), man)
icons = [f"suit_{n}" for n in SUITS] + ["skywright_chestplate", "vanguard_helmet", "gecko_leggings", "grapple", "kestrel"]
for k, n in enumerate(icons):
    im = Image.open(os.path.join(A, "textures/item", n + ".png")).resize((80, 80), Image.NEAREST); sheet.paste(im, (k * 98 + 12, 220), im)
for k, n in enumerate(("comet_shield_front", "comet_shield_back", "stormmaul_head")):
    im = Image.open(os.path.join(A, "textures/item", n + ".png")).resize((256, 256), Image.NEAREST); sheet.paste(im, (k * 300 + 40, 330), im)
sheet.save(os.path.join(HERE, "hero_preview.png"))
print(sum(len(f) for _, _, f in os.walk(A)), "pack files")
