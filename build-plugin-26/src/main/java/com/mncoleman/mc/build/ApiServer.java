package com.mncoleman.mc.build;

import com.google.gson.*;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.World;
import org.bukkit.entity.Player;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * Token-gated JSON API on the internal Docker network (not published to the host).
 * Callers are trusted (mc-auth enforces who may build where); this layer enforces
 * size caps, the server-thread rule, and protected-block safety.
 *
 *   POST /player {name}                       → online, world, x,y,z, yaw, pitch, facing, gamemode
 *   POST /scan   {world, mode, from, to}      → blocks | heightmap
 *   POST /build  {world, actor, label, ops, only_air, wait_ms} → job status
 *   POST /job    {id, wait_ms}                → job status
 *   POST /undo   {id, actor, wait_ms}         → undo job status
 *   POST /say    {message}
 *   POST /cancel {}
 *   POST /states {world, positions:[[x,y,z],...]} → current block state per position (null = chunk not loaded)
 *   POST /lever  {world, pos, powered?}          → flip a lever exactly like a player click (redstone updates)
 *   POST /survey {world, from, to}               → compact area summary (Tools.survey)
 *   POST /verify {id, limit}                     → blocks of a finished build that aren't what it placed
 *   POST /copy   {world, from, to}               → template {size, palette, data}
 *   POST /paste  {world, actor, label, at, size, palette, data, rotate, mirror, skip_air, only_air, verify, wait_ms} → job status
 *   /scan also takes mode find|count|slice and, for heightmap, step + encoding (rle|delta|array).
 *   /build and /paste take verify:true → a finished job also reports what didn't end up as placed.
 */
public final class ApiServer {
    private static final int MAX_BODY = 8 * 1024 * 1024;
    private final ClaudeBuildPlugin plugin;
    private final String token;
    private final HttpServer server;
    private final Gson gson = new GsonBuilder().disableHtmlEscaping().create();

    public ApiServer(ClaudeBuildPlugin plugin, int port, String token) throws Exception {
        this.plugin = plugin;
        this.token = token;
        server = HttpServer.create(new InetSocketAddress(port), 0);
        server.createContext("/", this::handle);
        server.setExecutor(Executors.newFixedThreadPool(16));
        server.start();
        plugin.getLogger().info("Build API listening on :" + port);
    }

    public void stop() { server.stop(0); }

    private void handle(HttpExchange ex) {
        try {
            String auth = ex.getRequestHeaders().getFirst("Authorization");
            if (token == null || token.isEmpty() || auth == null
                || !MessageDigest.isEqual(auth.getBytes(StandardCharsets.UTF_8), ("Bearer " + token).getBytes(StandardCharsets.UTF_8))) {
                send(ex, 401, err("unauthorized")); return;
            }
            if (!"POST".equals(ex.getRequestMethod())) { send(ex, 405, err("POST only")); return; }
            JsonObject body = readBody(ex);
            // Which AI is acting (ChatGPT, Claude...): the avatar's name tag follows it.
            if (body.has("ai") && !body.get("ai").isJsonNull()) {
                String ai = body.get("ai").getAsString();
                sync(() -> { plugin.avatar().setName(ai); return null; });
            }
            JsonObject out;
            switch (ex.getRequestURI().getPath()) {
                case "/player": out = player(body); break;
                case "/scan": out = scan(body); break;
                case "/build": out = build(body); break;
                case "/job": out = job(body); break;
                case "/undo": out = undo(body); break;
                case "/say": out = say(body); break;
                case "/chat": out = chat(body); break;
                case "/container": out = container(body); break;
                case "/avatar": out = avatar(body); break;
                case "/survey": out = survey(body); break;
                case "/verify": out = verifyJob(body); break;
                case "/copy": out = copy(body); break;
                case "/paste": out = paste(body); break;
                case "/rail_plan": out = railPlan(body); break;
                case "/rail_build": out = railBuild(body); break;
                case "/rail_verify": out = railVerify(body); break;
                case "/states": out = Levers.states(plugin, body); break;
                case "/lever": out = Levers.flip(plugin, body); break;
                case "/bluemap_markers": {
                    if (plugin.getServer().getPluginManager().getPlugin("BlueMap") == null) throw new IllegalArgumentException("BlueMap is not installed");
                    out = BlueMapMarkers.set(plugin, body); break;
                }
                case "/cancel": out = sync(() -> { JsonObject o = new JsonObject(); o.addProperty("cancelled", plugin.jobs().cancelCurrent()); return o; }); break;
                default: send(ex, 404, err("not found")); return;
            }
            send(ex, 200, out);
        } catch (IllegalArgumentException e) {
            safeSend(ex, 400, err(e.getMessage()));
        } catch (Throwable t) {
            plugin.getLogger().warning("API error: " + t);
            safeSend(ex, 500, err(t.toString()));
        }
    }

