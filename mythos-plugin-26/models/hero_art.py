"""Draws the hero gear for the server pack, all our own designs: five suits (worn textures and
suit-case icons), the Stormmaul (a silver block hammer), the Comet Shield (a round shield: a star on blue inside red, white and red rings), the web shooter, a missile and the Kestrel's icon.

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


    def texture(self, col, kind, amt=.12, parts=("head", "body", "arm", "leg")):
        """Work a material into everything painted in this colour: scales, plate rivets, cloth or folds."""
        for part in parts:
            for f, (x, y, w, h) in REG[part].items():
                for u in range(w * S):
                    for v in range(h * S):
                        q = (x * S + u, y * S + v); c = self.img.getpixel(q)
                        if not c[3] or sum(abs(a - b) for a, b in zip(c, col)) > 26: continue
                        if kind == "scales": k = (-1, 0, .7, 0)[(u + 2 * (v // 2 % 2)) % 4] if v % 2 else .25
                        elif kind == "cloth": k = .5 if (u + v) % 4 == 0 else (-.5 if (u - v) % 4 == 0 else 0)
                        elif kind == "folds": k = (-.9, -.2, .7, .3, -.3)[(u + v // 6) % 5]
                        else: k = -1 if v % 6 == 5 else (.9 if v % 6 == 0 else 0)          # plates
                        self.img.putpixel(q, tuple(max(0, min(255, round(a * (1 + amt * k)))) for a in c[:3]) + (255,))

    def finish(self, glow=()):
        """Light it from above: rounded limbs, a lit upper and shaded lower lip on every shape, and halos round what glows."""
        src = self.img.copy(); lit = lambda c: any(c[:3] == g for g in glow)
        for part in REG:
            for f, (x, y, w, h) in REG[part].items():
                W, H = w * S, h * S
                at = lambda u, v: src.getpixel((x * S + u, y * S + v)) if 0 <= u < W and 0 <= v < H else None
                for u in range(W):
                    for v in range(H):
                        c = at(u, v)
                        if not c[3] or lit(c): continue
                        differs = lambda o: o is not None and (not o[3] or sum(abs(a - b) for a, b in zip(o[:3], c[:3])) > 70)
                        k = 1.06 if f == "top" else .7 if f == "bottom" else (1.14 - .3 * v / H) * (1 - .2 * abs((u + .5) / W * 2 - 1) ** 3) * (.93 if f in ("left", "right") else 1)
                        if differs(at(u, v - 1)): k *= 1.2
                        elif differs(at(u, v + 1)): k *= .7
                        elif differs(at(u + 1, v)) or differs(at(u - 1, v)): k *= .88
                        col = [min(255, a * k) for a in c[:3]]
                        near = [at(u + i, v + j) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))]
                        for o in near:
                            if o and o[3] and lit(o): col = [a * .62 + b * .38 for a, b in zip(col, o)]; break
                        self.img.putpixel((x * S + u, y * S + v), tuple(round(a) for a in col) + (255,))


def bolt(x, y, k): return [(x + 1 * k, y), (x - 1.2 * k, y + 2.6 * k), (x, y + 2.6 * k), (x - .8 * k, y + 5 * k), (x + 1.5 * k, y + 1.8 * k), (x + .3 * k, y + 1.8 * k)]


def skywright():
    """A flying smith: slate plate, copper ribs, a round porthole visor and furnace vents."""
    slate, dark, copper, dcop, fire = (62, 78, 96), (30, 38, 48), (204, 122, 66), (128, 70, 40), (255, 196, 104)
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
    a.disc("body", "front", 4, 2.6, 1.3, copper); a.disc("body", "front", 4, 2.6, .8, fire)          # furnace heart
    for x in (.5, 7): a.rect("body", "front", x, 3, x + .5, 3.5, copper); a.rect("body", "front", x, 8, x + .5, 8.5, copper)
    for s in (a, b): s.texture(slate, "plates", .2); s.finish((fire,))
    return a, b


def vanguard():
    """A field guard: forest green coat, cream chevrons, brass buttons, an open helm with a crest."""
    green, dgreen, cream, brass, hide = (44, 92, 64), (28, 58, 44), (236, 226, 196), (214, 168, 76), (96, 62, 40)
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
    a.rect("body", "back", 1, 0, 2, 11, hide); a.rect("body", "back", 6, 0, 7, 11, hide)          # pack straps
    for x in (.5, 5.5): a.rect("body", "front", x, 10.2, x + 2, 12, hide); a.rect("body", "front", x + .5, 10.7, x + 1.5, 11.2, brass)
    for f in ("left", "right"): a.rect("head", f, 3, 4.5, 5, 6.5, brass)
    for s in (a, b): s.texture(green, "cloth", .16); s.texture(cream, "cloth", .06); s.texture(hide, "folds", .14); s.finish()
    return a, b


def tempest():
    """A storm caller: indigo robe-armour, yellow bolts, a hood with cloud-white eyes."""
    indigo, deep, volt, cloud = (58, 50, 124), (30, 26, 70), (255, 224, 92), (222, 232, 246)
    a, b = Suit(), Suit()
    a.fill("head", indigo); a.rect("head", "front", 1, 2, 7, 8, deep); a.rect("head", "front", 1.8, 4, 3.4, 4.8, cloud); a.rect("head", "front", 4.6, 4, 6.2, 4.8, cloud); a.poly("head", "front", [(2.5, 0), (5.5, 0), (4, 2.4)], volt)
    for f in ("left", "right"): a.poly("head", f, bolt(4, 1.5, 1), volt)
    a.fill("body", indigo); a.rect("body", "front", 0, 0, 8, 1.5, cloud); a.rect("body", "back", 0, 0, 8, 1.5, cloud)
    a.poly("body", "front", bolt(4, 2.4, 1.6), volt); a.poly("body", "back", bolt(4, 2.4, 1.6), volt); a.ring("body", 10.8, 12, deep)
    a.fill("arm", indigo); a.ring("arm", 0, 1.5, cloud); a.ring("arm", 7, 12, deep)
    for f in ("front", "right", "back"): a.poly("arm", f, bolt(2, 7, .8), volt)
    a.fill("leg", deep, 6.5); a.ring("leg", 6.5, 7, volt); a.ring("leg", 11, 12, cloud)
    b.fill("body", indigo, 7); b.fill("leg", indigo, 0, 9); b.poly("leg", "front", bolt(2, 2, .9), volt)
    a.ring("body", 10.2, 10.8, volt); a.rect("body", "front", 3.2, 10, 4.8, 11.6, cloud)          # sash and clasp
    for f in SIDES: a.rect("head", f, 0, 7.5, REG["head"][f][2], 8, volt) if f != "front" else None
    for s in (a, b): s.texture(indigo, "folds", .2); s.texture(deep, "scales", .3); s.finish((volt,))
    return a, b


def gecko():
    """A wall climber: leaf green with sandy belly, orange spots and big round yellow eyes."""
    leaf, dleaf, sand, spot, eye, black = (76, 158, 72), (40, 96, 52), (234, 216, 160), (240, 124, 46), (250, 222, 90), (24, 28, 24)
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
    for s in (a, b): s.texture(leaf, "scales", .24); s.texture(dleaf, "scales", .24); s.texture(sand, "plates", .1); s.finish((eye,))
    return a, b


def duskfox():
    """A night runner: plum cloth, a white and russet fox face, russet cuffs with white tips."""
    plum, dplum, rust, white, amber, nose = (66, 42, 82), (38, 24, 52), (204, 94, 44), (242, 232, 220), (255, 208, 88), (34, 26, 32)
    a, b = Suit(), Suit()
    a.fill("head", rust); a.poly("head", "front", [(0, 4.5), (3, 5.5), (4, 7), (5, 5.5), (8, 4.5), (8, 8), (0, 8)], white); a.rect("head", "front", 3.4, 6, 4.6, 7, nose)
    a.rect("head", "front", 1.2, 3.2, 3, 4.2, amber); a.rect("head", "front", 5, 3.2, 6.8, 4.2, amber); a.poly("head", "front", [(0, 0), (2.4, 0), (.6, 2)], nose); a.poly("head", "front", [(8, 0), (5.6, 0), (7.4, 2)], nose)
    a.rect("head", "back", 0, 5, 8, 8, plum)
    a.fill("body", plum); a.poly("body", "front", [(1, 0), (7, 0), (4, 5)], white); a.poly("body", "front", [(0, 5), (8, 9), (8, 10.2), (0, 6.2)], dplum); a.ring("body", 10.6, 12, rust)
    a.poly("body", "back", [(4, 3), (6.4, 7), (4, 11), (1.6, 7)], rust); a.poly("body", "back", [(4, 8), (5.2, 9), (4, 11), (2.8, 9)], white)
    a.fill("arm", plum); a.ring("arm", 7, 10.5, rust); a.ring("arm", 10.5, 12, white)
    a.fill("leg", rust, 7); a.ring("leg", 10.5, 12, white)
    b.fill("body", dplum, 8); b.fill("leg", plum, 0, 9); b.ring("leg", 4, 4.6, dplum)
    for y in (7.6, 8.8): a.ring("arm", y, y + .5, dplum)          # wrapped cuffs
    a.rect("body", "front", 3.3, 10.4, 4.7, 12, amber)
    for f in ("left", "right"): a.poly("head", f, [(2, 0), (6, 0), (4, 3)], nose); a.rect("head", f, 0, 6, 8, 8, white)
    for s in (a, b): s.texture(plum, "cloth", .22); s.texture(rust, "folds", .16); s.texture(dplum, "cloth", .2); s.finish((amber,))
    return a, b


SUITS = {"skywright": skywright(), "vanguard": vanguard(), "tempest": tempest(), "gecko": gecko(), "duskfox": duskfox()}


def from_skin(path):
    """A suit made from a player skin (models/skins/<suit>.png): the armour sheet shares the skin's layout, so each
    face is copied at twice the size with the skin's raised second layer pressed onto it. Armour mirrors one arm and leg."""
    skin = Image.open(path).convert("RGBA"); a, b = Suit(), Suit(); k = skin.width // 64       # k = 2: a 128x128 skin
    cut = lambda x, y, w, h: skin.crop((x * k, y * k, (x + w) * k, (y + h) * k))
    for part, faces in REG.items():
        for x, y, w, h in faces.values():
            t = cut(x, y, w, h); ox, oy = (32, 0) if part == "head" else (0, 16)
            if (y + oy + h) * k <= skin.height: t.alpha_composite(cut(x + ox, y + oy, w, h))
            t = t.resize((w * S, h * S), Image.NEAREST)
            for sheet in ((a,) if part in ("head", "arm") else (a, b)): sheet.img.paste(t, (x * S, y * S))
    for f in SIDES: a.clear("leg", f, 0, 0, 4, 7)                     # the boots stop below the knee
    a.clear("leg", "top", 0, 0, 4, 4)
    return a, b


