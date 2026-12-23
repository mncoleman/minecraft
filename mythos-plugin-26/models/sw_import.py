"""Turns the weapons of the downloaded SWRP resource pack (models/swrp/, not in the repository) into item models
for the server pack: same shapes and textures, new file layout, and blades that glow in the dark.

    python3 models/sw_import.py   -> pack/assets/mythos/{items,models/item,textures/item}/sw_*
"""
import json, os, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = os.path.join(HERE, "swrp"), os.path.join(os.path.dirname(HERE), "pack/assets/mythos")
SABERS = ["vader", "luke", "kenobi", "skywalker", "windu", "yoda", "maul", "dooku", "ren", "ahsoka", "quigon", "rey", "sidious"]
GUNS = {"e11": "blasters/imper/imper_blaster1", "a280": "blasters/alliance/alliance_blaster1", "pistol": "blasters/alliance/blaster1"}


def put(obj, rel):
    p = os.path.join(OUT, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f: json.dump(obj, f, indent=1)


def convert(src, name, glows):
    with open(os.path.join(SRC, "optifine/cit", src + ".json"), encoding="utf-8-sig") as f: m = json.load(f)
    tex = {}
    for key, path in m["textures"].items():
        path = path.replace("minecraft:", ""); new = f"sw_{name}" + ("" if key == "particle" or len(set(m["textures"].values())) == 1 else f"_{key}")
        for end in (".png", ".png.mcmeta"):
            a = os.path.join(SRC, "textures", path + end)
            if os.path.exists(a): shutil.copyfile(a, os.path.join(OUT, "textures/item", new + end))
        tex[key] = f"mythos:item/{new}"
    tex.setdefault("particle", next(iter(tex.values())))
    for e in m["elements"]:
        if glows(e): e["light_emission"] = 15; e["shade"] = False
    put({k: v for k, v in {"textures": tex, "elements": m["elements"], "display": m.get("display")}.items() if v}, f"models/item/sw_{name}.json")
    put({"model": {"type": "minecraft:model", "model": f"mythos:item/sw_{name}"}}, f"items/sw_{name}.json")


if __name__ == "__main__":
    if not os.path.isdir(SRC): raise SystemExit("models/swrp/ is missing: put the pack's assets/minecraft folder there")
    # a blade is a long thin box; hilts are made of short ones
    for s in SABERS: convert(f"lightasbers/{s}_lightsaber", f"saber_{s}", lambda e: e["to"][1] - e["from"][1] > 9)
    for g, path in GUNS.items(): convert(path, g, lambda e: False)
    print(len(SABERS), "sabers,", len(GUNS), "blasters")