    // ── endpoints ─────────────────────────────────────────────────────────────
    private JsonObject player(JsonObject b) throws Exception {
        String name = reqStr(b, "name");
        return sync(() -> {
            JsonObject o = new JsonObject();
            Player p = Bukkit.getPlayerExact(name);
            o.addProperty("online", p != null);
            if (p == null) return o;
            Location l = p.getLocation();
            o.addProperty("world", l.getWorld().getName());
            o.addProperty("x", Math.round(l.getX() * 10) / 10.0);
            o.addProperty("y", Math.round(l.getY() * 10) / 10.0);
            o.addProperty("z", Math.round(l.getZ() * 10) / 10.0);
            o.addProperty("block_x", l.getBlockX()); o.addProperty("block_y", l.getBlockY()); o.addProperty("block_z", l.getBlockZ());
            float yaw = ((l.getYaw() % 360) + 360) % 360;
            o.addProperty("yaw", Math.round(yaw)); o.addProperty("pitch", Math.round(l.getPitch()));
            String[] dirs = {"south (+z)", "west (-x)", "north (-z)", "east (+x)"};
            o.addProperty("facing", dirs[Math.round(yaw / 90f) & 3]);
            o.addProperty("gamemode", p.getGameMode().name().toLowerCase());
            o.addProperty("standing_on", BlockSpec.name(l.clone().add(0, -0.1, 0).getBlock().getBlockData()));
            return o;
        });
    }

    private JsonObject scan(JsonObject b) throws Exception {
        String world = reqStr(b, "world");
        String mode = b.has("mode") ? b.get("mode").getAsString() : "blocks";
        int[] f = vec(b, "from"), t = vec(b, "to");
        int capB = plugin.getConfig().getInt("max-scan-blocks", 32768), capC = plugin.getConfig().getInt("max-scan-columns", 16384);
        int step = b.has("step") ? b.get("step").getAsInt() : 1;
        String enc = str(b, "encoding");
        int limit = b.has("limit") ? Math.max(1, Math.min(2000, b.get("limit").getAsInt())) : 200;
        java.util.List<String> pats = new java.util.ArrayList<>();
        if (b.has("blocks") && b.get("blocks").isJsonArray()) for (JsonElement e : b.getAsJsonArray("blocks")) pats.add(e.getAsString());
        boolean states = b.has("states") && b.get("states").getAsBoolean();
        int top = b.has("top") ? Math.max(1, Math.min(200, b.get("top").getAsInt())) : 30;
        long capFind = 2_097_152L;
        return sync(() -> {
            World w = Bukkit.getWorld(world);
            if (w == null) throw new IllegalArgumentException("world not loaded: " + world);
            if ("heightmap".equals(mode)) {
                if (step == 1 && (enc == null || enc.equals("grid"))) return Scanner.heightmap(w, f[0], f[2], t[0], t[2], capC);
                return Tools.heightmap(w, f[0], f[2], t[0], t[2], step, enc == null ? "rle" : enc, "array".equals(enc) ? 70_000 : capC);
            }
            if ("blocks".equals(mode)) return Scanner.blocks(w, f[0], f[1], f[2], t[0], t[1], t[2], capB);
            if ("find".equals(mode)) return Tools.find(w, f, t, pats, limit, capFind);
            if ("count".equals(mode)) return Tools.count(w, f, t, states, top, capFind);
            if ("slice".equals(mode)) return Tools.slice(w, f, t, b.has("y") ? b.get("y").getAsInt() : f[1], !"grid".equals(enc), capC);
            throw new IllegalArgumentException("mode: heightmap | blocks | find | count | slice");
        }, 25);
    }

    private JsonObject build(JsonObject b) throws Exception {
        String world = reqStr(b, "world");
        JsonElement opsE = b.get("ops");
        if (opsE == null || !opsE.isJsonArray() || opsE.getAsJsonArray().size() == 0) throw new IllegalArgumentException("'ops' must be a non-empty array");
        if (opsE.getAsJsonArray().size() > 2000) throw new IllegalArgumentException("max 2000 ops per build");
        int[] lim = sync(() -> { World w = Bukkit.getWorld(world); return w == null ? null : new int[]{w.getMinHeight(), w.getMaxHeight() - 1}; });
        if (lim == null) throw new IllegalArgumentException("world not loaded: " + world);
        Ops ops = new Ops(plugin.getConfig().getInt("max-blocks-per-build", 200000), lim[0], lim[1]);
        int i = 0;
        for (JsonElement e : opsE.getAsJsonArray()) {
            if (!e.isJsonObject()) throw new IllegalArgumentException("op " + i + " is not an object");
            ops.add(e.getAsJsonObject(), i++);
        }
        if (ops.result().isEmpty()) throw new IllegalArgumentException("ops produced no blocks (all outside y " + lim[0] + ".." + lim[1] + "?)");
        JobManager.Job j = plugin.jobs().submitBuild(world, str(b, "actor"), str(b, "label"), ops.result().values(), b.has("only_air") && b.get("only_air").getAsBoolean());
        return withVerify(waitFor(j, b), j, b);
    }

