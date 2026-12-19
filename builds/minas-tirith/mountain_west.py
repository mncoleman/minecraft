"""Close the west end of Mindolluin.

plan.py's stage_mountain built the mountain as a shell over the real ground,
but only inside BOX (x >= C-600 = -180). The ridge is still ~200 high there, so
the hollow under the shell was open to the west. mountain_h() itself slopes down
to the plain by about x -430, so this continues the same shell westward until it
meets the ground, which seals the hollow without a cliff.

Neighbours outside the mountain fall back to the real ground height (not the
Pelennor level P, which the west isn't flattened to), so the shell's edge always
reaches the ground.

    python3 mountain_west.py --dry     # count only
    python3 mountain_west.py           # build (undo with the job ids in jobs.log)
"""
import sys
import mtapi
from plan import mountain_h, noise, BOX, P

X_WEST, X_EAST = -470, BOX[0] - 1          # new columns: x -470 .. -181
Z0, Z1 = BOX[1], BOX[3]
VILLAGE = (-480, 1760, -370, 1920)          # x0, z0, x1, z1: chests, beds, paths; keep clear
TAPER = 60                                  # the ridge slopes to the ground within this distance of it


def main(dry):
    hm = mtapi.heightmap(X_WEST - 1, Z0 - 1, X_EAST + 1, Z1 + 1)
    gy = lambda x, z: hm.get((x, z), (P, ""))[0]

    def top(x, z):
        """The mountain surface here, or None. It skips its low tail (under 6 blocks above
        the real ground) and slopes down to the ground before the village west of the
        ridge (0.8 up per block away from it), so neither leaves a cliff."""
        h = mountain_h(x, z)
        if h is None:
            return None
        g = gy(x, z)
        dx = max(VILLAGE[0] - x, 0, x - VILLAGE[2])
        dz = max(VILLAGE[1] - z, 0, z - VILLAGE[3])
        d = (dx * dx + dz * dz) ** 0.5
        if d < TAPER:
            h = min(h, int(g + 1 + 0.8 * d))
            return h if h > g + 2 else None
        return h if h > g + 6 else None

    b = mtapi.Batcher("Mindolluin west end (seal the hollow)")
    cols = blocks = 0
    for x in range(X_WEST, X_EAST + 1):
        for z in range(Z0, Z1 + 1):
            h = top(x, z)
            if h is None:
                continue
            g = gy(x, z)
            nb = []
            for k in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                t = top(*k) if k[0] <= X_EAST + 1 else mountain_h(*k)
                nb.append(t if t is not None else gy(*k))
            low = min(nb)
            bottom = max(min(low - 1, h - 3), min(g, h - 3))
            steep = h - low > 2
            if h >= 238:
                surf = "snow_block"
            elif h >= 150 or steep:
                surf = ("stone", "andesite", "tuff", "stone")[int(noise(x, z, 5, 7) * 3.99)]
            else:
                surf = "grass_block"
            body = "stone" if (h >= 150 or steep) else "dirt"
            cols += 1
            blocks += h - bottom + 1
            if dry:
                continue
            if h - 1 >= bottom:
                b.fill((x, bottom, z), (x, h - 1, z), body)
            b.set((x, h, z), surf)
            if bottom > g + 1 and x % 12 == 0 and z % 12 == 0:    # light the hollow (no mobs)
                for ly in range(g + 1, bottom, 12):
                    b.set((x, ly, z), "glowstone")
    print(f"{cols} columns, ~{blocks} blocks")
    if not dry:
        b.flush()
        print("jobs:", b.jobs)


if __name__ == "__main__":
    main("--dry" in sys.argv)
