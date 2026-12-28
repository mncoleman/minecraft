"""Send only what changed between the design last sent (old_*) and the new one; anything a player altered since is left alone."""
from place import *
from verify import live, fetch
import shutil
def patch(label, dry=False):
    fetch(); w, own = load(); G = np.load(SCRATCH + "/old_g.npy"); n = pickle.load(open(SCRATCH + "/old_n.pkl", "rb"))
    old = np.array([w.id(q) for q in n], np.uint16)[G]; L = live(w); NM = [parse(q)[0] for q in w.names]; u = {k: i for i, k in enumerate(dict.fromkeys(NM))}; N = np.array([u[k] for k in NM])
    K = np.array([kind(q) for q in w.names]); d = (w.g != old) & (w.g != L) & (K[w.g] != 9); keep = d & (N[L] != N[old]) & ~((K[L] == 0) & (K[old] == 0)); print("changed", int(d.sum()), "left alone (player or game changed)", int(keep.sum()))
    for p in np.argwhere(keep)[:12]: print("  kept", tuple(int(v) for v in p + [X0, Y0, Z0]), w.names[old[tuple(p)]], "->", w.names[L[tuple(p)]], "| wanted", w.names[w.g[tuple(p)]])
    d &= ~keep
    # taking down fittings before what holds them, then the usual order
    for ps, nm in ((0, "clear"), (1, "solid"), (2, "fittings"), (3, "water")):
        q = np.argwhere(d & (K[w.g] == ps)); print(nm, len(q))
        if len(q) and not dry: send(w, f"Hidden Retreat {label} {nm}", q)
    if not dry:
        for a in ("g.npy", "n.pkl"): shutil.copy(f"{SCRATCH}/all_{a}", f"{SCRATCH}/old_{a}")
if __name__ == "__main__": patch(sys.argv[1], "dry" in sys.argv)