    /** verify:true on a build that finished within the wait: attach what didn't end up as placed. */
    private JsonObject withVerify(JsonObject st, JobManager.Job j, JsonObject b) throws Exception {
        if (b.has("verify") && b.get("verify").getAsBoolean() && "done".equals(j.state)) {
            Thread.sleep(150); // let falling blocks / fluids settle a few ticks
            st.add("verify", sync(() -> {
                World w = Bukkit.getWorld(j.world);
                if (w == null) throw new IllegalArgumentException("world not loaded: " + j.world);
                return Tools.verify(w, j, 12);
            }, 20));
        }
        return st;
    }

    private JsonObject verifyJob(JsonObject b) throws Exception {
        JobManager.Job j = plugin.jobs().get(reqStr(b, "id"));
        if (j == null) throw new IllegalArgumentException("unknown or expired job id (verify works on the last ~150 jobs since the server started)");
        if (!"build".equals(j.kind)) throw new IllegalArgumentException("verify works on build jobs");
        if (!"done".equals(j.state)) throw new IllegalArgumentException("job is " + j.state + "; verify it when it's done");
        int limit = b.has("limit") ? Math.max(1, Math.min(200, b.get("limit").getAsInt())) : 12;
        return sync(() -> {
            World w = Bukkit.getWorld(j.world);
            if (w == null) throw new IllegalArgumentException("world not loaded: " + j.world);
            return Tools.verify(w, j, limit);
        }, 20);
    }

    private JsonObject survey(JsonObject b) throws Exception {
        String world = reqStr(b, "world");
        int[] f = vec(b, "from"), t = vec(b, "to");
        return sync(() -> {
            World w = Bukkit.getWorld(world);
            if (w == null) throw new IllegalArgumentException("world not loaded: " + world);
            return Tools.survey(w, f[0], f[2], t[0], t[2], 65_536);
        }, 25);
    }

    private JsonObject copy(JsonObject b) throws Exception {
        String world = reqStr(b, "world");
        int[] f = vec(b, "from"), t = vec(b, "to");
        return sync(() -> {
            World w = Bukkit.getWorld(world);
            if (w == null) throw new IllegalArgumentException("world not loaded: " + world);
            return Tools.copy(w, f, t, 1_048_576L);
        }, 25);
    }

    private JsonObject paste(JsonObject b) throws Exception {
        String world = reqStr(b, "world");
        if (!b.has("data") || !b.has("palette") || !b.has("size")) throw new IllegalArgumentException("paste needs the template's size, palette and data");
        int[] lim = sync(() -> { World w = Bukkit.getWorld(world); return w == null ? null : new int[]{w.getMinHeight(), w.getMaxHeight() - 1}; });
        if (lim == null) throw new IllegalArgumentException("world not loaded: " + world);
        Tools.PasteResult r = Tools.paste(b, lim[0], lim[1], plugin.getConfig().getInt("max-blocks-per-build", 200000));
        if (r.ops.result().isEmpty()) throw new IllegalArgumentException("nothing to paste (template is all air, or every block is outside the world)");
        JobManager.Job j = plugin.jobs().submitBuild(world, str(b, "actor"), str(b, "label"), r.ops.result().values(), b.has("only_air") && b.get("only_air").getAsBoolean());
        JsonObject st = withVerify(waitFor(j, b), j, b);
        if (r.denied > 0) st.addProperty("skipped_not_allowed_block_types", r.denied);
        if (r.unknown > 0) st.addProperty("skipped_unknown_block_types", r.unknown);
        return st;
    }

    private JsonObject job(JsonObject b) throws Exception {
        JobManager.Job j = plugin.jobs().get(reqStr(b, "id"));
        if (j == null) throw new IllegalArgumentException("unknown or expired job id (undo still works for builds)");
        return waitFor(j, b);
    }

    private JsonObject undo(JsonObject b) throws Exception {
        JobManager.Job u = plugin.jobs().submitUndo(reqStr(b, "id"), str(b, "actor"));
        return waitFor(u, b);
    }

    private JsonObject say(JsonObject b) throws Exception {
        String msg = reqStr(b, "message").replaceAll("[\\x00-\\x1F\\u00A7]", "").trim();
        if (msg.isEmpty()) throw new IllegalArgumentException("empty message");
        if (msg.length() > 256) msg = msg.substring(0, 256);
        String m = msg;
        String nm = b.has("name") && !b.get("name").isJsonNull() ? b.get("name").getAsString().replaceAll("[^A-Za-z0-9 _.'()-]", "").trim() : "";
        String name = nm.length() > 40 ? nm.substring(0, 40) : nm;
        return sync(() -> { plugin.avatar().say(m, name.isEmpty() ? null : name); JsonObject o = new JsonObject(); o.addProperty("ok", true); return o; });
    }

