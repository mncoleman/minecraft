"""Send the assembled design to the live world in undoable stages.
  python3 place.py plan             show the stages
  python3 place.py go <stage> ...   place them (each job id goes to jobs.log)
  python3 place.py check            compare a fresh copy of the world is done by verify.py
Order inside a stage: clear, solid blocks from the ground up, things that hang on other blocks,
then water. Only water sources are sent; the game lets them run."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "minas-tirith"))
import mtapi
from assemble import *
from kit import is_air
mtapi.WORLD = "w_07f1ff31"; mtapi.LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs.log")
FALL = ("sand", "red_sand", "gravel", "suspicious_sand", "suspicious_gravel", "anvil", "dragon_egg", "scaffolding", "pointed_dripstone")
HANG = ("_door", "torch", "_button", "lever", "_plate", "_carpet", "_sapling", "_sign", "_petals", "candle", "lantern", "ladder", "_wire", "repeater", "comparator", "cluster", "_bud", "grass", "fern", "rail", "vines", "vines_plant", "moss", "roots", "blossom", "_tulip", "lily_pad", "bush", "campfire", "daylight_detector", "_head", "_skull", "chain", "end_rod", "bell", "dripleaf", "dripleaf_stem", "kelp", "kelp_plant", "coral", "coral_fan", "sea_pickle", "seagrass", "azalea", "piston_head", "cactus", "sugar_cane", "bamboo", "wildflowers", "leaf_litter", "eyeblossom", "allium", "poppy", "dandelion", "cornflower", "orchid", "bluet", "daisy", "valley", "lilac", "peony", "sunflower", "rose", "torchflower", "_banner", "turtle_egg", "frogspawn", "_bed", "pitcher_plant")
WET = ("kelp", "kelp_plant", "seagrass", "tall_seagrass", "sea_pickle", "lily_pad")
SOLIDISH = ("grass_block", "moss_block", "pale_moss_block", "rooted_dirt", "froglight", "muddy_mangrove_roots", "sea_lantern", "bee_nest")


def kind(s):
    n, p = parse(s)
    if is_air(n): return 0
    if n in ("water", "lava", "bubble_column"): return 3 if n == "bubble_column" or p.get("level", "0") == "0" else 9
    if n in WET or n.endswith(("_coral", "_coral_fan", "_coral_wall_fan")): return 3
    if "piston" in n or n in ("redstone_wall_torch", "tripwire", "tripwire_hook"): return 2
    if n in FALL or n.endswith("concrete_powder"): return 1
    if n in SOLIDISH: return 1
    return 2 if n.endswith(HANG) or n.startswith("potted_") else 1


def heavy(s):
    n, p = parse(s); return n in FALL or n.endswith("concrete_powder") or n in ("water", "lava", "bubble_column") or p.get("waterlogged") == "true"


def jobs(w, own):
    """[(stage name, pass, [(x,y,z,id)])]"""
    K = np.array([kind(n) for n in w.names]); ch = w.g != w.orig; k = K[w.g]
    out = []; names = [n for n, _ in PARTS]
    for ps in (0, 1, 2, 3):
        for i, n in enumerate(names, 1):
            m = ch & (k == ps) & (own == i)
            if ps and i == 1: m |= ch & (k == ps) & (own == 9)
            if ps == 0 and i == 1: m |= ch & (k == 0) & (own == 9)
            q = np.argwhere(m)
            if len(q): q = q[np.lexsort((q[:, 2] // 16, q[:, 0] // 16, q[:, 1]))]
            out.append((n, ps, q))
    return out


def send(w, label, q):
    H = np.array([heavy(n) for n in w.names]); i = 0; mtj = []
    while i < len(q):
        g = w.g[q[i:, 0], q[i:, 1], q[i:, 2]]; n = min(len(g), 45_000); hc = np.cumsum(H[g[:n]])
        if hc[-1] > 1900: n = int(np.searchsorted(hc, 1900))
        part = q[i:i + n]; ids, inv = np.unique(g[:n], return_inverse=True)
        lst = np.column_stack([part + [X0, Y0, Z0], inv]).ravel().tolist()
        st = mtapi.build(label, [{"type": "cells", "origin": [0, 0, 0], "palette": [w.names[a] for a in ids], "list": lst}], n)
        print(label, st["id"], n, "placed", st.get("placed"), "skipped", {k: v for k, v in st.items() if "skip" in k or "err" in k or "warn" in k}, flush=True); mtj.append(st["id"]); i += n
    return mtj


if __name__ == "__main__":
    w, own = load(); J = jobs(w, own); P = ("clear", "solid", "fittings", "water")
    for n, ps, q in J: print(n, P[ps], len(q))
    if sys.argv[1:2] == ["go"]:
        for ps in map(int, sys.argv[2:]):
            for n, p, q in J:
                if p == ps: send(w, f"Hidden Retreat {n} {P[p]}", q)
