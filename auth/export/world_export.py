#!/usr/bin/env python3
"""Pack one 26.x world as a singleplayer-ready .zip.

The server keeps every world as a dimension of one shared save
(world/dimensions/minecraft/<key>). A singleplayer save wants that world as its
own overworld, plus a level.dat, its seed and game rules, and the datapack that
raises the build limit to y 1023 (without it the game cuts builds off at 319).
Player data is never included.

  world_export.py <out.zip> <save dir> <dimension key> <world name> [nether key] [end key]
"""
import gzip, os, re, struct, sys, time, zipfile

# NBT values are (tag type, payload), so everything round-trips exactly.
FMT = {1: ">b", 2: ">h", 3: ">i", 4: ">q", 5: ">f", 6: ">d"}
ARR = {7: 1, 11: 4, 12: 8}


def nbt_read(raw):
    pos = 0

    def num(fmt):
        nonlocal pos
        v = struct.unpack_from(fmt, raw, pos)[0]
        pos += struct.calcsize(fmt)
        return v

    def take(n):
        nonlocal pos
        v = raw[pos:pos + n]
        pos += n
        return v

    def payload(t):
        if t in FMT:
            return num(FMT[t])
        if t in ARR:
            n = num(">i")
            return (n, take(n * ARR[t]))
        if t == 8:
            return take(num(">H"))  # modified UTF-8, kept as bytes
        if t == 9:
            k, n = num(">b"), num(">i")
            return (k, [payload(k) for _ in range(n)])
        if t == 10:
            d = {}
            while True:
                k = num(">b")
                if k == 0:
                    return d
                name = take(num(">H")).decode("utf-8", "surrogateescape")
                d[name] = (k, payload(k))
        raise ValueError(f"bad NBT tag {t}")

    t = num(">b")
    take(num(">H"))
    return payload(t)


def nbt_write(root):
    out = bytearray()

    def text(b):
        out.extend(struct.pack(">H", len(b)) + b)

    def payload(t, v):
        if t in FMT:
            out.extend(struct.pack(FMT[t], v))
        elif t in ARR:
            out.extend(struct.pack(">i", v[0]) + v[1])
        elif t == 8:
            text(v)
        elif t == 9:
            out.extend(struct.pack(">bi", v[0], len(v[1])))
            for x in v[1]:
                payload(v[0], x)
        elif t == 10:
            for name, (k, x) in v.items():
                out.append(k)
                text(name.encode("utf-8", "surrogateescape"))
                payload(k, x)
            out.append(0)

    out.append(10)
    text(b"")
    payload(10, root)
    return bytes(out)


def load(path):
    with open(path, "rb") as f:
        raw = f.read()
    return nbt_read(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


def dump(root):
    return gzip.compress(nbt_write(root), 6)


def main():
    out, save, key, name = sys.argv[1:5]
    extra = [(k, d) for k, d in zip(sys.argv[5:7], ("the_nether", "the_end")) if k]
    dims = os.path.join(save, "dimensions", "minecraft")
    src = os.path.join(dims, key)
    if not os.path.isdir(os.path.join(src, "region")):
        sys.exit("no region folder")

    top = re.sub(r"[^\w .()'-]+", "", name).strip(" .")[:60] or "World"
    now = time.localtime()[:6]
    z = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1)

    def put(rel, data):
        zi = zipfile.ZipInfo(f"{top}/{rel}", now)
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        zi.file_size = len(data)
        # In slices, so a big region is never in memory twice.
        view = memoryview(data)
        with z.open(zi, "w") as f:
            for i in range(0, len(view), 1 << 20):
                f.write(view[i:i + (1 << 20)])

    def put_file(rel, path):
        # One read per file keeps the window for a live region write tiny.
        try:
            with open(path, "rb") as f:
                data = f.read()
        except FileNotFoundError:
            return
        if data:
            put(rel, data)

    def listing(folder):
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    # level.dat: the server's own, re-pointed at this world.
    level = load(os.path.join(save, "level.dat"))
    d = level["Data"][1]
    try:
        o = load(os.path.join(src, "data", "paper", "level_overrides.dat"))["data"][1]
    except (OSError, KeyError):
        o = {}
    for k in ("Bukkit.Version", "paperSpawnDimension", "ServerBrands", "Player", "singleplayer_uuid"):
        d.pop(k, None)
    d["LevelName"] = (8, name.encode("utf-8"))
    d["WasModded"] = (1, 0)
    d["allowCommands"] = (1, 1)
    d["LastPlayed"] = (4, int(time.time() * 1000))
    for theirs, ours in (("difficulty_settings", "difficulty_settings"), ("game_type", "GameType"), ("game_time", "Time")):
        if theirs in o:
            d[ours] = o[theirs]
    if "spawn" in o:
        spawn = dict(o["spawn"][1])
        spawn["dimension"] = (8, b"minecraft:overworld")
        d["spawn"] = (10, spawn)
    packs = os.path.join(save, "datapacks")
    dp = d.get("DataPacks", (10, {}))[1]
    dp["Enabled"] = (9, (8, [b"vanilla"] + [b"file/" + p.encode() for p in listing(packs)]))
    d["DataPacks"] = (10, dp)
    put("level.dat", dump(level))

    for base, _, files in os.walk(packs):
        for f in files:
            p = os.path.join(base, f)
            put_file("datapacks/" + os.path.relpath(p, packs), p)

    # Singleplayer reads the seed, rules, clock and weather from the save's own data folder.
    meta = os.path.join(src, "data", "minecraft")
    for f in ("world_gen_settings", "game_rules", "world_clocks", "weather", "wandering_trader", "scheduled_events"):
        put_file(f"data/minecraft/{f}.dat", os.path.join(meta, f + ".dat"))

    # Filled maps drawn in this world, now pointing at the overworld.
    moved = {f"minecraft:{key}": "minecraft:overworld"}
    moved.update({f"minecraft:{k}": f"minecraft:{t}" for k, t in extra})
    maps = os.path.join(save, "data", "minecraft", "maps")
    for f in listing(maps):
        p = os.path.join(maps, f)
        if f == "last_id.dat":
            put_file("data/minecraft/maps/" + f, p)
            continue
        try:
            m = load(p)
            dim = m["data"][1]["dimension"][1].decode()
        except Exception:
            continue
        if dim in moved:
            m["data"][1]["dimension"] = (8, moved[dim].encode())
            put("data/minecraft/maps/" + f, dump(m))

    for k, target in [(key, "overworld")] + extra:
        root = os.path.join(dims, k)
        for sub in ("region", "entities", "poi"):
            for f in listing(os.path.join(root, sub)):
                if f.endswith((".mca", ".mcc")):
                    put_file(f"dimensions/minecraft/{target}/{sub}/{f}", os.path.join(root, sub, f))
        folder = os.path.join(root, "data", "minecraft")
        for f in listing(folder):
            if f.endswith(".dat") and f != "chunk_tickets.dat":
                put_file(f"dimensions/minecraft/{target}/data/minecraft/{f}", os.path.join(folder, f))
    z.close()


main()
