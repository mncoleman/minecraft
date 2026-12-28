"""After the blocks: sign text, chest contents, study books, boats and fish, lifts, map entries.
python3 extras.py steps signs chests things lifts map"""
import sys, subprocess, os
from concurrent.futures import ThreadPoolExecutor
from place import *
from verify import live
from mcpc import tool
W = "w_07f1ff31"
import interiors, garden, tower, lake, outside
M = (interiors, garden, tower, lake, outside)


def rcon(cmds):
    r = subprocess.run(["ssh", "-i", os.path.expanduser("~/.ssh/id_mncoleman_arm.key"), "ubuntu@161.153.110.196", "docker exec -i mc-eagler26 rcon-cli"], input="\n".join(cmds) + "\n", capture_output=True, text=True); return r.stdout


def norm_(e, keys): return dict(zip(keys, e)) if isinstance(e, tuple) else e


LODGE = [
    dict(kind="building", name="The Lodge", pos=[126, 143, 104], box={"from": [110, 134, 52], "to": [202, 180, 136]}, floors=[{"y": 135, "name": "Baths and cellar"}, {"y": 142, "name": "Living floor"}, {"y": 149, "name": "Bedrooms"}],
         rooms=[dict(name=n, x=x, z=z, y=y) for n, x, z, y in [("Great Hall", 126, 104, 142), ("Living Hall", 126, 82, 142), ("Music Room", 126, 66, 142), ("Falls Gallery", 144, 118, 142), ("Dining Hall", 158, 120, 142), ("Library", 171, 123, 142), ("Tea Turret", 187, 120, 142),
                ("Baths", 126, 78, 135), ("Cellar", 126, 61, 135), ("Aquarium Lounge", 126, 108, 135), ("Kitchen", 158, 120, 135), ("Workshop", 171, 121, 135), ("Alchemy Room", 187, 120, 135),
                ("Lake Suite", 126, 66, 149), ("Willow Suite", 121, 86, 149), ("Forest Suite", 155, 122, 149), ("Starlight Suite", 164, 122, 149), ("Moon Suite", 180, 121, 149)]],
         detail="The lodge on the ridge between the two rings, with balconies over both.", status="Built"),
    dict(kind="place", name="Lodge Plaza", pos=[97, 128, 123], detail="Where the grand stair, the lake stair and the rim walks meet.", status="Built"),
    dict(kind="passage", name="Under-cliff Passage", points=[[101, 69, 58], [127, 69, 58], [127, 69, 91], [127, 75, 147]], underground=True, detail="Joins the lake, the lodge lift and the Moon Garden.", status="Built"),
    dict(kind="passage", name="Hidden Study", secret=True, pos=[174, 145, 115], points=[[174, 143, 119], [174, 145, 115]], detail="Behind the library bookcase.", status="Built"),
    dict(kind="control", name="Study bookcase", secret=True, pos=[175, 143, 118], control=dict(group="The Lodge", type="sensor", reach="Library, low chiseled shelf", on="Take or return the bottom right book: shelf slides open", off="Use any other book: shelf closes", drives="Two sticky pistons", verified=False)),
]


def steps():
    w, own = load(); L = live(w); q = []
    for p, s in (((-160, 67, -26), None), ((101, 129, 126), "east"), ((102, 130, 120), "east"), ((216, 139, 121), "west")):
        s = s or parse(next(w.get(p[0] + a, p[1], p[2] + b) for a, b in ((1, 0), (-1, 0)) if "birch_stairs" in w.get(p[0] + a, p[1], p[2] + b)))[1]["facing"]
        print(p, "live", w.names[L[p[0] - X0, p[1] - Y0, p[2] - Z0]]); w.set(*p, f"birch_stairs[facing={s}]"); q.append((p[0] - X0, p[1] - Y0, p[2] - Z0))
    send(w, "Hidden Retreat missing steps", np.array(q))


def signs():
    w, _ = load(); jobs = []
    for m in M:
        for e in m.SPECIAL["signs"]:
            e = norm_(e, ("pos", "front")); dark = "dark_oak" in w.name(*e["pos"]); jobs.append(dict(world=W, pos=list(e["pos"]), front=e["front"], color="white" if dark else e.get("color", "black"), glowing=True))
    with ThreadPoolExecutor(4) as ex:
        for j, (bad, t) in zip(jobs, ex.map(lambda j: tool("sign", **j), jobs)):
            if bad: print(j["pos"], t[:150])
    print("signs", len(jobs))


def chests():
    n = 0
    for m in M:
        for e in m.SPECIAL["containers"]:
            e = norm_(e, ("pos", "items")); bad, t = tool("container", world=W, pos=list(e["pos"]), items=e["items"], mode="set"); n += 1; print(e["pos"], "FAILED" if bad else "ok", t[:140] if bad else "")
    print(rcon([f"execute in minecraft:{W} run item replace block 175 143 118 container.{s} with book" for s in (5, 4, 3, 2, 1, 0)])[:300])


def things():
    c = []
    for m in M:
        for e in m.SPECIAL["entities"]:
            if isinstance(e, tuple): c.append(f"execute in minecraft:{W} run summon {e[0]} {e[1] + .5} {e[2]} {e[3] + .5} {{PersistenceRequired:1b,Tags:[\"hr\"]}}")
            else: p = e["pos"]; c.append(f"execute in minecraft:{W} run summon {e['type']} {p[0]} {p[1] + .2} {p[2]} {{Rotation:[{float(e.get('yaw', 0))}f,0f],Tags:[\"hr\"]}}")
    for x, y, z in ((163, 62, 189), (175, 62, 203), (168, 62, 208)): c.append(f"execute in minecraft:{W} run summon tropical_fish {x} {y} {z} {{PersistenceRequired:1b,Tags:[\"hr\"]}}")
    print(rcon(c).replace("Summoned", "\nSummoned")[:1500])


def lifts():
    for m in (interiors, tower):
        for l in m.SPECIAL["lifts"]: print(tool("lift", **{**l, "action": "create", "world": W})[1][:400])


def map_():
    F = LODGE + [f for m in M for f in m.MAP]
    for f in F:
        f = dict(f); f.pop("world", None); bad, t = tool("map", action="add", world=W, **f)
        if bad: print(f["name"], t[:200])
    print("map", len(F))


if __name__ == "__main__":
    ww = World()
    for m in M: m.build(ww)
    for a in sys.argv[1:]: print("==", a); {"steps": steps, "signs": signs, "chests": chests, "things": things, "lifts": lifts, "map": map_}[a]()
