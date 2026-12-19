"""Draws the Middle-earth skins for the panel's Skins page (auth/public/skins/me-*.png).

Standard 64x64 Minecraft skin layout (classic 4-pixel arms). Each body part is
painted face by face with a base colour and a little fabric noise, then detail
(faces, beards, hair, belts, emblems) is drawn on top.

    python3 auth/scripts/make_middle_earth_skins.py
"""
import os, random
from PIL import Image

OUT = os.path.join(os.path.dirname(__file__), "..", "public", "skins")

# (x, y, w, h) of each face: top, bottom, right, front, left, back
HEAD = dict(top=(8, 0, 8, 8), bottom=(16, 0, 8, 8), right=(0, 8, 8, 8), front=(8, 8, 8, 8), left=(16, 8, 8, 8), back=(24, 8, 8, 8))
HAT = {k: (x + 32, y, w, h) for k, (x, y, w, h) in HEAD.items()}
BODY = dict(top=(20, 16, 8, 4), bottom=(28, 16, 8, 4), right=(16, 20, 4, 12), front=(20, 20, 8, 12), left=(28, 20, 4, 12), back=(32, 20, 8, 12))
RARM = dict(top=(44, 16, 4, 4), bottom=(48, 16, 4, 4), right=(40, 20, 4, 12), front=(44, 20, 4, 12), left=(48, 20, 4, 12), back=(52, 20, 4, 12))
LARM = dict(top=(36, 48, 4, 4), bottom=(40, 48, 4, 4), right=(32, 52, 4, 12), front=(36, 52, 4, 12), left=(40, 52, 4, 12), back=(44, 52, 4, 12))
RLEG = dict(top=(4, 16, 4, 4), bottom=(8, 16, 4, 4), right=(0, 20, 4, 12), front=(4, 20, 4, 12), left=(8, 20, 4, 12), back=(12, 20, 4, 12))
LLEG = dict(top=(20, 48, 4, 4), bottom=(24, 48, 4, 4), right=(16, 52, 4, 12), front=(20, 52, 4, 12), left=(24, 52, 4, 12), back=(28, 52, 4, 12))
SIDES = ("right", "front", "left", "back")


class Skin:
    def __init__(self, seed):
        self.im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        self.r = random.Random(seed)

    def px(self, x, y, c, jitter=0):
        if jitter:
            j = self.r.randint(-jitter, jitter)
            c = tuple(max(0, min(255, v + j)) for v in c[:3]) + (c[3] if len(c) > 3 else 255,)
        elif len(c) == 3:
            c = c + (255,)
        self.im.putpixel((x, y), c)

    def rect(self, box, c, jitter=6, rows=None):
        x, y, w, h = box
        for j in range(h):
            if rows and not (rows[0] <= j < rows[1]):
                continue
            for i in range(w):
                self.px(x + i, y + j, c, jitter)

    def part(self, part, c, jitter=6, faces=("top", "bottom") + SIDES, rows=None):
        for f in faces:
            self.rect(part[f], c, jitter, rows if f in SIDES else None)

    def save(self, name):
        self.im.save(os.path.join(OUT, name))


SKIN = (226, 178, 140)
SKIN_PALE = (236, 200, 170)


def face(s, eye=(60, 90, 160), brow=(60, 45, 30), mouth=(150, 90, 80), skin=SKIN):
    x, y = HEAD["front"][:2]
    s.rect(HEAD["front"], skin, 4)
    s.px(x + 1, y + 4, (255, 255, 255)); s.px(x + 2, y + 4, eye)
    s.px(x + 5, y + 4, eye); s.px(x + 6, y + 4, (255, 255, 255))
    for i in (1, 2, 5, 6):
        s.px(x + i, y + 3, brow)
    s.px(x + 3, y + 6, mouth); s.px(x + 4, y + 6, mouth)
    for f in ("top", "right", "left", "back", "bottom"):
        s.rect(HEAD[f], skin, 4)