    private JsonObject avatar(JsonObject b) throws Exception {
        String action = b.has("action") ? b.get("action").getAsString() : "status";
        int seconds = b.has("seconds") ? Math.max(5, Math.min(600, b.get("seconds").getAsInt())) : 120;
        String player = b.has("player") && !b.get("player").isJsonNull() ? b.get("player").getAsString() : null;
        int[] pos = b.has("pos") && b.get("pos").isJsonArray() ? vec(b, "pos") : null;
        String world = b.has("world") && !b.get("world").isJsonNull() ? b.get("world").getAsString() : null;
        return sync(() -> {
            Avatar a = plugin.avatar();
            JsonObject o = new JsonObject();
            String msg;
            Player p = player == null ? null : Bukkit.getPlayerExact(player);
            switch (action) {
                case "appear": {
                    if (pos != null) {
                        World w = world == null ? null : Bukkit.getWorld(world);
                        if (w == null) throw new IllegalArgumentException("world not loaded: " + world);
                        float face = p != null ? (float) Math.toDegrees(Math.atan2(-(p.getLocation().getX() - pos[0] - 0.5), p.getLocation().getZ() - pos[2] - 0.5)) : 0f;
                        msg = a.appear(w, pos[0] + 0.5, pos[1], pos[2] + 0.5, face, seconds);
                    } else {
                        if (p == null) throw new IllegalArgumentException("player not online (give pos instead)");
                        Location l = p.getLocation(); double yawR = Math.toRadians(l.getYaw());
                        msg = a.appear(l.getWorld(), l.getX() - Math.sin(yawR) * 2.5, l.getY(), l.getZ() + Math.cos(yawR) * 2.5, (l.getYaw() + 180f) % 360f, seconds);
                    }
                    break;
                }
                case "walk_to": {
                    if (pos == null) throw new IllegalArgumentException("walk_to needs pos");
                    World w = Bukkit.getWorld(world == null ? "" : world);
                    if (w == null) throw new IllegalArgumentException("world not loaded: " + world);
                    msg = a.walkTo(w, pos[0] + 0.5, pos[1], pos[2] + 0.5, seconds); break;
                }
                case "follow": {
                    if (p == null) throw new IllegalArgumentException("player not online");
                    msg = a.follow(p, seconds); break;
                }
                case "look_at": {
                    if (pos != null) msg = a.look(pos[0] + 0.5, pos[1] + 0.5, pos[2] + 0.5);
                    else if (p != null) msg = a.look(p.getLocation().getX(), p.getLocation().getY() + 1.6, p.getLocation().getZ());
                    else throw new IllegalArgumentException("look_at needs pos or player");
                    break;
                }
                case "hide": msg = a.hide(); break;
                case "status": msg = null; break;
                default: throw new IllegalArgumentException("action: appear | walk_to | follow | look_at | hide | status");
            }
            if (msg != null) o.addProperty("result", msg);
            o.add("avatar", a.status());
            return o;
        });
    }