for n in SUITS:
    path = os.path.join(HERE, "skins", n + ".png")
    if os.path.exists(path): SUITS[n] = from_skin(path)
path = os.path.join(HERE, "skins", "falcon.png")                 # the skins are not in the repository: without them the suits are our own drawings
SUITS["falcon"] = from_skin(path) if os.path.exists(path) else vanguard()
path = os.path.join(HERE, "skins", "antman.png")
SUITS["antman"] = from_skin(path) if os.path.exists(path) else tempest()
for n in ("vader", "palpatine", "jedi", "stormtrooper", "hansolo", "chewbacca", "xwing_pilot", "tie_pilot"):       # only from their skins: nothing is drawn here
    path = os.path.join(HERE, "skins", n + ".png")
    if os.path.exists(path): SUITS[n] = from_skin(path)


def wings():
    """The Falcon's wings on the elytra layout: a steel arm along the top, then red, white and navy feathers."""
    im = Image.new("RGBA", (64 * S, 32 * S)); d = ImageDraw.Draw(im); W, H = 10 * S, 20 * S
    for x0, flip in ((24, False), (36, True)):                                       # the two broad faces, mirrored
        t = Image.new("RGBA", (W, H)); g = ImageDraw.Draw(t)
        for k in range(5):
            l, end = k * 4, H - 1 - k * 4                                          # long feathers at one edge, short at the other
            for col, stop in (((40, 58, 92), end), ((226, 228, 232), end - 12), ((166, 40, 50), end - 20)):
                stop = max(stop, 5)
                g.rectangle([l, 4, l + 3, stop], fill=col + (255,)); g.line([(l + 3, 4), (l + 3, stop)], fill=tuple(round(c * .72) for c in col) + (255,)); g.line([(l, 4), (l, stop)], fill=tuple(min(255, round(c * 1.12)) for c in col) + (255,))
            t.putpixel((l, end), (0, 0, 0, 0)); t.putpixel((l + 3, end), (0, 0, 0, 0))
        g.rectangle([0, 0, W - 1, 4], fill=(136, 144, 156, 255)); g.line([(0, 0), (W - 1, 0)], fill=(196, 202, 212, 255)); g.line([(0, 4), (W - 1, 4)], fill=(84, 92, 104, 255))
        im.paste(t.transpose(Image.FLIP_LEFT_RIGHT) if flip else t, (x0 * S, 2 * S))
    d.rectangle([24 * S, 0, 34 * S - 1, 2 * S - 1], fill=(136, 144, 156, 255))
    for x in (22, 34): d.rectangle([x * S, 2 * S, (x + 2) * S - 1, 6 * S], fill=(110, 118, 130, 255))
    return im