def hair(s, c, long=False, fringe=2):
    s.rect(HEAD["top"], c, 10)
    for f in ("right", "left", "back"):
        s.rect(HEAD[f], c, 10, rows=(0, 8 if long else 4))
    s.rect(HEAD["front"], c, 10, rows=(0, fringe))
    if long:
        s.rect(BODY["back"], c, 10, rows=(0, 5))


def beard(s, c, length=3, over_body=0):
    x, y = HEAD["front"][:2]
    for j in range(8 - length, 8):
        for i in range(8):
            if j == 8 - length and i in (3, 4):
                continue                    # the mouth shows above the beard
            s.px(x + i, y + j, c, 10)
    for f in ("right", "left"):
        s.rect(HEAD[f], c, 10, rows=(8 - length, 8))
    if over_body:
        bx, by = BODY["front"][:2]
        for j in range(over_body):
            for i in range(1, 7) if j < over_body - 1 else range(2, 6):
                s.px(bx + i, by + j, c, 10)


def gandalf():
    s = Skin(1)
    grey, dark = (140, 140, 145), (95, 95, 100)
    face(s, eye=(70, 110, 170))
    beard(s, (210, 210, 210), length=4, over_body=9)
    s.rect(HEAD["front"], (205, 205, 205), 8, rows=(0, 1))
    for f in ("right", "left", "back"):
        s.rect(HEAD[f], (200, 200, 200), 8, rows=(0, 7))
    for part in (BODY, RARM, LARM, RLEG, LLEG):
        s.part(part, grey, 8)
    beard(s, (210, 210, 210), length=4, over_body=9)
    s.rect(BODY["front"], dark, 4, rows=(7, 8))                  # belt
    s.rect(BODY["back"], dark, 4, rows=(7, 8))
    for part in (RLEG, LLEG):
        s.rect(part["front"], (70, 60, 50), 6, rows=(10, 12))      # boots under the robe
    # the pointed hat on the hat layer
    hg = (120, 120, 128)
    for f in ("top",) + SIDES:
        s.rect(HAT[f], hg, 8, rows=(0, 2) if f in SIDES else None)
    s.save("me-gandalf.png")


def aragorn():
    s = Skin(2)
    face(s, eye=(90, 110, 80))
    hair(s, (55, 40, 30), long=True, fringe=1)
    beard(s, (60, 45, 35), length=2)
    for part in (BODY, RARM, LARM):
        s.part(part, (52, 62, 45), 8)                            # ranger's green-grey coat
    s.rect(BODY["front"], (85, 60, 40), 6, rows=(6, 7))          # belt
    s.rect(BODY["front"], (40, 48, 36), 6, rows=(0, 1))
    for part in (RLEG, LLEG):
        s.part(part, (70, 55, 42), 8)
        for f in SIDES:
            s.rect(part[f], (45, 35, 28), 6, rows=(7, 12))           # boots
    for part in (RARM, LARM):
        for f in SIDES:
            s.rect(part[f], (90, 70, 50), 6, rows=(9, 12))           # leather bracers
    s.save("me-aragorn.png")


