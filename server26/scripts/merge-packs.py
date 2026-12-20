#!/usr/bin/env python3
"""Merge the server's resource packs into the one pack the 26 server sends.

  clients/26/packs/qualityarmory.zip         (guns, from QualityArmory)
+ server26/data/plugins/BetterModel/build.zip (models such as Shadewing, rebuilt by /bm reload)
= clients/26/packs/server-pack.zip

Prints the SHA-1 to put in docker-compose.yml (RESOURCE_PACK_SHA1). Re-run after any
BetterModel model change or QualityArmory pack change, then recreate the container.

    sudo python3 server26/scripts/merge-packs.py   (on the box, from ~/minecraft)
"""
import hashlib, json, os, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QA = os.path.join(ROOT, "clients/26/packs/qualityarmory.zip")
BM = os.path.join(ROOT, "server26/data/plugins/BetterModel/build.zip")
OUT = os.path.join(ROOT, "clients/26/packs/server-pack.zip")

seen = {}
tmp = OUT + ".tmp"
with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
    for src in (QA, BM):
        with zipfile.ZipFile(src) as s:
            for info in s.infolist():
                n = info.filename
                if n in ("pack.mcmeta",) or info.is_dir():
                    continue
                if n in seen:
                    if n != "pack.png":
                        print(f"conflict: {n} in {os.path.basename(seen[n])} and {os.path.basename(src)} (kept the first)", file=sys.stderr)
                    continue
                seen[n] = src
                z.writestr(n, s.read(n))
    z.writestr("pack.mcmeta", json.dumps({"pack": {
        "pack_format": 46, "min_format": 46, "max_format": 97, "supported_formats": [46, 97],
        "description": "Minecraft server pack: guns and creatures"}}, indent=2))
os.replace(tmp, OUT)
os.chmod(OUT, 0o644)
print(hashlib.sha1(open(OUT, "rb").read()).hexdigest(), len(seen), "files")