    /** Read or fill a container block (chest, dispenser, dropper, hopper, furnace, brewing stand...). */
    private JsonObject container(JsonObject b) throws Exception {
        String world = reqStr(b, "world");
        int[] pos = vec(b, "pos");
        String mode = b.has("mode") ? b.get("mode").getAsString() : "read"; // read | set | add | clear
        if (!mode.matches("read|set|add|clear")) throw new IllegalArgumentException("mode: read | set | add | clear");
        java.util.List<org.bukkit.inventory.ItemStack> stacks = new java.util.ArrayList<>();
        if (mode.equals("set") || mode.equals("add")) {
            if (!b.has("items") || !b.get("items").isJsonArray()) throw new IllegalArgumentException("'items' must be [{item, count, data?}, ...]");
            for (JsonElement e : b.getAsJsonArray("items")) {
                JsonObject it = e.getAsJsonObject();
                String name = reqStr(it, "item").trim().toLowerCase();
                String bare = name.replaceFirst("^minecraft:", "");
                if (bare.matches("\\d+(:\\d+)?")) throw new IllegalArgumentException("'" + name + "' is a 1.12 numeric id; use the modern item id, e.g. 'arrow', 'red_wool', 'cooked_beef'");
                org.bukkit.Material m = org.bukkit.Material.matchMaterial(bare);
                if (m == null || m.isLegacy()) {
                    java.util.Map<String, String> alias = new java.util.HashMap<>();
                    alias.put("fireball", "fire_charge"); alias.put("exp_bottle", "experience_bottle"); alias.put("snow_ball", "snowball");
                    alias.put("firework", "firework_rocket"); alias.put("fireworks", "firework_rocket"); alias.put("wool", "white_wool");
                    alias.put("golden_rail", "powered_rail"); alias.put("planks", "oak_planks"); alias.put("log", "oak_log"); alias.put("stonebrick", "stone_bricks");
                    String a = alias.get(bare);
                    throw new IllegalArgumentException("unknown item '" + name + "'" + (a != null ? " (1.12 name; the modern id is '" + a + "')" : "; use the modern item id"));
                }
                if (m.isAir() || !m.isItem()) throw new IllegalArgumentException("'" + name + "' isn't an item");
                if (bare.endsWith("_spawn_egg") || java.util.Set.of("command_block", "chain_command_block", "repeating_command_block", "command_block_minecart",
                        "structure_block", "structure_void", "jigsaw", "barrier", "light", "bedrock", "spawner", "trial_spawner", "vault", "knowledge_book",
                        "debug_stick", "test_block", "test_instance_block").contains(m.getKey().getKey()))
                    throw new IllegalArgumentException("'" + name + "' isn't allowed in containers");
                int count = it.has("count") ? Math.max(1, Math.min(m.getMaxStackSize(), it.get("count").getAsInt())) : 1;
                org.bukkit.inventory.ItemStack is = new org.bukkit.inventory.ItemStack(m, count);
                if (it.has("data") && !it.get("data").isJsonNull()) {
                    // 1.12 data values are gone; the only surviving meaning is tool/armour damage.
                    int dmg = it.get("data").getAsInt();
                    if (dmg != 0) {
                        if (!(is.getItemMeta() instanceof org.bukkit.inventory.meta.Damageable dm) || m.getMaxDurability() <= 0)
                            throw new IllegalArgumentException("'data' on '" + name + "': 1.12 data values aren't used on this server (colours/variants are part of the id, e.g. 'red_wool'); 'data' only sets damage on tools/armour");
                        dm.setDamage(Math.max(0, Math.min(m.getMaxDurability() - 1, dmg)));
                        is.setItemMeta(dm);
                    }
                }
                stacks.add(is);
            }
            if (stacks.size() > 54) throw new IllegalArgumentException("max 54 stacks");
        }
        return sync(() -> {
            World w = Bukkit.getWorld(world);
            if (w == null) throw new IllegalArgumentException("world not loaded: " + world);
            if (pos[1] < w.getMinHeight() || pos[1] >= w.getMaxHeight()) throw new IllegalArgumentException("y must be " + w.getMinHeight() + ".." + (w.getMaxHeight() - 1));
            int cx = pos[0] >> 4, cz = pos[2] >> 4;
            if (!Scanner.ensureChunk(w, cx, cz)) throw new IllegalArgumentException("that spot is in ungenerated terrain");
            org.bukkit.block.BlockState st = w.getBlockAt(pos[0], pos[1], pos[2]).getState();
            if (!(st instanceof org.bukkit.inventory.InventoryHolder))
                throw new IllegalArgumentException("no container at " + pos[0] + " " + pos[1] + " " + pos[2] + " (found " + BlockSpec.name(st.getBlockData()) + ")");
            org.bukkit.inventory.Inventory inv = ((org.bukkit.inventory.InventoryHolder) st).getInventory();
            int notFit = 0;
            if (mode.equals("set") || mode.equals("clear")) inv.clear();
            if (mode.equals("set") || mode.equals("add")) {
                for (org.bukkit.inventory.ItemStack is : stacks) for (org.bukkit.inventory.ItemStack left : inv.addItem(is).values()) notFit += left.getAmount();
            }
            JsonObject o = new JsonObject();
            o.addProperty("block", BlockSpec.name(st.getBlockData()));
            o.addProperty("slots", inv.getSize());
            JsonArray items = new JsonArray();
            for (int i = 0; i < inv.getSize(); i++) {
                org.bukkit.inventory.ItemStack is = inv.getItem(i);
                if (is == null || is.getType() == org.bukkit.Material.AIR) continue;
                JsonObject e = new JsonObject();
                e.addProperty("slot", i); e.addProperty("item", is.getType().getKey().getKey());
                if (is.getItemMeta() instanceof org.bukkit.inventory.meta.Damageable dm && dm.hasDamage() && dm.getDamage() != 0) e.addProperty("data", dm.getDamage());
                e.addProperty("count", is.getAmount());
                items.add(e);
            }
            o.add("contents", items);
            if (notFit > 0) o.addProperty("did_not_fit", notFit);
            return o;
        });
    }

    private static final java.util.concurrent.Semaphore CHAT_WAITERS = new java.util.concurrent.Semaphore(4);

    private JsonObject chat(JsonObject b) throws Exception {
        long since = b.has("since") && !b.get("since").isJsonNull() ? b.get("since").getAsLong() : -1;
        int limit = b.has("limit") ? Math.max(1, Math.min(200, b.get("limit").getAsInt())) : 50;
        long wait = b.has("wait_ms") ? Math.max(0, Math.min(25000, b.get("wait_ms").getAsLong())) : 0;
        // At most 4 long-polls held at once so live feeds can't starve the API pool.
        if (wait > 0 && !CHAT_WAITERS.tryAcquire()) wait = 0;
        else if (wait > 0) { try { return plugin.chat().read(since, limit, wait); } finally { CHAT_WAITERS.release(); } }
        return plugin.chat().read(since, limit, wait);
    }

