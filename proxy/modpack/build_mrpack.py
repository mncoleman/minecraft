#!/usr/bin/env python3
"""Build the Java Edition mod pack (.mrpack) for docs/java-bedrock.md.

Fabric 26.3 + Fabric API + Sodium + Iris + Distant Horizons, with MakeUp Ultra Fast
switched on and the server already in the multiplayer list. The .mrpack only lists
Modrinth download URLs + hashes (no jars are redistributed); the Modrinth App or
Prism Launcher imports it in one click.

Usage: python3 build_mrpack.py OUT.mrpack
"""
import hashlib, io, json, struct, sys, urllib.request, zipfile

MC = "26.3"
HOST = "play.minecraft.mncoleman.com"
MODS = ["fabric-api", "sodium", "iris", "distanthorizons"]
SHADER = "makeup-ultra-fast-shaders"

def get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "mncoleman-minecraft-modpack/1.0"})))

def pick(slug, loaders):
    vs = get(f"https://api.modrinth.com/v2/project/{slug}/version?game_versions=%5B%22{MC}%22%5D")
    vs = [v for v in vs if set(v["loaders"]) & set(loaders) and v["version_type"] == "release"] or vs
    v = vs[0]
    f = next((x for x in v["files"] if x["primary"]), v["files"][0])
    return v, f

files = []
for slug in MODS:
    v, f = pick(slug, ["fabric"])
    files.append({"path": f"mods/{f['filename']}", "hashes": {"sha1": f["hashes"]["sha1"], "sha512": f["hashes"]["sha512"]},
                  "env": {"client": "required", "server": "unsupported"}, "downloads": [f["url"]], "fileSize": f["size"]})
    print(slug, v["version_number"])
sv, sf = pick(SHADER, ["iris", "optifine"])
files.append({"path": f"shaderpacks/{sf['filename']}", "hashes": {"sha1": sf["hashes"]["sha1"], "sha512": sf["hashes"]["sha512"]},
              "env": {"client": "required", "server": "unsupported"}, "downloads": [sf["url"]], "fileSize": sf["size"]})
print(SHADER, sv["version_number"])
loader = get(f"https://meta.fabricmc.net/v2/versions/loader/{MC}")[0]["loader"]["version"]

# servers.dat: uncompressed NBT {servers: [{name, ip}]}
def nstr(s): b = s.encode(); return struct.pack(">H", len(b)) + b
def tag(t, name, payload): return bytes([t]) + nstr(name) + payload
server = tag(8, "name", nstr("MNColeman Minecraft")) + tag(8, "ip", nstr(HOST)) + b"\x00"
servers_dat = tag(10, "", tag(9, "servers", bytes([10]) + struct.pack(">i", 1) + server) + b"\x00")

index = {"formatVersion": 1, "game": "minecraft", "versionId": "1.0.0", "name": "MNColeman Minecraft (Java 26.3)",
         "summary": "Sodium + Iris + Distant Horizons for minecraft.mncoleman.com",
         "files": files, "dependencies": {"minecraft": MC, "fabric-loader": loader}}
out = sys.argv[1] if len(sys.argv) > 1 else "mncoleman-26.3.mrpack"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("modrinth.index.json", json.dumps(index, indent=2))
    z.writestr("overrides/servers.dat", servers_dat)
    z.writestr("overrides/config/iris.properties", f"enableShaders=true\nshaderPack={sf['filename']}\n")
print("fabric-loader", loader, "->", out)
