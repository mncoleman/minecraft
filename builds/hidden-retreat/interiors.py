"""Rooms of the lodge, the lift, the under-cliff passage, the falls, plaza and forecourt."""
from furnish import *
from lodge import *

SPECIAL = {"signs": [], "containers": [], "entities": [], "lifts": [], "commands": []}
MAP = []


def sign(w, x, y, z, f, lines, wood="birch", hang_=False):
    w.set(x, y, z, f"{wood}_wall_sign[facing={f}]"); SPECIAL["signs"].append(((x, y, z), list(lines)))


def build(w):
    for k in SPECIAL: SPECIAL[k].clear()
    MAP.clear()
    shell(w)
    stairs_(w); lift(w); great_hall(w); living(w); music(w); dining_room(w); library(w); turret(w)
    baths(w); grotto(w); kitchen(w); workshop(w); alchemy(w)
    master(w); cherry(w); corridor(w); suites(w); moon(w); galleries(w)
    outside_doors(w); terraces(w); passage(w); falls(w); plaza(w); forecourt(w); replant(w); lamps(w); names(w)


def names(w):
    """room names beside the doors, and how the hidden shelf works"""
    rows = [((126, 151, 76), "south", ["", "Lake Suite", "", ""]), ((126, 151, 84), "east", ["", "Willow Suite", "", ""]), ((128, 151, 85), "west", ["", "Bath", "", ""]),
            ((156, 151, 116), "north", ["", "Forest Suite", "", ""]), ((165, 151, 116), "north", ["", "Starlight", "Suite", ""]), ((174, 151, 116), "north", ["", "Moon Suite", "", ""]),
            ((123, 144, 73), "south", ["", "Music Room", "", ""]), ((164, 144, 117), "west", ["", "Library", "", ""]), ((166, 144, 123), "east", ["", "Dining Hall", "", ""]),
            ((164, 137, 117), "west", ["", "Workshop", "", ""]), ((166, 137, 123), "east", ["", "Kitchen", "", ""]), ((124, 137, 65), "south", ["", "Cellar", "", ""]),
            ((173, 144, 119), "south", ["Take the last", "book from the", "low shelf ->", ""]), ((172, 145, 115), "east", ["Lever: opens", "the shelf from", "inside", ""])]
    for p, f, l in rows:
        dx, dz = DIR[f]; sup = w.name(p[0] - dx, p[1], p[2] - dz)
        if w.name(*p) == "air" and not is_air(sup) and "pane" not in sup and "fence" not in sup: sign(w, *p, f, l)
        else: print("sign blocked", p, w.name(*p), sup)
    for z in (119, 127):                                       # lanterns half way up the grand stair
        for y in range(134, 142):
            if w.name(107, y, z).endswith(("_fence", "_wall")): w.set(107, y, z, "stripped_dark_oak_log[axis=y]"); w.set(107, y + 1, z, "lantern"); break


# ---------------------------------------------------------------- circulation
def stairs_(w):
    # living level -> baths: one flight under the south end of the living hall, going east
    for i in range(3, 8):
        for z in (87, 88): w.set(125 + i, F1, z, "air")
    for i in range(7):
        x = 126 + i; y = F1 - i          # descends east from the living hall
        for z in (87, 88): w.set(x, y, z, stair("birch", "west")); w.set(x, y - 1, z, stair("dark_oak", "east", True) if i < 6 else "dark_oak_planks")
        for z in (87, 88):
            for k in range(1, 4): w.set(x, y + k, z, "air") if y + k <= F1 + 3 else None
    for x in range(126, 134):
        w.set(x, F1 + 1, 86, "pale_oak_fence")
    w.set(133, F1, 87, "birch_planks"); w.set(133, F1, 88, "birch_planks")
    w.set(126, F1 + 1, 86, "stripped_dark_oak_log[axis=y]"); w.set(126, F1 + 2, 86, "lantern")
    for z in (87, 88): w.set(133, F1 + 1, z, "pale_oak_fence")
    # garden wing: two equal flights stacked at the north-west corner
    for F in (F0, F1):
        for i in range(7):
            x = 152 + i
            for z in (113, 114):
                w.set(x, F + 1 + i, z, stair("birch", "east"))
                if i: w.set(x, F + i, z, stair("dark_oak", "west", True))
                if i >= 3: w.set(x, F + 7, z, "air" if i < 6 else stair("birch", "east"))
            w.set(x, F + 1 + i, 115, "air")
        for i in range(3, 7): w.set(152 + i, F + 8, 115, "pale_oak_fence")
        w.set(154, F + 8, 115, "stripped_dark_oak_log[axis=y]"); w.set(154, F + 9, 115, "lantern")
        for z in (113, 114): w.set(154, F + 8, z, "pale_oak_fence") if F == F1 else None
    for z in (113, 114, 115): w.set(159, F1, z, "dark_oak_planks"); w.set(159, F2, z, "dark_oak_planks")


LX0, LX1, LZ0, LZ1 = 129, 133, 89, 93           # lift shaft outer walls; car 130..132, 90..92
LB = 68                                          # floor block of the lake level


def lift(w):
    for x in range(LX0, LX1 + 1):
        for z in range(LZ0, LZ1 + 1):
            e = x in (LX0, LX1) or z in (LZ0, LZ1); c = x in (LX0, LX1) and z in (LZ0, LZ1)
            for y in range(LB - 1, F2 + 7):
                if y == LB - 1: b = "polished_diorite"
                elif not e: b = "air"
                elif y < F0 - 1: b = "calcite" if not c else "polished_diorite"
                elif x == LX1: continue                                # the wing's own east wall
                elif c: b = "stripped_dark_oak_log[axis=y]"
                else: b = "pale_oak_planks" if y % 7 in (F0 % 7, (F0 + 6) % 7, (F0 + 1) % 7) else "tinted_glass" if False else "birch_planks"
                w.set(x, y, z, b)
            w.set(x, F2 + 7, z, "dark_oak_planks") if e or True else None
    for y in range(LB + 6, F0 - 2, 8): w.set(LX1 - 0, y, 91, "ochre_froglight")
    stops = []
    for y, n in ((LB, "Lake and gardens"), (F0, "Baths"), (F1, "Living hall"), (F2, "Bedrooms")):
        door(w, LX0, y + 1, 91, "east", "iron"); w.set(LX0, y, 91, "smooth_quartz")
        for z in (90, 92):
            for k in (1, 2, 3): w.set(LX0, y + k, z, "stripped_dark_oak_log[axis=y]")
        w.set(LX0, y + 3, 91, "chiseled_quartz_block")
        w.set(LX0 - 1, y + 3, 90, "air")
        w.set(LX0 - 1, y + 3, 92, "lantern[hanging=true]") if False else None
        sign(w, LX0 - 1, y + 3, 91, "west", ["", "Lift: click", "the door", ""])
        for x in (130, 131, 132):
            for z in (90, 91, 92): w.set(x, y, z, "air")
        stops.append({"y": y, "name": n, "shaft_door": [LX0, y + 1, 91]})
    # the cabin, parked at the lowest stop
    for x in (130, 131, 132):
        for z in (90, 91, 92):
            w.set(x, LB, z, "birch_planks" if (x + z) % 2 else "pale_oak_planks"); w.set(x, LB + 3, z, "pearlescent_froglight" if (x, z) == (131, 91) else "pale_oak_planks")
    for x, z in ((130, 90), (132, 90), (130, 92), (132, 92)):
        for k in (1, 2): w.set(x, LB + k, z, "pale_oak_fence")
    SPECIAL["lifts"].append(dict(action="create", id="retreat-lodge", name="Lodge lift", capture=True, car_height=4, car_from=[130, LB, 90], car_to=[132, LB, 92], stops=stops))