    // ── rail lines ────────────────────────────────────────────────────────────
    private static final java.util.concurrent.Semaphore PLANNING = new java.util.concurrent.Semaphore(1);

    private JsonObject railPlan(JsonObject b) throws Exception {
        if (!PLANNING.tryAcquire()) throw new IllegalArgumentException("the planner is busy with another route; try again in a few seconds");
        try { return railPlanLocked(b); } finally { PLANNING.release(); }
    }

    private JsonObject railPlanLocked(JsonObject b) throws Exception {
        RailPlanner.Params p = new RailPlanner.Params();
        p.world = reqStr(b, "world");
        if (!b.has("points") || !b.get("points").isJsonArray()) throw new IllegalArgumentException("'points' must be [[x,z] or [x,y,z], ...] (from, waypoints..., to)");
        for (JsonElement e : b.getAsJsonArray("points")) {
            JsonArray a = e.getAsJsonArray();
            long x, y = Integer.MIN_VALUE, z;
            if (a.size() == 2) { x = a.get(0).getAsLong(); z = a.get(1).getAsLong(); }
            else if (a.size() == 3) { x = a.get(0).getAsLong(); y = a.get(1).getAsLong(); z = a.get(2).getAsLong(); if (y < -2000 || y > 2000) throw new IllegalArgumentException("point y out of range"); }
            else throw new IllegalArgumentException("each point is [x,z] or [x,y,z]");
            if (Math.abs(x) > 29_999_000 || Math.abs(z) > 29_999_000) throw new IllegalArgumentException("point out of world bounds");
            p.points.add(new int[]{(int) x, (int) y, (int) z});
        }
        if (p.points.size() < 2 || p.points.size() > 12) throw new IllegalArgumentException("give 2-12 points (from, up to 10 waypoints, to)");
        for (int k = 1; k < p.points.size(); k++) {
            int[] a = p.points.get(k - 1), c = p.points.get(k);
            if (Math.abs(a[0] - c[0]) + Math.abs(a[2] - c[2]) > 2500) throw new IllegalArgumentException("a leg is longer than 2500 blocks; add waypoints or build it as separate lines");
        }
        if (b.has("style")) { p.style = b.get("style").getAsString(); if (!p.style.matches("auto|surface|tunnel|elevated")) throw new IllegalArgumentException("style: auto | surface | tunnel | elevated"); }
        if (b.has("depth")) p.depth = Math.max(3, Math.min(60, b.get("depth").getAsInt()));
        if (b.has("level") && !b.get("level").isJsonNull()) p.level = b.get("level").getAsInt(); // clamped to the world below
        if (b.has("grade")) p.grade = Math.max(1, Math.min(8, b.get("grade").getAsInt()));
        if (b.has("width")) p.width = b.get("width").getAsInt() >= 3 ? 3 : 1;
        if (b.has("clearance")) p.clearance = Math.max(2, Math.min(40, b.get("clearance").getAsInt()));
        if (b.has("band")) p.band = Math.max(4, Math.min(64, b.get("band").getAsInt()));
        p.fullLining = b.has("full_lining") && b.get("full_lining").getAsBoolean();
        p.shuttle = b.has("shuttle") && b.get("shuttle").getAsBoolean();
        p.lining = BlockSpec.parse(b.has("lining") ? b.get("lining").getAsString() : "stone_bricks");
        p.bed = BlockSpec.parse(b.has("bed") ? b.get("bed").getAsString() : "stone_bricks");
        p.light = BlockSpec.parse(b.has("light") ? b.get("light").getAsString() : "glowstone");
        java.util.Set<String> lights = java.util.Set.of("glowstone", "sea_lantern", "jack_o_lantern", "shroomlight", "ochre_froglight", "verdant_froglight", "pearlescent_froglight");
        if (!lights.contains(p.light.material.getKey().getKey()))
            throw new IllegalArgumentException("light must be one of " + String.join(", ", new java.util.TreeSet<>(lights)));
        for (BlockSpec s : new BlockSpec[]{p.lining, p.bed}) if (!s.material.isSolid() || BlockSpec.heavy(s.data)) throw new IllegalArgumentException("lining/bed must be a solid, non-falling, non-waterlogged block");
        int[] lim = sync(() -> { World ww = Bukkit.getWorld(p.world); return ww == null ? null : new int[]{ww.getMinHeight(), ww.getMaxHeight() - 1}; });
        if (lim == null) throw new IllegalArgumentException("world not loaded: " + p.world);
        World w = sync(() -> Bukkit.getWorld(p.world));
        p.minY = lim[0]; p.maxY = lim[1];
        for (int[] pt : p.points) if (pt[1] != Integer.MIN_VALUE && (pt[1] < p.minY + 2 || pt[1] > p.maxY - 5))
            throw new IllegalArgumentException("point y must be " + (p.minY + 2) + ".." + (p.maxY - 5) + " in this world");
        if (p.level != null) p.level = Math.max(p.minY + 6, Math.min(p.maxY - 5, p.level));
        Set<Long> chunks = RailPlanner.corridorChunks(p);
        if (chunks.size() > 800) throw new IllegalArgumentException("route corridor is too large (" + chunks.size() + " chunks); add waypoints closer together or reduce band");
        Map<Long, org.bukkit.ChunkSnapshot> snaps = RailPlanner.loadSnapshots(plugin, w, chunks).get(90, TimeUnit.SECONDS);
        RailPlanner.Plan plan = RailPlanner.plan(p, snaps);
        int cap = plugin.getConfig().getInt("max-blocks-per-build", 200000);
        if (plan.ops.size() > cap) throw new IllegalArgumentException("this line needs " + plan.ops.size() + " block changes (max " + cap + "); split it with waypoints");
        return plan.preview;
    }