def legolas():
    s = Skin(3)
    face(s, eye=(80, 130, 200), skin=SKIN_PALE)
    hair(s, (230, 210, 140), long=True, fringe=1)
    for part in (BODY, RARM, LARM):
        s.part(part, (95, 120, 80), 8)                           # green tunic
    s.rect(BODY["front"], (170, 170, 160), 6, rows=(0, 4))       # silver collar
    s.rect(BODY["front"], (110, 85, 55), 4, rows=(7, 8))
    for part in (RARM, LARM):
        for f in SIDES:
            s.rect(part[f], SKIN_PALE, 4, rows=(10, 12))
    for part in (RLEG, LLEG):
        s.part(part, (85, 70, 55), 8)
        for f in SIDES:
            s.rect(part[f], (60, 50, 40), 6, rows=(8, 12))
    x, y = BODY["back"][:2]                                      # quiver strap
    for j in range(12):
        s.px(x + min(7, j * 7 // 11), y + j, (110, 80, 50))
    s.save("me-legolas.png")


def frodo():
    s = Skin(4)
    face(s, eye=(60, 120, 210))
    hair(s, (70, 50, 35), long=False, fringe=2)
    for f in ("right", "left", "back"):
        s.rect(HEAD[f], (70, 50, 35), 12, rows=(0, 5))
    s.part(BODY, (225, 220, 200), 6)                             # shirt
    s.rect(BODY["front"], (170, 130, 60), 8, rows=(1, 9))        # waistcoat
    x, y = BODY["front"][:2]
    for j in range(1, 9):
        s.px(x + 3, y + j, (225, 220, 200)); s.px(x + 4, y + j, (225, 220, 200))
    s.rect(BODY["front"], (150, 40, 40), 4, rows=(0, 1))         # red scarf
    for part in (RARM, LARM):
        s.part(part, (225, 220, 200), 6)
        for f in SIDES:
            s.rect(part[f], SKIN, 4, rows=(10, 12))
    for part in (RLEG, LLEG):
        s.part(part, (110, 85, 60), 8)
        for f in SIDES:
            s.rect(part[f], SKIN, 4, rows=(8, 12))                 # bare hobbit feet
            s.rect(part[f], (70, 50, 35), 12, rows=(8, 9))
    s.save("me-frodo.png")


def gimli():
    s = Skin(5)
    face(s, eye=(90, 70, 50))
    beard(s, (150, 70, 35), length=5, over_body=10)
    s.rect(HEAD["top"], (150, 150, 155), 10)                     # steel helm
    for f in SIDES:
        s.rect(HEAD[f], (150, 150, 155), 10, rows=(0, 3))
    for part in (BODY, RARM, LARM):
        s.part(part, (120, 120, 125), 14)                        # mail
    beard(s, (150, 70, 35), length=5, over_body=10)
    s.rect(BODY["front"], (100, 70, 40), 6, rows=(10, 11))
    for part in (RLEG, LLEG):
        s.part(part, (95, 70, 45), 8)
        for f in SIDES:
            s.rect(part[f], (55, 40, 30), 6, rows=(8, 12))
    s.save("me-gimli.png")


def gondor():
    s = Skin(6)
    face(s, eye=(80, 90, 110))
    steel, black = (170, 170, 175), (35, 35, 40)
    s.rect(HEAD["top"], steel, 8)
    for f in SIDES:
        s.rect(HEAD[f], steel, 8, rows=(0, 3))
    s.rect(HEAD["front"], steel, 8, rows=(0, 2))
    for f in ("right", "left"):                                  # cheek guards
        s.rect(HEAD[f], steel, 8, rows=(0, 7))
    for part in (BODY, RARM, LARM, RLEG, LLEG):
        s.part(part, black, 6)
    s.rect(BODY["front"], steel, 6, rows=(0, 7))
    x, y = BODY["front"][:2]                                     # the White Tree
    for (i, j) in ((3, 1), (4, 1), (2, 2), (3, 2), (4, 2), (5, 2), (3, 3), (4, 3), (3, 4), (4, 4), (3, 5), (4, 5), (2, 6), (5, 6)):
        s.px(x + i, y + j, (245, 245, 240))
    for part in (RARM, LARM):
        for f in SIDES:
            s.rect(part[f], steel, 6, rows=(0, 4))
    s.save("me-gondor-soldier.png")


def elrond():
    s = Skin(7)
    face(s, eye=(70, 60, 50))
    hair(s, (40, 30, 25), long=True, fringe=1)
    x, y = HEAD["front"][:2]
    for i in range(8):
        s.px(x + i, y + 1, (210, 170, 60))                       # circlet
    for part in (BODY, RARM, LARM, RLEG, LLEG):
        s.part(part, (110, 30, 40), 8)                           # wine-red robe
    for part in (BODY,):
        s.rect(part["front"], (200, 160, 60), 4, rows=(0, 1))
        s.rect(part["front"], (200, 160, 60), 4, rows=(7, 8))
    bx, by = BODY["front"][:2]
    for j in range(12):
        s.px(bx + 3, by + j, (200, 160, 60), 4)
    s.save("me-elrond.png")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for f in (gandalf, aragorn, legolas, frodo, gimli, gondor, elrond):
        f()
    print("ok")