# ---------------------------------------------------------------- main level
def great_hall(w):
    cx, cz = BC
    # imperial stair: five wide up to a landing, then left and right to the gallery
    y = F1 + 1
    for i in range(4):
        for s in range(-2, 3):
            w.set(cx + s, y + i, cz + 2 + i, stair("birch", "south"))
            for k in range(y, y + i): w.set(cx + s, k, cz + 2 + i, "pale_oak_planks")
        for s in (-3, 3):
            for k in range(y, y + i + 1): w.set(cx + s, k, cz + 2 + i, "pale_oak_planks")
            w.set(cx + s, y + i + 1, cz + 2 + i, "pale_oak_fence")
    for s in range(-3, 4):
        for z in range(cz + 6, cz + 10):
            w.set(cx + s, y + 3, z, "birch_planks" if abs(s) < 3 and cz + 6 < z < cz + 9 else "dark_oak_planks")
            for k in range(y, y + 3): w.set(cx + s, k, z, "pale_oak_planks" if (abs(s) == 3 or z in (cz + 6, cz + 9)) else "air")
    for sgn, f in ((-1, "west"), (1, "east")):
        for i in range(3):
            x = cx + sgn * (4 + i)
            for z in range(cz + 6, cz + 10):
                w.set(x, y + 4 + i, z, stair("birch", f)); w.set(x, y + 3 + i, z, stair("dark_oak", OPP[f], True))
                for k in range(1, 4): w.set(x, y + 4 + i + k, z, "air")
                if i < 2 and z in (cz + 6,): w.set(x, y + 5 + i, z, "air")
            w.set(x, y + 5 + i, cz + 5, "pale_oak_fence"); w.set(x, y + 4 + i, cz + 5, "pale_oak_planks"); w.set(x, y + 3 + i, cz + 5, "pale_oak_planks")
        for z in range(cz + 6, cz + 10): w.set(cx + sgn * 7, F2, z, "dark_oak_planks")
    for s in range(-3, 4): w.set(cx + s, y + 4, cz + 9, "pale_oak_fence")
    for s, z in ((-3, cz + 6), (3, cz + 6)): w.set(cx + s, y + 4, z, "stripped_dark_oak_log[axis=y]"); w.set(cx + s, y + 5, z, "lantern")
    for s in (-3, 3): w.set(cx + s, y + 1, cz + 2, "stripped_dark_oak_log[axis=y]"); w.set(cx + s, y + 2, cz + 2, "lantern"); w.set(cx + s, y, cz + 2, "stripped_dark_oak_log[axis=y]")
    # white tree of the house in a planter behind the landing, seen under the dome
    for x, z in disc(cx, cz + 11, 1): pass
    # gallery balustrade round the opening
    hole = disc(cx, cz, 8)
    ring = {p for p in edge8(grow(hole, 1)) if p not in hole}
    for x, z in ring:
        if cz + 6 <= z <= cz + 9 and abs(x - cx) <= 9: continue
        w.set(x, F2 + 1, z, "pale_oak_fence"); w.set(x, F2, z, "dark_oak_planks")
    for i in range(12):
        a = 2 * math.pi * i / 12
        x, z = min(ring, key=lambda p: math.hypot(p[0] - cx - 8.8 * math.cos(a), p[1] - cz - 8.8 * math.sin(a)))
        if cz + 5 <= z <= cz + 10: continue
        for k in range(1, 7): w.set(x, F1 + k, z, COL + "[axis=y]")
        w.set(x, F2 + 1, z, "stripped_dark_oak_log[axis=y]"); w.set(x, F2 + 2, z, "lantern")
        for f, (dx, dz) in DIR.items():
            if (x + dx, z + dz) in ring | hole and w.name(x + dx, F1 + 6, z + dz) == "air": w.set(x + dx, F1 + 6, z + dz, stair("pale_oak", OPP[f], True))
    # ceiling under the dome: night sky with stars, a three-tier chandelier on chains
    c = FT + 19
    for q in range(FT + 21 - 1, F2 + 7, -1):
        if w.name(cx, q, cz) == "air": w.set(cx, q, cz, "iron_chain[axis=y]")
    for r, yy in ((5, F2 + 6), (3, F2 + 8), (1, F2 + 10)):
        rr = edge8(disc(cx, cz, r))
        for x, z in rr: w.set(x, yy, z, "dark_oak_fence")
        for i, (x, z) in enumerate(sorted(rr, key=lambda p: math.atan2(p[1] - cz, p[0] - cx))):
            if i % 3 == 0: w.set(x, yy - 1, z, "lantern[hanging=true]"); w.set(x, yy + 1, z, "candle[candles=4,lit=true]")
        for f, (dx, dz) in DIR.items():
            for i in range(1, r): w.set(cx + dx * i, yy, cz + dz * i, "dark_oak_fence")
        w.set(cx, yy, cz, "pearlescent_froglight")
    # floor furniture round the edge
    for a, item in ((200, "statue"), (160, "statue"), (335, "statue"), (25, "statue")):
        x, z = cx + round(11.6 * math.cos(math.radians(a))), cz + round(11.6 * math.sin(math.radians(a)))
        statue(w, x, F1 + 1, z, "east" if x < cx else "west", "star" if a in (200, 335) else "standing")
    for x, z in ((117, 101), (135, 101), (117, 115), (135, 115)):
        planter(w, x, F1 + 1, z, "flowering_azalea")
    for x in (120, 132):
        for z in (103,):
            pass
    sofa(w, 116, F1 + 1, 105, "east", 3, "white_wool"); sofa(w, 136, F1 + 1, 105, "west", 3, "white_wool")
    # upper gallery: display shelves, seats and trailing plants
    for a in range(0, 360, 30):
        x, z = cx + round(12.6 * math.cos(math.radians(a + 11))), cz + round(12.6 * math.sin(math.radians(a + 11)))
        if (x, z) in B and (x, z) not in edge8(B) and w.name(x, F2 + 1, z) == "air" and not (z < 97):
            w.set(x, F2 + 1, z, ["potted_flowering_azalea_bush", "decorated_pot", "pale_oak_log[axis=y]"][a // 30 % 3] if a % 90 else "stripped_birch_log[axis=y]")
            if a % 90 == 0 or a // 30 % 3 == 2: w.set(x, F2 + 1, z, "chiseled_quartz_block"); w.set(x, F2 + 2, z, "amethyst_cluster[facing=up]" if a % 60 else "waxed_oxidized_copper_golem_statue[copper_golem_pose=sitting,facing=%s]" % ("east" if x < cx else "west"))
    for a in range(0, 360, 45):
        x, z = cx + round(11.3 * math.cos(math.radians(a + 22))), cz + round(11.3 * math.sin(math.radians(a + 22)))
        if w.name(x, F2, z).endswith(("planks", "log")): hang(w, x, F2, z, 1)
        hang(w, x, FT + 1, z, 2) if not is_air(w.name(x, FT + 1, z)) else None


def living(w):
    y = F1 + 1
    partition(w, [(x, 72) for x in range(119, 134)], F1, arch=[(x, 72) for x in range(124, 129)])
    hearth(w, 133, y, 80, "west", F2 + 7 + 14)
    rug(w, 122, 75, 129, 85, y, "gray", "white", "light_gray")
    # sunken-feeling lounge: three sofas round a long low table
    sofa(w, 125, y, 76, "south", 5); sofa(w, 125, y, 84, "north", 5); sofa(w, 121, y, 80, "east", 3)
    coffee(w, [(124, 80), (125, 80), (126, 80)], y, deco=("candle[candles=4,lit=true]", "potted_white_tulip", "decorated_pot"))
    coffee(w, [(124, 79), (125, 79), (126, 79)], y, deco=(None, "candle[candles=2,lit=true]", None))
    chandelier(w, 125, F2, 80, 3, 2)
    for z in (75, 85): hang(w, 121, F2, z, 1); hang(w, 130, F2, z, 1)
    for x in (120, 124, 128): hang(w, x, F2, 91, 1)
    # window seats along the lake side
    for z0 in (81, 85, 89):
        for z in (z0, z0 + 1): w.set(119, y, z, stair("pale_oak", "west"))
        w.set(119, y, z0 + 2, "barrel[facing=up]"); w.set(119, y + 1, z0 + 2, "potted_white_tulip")
    planter(w, 119, y, 73, "azalea"); 
    books(w, [(x, 73) for x in range(129, 134)], y, 5, "south")
    armchair(w, 130, y, 75, "south")
    w.set(133, y, 84, "chiseled_quartz_block"); w.set(133, y + 1, 84, "potted_flowering_azalea_bush")
    sign(w, 128, F1 + 3, 71, "north", ["", "<- Living Hall", "", ""]) if False else None


def music(w):
    y = F1 + 1
    rug(w, 121, 62, 131, 69, y, "light_blue", "white")
    # grand piano: eight tuned note blocks as the keys (dirt under each for the piano sound)
    for i in range(8):
        w.set(123 + i, F1, 66, "dirt"); w.set(123 + i, y, 66, "note_block[note=%d,instrument=harp]" % [6, 8, 10, 11, 13, 15, 17, 18][i])
        w.set(123 + i, y + 1, 66, "air")
    for x in range(123, 131):
        for z in (63, 64, 65):
            if (x - 123) + (65 - z) * 0 <= 7 - (65 - z) * 2 or z == 65:
                w.set(x, y, z, "dark_oak_slab[type=top]"); w.set(x, y + 1, z, "air")
    for x in range(123, 128): w.set(x, y + 1, 63, "dark_oak_trapdoor[facing=south,half=bottom,open=true]")
    w.set(123, y, 63, "dark_oak_fence"); w.set(123, y + 1, 65, "candle[candles=3,lit=true]"); w.set(130, y + 1, 65, "candle[candles=3,lit=true]")
    for x in (126, 127): w.set(x, y, 68, slab("dark_oak"))
    # harp and cello
    w.set(120, y, 61, "gold_block"); 
    for k in range(1, 4): w.set(120, y + k, 61, "pale_oak_fence")
    w.set(120, y + 4, 61, stair("pale_oak", "north", True)); w.set(120, y + 4, 60, slab("pale_oak", True))
    for k in range(0, 4): w.set(120, y + k, 60, "iron_chain[axis=y]") if k else w.set(120, y, 60, slab("pale_oak"))
    w.set(132, y, 60, "stripped_birch_wood"); w.set(132, y + 1, 60, "birch_trapdoor[facing=south,half=bottom,open=true]"); w.set(132, y + 1, 60, "dark_oak_fence"); w.set(132, y + 2, 60, "dark_oak_fence")
    w.set(131, y, 60, stair("dark_oak", "north"))
    w.set(133, y, 70, "jukebox"); w.set(133, y + 1, 70, "air"); w.set(132, y, 70, "barrel[facing=north]"); w.set(132, y + 1, 70, "potted_azalea_bush")
    for x in (121, 124, 128, 131): armchair(w, x, y, 70, "north") if x in (121, 128) else None
    chandelier(w, 126, F2, 65, 2, 2)
    for x, z in ((121, 61), (131, 61), (121, 69), (131, 69)): hang(w, x, F2, z, 1)
    planter(w, 119, y, 66, "flowering_azalea"); planter(w, 133, y, 65, "azalea")
    SPECIAL["containers"].append(((132, y, 70), [dict(item=f"music_disc_{n}", count=1) for n in ("cat", "wait", "chirp", "far", "mellohi", "strad", "otherside", "relic", "precipice", "creator")]))


def dining_room(w):
    y = F1 + 1
    partition(w, [(165, z) for z in range(113, 128)], F1, arch=[(165, z) for z in range(118, 123)])
    rug(w, 153, 117, 163, 124, y, "light_gray", "white")
    dining(w, 154, 162, 120, y)
    for x in (155, 161): chandelier(w, x, F2, 120, 2, 2)
    for x, z in ((152, 125), (158, 125), (163, 125), (162, 115)): hang(w, x, F2, z, 1)
    # sideboard with display shelves, and a self-serve buffet
    for i, x in enumerate(range(160, 165)):
        w.set(x, y, 113, "barrel[facing=south]" if i % 2 == 0 else "stripped_birch_log[axis=y]")
        w.set(x, y + 1, 113, ["candle[candles=4,lit=true]", "cake", "decorated_pot", "cake", "candle[candles=4,lit=true]"][i])
        w.set(x, y + 3, 113, "pale_oak_shelf[facing=south]")
    for x in (151, 164): planter(w, x, y, 127, "flowering_azalea")
    for x in (155, 156, 157): w.set(x, y, 127, stair("pale_oak", "south"))


def library(w):
    y = F1 + 1
    # books on the north and west walls, hidden study in the north-east corner
    books(w, [(x, 113) for x in range(166, 171)], y, 5, "south", 1)
    books(w, [(166, z) for z in range(114, 117)], y, 5, "east", 2); books(w, [(166, z) for z in range(124, 128)], y, 5, "east", 3)
    # study walls: x 171..177, z 113..116 is the secret room; its front is this bookcase at z=117
    for i, x in enumerate(range(171, 178)):
        for k in range(6): w.set(x, y + k, 117, "bookshelf" if k < 5 else BEAM + "[axis=x]")
    for k in range(6): 
        for z in range(113, 117): w.set(171, y + k, z, "bookshelf" if k < 5 else BEAM + "[axis=z]")
    secret_door(w)
    # reading tables and globe
    rug(w, 168, 119, 176, 125, y, "green", "light_gray")
    for x in (170, 174):
        w.set(x, y, 122, "dark_oak_slab[type=top]"); w.set(x + 1, y, 122, "dark_oak_slab[type=top]"); w.set(x, y + 1, 122, "candle[candles=4,lit=true]"); w.set(x + 1, y + 1, 122, "lectern[facing=north]" if False else "potted_fern")
        w.set(x, y, 121, stair("birch", "north")); w.set(x + 1, y, 123, stair("birch", "south"))
    w.set(168, y, 126, "lectern[facing=north]"); w.set(177, y, 126, "pale_oak_fence"); w.set(177, y + 1, 126, "conduit") if False else w.set(177, y, 126, "cartography_table")
    for x in (171, 172, 173): w.set(x, y, 127, stair("pale_oak", "south"))
    for x, z in ((170, 119), (171, 119)): w.set(x, y, z, 'air') if False else None
    armchair(w, 168, y, 119, "south", "dark_oak"); 
    chandelier(w, 172, F2, 122, 3, 2); hang(w, 168, F2, 115, 1); hang(w, 167, F2, 126, 1); hang(w, 177, F2, 126, 1)
    # rolling ladder
    for k in range(4): w.set(168, y + k, 114, "ladder[facing=south]")


def secret_door(w):
    """The shelf in the library's niche slides aside when the marked bookcase is used.

    Chiseled bookshelf (175,143,118) remembers which of its six slots was touched last ->
    comparator gives 1-6 -> six dust, so only slot 6 (bottom right) reaches the target block ->
    the torch on it goes out -> both sticky pistons let go and pull the two shelves in.
    Any other slot shuts it again. All wiring is under the study's raised floor.
    A lever inside does the same from the study.
    """
    y = F1 + 1
    X = range(171, 178)
    for x in X:                                                # mechanism layer, then the visible bookcase in front
        for k in range(6):
            w.set(x, y + k, 117, "dark_oak_planks")
            w.set(x, y + k, 118, ("stripped_dark_oak_log[axis=y]" if x in (171, 177) else "bookshelf") if k < 5 else BEAM + "[axis=x]")
    for z in range(113, 118):
        for k in range(6): w.set(171, y + k, z, "bookshelf" if k < 5 else BEAM + "[axis=z]")
    for k in range(5): w.set(171, y + k, 118, "stripped_dark_oak_log[axis=y]")
    # niche in front of the sliding shelves
    for k in (0, 1): w.set(174, y + k, 118, "air")
    w.set(174, y + 2, 118, stair("dark_oak", "north", True)); w.set(173, y + 2, 118, "stripped_dark_oak_log[axis=x]"); w.set(175, y + 2, 118, "stripped_dark_oak_log[axis=x]")
    w.set(173, y, 118, "bookshelf"); w.set(173, y + 1, 118, "bookshelf")
    for k in (0, 1):
        w.set(172, y + k, 117, "sticky_piston[facing=east,extended=true]")
        w.set(173, y + k, 117, "piston_head[facing=east,type=sticky,short=false]")
        w.set(174, y + k, 117, "bookshelf")
    w.set(174, F1, 117, "dark_oak_planks"); w.set(174, F1, 118, "dark_oak_planks")
    # the marked bookcase and its reader
    w.set(175, y, 118, "chiseled_bookshelf[facing=south," + ",".join(f"slot_{q}_occupied=true" for q in range(6)) + "]")
    w.set(175, y + 1, 118, "chiseled_bookshelf[facing=south,slot_0_occupied=true,slot_2_occupied=true,slot_4_occupied=true]") if False else None
    w.set(175, y, 117, "comparator[facing=south]")
    # raised study floor over the wiring
    for x in range(172, 178):
        for z in range(113, 117):
            w.set(x, y, z, "dark_oak_planks"); w.set(x, y + 1, z, parquet("dark_oak_planks", "stripped_dark_oak_log[axis=x]", 1)(x, z))
            for k in range(2, 6): w.set(x, y + k, z, "air")
    for x, z in ((175, 116), (175, 115), (175, 114), (174, 114), (173, 114), (172, 114)): w.set(x, y, z, "redstone_wire")
    w.set(172, y, 115, "target"); w.set(172, y, 116, "redstone_wall_torch[facing=south,lit=true]"); w.set(172, y + 1, 116, "polished_diorite")
    # steps up into the study
    w.set(174, y, 116, stair("dark_oak", "north")); w.set(174, y, 115, "dark_oak_planks"); w.set(174, y + 1, 115, stair("dark_oak", "north"))
    for k in (1, 2, 3): w.set(174, y + k, 116, "air")
    # way out: lever in a floor well, standing on the target block
    w.set(172, y + 1, 115, "lever[face=floor,facing=north,powered=false]")
    sign(w, 172, y + 3, 116, "north", ["Lever: opens", "the shelf", "from inside", ""], "dark_oak") if False else None
    for z in range(113, 117):
        for k in range(1, 7): w.set(178, F1 + k, z, "pale_oak_planks" if z != 116 else COL + "[axis=y]")
    for x in range(171, 178):
        for k in range(1, 7): w.set(x, F1 + k, 112, WALL if x != 174 else COL + "[axis=y]")
    study(w)


def study(w):
    """hidden study: desk, treasure, charts and a crystal lamp"""
    y = F1 + 3
    for x in range(172, 178):
        for k in range(4): w.set(x, y + k, 113, "bookshelf" if x not in (174, 175) else "air")
    w.set(174, y, 113, "dark_oak_slab[type=top]"); w.set(175, y, 113, "dark_oak_slab[type=top]"); w.set(174, y + 1, 113, "candle[candles=4,lit=true]"); w.set(175, y + 1, 113, "potted_crimson_roots")
    w.set(175, y, 114, stair("dark_oak", "south")); w.set(174, y + 3, 113, "bookshelf"); w.set(175, y + 3, 113, "bookshelf")
    w.set(177, y, 114, "ender_chest[facing=west]"); w.set(177, y, 115, "barrel[facing=west]"); w.set(177, y + 1, 115, "candle[candles=3,lit=true]"); w.set(177, y, 116, "calcite"); w.set(177, y + 1, 116, "amethyst_cluster[facing=up]"); w.set(176, y, 116, "cartography_table"); w.set(176, y + 1, 116, "lantern")
    hang(w, 175, F2, 115, 1); hang(w, 173, F2, 114, 1)
    SPECIAL["containers"].append(((177, y, 115), [dict(item="diamond", count=16), dict(item="emerald", count=32), dict(item="ender_pearl", count=16), dict(item="golden_apple", count=8), dict(item="name_tag", count=4), dict(item="spyglass", count=1)]))


def turret(w):
    y = F1 + 1; cx, cz = EC
    for x, z in disc(cx, cz, 3): w.set(x, y, z, ("white" if math.hypot(x - cx, z - cz) < 1.8 else "light_blue") + "_carpet")
    w.set(cx, y, cz, "stripped_pale_oak_log[axis=y]"); 
    for f, (dx, dz) in DIR.items(): w.set(cx + dx, y, cz + dz, slab("pale_oak", True))
    for a in (-1, 1):
        for b in (-1, 1): w.set(cx + a, y, cz + b, slab("pale_oak", True))
    w.set(cx, y + 1, cz, "candle[candles=4,lit=true]"); w.set(cx - 1, y + 1, cz + 1, "potted_lily_of_the_valley"); w.set(cx + 1, y + 1, cz - 1, "flower_pot"); w.set(cx + 1, y + 1, cz, "candle[candles=1,lit=true]")
    for f, (dx, dz) in DIR.items():
        if f in ("north", "east", "south", "west"): w.set(cx + dx * 3, y, cz + dz * 3, stair("birch", f)) if f != "west" else w.set(cx - 3, y, cz, stair("birch", "west"))
    for f, x, z in (("south", 184, 114), ("south", 190, 114), ("north", 183, 126), ("north", 191, 126)): planter(w, x, y, z, "azalea")
    chandelier(w, cx, F2, cz, 3, 2)
    for a in range(0, 360, 60):
        x, z = cx + round(6 * math.cos(math.radians(a + 30))), cz + round(6 * math.sin(math.radians(a + 30))); hang(w, x, F2, z, 1)


# ---------------------------------------------------------------- lower level
def baths(w):
    y = F0 + 1
    # warm pool with an infinity edge over the lake
    for x in range(118, 127):
        for z in range(65, 86):
            if x == 118: continue
            for yy in range(F0 - 3, F0): w.set(x, yy, z, "calcite")
    for x in range(119, 126):
        for z in range(66, 85):
            e = x == 125 or z in (66, 84)
            w.set(x, F0, z, "water"); w.set(x, F0 - 1, z, "smooth_quartz_slab[type=bottom,waterlogged=true]" if e else "water")
            w.set(x, F0 - 2, z, "sea_lantern" if (x - 119) % 3 == 1 and (z - 66) % 4 == 2 else "prismarine_bricks" if (x + z) % 2 else "dark_prismarine")
    for z in range(65, 86): w.set(126, F0, z, "smooth_quartz")
    for x in range(119, 127): w.set(x, F0, 65, "smooth_quartz"); w.set(x, F0, 85, "smooth_quartz")
    for x, z in ((121, 70), (123, 78), (120, 81), (122, 74)): w.set(x, y, z, "lily_pad" if z % 4 else "lily_pad")
    # bubbling plunge pool
    for x in range(129, 134):
        for z in range(66, 71):
            e = x == 129 or z in (66, 70) or x == 133
            if e and x < 134: w.set(x, y, z, "smooth_quartz_stairs[facing=%s,half=bottom]" % ("east" if x == 129 else "south" if z == 66 else "north") if x < 133 else "smooth_quartz")
            else:
                w.set(x, y, z, "bubble_column[drag=false]"); w.set(x, F0, z, "bubble_column[drag=false]"); w.set(x, F0 - 1, z, "soul_sand"); 
            w.set(x, F0 - 1, z, "calcite") if e else None; w.set(x, F0 - 2, z, "calcite")
    # loungers facing the lake
    for z in (72, 76, 80):
        w.set(129, y, z, stair("birch", "east")); w.set(128, y, z, slab("birch")); w.set(130, y, z, "air")
        w.set(129, y, z + 1, "barrel[facing=up]"); w.set(129, y + 1, z + 1, "candle[candles=3,lit=true]")
    for z in range(72, 84, 1):
        if z % 4 == 2: w.set(133, y, z, "stripped_birch_log[axis=y]"); w.set(133, y + 1, z, "lantern")
        else: w.set(133, y, z, stair("pale_oak", "east") if z % 4 != 0 else "potted_azalea_bush")
    for z in (68, 74, 80):
        hang(w, 122, F1, z, 2); hang(w, 128, F1, z + 1, 1); hang(w, 131, F1, z, 1)
    for x, z in ((119, 86), (124, 92), (119, 92)): planter(w, x, y, z, "flowering_azalea")
    for x in (121, 126): hang(w, x, F1, 90, 1)
    sofa(w, 121, y, 92, "north", 3, "light_blue_wool")
    # vines trailing from the arcade
    for z in (69, 73, 77, 81, 85): w.set(119, F0 + 6, z, "pale_hanging_moss[tip=true]") if False else None
    cellar(w)


def cellar(w):
    y = F0 + 1
    partition(w, [(x, 64) for x in range(119, 134)], F0, "birch_planks", arch=[(x, 64) for x in range(125, 128)])
    for x in range(119, 134):
        for h in range(4):
            if 119 <= x <= 133 and not 125 <= x <= 127: 
                w.set(x, y + h, 59, "barrel[facing=south]" if (x + h) % 3 else "stripped_dark_oak_log[axis=x]")
    for x in range(125, 128): w.set(x, y, 59, "barrel[facing=up]"); w.set(x, y + 1, 59, "candle[candles=4,lit=true]"); w.set(x, y + 3, 59, "dark_oak_shelf[facing=south]")
    for x in (121, 131):
        w.set(x, y, 62, "barrel[facing=up]"); w.set(x, y + 1, 62, "candle[candles=3,lit=true]")
        for f in ("west", "east"): w.set(x + DIR[f][0], y, 62, stair("dark_oak", f))
    for x in (121, 126, 131): hang(w, x, F1, 61, 2)
    for x in (119, 133): w.set(x, y, 63, "water_cauldron[level=3]" if x == 133 else "decorated_pot")


def grotto(w):
    """lounge under the great hall round a coral aquarium"""
    cx, cz = BC; y = F0 + 1
    fish = aquarium(w, disc(cx, cz, 3), y, y + 4)
    SPECIAL["entities"] += [("tropical_fish", *p) for p in fish[::max(1, len(fish) // 10)][:10]]
    ring = edge8(disc(cx, cz, 4))
    for x, z in ring: w.set(x, y, z, stair("pale_oak", "west" if x > cx and abs(x - cx) >= abs(z - cz) else "east" if x < cx and abs(x - cx) >= abs(z - cz) else "north" if z > cz else "south"))
    # curved bar on the east side
    for a in range(-50, 51, 6):
        x, z = cx + round(9.5 * math.cos(math.radians(a))), cz + round(9.5 * math.sin(math.radians(a))); w.set(x, y, z, "dark_oak_planks"); w.set(x, y + 1, z, slab("smooth_quartz") if a % 24 else "candle[candles=3,lit=true]")
    for a in range(-40, 41, 10):
        x, z = cx + round(12.6 * math.cos(math.radians(a))), cz + round(12.6 * math.sin(math.radians(a)))
        if (x, z) not in edge8(B): w.set(x, y, z, "barrel[facing=west]" if a % 20 else "brewing_stand"); w.set(x, y + 1, z, "decorated_pot" if a % 20 else "air")
    for a in (120, 150, 180, 210):
        x, z = cx + round(10.8 * math.cos(math.radians(a))), cz + round(10.8 * math.sin(math.radians(a)))
        w.set(x, y, z, stair("dark_oak", "west")); w.set(x + 1, y, z, "dark_oak_trapdoor[half=top,open=false]"); w.set(x + 1, y + 1, z, "candle[candles=3,lit=true]"); w.set(x + 2, y, z, stair("dark_oak", "east"))
    for a in range(0, 360, 30):
        x, z = cx + round(7 * math.cos(math.radians(a))), cz + round(7 * math.sin(math.radians(a))); hang(w, x, F1, z, 2 if a % 60 else 1)
        x, z = cx + round(12 * math.cos(math.radians(a + 15))), cz + round(12 * math.sin(math.radians(a + 15)))
        if (x, z) in B - edge8(B): hang(w, x, F1, z, 1)


def kitchen(w):
    y = F0 + 1
    partition(w, [(165, z) for z in range(113, 128)], F0, arch=[(165, z) for z in range(118, 123)])
    top = "smooth_quartz_slab[type=top]"
    for i, x in enumerate(range(151, 165)):                          # counter under the south windows
        w.set(x, y, 127, ["barrel[facing=north]", "smoker[facing=north,lit=false]", "smooth_quartz", "blast_furnace[facing=north]", "water_cauldron[level=3]", "furnace[facing=north]", "smooth_quartz"][i % 7])
    for x, b in ((153, "potted_azalea_bush"), (157, "candle[candles=3,lit=true]"), (160, "decorated_pot"), (164, "cake")): w.set(x, y + 1, 127, b) if not is_air(w.name(x, y, 127)) else None
    for x in range(155, 162):                                        # island
        for z in (120, 121): w.set(x, y, z, "stripped_birch_log[axis=y]" if x in (155, 161) else top)
        w.set(x, y + 1, 120, {155: "lantern", 157: "cake", 159: "potted_red_mushroom", 161: "lantern"}.get(x, "air")); w.set(x, y + 1, 121, {156: "candle[candles=2,lit=true]", 158: "stonecutter[facing=south]", 160: "decorated_pot"}.get(x, "air"))
        if x % 2 == 0: w.set(x, y, 123, stair("dark_oak", "south"))
        w.set(x, F0 + 5, 120, "dark_oak_trapdoor[half=top,open=false]")
        if x % 2: w.set(x, F0 + 4, 120, "lantern[hanging=true]" if x in (157, 161) else "iron_chain[axis=y]")
        w.set(x, F0 + 6, 120, "iron_chain[axis=y]") if x in (155, 158, 161) else None
    for z in range(116, 127):                                        # pantry wall
        if z in range(116, 121): continue
        for k in range(4): w.set(151, y + k, z, "barrel[facing=east]" if k != 2 else "bookshelf" if False else "birch_shelf[facing=east]" if False else "barrel[facing=east]")
    for x, z in ((153, 117), (162, 117), (153, 124), (163, 124), (160, 114)): hang(w, x, F1, z, 1)
    for x in range(160, 165): w.set(x, y, 113, "barrel[facing=south]" if x % 2 else "hay_block[axis=y]"); w.set(x, y + 1, 113, "melon" if x == 161 else "pumpkin" if x == 163 else "barrel[facing=south]" if x % 2 == 0 else "air")
    SPECIAL["containers"].append(((155 if False else 151, y, 121), [dict(item="bread", count=32), dict(item="cooked_beef", count=32), dict(item="golden_carrot", count=32), dict(item="cookie", count=32), dict(item="apple", count=32), dict(item="sweet_berries", count=32)]))


def workshop(w):
    """enchanting circle and maker's bench"""
    y = F0 + 1; cx, cz = 172, 118
    w.set(cx, y, cz, "enchanting_table")
    for x in range(cx - 2, cx + 3):
        for z in range(cz - 2, cz + 3):
            if max(abs(x - cx), abs(z - cz)) == 2 and z != cz + 2 and not (abs(x - cx) == 2 and abs(z - cz) == 2 and False):
                w.set(x, y, z, "bookshelf"); w.set(x, y + 1, z, "bookshelf" if (x + z) % 2 or z == cz - 2 else "candle[candles=4,lit=true]")
    for i, b in enumerate(["crafting_table", "smithing_table", "anvil[facing=east]", "grindstone[face=floor,facing=north]", "loom[facing=north]", "cartography_table", "fletching_table", "stonecutter[facing=north]"]): w.set(167 + i, y, 127, b)
    for x in (175, 176, 177): w.set(x, y, 127, "barrel[facing=north]"); w.set(x, y + 1, 127, "lantern" if x == 176 else "air")
    for z in (124, 125): 
        for k in range(3): w.set(177, y + k, z, "barrel[facing=west]")
    w.set(167, y, 114, "ender_chest[facing=south]"); w.set(168, y, 113, "chest[facing=south,type=right]"); w.set(169, y, 113, "chest[facing=south,type=left]"); w.set(167, y, 113, "blast_furnace[facing=south]")
    for x, z in ((168, 122), (172, 123), (176, 122), (168, 116), (176, 114)): hang(w, x, F1, z, 1)
    w.set(cx, F1 - 1, cz, "pearlescent_froglight")


def alchemy(w):
    """potion room in the turret foot"""
    y = F0 + 1; cx, cz = EC
    for x, z in disc(cx, cz, 2): w.set(x, F0, z, "verdant_froglight" if (x, z) == (cx, cz) else "dark_prismarine" if math.hypot(x - cx, z - cz) > 1.5 else "prismarine_bricks")
    w.set(cx, y, cz, "water_cauldron[level=3]")
    for f, (dx, dz) in DIR.items():
        if f != "west": w.set(cx + dx * 2, y, cz + dz * 2, "brewing_stand"); 
    for a in range(-75, 256, 15):
        if 160 < a % 360 < 200: continue
        x, z = cx + round(6.6 * math.cos(math.radians(a))), cz + round(6.6 * math.sin(math.radians(a)))
        if (x, z) in edge8(E): continue
        i = int(hsh(x, z, 7) * 6)
        w.set(x, y, z, "barrel[facing=up]" if i % 2 else "stripped_dark_oak_log[axis=y]")
        w.set(x, y + 1, z, ["potted_crimson_fungus", "candle[candles=3,lit=true]", "potted_warped_fungus", "brewing_stand", "amethyst_cluster[facing=up]", "decorated_pot"][i])
    for a in range(0, 360, 60): hang(w, cx + round(4 * math.cos(math.radians(a))), F1, cz + round(4 * math.sin(math.radians(a))), 1 + a // 60 % 2, "soul_lantern" if a // 60 % 2 else "lantern")


# ---------------------------------------------------------------- bedrooms
def corridor(w):
    partition(w, [(x, 75) for x in range(119, 134)], F2, doors=[(127, 75)]); door(w, 127, F2 + 1, 75, "north", "birch")
    partition(w, [(125, z) for z in range(76, 94)], F2, doors=[(125, 85)]); door(w, 125, F2 + 1, 85, "west", "birch")
    partition(w, [(129, z) for z in range(76, 89)], F2, "birch_planks", doors=[(129, 84)]); door(w, 129, F2 + 1, 84, "east", "birch")
    for z in range(76, 94): w.set(127, F2 + 1, z, "white_carpet"); w.set(126, F2 + 1, z, "gray_carpet"); w.set(128, F2 + 1, z, "gray_carpet") if not (z in (91,)) else None
    for z in (78, 83, 88, 92): hang(w, 127, FT, z, 1)
    for z in (80, 87): w.set(128, F2 + 1, z, "stripped_birch_log[axis=y]"); w.set(128, F2 + 2, z, "potted_flowering_azalea_bush")
    ceiling(w)


def ceiling(w):
    """lay ceilings under the roofs so rooms read as rooms"""
    for m in (A, C, E, L):
        for x, z in m - edge(m):
            w.set(x, FT, z, "birch_planks" if (x + z) % 5 else "pale_oak_planks")
    # rooms below the coloured floors keep a plain timber ceiling
    for m in (rect(119, 76, 124, 93), rect(130, 76, 132, 88), rect(151, 118, 158, 127), rect(160, 118, 168, 127), disc(*EC, 7)):
        for x, z in m:
            if w.name(x, F2 - 1, z) == "air": w.set(x, F2 - 1, z, "birch_slab[type=top]" if (x + z) % 4 else "pale_oak_slab[type=top]")
    for x, z in B - disc(*BC, 9) - edge8(B): w.set(x, FT, z, "birch_planks") if w.name(x, FT, z) == "air" else None


def master(w):
    """the Lake Suite: canopy bed, private balcony on two sides, quartz bath"""
    y = F2 + 1
    rug(w, 121, 61, 131, 71, y, "light_gray", "white", "light_blue")
    bed(w, 126, y, 73, "north", "light_blue", "white")
    sofa(w, 122, y, 67, "west", 3, "white_wool"); w.set(120, y, 67, "dark_oak_trapdoor[half=top,open=false]"); w.set(120, y + 1, 67, "candle[candles=3,lit=true]")
    hearth_small(w, 133, y, 66, "west")
    armchair(w, 130, y, 63, "south"); armchair(w, 130, y, 69, "north")
    wardrobe(w, 119, y, 74, "north", 3); desk(w, 121, y, 59, "south", 3)
    vanity(w, 133, y, 60, "west", 3) if False else None
    planter(w, 119, y, 59, "flowering_azalea"); planter(w, 133, y, 59, "azalea")
    chandelier(w, 126, FT, 66, 3, 2)
    for x, z in ((121, 61), (131, 61), (121, 71), (131, 71)): hang(w, x, FT, z, 1)
    # bath, reached from the corridor and beside the chimney
    for x in range(130, 134):
        for z in range(76, 89): w.set(x, F2, z, "polished_diorite" if (x + z) % 2 else "smooth_quartz")
    tub(w, 131, y, 77, "south", 2); vanity(w, 130, y, 88, "north", 3) if False else None
    for i, z in enumerate((85, 86, 87)): w.set(133, y, z, "water_cauldron[level=3]" if i == 1 else "smooth_quartz"); w.set(133, y + 1, z, ["candle[candles=4,lit=true]", "air", "potted_white_tulip"][i])
    hang(w, 131, FT, 86, 1); hang(w, 131, FT, 78, 1); w.set(130, y, 88, "barrel[facing=up]"); w.set(130, y + 1, 88, "lantern")


def hearth_small(w, x, y, z, f):
    for s in (-1, 0, 1):
        for h in range(5):
            put(w, x, y, z, f, 0, s, ("campfire[lit=true,facing=%s]" % f if h == 0 else "air") if s == 0 and h < 2 else "polished_diorite" if h < 4 else "calcite", h)
    for s in (-1, 0, 1): put(w, x, y, z, f, 1, s, stair("smooth_quartz", OPP[f], True), 2)
    put(w, x, y, z, f, 0, 0, "polished_diorite", 2); w.set(x, y - 1, z, "polished_diorite")
    put(w, x, y, z, f, 1, -1, "candle[candles=3,lit=true]", 3); put(w, x, y, z, f, 1, 1, "potted_allium", 3)


def cherry(w):
    """Willow Suite: white and pale grey under a pale willow canopy with trailing moss"""
    y = F2 + 1
    for x in range(119, 125):
        for z in range(76, 94): w.set(x, F2, z, "stripped_pale_oak_log[axis=z]" if x in (119, 124) else "birch_planks" if (x + z // 2) % 4 else "pale_oak_planks")
    rug(w, 120, 80, 123, 91, y, "light_gray", "white")
    bed(w, 121, y, 78, "south", "white", "light_gray", "pale_oak_log[axis=y]")
    for x in (119, 124):
        for k in range(5): w.set(x, y + k, 76, "pale_oak_log[axis=y]")
    for x in range(119, 125):
        for z in range(76, 81):
            if hsh(x, z, 9) < (.95 if z < 79 else .55):
                w.set(x, y + 5, z, "pale_oak_leaves[persistent=true]")
                if w.name(x, y + 4, z) == "air" and hsh(x, z, 12) < .5 and z != 76:
                    long = w.name(x, y + 3, z) == "air" and x in (119, 124)
                    w.set(x, y + 4, z, "pale_hanging_moss[tip=%s]" % ("false" if long else "true"))
                    if long: w.set(x, y + 3, z, "pale_hanging_moss[tip=true]")
    sofa(w, 122, y, 92, "north", 3, "white_wool"); coffee(w, [(122, 90)], y, deco=("candle[candles=3,lit=true]",))
    wardrobe(w, 124, y, 88, "west", 2)
    planter(w, 119, y, 93, "azalea"); w.set(119, y, 91, "barrel[facing=up]"); w.set(119, y + 1, 91, "potted_white_tulip")
    chandelier(w, 121, FT, 85, 2, 2); hang(w, 121, FT, 91, 1); hang(w, 120, FT, 80, 1)


def suites(w):
    """three garden suites off a north corridor: Forest, Starlight, and the Moon suite with the round turret bedroom"""
    y = F2 + 1
    partition(w, [(x, 117) for x in range(151, 178)], F2, doors=[(155, 117), (164, 117), (173, 117)])
    for x in (155, 164, 173): door(w, x, y, 117, "south", "dark_oak")
    for x in (159, 169): partition(w, [(x, z) for z in range(118, 128)], F2, "birch_planks")
    for x in range(160, 178): w.set(x, y, 115, "white_carpet"); w.set(x, y, 114, "gray_carpet"); w.set(x, y, 116, "gray_carpet")
    for x in (161, 166, 171, 176): hang(w, x, FT, 115, 1)
    hang(w, 152, FT, 115, 1); hang(w, 156, FT, 116, 1)
    for x in (163, 167, 171, 175): w.set(x, y, 113, "stripped_birch_log[axis=y]"); w.set(x, y + 1, 113, ["potted_azalea_bush", "candle[candles=4,lit=true]"][x // 4 % 2])
    # Forest suite 151..158: moss floor inlay, birch trees as bedposts, leaf canopy
    for x in range(151, 159):
        for z in range(118, 128): w.set(x, F2, z, "moss_block" if 152 <= x <= 157 and 121 <= z <= 126 and hsh(x, z, 4) < .8 else "stripped_birch_log[axis=x]")
    bed(w, 152, y, 121, "east", "green", "white", "birch_log[axis=y]")
    for x in range(151, 156):
        for z in range(119, 125):
            if hsh(x, z, 5) < .75: w.set(x, y + 4, z, "azalea_leaves[persistent=true]" if hsh(x, z, 6) < .6 else "flowering_azalea_leaves[persistent=true]")
    wardrobe(w, 158, y, 119, "west", 2, "birch"); sofa(w, 155, y, 127, "north", 3, "lime_wool", "birch"); w.set(152, y, 127, "moss_block"); w.set(152, y + 1, 127, "azalea")
    w.set(158, y, 126, "firefly_bush") if False else planter(w, 158, y, 126, "fern")
    hang(w, 157, FT, 122, 2); hang(w, 154, FT, 126, 1); hang(w, 156, FT, 119, 1)
    # Starlight suite 160..168: deep blue, amethyst and end rods set in a dark ceiling
    for x in range(160, 169):
        for z in range(118, 128):
            w.set(x, F2, z, "dark_oak_planks" if (x + z) % 4 else "stripped_dark_oak_log[axis=x]"); w.set(x, FT, z, "blue_concrete" if hsh(x, z, 8) > .16 else "sea_lantern")
    rug(w, 161, 120, 167, 125, y, "blue", "light_blue", "white")
    bed(w, 163, y, 126 if False else 119, "south", "blue", "light_blue", "stripped_dark_oak_log[axis=y]") if False else bed(w, 168, y, 121, "west", "blue", "light_blue", "stripped_dark_oak_log[axis=y]")
    w.set(160, y, 126, "calcite"); w.set(160, y + 1, 126, "amethyst_cluster[facing=up]"); w.set(160, y, 119, "calcite"); w.set(160, y + 1, 119, "amethyst_cluster[facing=up]")
    desk(w, 160, y, 121, "east", 3) if False else None
    for z in (121, 122, 123): w.set(160, y, z, slab("dark_oak", True))
    w.set(160, y + 1, 121, "candle[candles=4,lit=true]"); w.set(160, y + 1, 123, "decorated_pot"); w.set(161, y, 122, stair("birch", "east"))
    wardrobe(w, 166, y, 118, "south", 2) if False else None
    for x in (161, 166): hang(w, x, FT, 124, 2, "soul_lantern"); 
    hang(w, 164, FT, 120, 1); hang(w, 164, FT, 126, 1)
    # Moon suite sitting room 170..177
    rug(w, 171, 119, 176, 125, y, "gray", "white")
    sofa(w, 173, y, 126, "north", 4, "white_wool"); coffee(w, [(173, 123), (174, 123)], y)
    books(w, [(170, z) for z in range(121, 126)], y, 4, "east", 9); wardrobe(w, 176, y, 118, "south", 2)
    chandelier(w, 174, FT, 122, 2, 2); hang(w, 171, FT, 119, 1)


def moon(w):
    """round bedroom under the turret roof: circular bed under a crescent"""
    y = F2 + 1; cx, cz = EC
    for x, z in disc(cx, cz, 7): w.set(x, F2, z, "pale_oak_planks" if math.hypot(x - cx, z - cz) > 4.6 else "stripped_pale_oak_log[axis=x]")
    for x, z in disc(cx + 2, cz, 3) - disc(cx + 2, cz, 1): w.set(x, y, z, "white_carpet")
    bed(w, cx + 6, y, cz, "west", "white", "white", "stripped_pale_oak_log[axis=y]")
    # crescent moon of froglight on the ceiling
    for x, z in disc(cx, cz, 4):
        w.set(x, FT, z, "pearlescent_froglight" if math.hypot(x - cx - 1.6, z - cz - 1) > 3.4 else "blue_concrete")
    for x, z in disc(cx, cz, 7) - disc(cx, cz, 4) - edge8(E): w.set(x, FT, z, "blue_concrete" if hsh(x, z, 3) > .1 else "sea_lantern")
    for a in (60, 120, 240, 300):
        x, z = cx + round(6 * math.cos(math.radians(a))), cz + round(6 * math.sin(math.radians(a)))
        w.set(x, y, z, "chiseled_quartz_block"); w.set(x, y + 1, z, "amethyst_cluster[facing=up]" if a in (60, 300) else "candle[candles=4,lit=true]")
        hang(w, cx + round(5 * math.cos(math.radians(a))), FT, cz + round(5 * math.sin(math.radians(a))), 2)


def galleries(w):
    """glass gallery over the falls, both floors"""
    for F in (F1, F2):
        y = F + 1; top = F + 7
        for x in (140, 144, 148): hang(w, x, top, 118, 2 if F == F1 else 1)
        for x in (139, 143, 147):
            if w.name(x, F + 1, 115) == "air": w.set(x, y, 115, "moss_block"); w.set(x, y + 1, 115, "flowering_azalea" if x != 143 else "azalea")
            if x != 143: w.set(x, y, 121, stair("pale_oak", "south")); w.set(x + 1, y, 121, stair("pale_oak", "south"))
        for x in range(139, 150, 2): w.set(x, F + 6, 115, "cave_vines[berries=true]") if False else None
    # light under the glass floor
    for x in range(140, 148, 3): w.set(x, F1 - 1, 115, "ochre_froglight"); w.set(x, F1 - 1, 121, "ochre_froglight")


# ---------------------------------------------------------------- outside
def outside_doors(w):
    def set_door(x, z, F, f):
        w.set(x, F, z, "dark_oak_planks"); door(w, x, F + 1, z, f, "dark_oak")
        w.set(x, F + 3, z, "pale_oak_slab[type=bottom]") if False else None
    for x, z, f in ((118, 76, "east"), (118, 68, "east"), (124, 58, "south"), (134, 76, "west"), (160, 128, "north"), (168, 128, "north"), (144, 122, "north")): set_door(x, z, F1, f)
    for x, z, f in ((118, 84, "east"), (118, 64, "east"), (128, 58, "south"), (156, 128, "north"), (164, 128, "north"), (172, 128, "north")): set_door(x, z, F2, f)
    for x, z, f in ((112, 108, "east"), (187, 128, "north"), (195, 120, "west")):
        for dy in (1, 2, 3): w.set(x, F1 + dy, z, "air")
        set_door(x, z, F1, f); w.set(x, F1 + 3, z, GL)
    ns = ((112, 107), (112, 109), (186, 128), (188, 128), (195, 119), (195, 121))
    for x, z in ns:
        for dy in range(1, 5): w.set(x, F1 + dy, z, "stripped_dark_oak_log[axis=y]")


def terraces(w):
    """deck furniture, planters and lanterns under the balconies"""
    y = F1 + 1
    for z in (64, 72, 84, 92):
        w.set(114, y, z, stair("birch", "east")); w.set(114, y, z + 1, "barrel[facing=up]"); w.set(114, y + 1, z + 1, "candle[candles=3,lit=true]"); w.set(114, y, z + 2, stair("birch", "east"))
    for z in range(61, 94, 8):
        if w.name(117, F2, z) != "air": hang(w, 116, F2, z, 1)
    for x in range(120, 134, 6): hang(w, x, F2, 56, 1)
    for x in range(152, 178, 6): hang(w, x, F2, 130, 1)
    for x in (154, 162, 170):
        w.set(x, y, 131, stair("birch", "north")); w.set(x + 1, y, 131, "barrel[facing=up]"); w.set(x + 1, y + 1, 131, "candle[candles=3,lit=true]"); w.set(x + 2, y, 131, stair("birch", "north"))
    for x, z in ((119, 126), (150, 131), (179, 131), (117, 56)): planter(w, x, y, z, "flowering_azalea")
    # eave lanterns hang from every roof edge
    ra = edge(grow(A, 2, False)); rc = edge(grow(C, 2, False))
    for m in (ra, rc):
        for x, z in m:
            if (x + z) % 9 == 0 and is_air(w.name(x, FT, z)) and not is_air(w.name(x, FT + 1, z)): w.set(x, FT, z, "lantern[hanging=true]")
    for x, z in edge8(disc(*BC, 17)):
        if (x * 3 + z) % 10 == 0 and is_air(w.name(x, FT, z)) and not is_air(w.name(x, FT + 1, z)): w.set(x, FT, z, "lantern[hanging=true]")


def tunnel_seg(w, x0, z0, x1, z1, fl, along, step0=0):
    """arched passage, 3 wide: calcite ribs, birch floor, glow-berry vines and amethyst niches. fl(i) = floor block y"""
    n = max(abs(x1 - x0), abs(z1 - z0)); dx, dz = (x1 > x0) - (x1 < x0), (z1 > z0) - (z1 < z0); px, pz = (0, 1) if dx else (1, 0)
    for i in range(n + 1):
        x, z = x0 + dx * i, z0 + dz * i; F = fl(i); rib = i % 6 == 0
        for s in range(-3, 4):
            a, b = x + px * s, z + pz * s
            for h in range(-1, 6):
                yy = F + h
                if h <= 0: m = ("birch_planks" if abs(s) < 2 else "polished_diorite") if h == 0 else "calcite"
                elif abs(s) == 3 or h == 5 or (abs(s) == 2 and not (0 < h < 4)): m = "calcite" if not rib else "polished_diorite"
                elif abs(s) == 2: m = "stripped_pale_oak_log[axis=y]" if rib else ("air" if h < 4 else "calcite")
                else: m = "air"
                if abs(s) == 2 and not rib and h in (1,): m = ("moss_block" if i % 3 else "calcite")
                if abs(s) == 2 and not rib and h == 2: m = "amethyst_cluster[facing=up]" if i % 6 == 3 else ("fern" if i % 3 else "air")
                w.set(a, yy, b, m)
        if rib:
            for s in (-1, 1): w.set(x + px * s, F + 4, z + pz * s, stair("pale_oak", {(1, 0): ("west", "east"), (0, 1): ("north", "south")}[(px, pz)][0 if s < 0 else 1], True))
            w.set(x, F + 4, z, "lantern[hanging=true]") 
        elif i % 6 == 3: w.set(x, F + 4, z, "cave_vines[berries=true]"); w.set(x + px * -1, F + 4, z + pz * -1, "cave_vines[berries=true]")


def passage(w):
    """Lake Gate - lift - Moon Gate, under the ridge"""
    tunnel_seg(w, 127, 91, 127, 147, lambda i: LB + max(0, min(6, i - 40)), "z")
    tunnel_seg(w, 127, 91, 127, 58, lambda i: LB, "z")
    tunnel_seg(w, 127, 58, 101, 58, lambda i: LB, "x")
    # lobby round the lift door
    for x in range(122, 129):
        for z in range(87, 96):
            for h in range(-1, 7):
                e = x == 122 or z in (87, 95); yy = LB + h
                if h <= 0: b = parquet()(x, z) if h == 0 else "calcite"
                elif h == 6: b = "calcite"
                elif e and not (125 < x < 129): b = "calcite" if (x + z) % 4 else "stripped_pale_oak_log[axis=y]"
                elif e: continue
                else: b = "air"
                w.set(x, yy, z, b)
    for k in range(1, 6): w.set(128, LB + k, 88, "stripped_pale_oak_log[axis=y]"); w.set(128, LB + k, 94, "stripped_pale_oak_log[axis=y]")
    chandelier(w, 125, LB + 6, 91, 2, 1); planter(w, 123, LB + 1, 88, "azalea"); planter(w, 123, LB + 1, 94, "azalea")
    for z in (90, 91, 92): w.set(123, LB + 1, z, stair("birch", "west"))
    door(w, LX0, LB + 1, 91, "east", "iron")
    for z in (90, 92):
        for k in (1, 2, 3): w.set(LX0, LB + k, z, "stripped_dark_oak_log[axis=y]")
    w.set(LX0, LB + 3, 91, "chiseled_quartz_block"); w.set(128, LB + 3, 91, "birch_wall_sign[facing=west]")
    # the tunnel lining crossed the lift shaft: open it again and put the cabin back
    for x in (130, 131, 132):
        for z in (90, 91, 92):
            c = x != 131 and z != 91
            for y in range(LB + 1, LB + 7): w.set(x, y, z, "air")
            w.set(x, LB, z, "birch_planks" if (x + z) % 2 else "pale_oak_planks"); w.set(x, LB + 3, z, "pearlescent_froglight" if (x, z) == (131, 91) else "pale_oak_planks")
            if c:
                for k in (1, 2): w.set(x, LB + k, z, "pale_oak_fence")
    # clean stair up to the Moon Gate: six steps
    for i in range(41, 47):
        for x in (126, 127, 128): w.set(x, LB + i - 40, 91 + i, stair("birch", "south"))
    # turn at the north corner and gates at both mouths
    for x, z, f in ((126, 58, "w"),):
        for h in range(1, 5):
            for a in range(125, 130):
                for b in range(56, 61):
                    if abs(a - 127) <= 1 or abs(b - 58) <= 1: w.set(a, LB + h, b, "air") if h < 4 or (abs(a - 127) <= 1 and abs(b - 58) <= 1) else None
    w.set(127, LB + 4, 58, "lantern[hanging=true]")
    gate(w, 101, LB, 58, "west"); gate(w, 127, LB + 6, 147, "south")


def gate(w, x, F, z, f):
    """elven portal: pointed arch with copper leaf-lanterns"""
    dx, dz = DIR[f]; px, pz = DIR[CW[f]]
    for a in (0, 1):
        for s in range(-4, 5):
            for h in range(1, 9):
                p, q = x + dx * a + px * s, z + dz * a + pz * s
                if abs(s) <= 1 and h <= 5 - abs(s) or abs(s) == 2 and h <= 3: b = "air"
                elif abs(s) <= 3 and h <= 8 - abs(s): b = "calcite" if (abs(s) + h) % 3 else "polished_diorite"
                elif abs(s) == 4 and h <= 5: b = "stripped_pale_oak_log[axis=y]" if a else "calcite"
                else: continue
                w.set(p, F + h, q, b)
            p, q = x + dx * a + px * s, z + dz * a + pz * s
            w.set(p, F, q, "birch_planks" if abs(s) < 2 else "pale_oak_planks")
    for s in (-4, 4): w.set(x + dx + px * s, F + 6, z + dz + pz * s, "lantern")
    w.set(x + dx, F + 9, z + dz, "pale_oak_fence"); w.set(x + dx, F + 10, z + dz, "end_rod"); w.set(x + dx, F + 5, z + dz, "lantern[hanging=true]")
    for a in range(2, 5):
        for s in range(-2, 3):
            for h in range(1, 6): clear_cell(w, x + dx * a + px * s, F + h, z + dz * a + pz * s)


def falls(w):
    """a stone lip under the gallery, fed at nine points, lets the spring fall clear of the building"""
    for x in range(139, 151):
        for z in (121, 122, 123):
            for y in (130, 131): w.set(x, y, z, "calcite" if (x + y) % 3 else "polished_diorite")
        w.set(x, 132, 121, "polished_diorite"); w.set(x, 132, 122, "polished_diorite"); w.set(x, 132, 123, "polished_diorite" if x in (139, 150) else "water")
    for x in (139, 150): w.set(x, 133, 123, "lantern")
    for x, z in ((139, 122), (150, 122)):
        for y in range(120, 130):
            if is_air(w.name(x, y, z)): w.set(x, y, z, "calcite")
    for i, x in enumerate(range(139, 151)):
        k = min(x - 139, 150 - x)
        if k < 3: w.set(x, 129 , 122, stair("smooth_quartz", "west" if x < 144 else "east", True))


def plaza(w):
    """round court on the saddle at the foot of the grand stair"""
    F = 127; c = (95, 123)
    for x, z in disc(*c, 6) | rect(95, 119, 100, 127):
        r = math.hypot(x - c[0], z - c[1])
        for y in range(F + 1, F + 8):
            if not is_tree(w.name(x, y, z)) or y < F + 4: clear_cell(w, x, y, z)
        w.set(x, F, z, "pearlescent_froglight" if r < .5 else "smooth_quartz" if 3.4 < r < 4.4 else "polished_diorite" if r > 5.6 else "birch_planks" if r > 4 else "pale_oak_planks" if (x + z) % 2 else "birch_planks")
        q = F - 1
        while is_air(w.name(x, q, z)): w.set(x, q, z, "calcite"); q -= 1
    for x, z in edge8(grow(disc(*c, 6), 1)):
        if x < 99 and w.name(x, F + 1, z) in ("dirt", "grass_block", "stone", "coarse_dirt"):
            g = ground_y(w, x, z)
            for y in range(F + 1, g + 1): w.set(x, y, z, "calcite" if y < g else "polished_diorite_slab")
    flight(w, 100, 123, 128, "east", 15, 3)
    for a in (45, 135, 225, 315):
        x, z = c[0] + round(5 * math.cos(math.radians(a))), c[1] + round(5 * math.sin(math.radians(a))); lamp_post(w, x, F + 1, z, 3)


def lamps(w):
    """lamp posts over the open ground round the lodge until none of it is dark"""
    light_ground(w, (134, 44, 206, 116), 136, 147)
    light_ground(w, (94, 92, 118, 134), 120, 134)


def light_ground(w, area, lo, hi):
    from walk import lightmap
    x0, z0, x1, z1 = area
    G = {(x, z): ground_y(w, x, z, hi + 3) for x in range(x0, x1) for z in range(z0, z1)}
    G = {(x, z): g for (x, z), g in G.items() if lo <= g <= hi and w.name(x, g, z) in ("grass_block", "dirt", "stone") and is_air(w.name(x, g + 1, z)) and is_air(w.name(x, g + 2, z))}
    ox, oy, oz = x0 - 6, lo - 4, z0 - 6
    for _ in range(60):
        L = lightmap(w, (ox, oy, oz, x1 + 6, hi + 13, z1 + 6))
        dk = [p for p, g in G.items() if L[p[0] - ox, g + 1 - oy, p[1] - oz] == 0]
        if len(dk) < 8: break
        S = set(dk)
        def score(p): return sum((p[0] + a, p[1] + b) in S for a in range(-8, 9, 2) for b in range(-8 + abs(a), 9 - abs(a), 2))
        cand = [p for p in dk if all(w.name(p[0] + a, G[p] + k, p[1] + b) in ("air", "pink_petals", "short_grass") for a in (-1, 0, 1) for b in (-1, 0, 1) for k in (2, 3, 4))]
        if not cand: break
        p = max(cand, key=score); lamp_post(w, p[0], G[p] + 1, p[1], 3)


def forecourt(w):
    """garden court on the plateau behind the lodge, under the old cherries"""
    F = 142
    cells = rect(135, 74, 150, 78) | {p for p in disc(150, 76, 6)}
    for x, z in cells:
        g = ground_y(w, x, z, 160)
        if is_tree(w.name(x, F + 1, z)): continue
        for y in range(F + 1, F + 5):
            if not is_tree(w.name(x, y, z)): clear_cell(w, x, y, z)
        r = math.hypot(x - 150, z - 76)
        w.set(x, F, z, "pale_oak_planks" if (z in (74, 78) and x < 145) or 5.4 < r else "birch_planks")
        q = F - 1
        while is_air(w.name(x, q, z)): w.set(x, q, z, "calcite"); q -= 1
    # small fountain
    for x, z in disc(150, 76, 2):
        e = (x, z) in edge8(disc(150, 76, 2)); w.set(x, F + 1, z, "polished_diorite_slab[type=top]" if False else "polished_diorite" if e else "water")
        w.set(x, F, z, "sea_lantern" if not e else "polished_diorite")
    for k, b in ((1, "smooth_quartz"), (2, "stripped_pale_oak_log[axis=y]"), (3, "chiseled_quartz_block"), (4, "waxed_oxidized_copper_golem_statue[copper_golem_pose=star,facing=west]")): w.set(150, F + k, 76, b)
    for x, z in ((138, 74), (138, 78), (144, 74), (144, 78), (154, 72), (154, 80)): lamp_post(w, x, F + 1, z, 3) if w.name(x, F + 1, z) == "air" and not is_tree(w.name(x, F + 3, z)) else None


def replant(w):
    """give back every cherry the lodge displaced, close to where it stood"""
    spots = [(107, 96), (110, 136), (104, 134), (142, 84), (204, 114), (206, 122), (146, 88), (154, 94), (190, 104), (196, 108), (106, 90), (140, 88), (146, 98), (201, 104), (205, 128), (112, 50), (188, 98), (106, 100), (196, 100)]
    n = 0
    for i, (x, z) in enumerate(spots):
        if n >= len(w.gone): break
        g = ground_y(w, x, z)
        if w.name(x, g, z) not in ("grass_block", "dirt") or any(is_tree(w.name(x + a, g + k, z + b)) for a in range(-2, 3) for b in range(-2, 3) for k in range(1, 7)): continue
        tree_cherry(w, x, g + 1, z, i); n += 1
    w.replanted = n


if __name__ == "__main__":
    from view import *
    w = World(); build(w); finish(w); print("gone", w.gone, "replanted", w.replanted)
    room(w, 111, 52, 141, 124, F1, "r_main_a", 14); room(w, 136, 108, 202, 136, F1, "r_main_c", 18)
    room(w, 111, 52, 141, 124, F0, "r_low_a", 14); room(w, 136, 108, 202, 136, F0, "r_low_c", 18)
    room(w, 111, 52, 141, 124, F2, "r_up_a", 14); room(w, 136, 108, 202, 136, F2, "r_up_c", 18)
