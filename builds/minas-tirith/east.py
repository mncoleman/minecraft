"""East of Minas Tirith: the Pelennor corridor to the Anduin and Osgiliath.

Compressed (owner's choice, 2026-11-30): the city stays half scale, but the
~15 miles to Osgiliath are squeezed to ~2,400 blocks. The corridor is about
1,200 blocks wide (z 1230..2430).

  python3 east.py terrain [--dry]   flatten the fields, cut the river channel
  python3 east.py water             fill the Anduin over RCON (/fill; the build
                                    API caps fluids at 2,000 per build)
  python3 east.py works  [--dry]    the road east, the Rammas Echor stretch and
                                    the Causeway Forts gate
Osgiliath itself (ruins, bridge, Dome of Stars) is built on its own plots.
"""
import json, math, os, subprocess, sys
import mtapi
from plan import C, P, PELENNOR_R, polar, in_city, mountain_h, noise, _h

X0, X1 = C[0] + 360, 3190          # corridor, west to east
Z0, Z1 = 1230, 2430                # corridor, north to south
RIVER_HW = 32                      # half-width of the Anduin
BED = 53                           # deepest point of the river bed
WATER = 62                         # river surface (sea level)
RAMMAS_R = 1900                    # the Rammas Echor's distance from the city
OSG_Z = C[1] - 140                 # Osgiliath: on the river, a little north of due east


def river_x(z):
    """Centre line of the Anduin: north-south with a gentle bend."""
    return C[0] + 2380 + 110 * math.sin((z - C[1]) / 260.0)


OSG = (int(round(river_x(OSG_Z))), OSG_Z)


def road_line():
    """The road east: from the end of the Pelennor road to Osgiliath's west gate."""
    a = (C[0] + PELENNOR_R - 20, C[1])
    bx = OSG[0] - RIVER_HW - 172            # the west edge of Osgiliath's west-bank plot
    return a, (bx, OSG_Z)


def target(x, z):
    """(surface y, surface block, kind) the ground should have here."""
    d = x - river_x(z)
    ad = abs(d)
    if ad < RIVER_HW:                                   # river channel
        depth = min(WATER - BED, 2 + (RIVER_HW - ad) * 0.45)
        bed = int(round(WATER - depth))
        return bed, ("sand" if ad > RIVER_HW - 6 else "gravel" if _h(x, 9, z) < 0.3 else "mud"), "river"
    if ad < RIVER_HW + 6:                               # sloping banks
        return WATER + int((ad - RIVER_HW) / 3), "sand", "bank"
    y = P
    if d > 0:                                           # Ithilien side rises slowly to the east
        y = P + int(max(0, d - RIVER_HW - 160) * 0.025)
    y += int(round((noise(x, z, 90, 31) - 0.5) * 2))    # the faintest roll in the fields
    return y, "grass_block", "field"


def stage_terrain(b, hm):
    for x in range(X0, X1 + 1):
        for z in range(Z0, Z1 + 1):
            r, th = polar(x, z)
            if r <= PELENNOR_R or in_city(x, z) or mountain_h(x, z) is not None:
                continue
            g = hm.get((x, z))
            if g is None:
                continue
            gy, surf = g
            ty, top, kind = target(x, z)
            water = "water" in surf
            if kind == "river":
                # carve to the bed; the water goes in afterwards over RCON
                if gy > ty:
                    b.fill((x, ty + 1, z), (x, max(gy, WATER) + (10 if not water else 0), z), "air")
                elif gy < ty and not water:
                    b.fill((x, gy + 1, z), (x, ty - 1, z), "dirt")
                b.set((x, ty, z), top)
                continue
            if gy > ty:
                b.fill((x, ty + 1, z), (x, gy + 10, z), "air")     # cut hills (and the trees on them)
            elif gy < ty or water:
                lo = min(gy, ty - 1) - (1 if water else 0)
                if ty - 1 >= lo:
                    b.fill((x, lo, z), (x, ty - 1, z), "dirt" if ty - lo < 6 else "stone")
            if gy != ty or water or surf.replace("minecraft:", "") != top:
                b.set((x, ty, z), top)


def stage_water():
    """Fill the river over RCON with vanilla /fill (raises max_block_modifications
    for the job, force-loads each stretch, then restores both)."""
    cmds = ["gamerule max_block_modifications 500000"]
    for zs in range(Z0, Z1 + 1, 64):
        ze = min(Z1, zs + 63)
        xs = [int(river_x(z)) for z in range(zs, ze + 1)]
        lo, hi = min(xs) - RIVER_HW - 2, max(xs) + RIVER_HW + 2
        cmds.append(f"forceload add {lo} {zs} {hi} {ze}")
        for z in range(zs, ze + 1):
            c = river_x(z)
            cmds.append(f"fill {int(math.floor(c - RIVER_HW + 1))} {BED + 1} {z} {int(math.ceil(c + RIVER_HW - 1))} {WATER} {z} water replace air")
        cmds.append(f"forceload remove {lo} {zs} {hi} {ze}")
    cmds.append("gamerule max_block_modifications 32768")
    script = "\n".join(f"execute in minecraft:middleearth run {c}" for c in cmds)
    remote = ("while IFS= read -r c; do docker exec mc-eagler26 rcon-cli \"$c\" >/dev/null || echo FAIL: $c; done; "
              "docker exec mc-eagler26 rcon-cli 'execute in minecraft:middleearth run gamerule max_block_modifications 32768'; echo done")
    out = subprocess.run(["ssh", "-i", mtapi.KEY, mtapi.HOST, remote], input=script, capture_output=True, text=True, timeout=3600)
    print(out.stdout[-2000:], out.stderr[-500:])


