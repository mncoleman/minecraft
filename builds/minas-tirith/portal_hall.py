"""The Portal Hall at Middle-earth's spawn (288, 70, 208).

Replaces the little gateway hut (x 273-280, z 217-224) with a deepslate hall
(x 272-300, z 198-222, floor y 69) around the spawn point. Each place gets an
arched bay with a labelled sign: an end gateway where the place is built, iron
bars and "Coming soon" where it isn't yet. Gateways are set with exit_portal +
ExactTeleport over RCON by `gateways.py` (block entity data can't go through build).

    python3 portal_hall.py
"""
import mtapi

X0, X1, Z0, Z1 = 272, 300, 198, 222
FLOOR = 69                     # floor block; players stand at 70 (the spawn point's y)
TOP = 77                       # last wall layer; roof at 78
DOOR_X = (285, 287)            # north entrance

# (bay x, side, label lines, active)
BAYS = [
    (279, "S", ["Minas Tirith", "the White City"], True),
    (286, "S", ["Osgiliath", "on the Anduin"], True),
    (293, "S", ["Helm's Deep", "the Hornburg"], True),
    (279, "N", ["Rivendell", "coming soon"], False),
    (293, "N", ["The Shire", "coming soon"], False),
]


def bay_cells(bx, side):
    """(gateway z, back z, front z, sign facing) for a bay on the south or north wall."""
    if side == "S":
        return Z1 - 2, Z1 - 1, Z1 - 3, "north"
    return Z0 + 2, Z0 + 1, Z0 + 3, "south"


def main():
    b = mtapi.Batcher("Portal Hall at spawn")
    # clear the site (and the old hut) and lay the foundation
    b.fill((X0, FLOOR + 1, Z0), (X1, 90, Z1), "air")
    b.fill((273, FLOOR + 1, 223), (280, 76, 224), "air")
    b.fill((X0, 58, Z0), (X1, FLOOR - 1, Z1), "stone")
    b.flush()

    # floor: polished deepslate, a calcite aisle from the door to the south bays, tile border
    b.fill((X0, FLOOR, Z0), (X1, FLOOR, Z1), "polished_deepslate")
    b.fill((X0 + 1, FLOOR, Z0 + 1), (X1 - 1, FLOOR, Z0 + 1), "deepslate_tiles")
    b.fill((X0 + 1, FLOOR, Z1 - 1), (X1 - 1, FLOOR, Z1 - 1), "deepslate_tiles")
    b.fill((DOOR_X[0], FLOOR, Z0), (DOOR_X[1], FLOOR, Z1 - 4), "calcite")
    b.fill((X0 + 6, FLOOR, Z1 - 5), (X1 - 6, FLOOR, Z1 - 5), "calcite")      # cross aisle past the south bays
    b.fill((X0 + 6, FLOOR, Z0 + 5), (X1 - 6, FLOOR, Z0 + 5), "calcite")      # ... and the north bays
    # walls with tile pilasters, a blackstone plinth and windows
    for (a, c) in (((X0, Z0), (X1, Z0)), ((X0, Z1), (X1, Z1)), ((X0, Z0), (X0, Z1)), ((X1, Z0), (X1, Z1))):
        b.fill((a[0], FLOOR, a[1]), (c[0], TOP, c[1]), "deepslate_bricks")
        b.fill((a[0], FLOOR + 1, a[1]), (c[0], FLOOR + 1, c[1]), "polished_blackstone_bricks")
    for x in range(X0, X1 + 1, 7):
        for z in (Z0, Z1):
            b.fill((x, FLOOR, z), (x, TOP, z), "deepslate_tiles")
    for z in range(Z0, Z1 + 1, 6):
        for x in (X0, X1):
            b.fill((x, FLOOR, z), (x, TOP, z), "deepslate_tiles")
    for x in range(X0 + 2, X1 - 1, 7):           # windows between the pilasters (long walls)
        for z in (Z0, Z1):
            b.fill((x, 72, z), (x + 3, 75, z), "glass_pane")
    for z in range(Z0 + 2, Z1 - 1, 6):           # side walls
        for x in (X0, X1):
            b.fill((x, 72, z), (x, 75, z + 2), "glass_pane")
    # entrance: a 3-wide arch in the north wall with a step down from the ground outside
    b.fill((DOOR_X[0], FLOOR + 1, Z0), (DOOR_X[1], FLOOR + 4, Z0), "air")
    b.fill((DOOR_X[0] - 1, FLOOR + 5, Z0), (DOOR_X[1] + 1, FLOOR + 5, Z0), "chiseled_deepslate")
    b.fill((DOOR_X[0], FLOOR, Z0 - 2), (DOOR_X[1], FLOOR, Z0 - 1), "polished_deepslate")
    b.fill((DOOR_X[0], FLOOR + 1, Z0 - 2), (DOOR_X[1], FLOOR + 4, Z0 - 1), "air")
    b.set((DOOR_X[0] - 1, FLOOR + 3, Z0 - 1), "lantern")
    b.set((DOOR_X[1] + 1, FLOOR + 3, Z0 - 1), "lantern")
    # roof: tiles, a glass ridge over the aisle, froglights in a grid, parapet
    b.fill((X0, TOP + 1, Z0), (X1, TOP + 1, Z1), "deepslate_tiles")
    b.fill((DOOR_X[0], TOP + 1, Z0 + 3), (DOOR_X[1], TOP + 1, Z1 - 3), "glass")
    for x in range(X0 + 4, X1 - 2, 6):
        for z in range(Z0 + 4, Z1 - 2, 6):
            if not (DOOR_X[0] <= x <= DOOR_X[1]):
                b.set((x, TOP + 1, z), "pearlescent_froglight")
    for (a, c) in (((X0, Z0), (X1, Z0)), ((X0, Z1), (X1, Z1)), ((X0, Z0), (X0, Z1)), ((X1, Z0), (X1, Z1))):
        b.fill((a[0], TOP + 2, a[1]), (c[0], TOP + 2, c[1]), "deepslate_brick_wall")
    # bays
    for (bx, side, _lines, active) in BAYS:
        g, back, front, _face = bay_cells(bx, side)
        b.fill((bx - 1, FLOOR + 1, back), (bx + 1, FLOOR + 6, back), "polished_blackstone")
        b.fill((bx - 1, FLOOR + 1, g), (bx - 1, FLOOR + 4, g), "polished_blackstone_bricks")
        b.fill((bx + 1, FLOOR + 1, g), (bx + 1, FLOOR + 4, g), "polished_blackstone_bricks")
        b.fill((bx - 1, FLOOR + 5, g), (bx + 1, FLOOR + 5, g), "chiseled_polished_blackstone")
        b.set((bx, FLOOR + 6, g), "gilded_blackstone")
        b.fill((bx - 1, FLOOR, front), (bx + 1, FLOOR, front), "polished_blackstone")
        b.set((bx, FLOOR, front), "gold_block" if active else "polished_blackstone")
        b.fill((bx, FLOOR + 1, g), (bx, FLOOR + 4, g), "air" if active else "iron_bars")
        b.set((bx - 1, FLOOR + 1, front), "soul_lantern[hanging=false]")
        b.set((bx + 1, FLOOR + 1, front), "soul_lantern[hanging=false]")
        b.set((bx, FLOOR + 6, front), f"dark_oak_wall_sign[facing={_face}]")
    b.flush()
    print("jobs:", b.jobs)


if __name__ == "__main__":
    main()