save(wings(), "entity/equipment/wings/falcon")
for n, (a, b) in SUITS.items():
    save(a.img, f"entity/equipment/humanoid/{n}"); save(b.img, f"entity/equipment/humanoid_leggings/{n}")
    dump({"layers": {"humanoid": [{"texture": f"mythos:{n}"}], "humanoid_leggings": [{"texture": f"mythos:{n}"}], **({"wings": [{"texture": "mythos:falcon"}]} if n == "falcon" else {})}}, f"equipment/{n}")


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


def web_shooter():
    """Spider-Man's web shooter: a red cuff with black webbing, silver cartridges and a nozzle, and a web going off."""
    im = Image.new("RGBA", (32, 32)); d = ImageDraw.Draw(im)
    out, red, lit, dark, web = (24, 14, 20, 255), (200, 28, 40, 255), (236, 70, 74, 255), (128, 14, 28, 255), (246, 249, 255, 255)
    # the web: one strand out of the nozzle, fraying at its end
    d.line([(16, 13), (27, 2)], fill=web); d.line([(17, 13), (27, 3)], fill=(206, 216, 232, 255))
    for x, y in ((23, 2), (24, 3), (29, 7), (28, 6), (29, 1), (30, 0)): d.point((x, y), fill=web)       # three short threads at its end
    # the cuff, seen a little from above
    d.ellipse([1, 14, 21, 22], fill=out); d.rectangle([1, 18, 21, 27], fill=out); d.ellipse([1, 23, 21, 31], fill=out)
    d.rectangle([2, 18, 20, 26], fill=red); d.ellipse([2, 23, 20, 30], fill=red); d.ellipse([2, 15, 20, 21], fill=lit); d.ellipse([4, 16, 18, 20], fill=(52, 10, 18, 255))
    d.rectangle([2, 19, 3, 26], fill=dark); d.rectangle([19, 19, 20, 26], fill=dark)
    for x in (5, 17): d.line([(x, 21), (x, 28)], fill=out)                       # webbing
    d.arc([2, 19, 20, 25], 20, 160, fill=out)
    # cartridges and the nozzle
    d.rectangle([7, 18, 15, 28], fill=out)
    for x in (8, 12): d.rectangle([x, 19, x + 2, 27], fill=(176, 186, 200, 255)); d.line([(x, 19), (x, 27)], fill=(238, 243, 250, 255)); d.line([(x, 24), (x + 2, 24)], fill=(92, 102, 118, 255))
    d.polygon([(9, 19), (13, 19), (18, 14), (15, 11)], fill=out); d.polygon([(11, 18), (13, 18), (16, 14), (15, 13)], fill=(214, 222, 234, 255))
    return im


