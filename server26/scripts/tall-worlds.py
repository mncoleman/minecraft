#!/usr/bin/env python3
"""Raise the overworld build limit from y 319 to y 1023 with a data pack.

Reads the server's own overworld dimension type, changes only its height, and writes
the pack: tall-worlds.py <paper-26.x.jar> <world/datapacks folder>
Restart the server to load it. It reaches every normal world, not the Nether or End.

Never remove the pack once people have built above y 319: the server throws away
everything above the old limit when it next loads those chunks.
"""
import json, pathlib, sys, zipfile

TOP = 1023
jar, out = sys.argv[1], pathlib.Path(sys.argv[2]) / "tall-worlds"
with zipfile.ZipFile(jar) as z:
    dim = json.loads(z.read("data/minecraft/dimension_type/overworld.json"))
    fmt = json.loads(z.read("version.json"))["pack_version"]
dim["height"] = TOP + 1 - dim["min_y"]
f = out / "data/minecraft/dimension_type/overworld.json"
f.parent.mkdir(parents=True, exist_ok=True)
f.write_text(json.dumps(dim, indent=2) + "\n")
v = [fmt["data_major"], fmt["data_minor"]]
(out / "pack.mcmeta").write_text(json.dumps({"pack": {"description": f"Overworld build limit y {TOP}", "min_format": v, "max_format": v}}) + "\n")
print(f"{out}: y {dim['min_y']}..{TOP}")