    private JsonObject railBuild(JsonObject b) throws Exception {
        RailPlanner.Plan plan = RailPlanner.PLANS.get(reqStr(b, "plan_id"));
        if (plan == null || System.currentTimeMillis() - plan.created > RailPlanner.TTL_MS) throw new IllegalArgumentException("unknown or expired plan (plans last 15 minutes, since the terrain changes as people build) — plan it again");
        java.util.LinkedHashMap<Long, Ops.Placement> ops;
        synchronized (plan) { ops = plan.ops; plan.ops = null; }
        if (ops == null) throw new IllegalArgumentException("this plan was already built — plan again for another copy");
        JobManager.Job j;
        try { j = plugin.jobs().submitBuild(plan.world, str(b, "actor"), "rail line " + plan.id, ops.values(), false); }
        catch (RuntimeException e) { plan.ops = ops; throw e; }   // queue full etc.: plan stays usable
        JsonObject st = waitFor(j, b);
        st.addProperty("plan_id", plan.id);
        if ("done".equals(j.state)) {
            Thread.sleep(300); // let redstone settle a few ticks
            st.add("verification", railVerify(b));
        }
        return st;
    }

    /** Walk the planned track: every rail present with the planned shape, every boost rail powered. */
    private JsonObject railVerify(JsonObject b) throws Exception {
        RailPlanner.Plan plan = RailPlanner.PLANS.get(reqStr(b, "plan_id"));
        if (plan == null) throw new IllegalArgumentException("unknown or expired plan");
        return sync(() -> {
            World w = Bukkit.getWorld(plan.world);
            if (w == null) throw new IllegalArgumentException("world not loaded: " + plan.world);
            int missing = 0, wrongShape = 0, unpowered = 0, noBed = 0;
            JsonArray problems = new JsonArray();
            for (int i = 0; i < plan.xs.length; i++) {
                org.bukkit.block.Block bl = w.getBlockAt(plan.xs[i], plan.ys[i], plan.zs[i]);
                String where = plan.xs[i] + " " + plan.ys[i] + " " + plan.zs[i];
                org.bukkit.block.data.BlockData bd = bl.getBlockData();
                if (bl.getType() != plan.railMat[i] || !(bd instanceof org.bukkit.block.data.Rail rail)) { missing++; if (problems.size() < 12) problems.add(new JsonPrimitive("no/odd rail at " + where + " (found " + BlockSpec.name(bd) + ")")); continue; }
                if (rail.getShape() != plan.railShape[i]) { wrongShape++; if (problems.size() < 12) problems.add(new JsonPrimitive("rail shape differs at " + where + " (want " + plan.railShape[i].name().toLowerCase() + ", found " + rail.getShape().name().toLowerCase() + ")")); }
                if (plan.mustBePowered[i] && !(bd instanceof org.bukkit.block.data.type.RedstoneRail rr && rr.isPowered())) { unpowered++; if (problems.size() < 12) problems.add(new JsonPrimitive("boost rail unpowered at " + where)); }
                if (!bl.getRelative(0, -1, 0).getType().isSolid()) { noBed++; if (problems.size() < 12) problems.add(new JsonPrimitive("no solid block under rail at " + where)); }
            }
            JsonObject o = new JsonObject();
            o.addProperty("track_blocks", plan.xs.length);
            o.addProperty("missing_rails", missing); o.addProperty("wrong_shape", wrongShape);
            o.addProperty("unpowered_boost_rails", unpowered); o.addProperty("unsupported_rails", noBed);
            o.addProperty("ok", missing + wrongShape + unpowered + noBed == 0);
            o.add("problems", problems);
            return o;
        }, 10);
    }

    // ── helpers ───────────────────────────────────────────────────────────────
    private JsonObject waitFor(JobManager.Job j, JsonObject b) throws InterruptedException {
        long waitMs = b.has("wait_ms") ? Math.max(0, Math.min(25000, b.get("wait_ms").getAsLong())) : 0;
        long until = System.currentTimeMillis() + waitMs;
        while (System.currentTimeMillis() < until && (j.state.equals("queued") || j.state.equals("running"))) Thread.sleep(100);
        return status(j);
    }