flat("grapple", web_shooter())
im = Image.new("RGBA", (32, 32)); d = ImageDraw.Draw(im)                   # the jet from above, nose up
half = [(16, 1), (18, 2), (20, 6), (21, 11), (25, 15), (31, 23), (31, 26), (22, 24), (21, 28), (16, 27)]
d.polygon(half + [(31 - x, y) for x, y in half[::-1]], fill=(84, 92, 103, 255), outline=(36, 40, 47, 255))
d.polygon([(14, 4), (17, 4), (19, 9), (18, 12), (13, 12), (12, 9)], fill=(232, 138, 30, 255), outline=(47, 51, 58, 255)); d.line([(15, 4), (15, 12)], fill=(255, 196, 104, 255))
for x in (10, 18): d.rectangle([x, 16, x + 3, 27], fill=(108, 117, 129, 255), outline=(47, 51, 58, 255)); d.rectangle([x + 1, 28, x + 2, 29], fill=(255, 150, 50, 255))
d.line([(9, 20), (6, 28)], fill=(47, 51, 58, 255), width=2); d.line([(22, 20), (25, 28)], fill=(47, 51, 58, 255), width=2)
flat("kestrel", im)
ring = Image.new("RGBA", (32, 32)); d = ImageDraw.Draw(ring)              # the remover: the jet, crossed out
d.ellipse([0, 0, 31, 31], outline=(40, 10, 12, 255), width=5); d.line([(5, 26), (26, 5)], fill=(40, 10, 12, 255), width=5)
d.ellipse([1, 1, 30, 30], outline=(226, 54, 48, 255), width=3); d.line([(5, 26), (26, 5)], fill=(226, 54, 48, 255), width=3)
small = im.resize((22, 22), Image.NEAREST); im = Image.new("RGBA", (32, 32)); im.paste(small, (5, 5), small); im.alpha_composite(ring)
flat("jet_remover", im)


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


