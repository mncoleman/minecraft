#!/usr/bin/env python3
"""Merge the server's resource packs into the one pack the 26 server sends.

  clients/26/packs/qualityarmory.zip         (guns, from QualityArmory)
+ server26/data/plugins/BetterModel/build.zip (models such as Shadewing, rebuilt by /bm reload)
+ mythos-plugin-26/pack/                       (our own items and suits, drawn by models/hero_art.py)
= clients/26/packs/server-pack.zip

Prints the SHA-1 to put in docker-compose.yml (RESOURCE_PACK_SHA1). Re-run after any
BetterModel model change, QualityArmory pack change or change in mythos-plugin-26/pack, then recreate the container.
Copy the result into the Mac's clients/26/packs/ too: the clients rsync deletes files it doesn't have.

    sudo python3 server26/scripts/merge-packs.py   (on the box, from ~/minecraft)
"""
import hashlib, json, os, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QA = os.path.join(ROOT, "clients/26/packs/qualityarmory.zip")
BM = os.path.join(ROOT, "server26/data/plugins/BetterModel/build.zip")
OURS = os.path.join(ROOT, "mythos-plugin-26/pack")
OUT = os.path.join(ROOT, "clients/26/packs/server-pack.zip")

def fixed(name):  # fixed timestamp so the same inputs give the same SHA-1
    zi = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = 0o644 << 16
    return zi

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
                z.writestr(fixed(n), s.read(n))
    for folder, dirs, files in os.walk(OURS):
        dirs.sort()
        for f in sorted(files):
            path = os.path.join(folder, f)
            n = os.path.relpath(path, OURS).replace(os.sep, "/")
            if not n.startswith("assets/mythos/"):
                continue
            if n in seen:
                sys.exit(f"conflict: {n} is also in {os.path.basename(seen[n])}")
            seen[n] = OURS
            z.writestr(fixed(n), open(path, "rb").read())
    z.writestr(fixed("pack.mcmeta"), json.dumps({"pack": {
        "pack_format": 46, "min_format": 46, "max_format": 97, "supported_formats": [46, 97],
        "description": "Minecraft server pack: guns, creatures and hero gear"}}, indent=2))
os.replace(tmp, OUT)
os.chmod(OUT, 0o644)
print(hashlib.sha1(open(OUT, "rb").read()).hexdigest(), len(seen), "files")