def stage_works(b, hm):
    # the road east: 9 wide, dirt path with coarse edges, kerbs of stone
    (ax, az), (bx, bz) = road_line()
    L = math.hypot(bx - ax, bz - az)
    ux, uz = (bx - ax) / L, (bz - az) / L
    for k in range(int(L) + 1):
        cx, cz = ax + ux * k, az + uz * k
        for w in range(-6, 7):
            x, z = int(round(cx - uz * w)), int(round(cz + ux * w))
            if polar(x, z)[0] <= PELENNOR_R - 25:
                continue
            ty = target(x, z)[0]
            if abs(w) <= 3:
                b.set((x, ty, z), "dirt_path")
            elif abs(w) <= 4:
                b.set((x, ty, z), "coarse_dirt")
            b.fill((x, ty + 1, z), (x, ty + 3, z), "air")
    # the Rammas Echor across the corridor, with the Causeway Forts where the road passes
    gate = None
    for k in range(int(L) + 1):
        cx, cz = ax + ux * k, az + uz * k
        if abs(polar(int(cx), int(cz))[0] - RAMMAS_R) < 1:
            gate = (cx, cz)
            break
    for x in range(C[0] + RAMMAS_R - 300, C[0] + RAMMAS_R + 20):
        for z in range(Z0, Z1 + 1):
            r, th = polar(x, z)
            if not (RAMMAS_R - 2 < r <= RAMMAS_R + 2):
                continue
            ty = target(x, z)[0]
            if gate and math.hypot(x - gate[0], z - gate[1]) <= 5:
                continue                                       # the gateway
            b.fill((x, ty - 2, z), (x, ty + 8, z), "stone_bricks" if _h(x, 3, z) > 0.25 else "andesite")
            if r > RAMMAS_R + 1 and (x + z) % 2 == 0:
                b.set((x, ty + 9, z), "stone_bricks")          # crenels on the outer face
            if r > RAMMAS_R + 1 and int(round(math.radians(th) * r)) % 24 == 0:
                b.set((x, ty + 10, z), "lantern")
    if gate:                                                   # the Causeway Forts: two towers
        gx, gz = gate
        for side in (-1, 1):
            tx, tz = gx - uz * 10 * side, gz + ux * 10 * side
            for x in range(int(tx) - 5, int(tx) + 6):
                for z in range(int(tz) - 5, int(tz) + 6):
                    ty = target(x, z)[0]
                    edge = abs(x - int(tx)) == 5 or abs(z - int(tz)) == 5
                    b.fill((x, ty - 2, z), (x, ty + 18, z), "stone_bricks" if edge else "air")
                    b.set((x, ty, z), "stone_bricks")
                    b.set((x, ty + 9, z), "stone_bricks")
                    b.set((x, ty + 18, z), "stone_bricks")
                    if edge and (x + z) % 2 == 0:
                        b.set((x, ty + 19, z), "stone_bricks")
            b.set((int(tx), target(int(tx), int(tz))[0] + 19, int(tz)), "lantern")
            for x, z in ((int(tx) - 5, int(tz)), (int(tx) + 5, int(tz)), (int(tx), int(tz) - 5), (int(tx), int(tz) + 5)):
                ty = target(x, z)[0]
                b.fill((x, ty + 1, z), (x, ty + 3, z), "air")      # doorways
        for k in range(-7, 8):                                 # lintel over the road
            x, z = int(round(gx - uz * k)), int(round(gz + ux * k))
            ty = target(x, z)[0]
            b.fill((x, ty + 7, z), (x, ty + 8, z), "stone_bricks")
    print("road", (ax, az), "->", (bx, bz), "gate", gate)


if __name__ == "__main__":
    stage, dry = sys.argv[1], "--dry" in sys.argv
    if stage == "water":
        stage_water(); sys.exit(0)
    cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".heightmap-east.json")
    if os.path.exists(cache):
        hm = {tuple(map(int, k.split(","))): tuple(v) for k, v in json.load(open(cache)).items()}
    else:
        hm = mtapi.heightmap(X0, Z0, X1, Z1)
        json.dump({f"{k[0]},{k[1]}": v for k, v in hm.items()}, open(cache, "w"))
    from plan import DryBatcher
    b = (DryBatcher if dry else mtapi.Batcher)(f"east {stage}")
    {"terrain": stage_terrain, "works": stage_works}[stage](b, hm)
    b.flush()
    print("done", stage, "total blocks", b.n, "jobs:", b.jobs)