def plate(n, c, lip):          # a silver plate with a lit upper-left lip and a shaded lower-right one
    im = Image.new("RGBA", (n, n))
    for i in range(n):
        for j in range(n):
            e = min(i, j, n - 1 - i, n - 1 - j); k = 1.1 - .2 * (i + j) / (2 * n) + .035 * math.sin(j * 2.3 + i * .2)
            if e < lip: k *= 1.16 if min(i, j) == e else .62
            elif e == lip: k *= .72 if min(i, j) == e else 1.12
            im.putpixel((i, j), tuple(min(255, round(v * k)) for v in c) + (255,))
    return im


# the long sides are nearly twice as wide as tall, so this one is drawn tall: a storm knot cut into the silver
m = plate(32, (176, 184, 196), 2); d = ImageDraw.Draw(m); knot = [(19, 5), (12, 17), (19, 15), (12, 27)]
d.line([(x + 1, y + 1) for x, y in knot], fill=(228, 234, 242, 255), width=2); d.line(knot, fill=(84, 92, 108, 255), width=2)
for x in (6, 25): d.line([(x, 6), (x, 25)], fill=(112, 120, 134, 255)); d.line([(x + 1, 6), (x + 1, 25)], fill=(222, 228, 236, 255))
save(m, "item/stormmaul_head"); save(plate(16, (184, 192, 204), 1), "item/stormmaul_amber")
g = noise((112, 70, 42), 16, 6); d = ImageDraw.Draw(g)
for j in range(-4, 16, 4): d.line([(0, j), (15, j + 3)], fill=(66, 40, 24, 255)); d.line([(0, j + 1), (15, j + 4)], fill=(150, 98, 60, 255))
save(g, "item/stormmaul_grip"); save(plate(16, (120, 128, 142), 1), "item/stormmaul_trim")
HAND = {"thirdperson_righthand": {"rotation": [0, -90, 0], "translation": [0, 5, 0.5], "scale": [1, 1, 1]}, "thirdperson_lefthand": {"rotation": [0, 90, 0], "translation": [0, 5, 0.5], "scale": [1, 1, 1]},
        "firstperson_righthand": {"rotation": [0, -90, -15], "translation": [1.1, 1.6, -.6], "scale": [.5, .5, .5]}, "firstperson_lefthand": {"rotation": [0, 90, 15], "translation": [1.1, 1.6, -.6], "scale": [.5, .5, .5]},
        "gui": {"rotation": [20, 35, -40], "translation": [0, 0, 0], "scale": [.95, .95, .95]}, "ground": {"translation": [0, 2, 0], "scale": [.6, .6, .6]}, "fixed": {"rotation": [0, 90, 0], "scale": [1, 1, 1]}}