    private JsonObject status(JobManager.Job j) {
        JsonObject o = new JsonObject();
        o.addProperty("id", j.id); o.addProperty("kind", j.kind); o.addProperty("state", j.state);
        o.addProperty("world", j.world);
        if (j.label != null) o.addProperty("label", j.label);
        if (j.undoOf != null) o.addProperty("undo_of", j.undoOf);
        o.addProperty("total", j.size()); o.addProperty("processed", j.cursor);
        o.addProperty("placed", j.placed); o.addProperty("unchanged", j.unchanged);
        o.addProperty("skipped_protected_tile_entities", j.skippedProtected);
        o.addProperty("skipped_ungenerated_chunks", j.skippedUngenerated);
        o.addProperty(j.kind.equals("undo") ? "skipped_changed_since" : "skipped_not_air", j.skippedOccupied);
        if (j.error != null) o.addProperty("error", j.error);
        if (j.size() > 0) {
            int ax = Integer.MAX_VALUE, ay = ax, az = ax, bx = Integer.MIN_VALUE, by = bx, bz = bx;
            for (int i = 0; i < j.size(); i++) {
                ax = Math.min(ax, j.xs[i]); ay = Math.min(ay, j.ys[i]); az = Math.min(az, j.zs[i]);
                bx = Math.max(bx, j.xs[i]); by = Math.max(by, j.ys[i]); bz = Math.max(bz, j.zs[i]);
            }
            JsonArray from = new JsonArray(); from.add(new JsonPrimitive(ax)); from.add(new JsonPrimitive(ay)); from.add(new JsonPrimitive(az));
            JsonArray to = new JsonArray(); to.add(new JsonPrimitive(bx)); to.add(new JsonPrimitive(by)); to.add(new JsonPrimitive(bz));
            o.add("bbox_from", from); o.add("bbox_to", to);
        }
        return o;
    }

    private <T> T sync(Callable<T> c) throws Exception { return sync(c, 5); }
    private <T> T sync(Callable<T> c, int seconds) throws Exception {
        try {
            return Bukkit.getScheduler().callSyncMethod(plugin, c).get(seconds, TimeUnit.SECONDS);
        } catch (java.util.concurrent.ExecutionException e) {
            if (e.getCause() instanceof IllegalArgumentException) throw (IllegalArgumentException) e.getCause();
            throw e;
        }
    }

    private JsonObject readBody(HttpExchange ex) throws Exception {
        try (InputStream in = ex.getRequestBody()) {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192]; int n, total = 0;
            while ((n = in.read(buf)) > 0) { total += n; if (total > MAX_BODY) throw new IllegalArgumentException("request too large"); bo.write(buf, 0, n); }
            String s = bo.toString(StandardCharsets.UTF_8);
            if (s.isEmpty()) return new JsonObject();
            JsonElement e = JsonParser.parseString(s);
            if (!e.isJsonObject()) throw new IllegalArgumentException("body must be a JSON object");
            return e.getAsJsonObject();
        } catch (JsonParseException e) {
            throw new IllegalArgumentException("invalid JSON: " + e.getMessage());
        }
    }

    private static String reqStr(JsonObject b, String k) {
        if (!b.has(k) || b.get(k).isJsonNull()) throw new IllegalArgumentException("missing '" + k + "'");
        return b.get(k).getAsString();
    }
    private static String str(JsonObject b, String k) { return b.has(k) && !b.get(k).isJsonNull() ? b.get(k).getAsString() : null; }
    private static int[] vec(JsonObject b, String k) {
        if (!b.has(k) || !b.get(k).isJsonArray() || b.getAsJsonArray(k).size() != 3) throw new IllegalArgumentException("'" + k + "' must be [x,y,z]");
        JsonArray a = b.getAsJsonArray(k);
        long x = a.get(0).getAsLong(), y = a.get(1).getAsLong(), z = a.get(2).getAsLong();
        if (Math.abs(x) > 29_999_000 || Math.abs(z) > 29_999_000 || y < -64 || y > 1024) throw new IllegalArgumentException("'" + k + "' out of world bounds");
        return new int[]{(int) x, (int) y, (int) z};
    }
    private static JsonObject err(String m) { JsonObject o = new JsonObject(); o.addProperty("error", m == null ? "error" : m); return o; }

    private void send(HttpExchange ex, int code, JsonObject o) throws Exception {
        byte[] body = gson.toJson(o).getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().set("Content-Type", "application/json");
        ex.sendResponseHeaders(code, body.length);
        try (OutputStream os = ex.getResponseBody()) { os.write(body); }
    }
    private void safeSend(HttpExchange ex, int code, JsonObject o) { try { send(ex, code, o); } catch (Exception ignored) { ex.close(); } }
}
