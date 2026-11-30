"""One-off: refill the trench a summoned ender dragon gouged on 2026-11-30 from
the Pelennor road (~740,1828) north-north-west to the world origin. Each column in
a band along the line is filled up to the height and surface of the undamaged
ground beside the trench. Water columns are left alone."""
import statistics, mtapi

def cx(z):                      # centre of the trench: a straight line to (0,0)
    return 0.4040 * z

HALF, S0, S1 = 14, 18, 26       # trench half-width; sample band either side
tiles = set()
for z in range(0, 1841):
    for x in (int(cx(z)) - S1, int(cx(z)) + S1):
        tiles.add((x // 128, z // 128))
hm = {}
for tx, tz in sorted(tiles):
    hm.update(mtapi.heightmap(tx * 128, tz * 128, tx * 128 + 127, tz * 128 + 127))

b = mtapi.Batcher("dragon trench repair")
fixed = 0
for z in range(0, 1841):
    c = int(round(cx(z)))
    side = [hm[(c + d, z)] for d in list(range(-S1, -S0 + 1)) + list(range(S0, S1 + 1)) if (c + d, z) in hm]
    if len(side) < 6:
        continue
    for x in range(c - HALF, c + HALF + 1):
        if (x, z) not in hm:
            continue
        y, surf = hm[(x, z)]
        if "water" in surf:
            continue
        # reference: undamaged ground just beside this column (same z), nearest first
        near = [hm[(x + d, z)] for d in range(-S1, S1 + 1)
                if (x + d, z) in hm and abs((x + d) - c) >= S0 - 6 and abs(d) <= S1]
        if not near:
            near = side
        ref_y = int(statistics.median(v[0] for v in near))
        if y >= ref_y:
            continue
        surfs = [v[1] for v in near if v[0] == ref_y and "water" not in v[1]]
        if not surfs:
            continue
        top = statistics.mode(surfs).replace("minecraft:", "")
        body = "sand" if "sand" in top else "stone" if top in ("stone", "andesite", "diorite", "granite") else "dirt"
        if ref_y - 1 >= y + 1:
            b.fill((x, y + 1, z), (x, ref_y - 1, z), body)
        b.set((x, ref_y, z), top)
        fixed += 1
b.flush()
print("columns refilled:", fixed, "jobs:", b.jobs)