side = {f: ([0, 0, 16, 16], "#head") for f in ("east", "west")}
drum = [el([4.4, 10.8, 3], [11.6, 17.2, 13], "#amber", faces=side)]                              # a square silver block
caps = [el([3.8, 10.2, z], [12.2, 17.8, z + 2.2], "#amber") for z in (1.4, 12.4)]                  # with a heavier face at each end
dump({"textures": {"head": "mythos:item/stormmaul_head", "amber": "mythos:item/stormmaul_amber", "grip": "mythos:item/stormmaul_grip", "trim": "mythos:item/stormmaul_trim", "particle": "mythos:item/stormmaul_head"}, "display": HAND,
      "elements": drum + caps + [el([7.2, -8, 7.2], [8.8, 10.6, 8.8], "#grip", [0, 0, 3, 16]), el([6.7, 9.4, 6.7], [9.3, 10.8, 9.3], "#trim"), el([6.9, 1, 6.9], [9.1, 2, 9.1], "#trim"),
                                 el([6.8, -9.6, 6.8], [9.2, -8, 9.2], "#amber")]}, "models/item/stormmaul")
dump({"model": {"type": "minecraft:model", "model": "mythos:item/stormmaul"}}, "items/stormmaul")

N = 64
disc = lambda r: [32 - r, 32 - r, 31 + r, 31 + r]
star = lambda x, y, r: [(x + (r if k % 2 == 0 else r * .4) * math.sin(k * math.pi / 5), y - (r if k % 2 == 0 else r * .4) * math.cos(k * math.pi / 5)) for k in range(10)]
RED, WHITE, BLUE = (178, 34, 46), (226, 228, 232), (32, 52, 112)
front = Image.new("RGBA", (N, N)); d = ImageDraw.Draw(front)          # rings from the rim in: red, white, red, then blue with a star
for r, c in ((32, RED), (26, WHITE), (20.5, RED), (15, BLUE)): d.ellipse(disc(r), fill=c + (255,))
d.polygon(star(31.5, 32.5, 14), fill=(250, 250, 250, 255))


