"""Compare the live world with the design: python3 verify.py [fetch]"""
import sys, subprocess, os
from assemble import *
from collections import Counter
sys.path.append(SCRATCH); import vox
D = SCRATCH + "/live"


def fetch():
    os.makedirs(D + "/region", exist_ok=True); ssh = ["-i", os.path.expanduser("~/.ssh/id_mncoleman_arm.key")]; H = "ubuntu@161.153.110.196"
    subprocess.run(["ssh", *ssh, H, 'docker exec mc-eagler26 rcon-cli "save-all flush"; sleep 2'], check=True, capture_output=True)
    subprocess.run(["scp", "-q", "-C", *ssh] + [f"{H}:/home/ubuntu/minecraft/server26/data/world/dimensions/minecraft/w_07f1ff31/region/r.{a}.{b}.mca" for a in (-1, 0) for b in (-1, 0)] + [D + "/region/"], check=True)
    vox.S = D; vox.NY = 240; vox.DBG = []; A, n = vox.load(); np.save(D + "/A.npy", A); pickle.dump(n, open(D + "/names.pkl", "wb"))


def live(w):
    """the live world as ids of canvas w"""
    A = np.load(D + "/A.npy"); n = pickle.load(open(D + "/names.pkl", "rb")); return np.array([w.id(q.replace("minecraft:", "")) for q in n], np.uint16)[A]


if __name__ == "__main__":
    if "fetch" in sys.argv: fetch()
    w, own = load(); L = live(w); base = w.orig if "base" in sys.argv else w.g
    df = L != base; print("cells different", int(df.sum()))
    q = np.argwhere(df); c = Counter((w.names[base[tuple(p)]], w.names[L[tuple(p)]]) for p in q); ex = {}
    for p in q: ex.setdefault((w.names[base[tuple(p)]], w.names[L[tuple(p)]]), (int(p[0]) + X0, int(p[1]) + Y0, int(p[2]) + Z0))
    for k, v in c.most_common(40): print(v, k[0], "->", k[1], ex[k])