def forge(im, glow):          # brushed metal: light from the upper left, bevels where the colour changes
    src = im.copy()
    for i in range(N):
        for j in range(N):
            c = src.getpixel((i, j))
            if not c[3] or c[:3] in glow: continue
            o = [src.getpixel((max(0, min(N - 1, i + a)), max(0, min(N - 1, j + b)))) for a, b in ((-1, -1), (1, 1))]
            step = [not q[3] or sum(abs(x - y) for x, y in zip(q[:3], c[:3])) > 24 for q in o]
            r = math.hypot(i - 32, j - 32); k = 1.2 - .34 * (i + j) / (2 * N) + .05 * math.sin(r * 2.4) + .1 * math.cos(2 * math.atan2(j - 32, i - 32) + 1.6)
            k *= 1.35 if step[0] else .62 if step[1] else 1
            im.putpixel((i, j), tuple(max(0, min(255, round(v * k))) for v in c[:3]) + (255,))


forge(front, {(250, 250, 250)})
back = Image.new("RGBA", (N, N)); d = ImageDraw.Draw(back); d.ellipse(disc(32), fill=(120, 128, 140, 255)); d.ellipse(disc(28), fill=(146, 108, 72, 255)); d.rectangle([14, 24, 20, 40], fill=(70, 50, 36, 255)); d.rectangle([43, 24, 49, 40], fill=(70, 50, 36, 255))
for x in range(12, 54, 8): d.line([(x, 14), (x, 49)], fill=(112, 80, 52, 255)) if x not in (20, 44) else None
for y in (24, 40): d.rectangle([12, y - 1, 51, y + 1], fill=(120, 124, 132, 255))
forge(back, set())
save(front, "item/comet_shield_front"); save(back, "item/comet_shield_back"); save(noise(RED, 16, 6), "item/comet_shield_edge")
face = lambda z0, z1: {"from": [0, 0, z0], "to": [16, 16, z1], "faces": {"north": {"uv": [0, 0, 16, 16], "texture": "#front"}, "south": {"uv": [0, 0, 16, 16], "texture": "#back"}}}
# (bottom, left, right) of each step of the round edge, kept just inside the painted disc
half = lambda y: math.sqrt(max(0, 64 - max(abs(y - 8), abs(y - 7)) ** 2)) - .1
rows = [(y, round(8 - half(y), 2), round(8 + half(y), 2)) for y in range(1, 15)]
rim = [{"from": [x0 + .12, y + .1, 7.55], "to": [x1 - .12, y + .9, 8.45],
        "faces": {f: {"uv": [0, 0, 16, 2], "texture": "#edge"} for f in ("east", "west", "up", "down")}} for i, (y, x0, x1) in enumerate(rows)]
boss = [el([6.5, 6, 8.5], [9.5, 10, 9.3], "#back", [3, 6, 5, 10])]


def shield(disp): return {"textures": {"front": "mythos:item/comet_shield_front", "back": "mythos:item/comet_shield_back", "edge": "mythos:item/comet_shield_edge", "particle": "mythos:item/comet_shield_front"},
                          "gui_light": "front", "display": disp, "elements": [face(7.5, 8.5)] + rim + boss}


base = {"gui": {"rotation": [0, 180, 0], "scale": [.95, .95, .95]}, "ground": {"translation": [0, 2, 0], "scale": [.6, .6, .6]}, "fixed": {"rotation": [0, 180, 0], "scale": [1, 1, 1]}}
# the game mirrors the left hand itself, so both hands take the same turn: the star faces out, the straps the arm
carry = dict(base, thirdperson_righthand={"rotation": [0, -90, 0], "translation": [2.2, 2, 1], "scale": [1.05, 1.05, 1.05]}, thirdperson_lefthand={"rotation": [0, -90, 0], "translation": [2.2, 2, 1], "scale": [1.05, 1.05, 1.05]},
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

# Ant-Man's size control: a dark grip with a blue button (small) and a red one (big)
im = Image.new("RGBA", (16, 16)); d = ImageDraw.Draw(im)
d.rectangle([5, 1, 10, 14], fill=(30, 32, 38, 255)); d.rectangle([6, 2, 9, 13], fill=(96, 102, 114, 255)); d.line([(6, 2), (6, 13)], fill=(150, 156, 168, 255))
d.rectangle([7, 3, 9, 5], fill=(214, 40, 48, 255)); d.point((7, 3), fill=(255, 150, 150, 255)); d.rectangle([7, 7, 9, 9], fill=(52, 120, 226, 255)); d.point((7, 7), fill=(160, 204, 255, 255)); d.rectangle([7, 11, 9, 12], fill=(30, 32, 38, 255))
flat("size_control", im)

# the lightning the Thor suit holds while sneaking
im = Image.new("RGBA", (16, 16)); d = ImageDraw.Draw(im)
d.polygon([(10, 0), (3, 8), (7, 8), (4, 15), (13, 6), (9, 6), (13, 0)], fill=(96, 176, 255, 255)); d.line([(11, 1), (5, 7), (9, 7), (6, 12)], fill=(240, 250, 255, 255))
flat("storm_charge", im)

# the Falcon's uzis: the gun pack's own model, held the same way in both hands (its left hand is made for a two-handed grip)
uzi = {"thirdperson": {"rotation": [-7, -2, -3], "translation": [0, 1.5, -2], "scale": [.7, .7, .7]}, "firstperson": {"rotation": [0, -2, 0], "translation": [0, 5, 0]}}
dump({"parent": "qualityarmory:gun/uzi", "display": {f"{v}_{h}hand": t for v, t in uzi.items() for h in ("right", "left")}}, "models/item/falcon_uzi")
dump({"model": {"type": "minecraft:model", "model": "mythos:item/falcon_uzi"}}, "items/falcon_uzi")

# --- preview: each suit from the front and back, then the icons ------------------------------------
sheet = Image.new("RGB", (len(SUITS) * 200, 620), (150, 190, 225))
for k, (n, (a, b)) in enumerate(SUITS.items()):
    for v, (f, ox) in enumerate((("front", 0), ("back", 100))):
        man = Image.new("RGBA", (32, 64))
        def put(t, x, y): man.paste(t, (x, y), t)
        skin = Image.new("RGBA", (16, 16), (214, 168, 134, 255)); put(skin, 8, 0)
        leg = lambda sh: crop(sh.img, "leg", f)
        for sh in (b, a): put(leg(sh), 8, 40); put(leg(sh).transpose(Image.FLIP_LEFT_RIGHT), 16, 40)
        put(crop(b.img, "body", f), 8, 16); put(crop(a.img, "body", f), 8, 16); arm = crop(a.img, "arm", f); put(arm, 0, 16); put(arm.transpose(Image.FLIP_LEFT_RIGHT), 24, 16); put(crop(a.img, "head", f), 8, 0)
        man = man.resize((96, 192), Image.NEAREST); sheet.paste(man, (k * 200 + ox + 2, 10), man)
icons = [f"suit_{n}" for n in SUITS] + ["skywright_chestplate", "vanguard_helmet", "falcon_chestplate", "grapple", "kestrel"]
for k, n in enumerate(icons):
    im = Image.open(os.path.join(A, "textures/item", n + ".png")).resize((80, 80), Image.NEAREST); sheet.paste(im, (k * 98 + 12, 220), im)
for k, n in enumerate(("comet_shield_front", "comet_shield_back", "stormmaul_head")):
    im = Image.open(os.path.join(A, "textures/item", n + ".png")).resize((256, 256), Image.NEAREST); sheet.paste(im, (k * 300 + 40, 330), im)
w = Image.open(os.path.join(A, "textures/entity/equipment/wings/falcon.png")).crop((48, 4, 92, 44)).resize((264, 240), Image.NEAREST); sheet.paste(w, (930, 330), w)
sheet.save(os.path.join(HERE, "hero_preview.png"))
print(sum(len(f) for _, _, f in os.walk(A)), "pack files")
