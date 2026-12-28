package com.mncoleman.mc.build;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.Tag;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.block.data.BlockData;
import org.bukkit.block.structure.Mirror;
import org.bukkit.block.structure.StructureRotation;

import java.util.*;

/**
 * Lean reads and template tools, all run on the server thread:
 *   survey   — a compact summary of an x/z area (ground stats, water, slope, biomes, existing builds)
 *   heightmap with step + rle/delta/array encodings
 *   find / count / slice block scans
 *   verify   — which blocks of a finished build are not what it placed
 *   copy / paste — a box to a template (palette + RLE) and back, with rotation and mirror
 * Output is written for a language model: short keys, compact strings, no repetition.
 */
public final class Tools {
    private Tools() {}

    // ── natural vs built ────────────────────────────────────────────────────────
    private static final Set<Material> NATURAL = EnumSet.noneOf(Material.class);
    static {
        for (String n : new String[]{"stone", "granite", "diorite", "andesite", "deepslate", "tuff", "calcite", "dirt", "coarse_dirt",
                "rooted_dirt", "grass_block", "podzol", "mycelium", "mud", "clay", "sand", "red_sand", "gravel", "sandstone",
                "red_sandstone", "water", "lava", "ice", "packed_ice", "blue_ice", "snow_block", "powder_snow", "obsidian",
                "magma_block", "netherrack", "soul_sand", "soul_soil", "basalt", "blackstone", "end_stone", "dripstone_block",
                "pointed_dripstone", "amethyst_block", "budding_amethyst", "moss_block", "pale_moss_block", "terracotta",
                "white_terracotta", "orange_terracotta", "yellow_terracotta", "brown_terracotta", "red_terracotta",
                "light_gray_terracotta", "smooth_basalt", "crimson_nylium", "warped_nylium", "bedrock", "sculk", "suspicious_sand",
                "suspicious_gravel", "mossy_cobblestone", "infested_stone", "infested_deepslate", "bubble_column", "seagrass", "tall_seagrass", "kelp",
                "kelp_plant", "sea_pickle", "farmland", "dirt_path", "glow_lichen", "brown_mushroom_block", "red_mushroom_block",
                "mushroom_stem", "pumpkin", "melon", "bamboo", "cactus", "sugar_cane", "snow", "bee_nest"}) {
            Material m = Material.matchMaterial(n);
            if (m != null) NATURAL.add(m);
        }
        for (Material m : Material.values()) {
            if (m.isLegacy() || !m.isBlock()) continue;
            String k = m.getKey().getKey();
            if (k.endsWith("_ore") || k.contains("coral") || k.endsWith("_leaves") || k.endsWith("_log") || k.endsWith("_wood")
                || k.endsWith("_stem") || k.endsWith("_hyphae") || k.endsWith("_wart_block")) NATURAL.add(m);
        }
    }
    /** Can this block occur without a player having placed it? (rough, for spotting builds) */
    static boolean natural(Material m) { return m.isAir() || NATURAL.contains(m) || Scanner.notGround(m); }

    private static final class Col { int y; Material top; boolean loaded; }

    /** Chunk loads happen on the server thread; keep each read within ~1,100 chunks (about 512x512 blocks). */
    static final int MAX_CHUNKS = 1100;
    static void chunkBudget(int ax, int az, int bx, int bz, String what) {
        long n = ((long) (bx >> 4) - (ax >> 4) + 1) * ((long) (bz >> 4) - (az >> 4) + 1);
        if (n > MAX_CHUNKS) throw new IllegalArgumentException(what + " spans " + n + " chunks; keep it within " + MAX_CHUNKS + " (about 512x512 blocks)");
    }

    /** Ground column: y of the top ground block (plants, snow, trees skipped) and that block. */
    private static Col column(World w, int x, int z, int minY) {
        Col c = new Col();
        if (!Scanner.ensureChunk(w, x >> 4, z >> 4)) return c;
        c.loaded = true;
        int y = w.getHighestBlockYAt(x, z);
        Block b = w.getBlockAt(x, y, z);
        while (y > minY && Scanner.notGround(b.getType())) { y--; b = w.getBlockAt(x, y, z); }
        c.y = y; c.top = b.getType();
        return c;
    }

    // ── survey ──────────────────────────────────────────────────────────────────
    public static JsonObject survey(World w, int x1, int z1, int x2, int z2, int cap) {
        int ax = Math.min(x1, x2), bx = Math.max(x1, x2), az = Math.min(z1, z2), bz = Math.max(z1, z2);
        long cols = ((long) bx - ax + 1) * ((long) bz - az + 1);
        if (cols > cap) throw new IllegalArgumentException("survey area is " + cols + " columns; max " + cap + " (e.g. 256x256)");
        chunkBudget(ax, az, bx, bz, "survey");
        int nx = bx - ax + 1, nz = bz - az + 1, minY = w.getMinHeight();
        int[] gy = new int[nx * nz];
        boolean[] water = new boolean[nx * nz], built = new boolean[nx * nz], known = new boolean[nx * nz];
        Map<String, Integer> biomes = new HashMap<>();
        Map<Material, Integer> tops = new EnumMap<>(Material.class);
        int unknown = 0, waterN = 0;
        List<Integer> land = new ArrayList<>();
        for (int z = az; z <= bz; z++) for (int x = ax; x <= bx; x++) {
            int i = (z - az) * nx + (x - ax);
            Col c = column(w, x, z, minY);
            if (!c.loaded) { unknown++; continue; }
            known[i] = true; gy[i] = c.y;
            Material t = c.top;
            boolean wat = t == Material.WATER || t == Material.ICE || t == Material.BUBBLE_COLUMN || t == Material.SEAGRASS || t == Material.TALL_SEAGRASS || t == Material.KELP || t == Material.KELP_PLANT;
            water[i] = wat;
            if (wat) waterN++; else land.add(c.y);
            built[i] = !natural(t);
            tops.merge(t, 1, Integer::sum);
            if (((x - ax) & 3) == 0 && ((z - az) & 3) == 0) biomes.merge(w.getBiome(x, c.y, z).getKey().getKey(), 1, Integer::sum);
        }
        int knownN = (int) cols - unknown;
        JsonObject o = new JsonObject();
        o.addProperty("area", "x " + ax + ".." + bx + ", z " + az + ".." + bz + " (" + nx + "x" + nz + ")");
        if (knownN == 0) { o.addProperty("note", "all ungenerated"); return o; }
        Collections.sort(land);
        if (!land.isEmpty()) o.addProperty("ground_y", "min " + land.get(0) + ", median " + land.get(land.size() / 2) + ", max " + land.get(land.size() - 1));
        o.addProperty("water_pct", Math.round(waterN * 100.0 / knownN));
        if (unknown > 0) o.addProperty("ungenerated_pct", Math.round(unknown * 100.0 / cols));
        // slope: steepest step to an east/south neighbour, land only
        int flat = 0, gentle = 0, steep = 0, cliff = 0;
        for (int z = 0; z < nz; z++) for (int x = 0; x < nx; x++) {
            int i = z * nx + x;
            if (!known[i] || water[i]) continue;
            int d = 0;
            if (x + 1 < nx && known[i + 1] && !water[i + 1]) d = Math.max(d, Math.abs(gy[i + 1] - gy[i]));
            if (z + 1 < nz && known[i + nx] && !water[i + nx]) d = Math.max(d, Math.abs(gy[i + nx] - gy[i]));
            if (d == 0) flat++; else if (d == 1) gentle++; else if (d <= 3) steep++; else cliff++;
        }
        int ln = Math.max(1, flat + gentle + steep + cliff);
        o.addProperty("slope_pct", "flat " + pct(flat, ln) + ", gentle(1) " + pct(gentle, ln) + ", steep(2-3) " + pct(steep, ln) + ", cliff(4+) " + pct(cliff, ln));
        o.addProperty("biomes", top(biomes, 4, biomes.values().stream().mapToInt(Integer::intValue).sum()));
        Map<String, Integer> topNames = new HashMap<>();
        for (Map.Entry<Material, Integer> e : tops.entrySet()) topNames.put(e.getKey().getKey().getKey(), e.getValue());
        o.addProperty("surface", top(topNames, 4, knownN));
        // relief: mean ground per cell on a coarse grid (~8x8), water cells marked ~
        int cell = Math.max(4, (Math.max(nx, nz) + 7) / 8);
        StringBuilder rel = new StringBuilder();
        for (int cz = 0; cz < nz; cz += cell) {
            if (rel.length() > 0) rel.append(" / ");
            for (int cx = 0; cx < nx; cx += cell) {
                long sum = 0; int n = 0, wn = 0;
                for (int z = cz; z < Math.min(nz, cz + cell); z++) for (int x = cx; x < Math.min(nx, cx + cell); x++) {
                    int i = z * nx + x;
                    if (!known[i]) continue;
                    if (water[i]) wn++; else { sum += gy[i]; n++; }
                }
                if (cx > 0) rel.append(' ');
                rel.append(n == 0 ? (wn > 0 ? "~" : "?") : String.valueOf(Math.round((double) sum / n)) + (wn * 2 > n + wn ? "~" : ""));
            }
        }
        o.addProperty("relief", rel.toString());
        o.addProperty("relief_cell", cell + "x" + cell + " mean ground, rows N→S, W→E, ~ = water");
        // existing builds: 8-connected clusters of columns whose top block isn't natural
        boolean[] seen = new boolean[nx * nz];
        List<int[]> clusters = new ArrayList<>(); // x1,z1,x2,z2,count,ymin,ymax
        List<Map<Material, Integer>> mats = new ArrayList<>();
        int scattered = 0;
        ArrayDeque<Integer> q = new ArrayDeque<>();
        for (int s = 0; s < nx * nz; s++) {
            if (!built[s] || seen[s]) continue;
            int[] c = {Integer.MAX_VALUE, Integer.MAX_VALUE, Integer.MIN_VALUE, Integer.MIN_VALUE, 0, Integer.MAX_VALUE, Integer.MIN_VALUE};
            Map<Material, Integer> m = new EnumMap<>(Material.class);
            seen[s] = true; q.add(s);
            while (!q.isEmpty()) {
                int i = q.poll(), x = i % nx, z = i / nx;
                c[0] = Math.min(c[0], x); c[1] = Math.min(c[1], z); c[2] = Math.max(c[2], x); c[3] = Math.max(c[3], z); c[4]++;
                c[5] = Math.min(c[5], gy[i]); c[6] = Math.max(c[6], gy[i]);
                Block b = w.getBlockAt(ax + x, gy[i], az + z);
                m.merge(b.getType(), 1, Integer::sum);
                for (int dz = -1; dz <= 1; dz++) for (int dx = -1; dx <= 1; dx++) {
                    int xx = x + dx, zz = z + dz;
                    if (xx < 0 || zz < 0 || xx >= nx || zz >= nz) continue;
                    int j = zz * nx + xx;
                    if (built[j] && !seen[j]) { seen[j] = true; q.add(j); }
                }
            }
            if (c[4] < 4) { scattered += c[4]; continue; }
            clusters.add(c); mats.add(m);
        }
        Integer[] order = new Integer[clusters.size()];
        for (int i = 0; i < order.length; i++) order[i] = i;
        Arrays.sort(order, (p, r) -> clusters.get(r)[4] - clusters.get(p)[4]);
        JsonArray bl = new JsonArray();
        for (int k = 0; k < Math.min(6, order.length); k++) {
            int[] c = clusters.get(order[k]);
            Map<String, Integer> names = new HashMap<>();
            for (Map.Entry<Material, Integer> e : mats.get(order[k]).entrySet()) names.put(e.getKey().getKey().getKey(), e.getValue());
            bl.add(new JsonPrimitive("x " + (ax + c[0]) + ".." + (ax + c[2]) + " z " + (az + c[1]) + ".." + (az + c[3]) + " top y " + c[5] + ".." + c[6]
                + ", " + c[4] + " cols: " + top(names, 2, c[4])));
        }
        if (bl.size() > 0) o.add("builds", bl);
        int more = Math.max(0, order.length - 6);
        if (more > 0 || scattered > 0) o.addProperty("builds_more", (more > 0 ? more + " smaller clusters" : "") + (more > 0 && scattered > 0 ? ", " : "") + (scattered > 0 ? scattered + " scattered built columns" : ""));
        return o;
    }
    private static String pct(int n, int of) { return Math.round(n * 100.0 / of) + "%"; }
    private static String top(Map<String, Integer> m, int k, int total) {
        StringBuilder sb = new StringBuilder();
        m.entrySet().stream().sorted((a, b) -> b.getValue() - a.getValue()).limit(k).forEach(e -> {
            if (sb.length() > 0) sb.append(", ");
            sb.append(e.getKey()).append(' ').append(Math.round(e.getValue() * 100.0 / Math.max(1, total))).append('%');
        });
        return sb.toString();
    }

    // ── heightmap: step + encodings ────────────────────────────────────────────
    /** encoding: rle ("64*12 65"), delta (first value, then changes; "0*11" = 11 unchanged), array (internal: int arrays). */
    public static JsonObject heightmap(World w, int x1, int z1, int x2, int z2, int step, String enc, int cap) {
        int ax = Math.min(x1, x2), bx = Math.max(x1, x2), az = Math.min(z1, z2), bz = Math.max(z1, z2);
        step = Math.max(1, Math.min(16, step));
        int nx = (bx - ax) / step + 1, nz = (bz - az) / step + 1;
        if ((long) nx * nz > cap) throw new IllegalArgumentException("heightmap is " + ((long) nx * nz) + " samples; max " + cap + " (raise step)");
        chunkBudget(ax, az, bx, bz, "heightmap");
        int minY = w.getMinHeight();
        boolean arr = "array".equals(enc);
        int[] hs = new int[nx * nz], tops = arr ? new int[nx * nz] : null, floors = arr ? new int[nx * nz] : null;
        Map<String, Integer> pal = new LinkedHashMap<>();
        int[] sIdx = new int[nx * nz];
        StringBuilder builtBits = arr ? new StringBuilder() : null;
        int min = Integer.MAX_VALUE, max = Integer.MIN_VALUE;
        for (int iz = 0; iz < nz; iz++) for (int ix = 0; ix < nx; ix++) {
            int x = ax + ix * step, z = az + iz * step, i = iz * nx + ix;
            Col c = column(w, x, z, minY);
            if (!c.loaded) { hs[i] = Integer.MIN_VALUE; sIdx[i] = -1; if (arr) { tops[i] = Integer.MIN_VALUE; floors[i] = Integer.MIN_VALUE; builtBits.append('?'); } continue; }
            hs[i] = c.y; min = Math.min(min, c.y); max = Math.max(max, c.y);
            String name = arr ? BlockSpec.name(w.getBlockAt(x, c.y, z).getBlockData()) : c.top.getKey().getKey();
            sIdx[i] = pal.computeIfAbsent(name, k -> pal.size());
            if (arr) {
                tops[i] = w.getHighestBlockYAt(x, z); builtBits.append(natural(c.top) ? '0' : '1');
                int fy = c.y;   // under water: the bed (first solid block below the fluid)
                if (fluid(c.top)) { while (fy > minY && c.y - fy < 128 && (fluid(w.getBlockAt(x, fy, z).getType()) || w.getBlockAt(x, fy, z).getType().isAir())) fy--; }
                floors[i] = fy;
            }
        }
        JsonObject o = new JsonObject();
        o.addProperty("mode", "heightmap");
        o.addProperty("x_range", ax + ".." + (ax + (nx - 1) * step));
        o.addProperty("z_range", az + ".." + (az + (nz - 1) * step));
        if (step > 1) o.addProperty("step", step);
        o.addProperty("size", nx + "x" + nz);
        if (min != Integer.MAX_VALUE) { o.addProperty("min_ground_y", min); o.addProperty("max_ground_y", max); }
        if (arr) {
            JsonArray h = new JsonArray(), t = new JsonArray(), s = new JsonArray(), fl = new JsonArray();
            for (int i = 0; i < hs.length; i++) {
                fl.add(floors[i] == Integer.MIN_VALUE ? JsonNullOr() : new JsonPrimitive(floors[i]));
                h.add(hs[i] == Integer.MIN_VALUE ? JsonNullOr() : new JsonPrimitive(hs[i]));
                t.add(tops[i] == Integer.MIN_VALUE ? JsonNullOr() : new JsonPrimitive(tops[i]));
                s.add(sIdx[i]);
            }
            o.addProperty("nx", nx); o.addProperty("nz", nz); o.addProperty("x0", ax); o.addProperty("z0", az);
            o.add("heights", h); o.add("tops", t); o.add("floors", fl); o.add("surface_idx", s);
            JsonArray p = new JsonArray(); for (String k : pal.keySet()) p.add(k);
            o.add("palette", p);
            o.addProperty("built", builtBits.toString());
            return o;
        }
        boolean delta = "delta".equals(enc);
        StringBuilder g = new StringBuilder(), sf = new StringBuilder();
        char[] chars = new char[pal.size()];
        String cs = RLE_CHARS;
        if (pal.size() > cs.length()) throw new IllegalArgumentException("too many surface blocks; scan a smaller area");
        JsonObject palette = new JsonObject();
        int k0 = 0; for (String n : pal.keySet()) { chars[k0] = cs.charAt(k0); palette.addProperty(String.valueOf(cs.charAt(k0)), n); k0++; }
        for (int iz = 0; iz < nz; iz++) {
            if (iz > 0) { g.append('\n'); sf.append('\n'); }
            List<String> toks = new ArrayList<>();
            int prev = 0; boolean first = true;
            for (int ix = 0; ix < nx; ix++) {
                int v = hs[iz * nx + ix];
                if (v == Integer.MIN_VALUE) { toks.add("?"); first = true; continue; }
                if (delta && !first) { int d = v - prev; toks.add(d > 0 ? "+" + d : String.valueOf(d)); }
                else toks.add(String.valueOf(v));
                prev = v; first = false;
            }
            g.append(rleTokens(toks));
            StringBuilder row = new StringBuilder();
            for (int ix = 0; ix < nx; ix++) { int si = sIdx[iz * nx + ix]; row.append(si < 0 ? '?' : chars[si]); }
            sf.append(rleChars(row));
        }
        o.addProperty("encoding", delta ? "delta" : "rle");
        o.addProperty("reading", "One row per z (north→south), x west→east" + (step > 1 ? " every " + step + " blocks" : "") + ". 'v*n' = v repeated n times."
            + (delta ? " Each row starts with an absolute ground y; after that each value is the change from the previous column." : "")
            + " ground_y = top ground block (plants/snow/trees skipped); build on y+1. surface: palette chars, 'c5' = 5 columns of c.");
        o.addProperty("ground_y", g.toString());
        o.addProperty("surface", sf.toString());
        o.add("palette", palette);
        return o;
    }
    static boolean fluid(Material m) {
        return m == Material.WATER || m == Material.LAVA || m == Material.BUBBLE_COLUMN || m == Material.SEAGRASS || m == Material.TALL_SEAGRASS
            || m == Material.KELP || m == Material.KELP_PLANT || m == Material.ICE;
    }
    private static JsonElement JsonNullOr() { return com.google.gson.JsonNull.INSTANCE; }

    /** Palette characters for RLE grids: no digits, so "a12" reads as 12 x 'a'. */
    static final String RLE_CHARS = "#abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ!$%&+=<>@^~"
        + "¡¢£¥§©®±µ¶¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖØÙÚÛÜÝÞß"
        + "ΑΒΓΔΘΛΞΠΣΦΨΩαβγδεζηθλμξπρσφψω"
        + "ДЖИЛФЦШЭЮЯбджилфцшэюя";

    static String rleTokens(List<String> toks) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < toks.size(); ) {
            int j = i; while (j < toks.size() && toks.get(j).equals(toks.get(i))) j++;
            if (sb.length() > 0) sb.append(' ');
            sb.append(toks.get(i)); if (j - i > 1) sb.append('*').append(j - i);
            i = j;
        }
        return sb.toString();
    }
    static String rleChars(CharSequence row) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < row.length(); ) {
            int j = i; while (j < row.length() && row.charAt(j) == row.charAt(i)) j++;
            sb.append(row.charAt(i)); if (j - i > 1) sb.append(j - i);
            i = j;
        }
        return sb.toString();
    }

    // ── block patterns (find) ──────────────────────────────────────────────────
    /** 'chest', 'minecraft:oak_stairs[facing=east]' (listed states must match), '*_log' (wildcard), '#minecraft:logs' (tag). */
    static final class Pattern {
        final String raw; Tag<Material> tag; java.util.regex.Pattern glob; Material mat; Map<String, String> states = Map.of();
        Pattern(String s0) {
            raw = s0;
            String s = s0.trim().toLowerCase(Locale.ROOT);
            if (s.startsWith("#")) {
                String k = s.substring(1); NamespacedKey nk = k.contains(":") ? NamespacedKey.fromString(k) : NamespacedKey.minecraft(k);
                tag = nk == null ? null : Bukkit.getTag(Tag.REGISTRY_BLOCKS, nk, Material.class);
                if (tag == null) throw new IllegalArgumentException("unknown block tag '" + s0 + "'");
                return;
            }
            String id = s.contains("[") ? s.substring(0, s.indexOf('[')) : s;
            if (id.startsWith("minecraft:")) id = id.substring(10);
            if (s.contains("[") && s.endsWith("]")) {
                Map<String, String> st = new HashMap<>();
                if (!s.substring(s.indexOf('[')).matches("\\[[a-z0-9_=,]{0,200}\\]")) throw new IllegalArgumentException("bad block states in '" + s0 + "'");
                for (String kv : s.substring(s.indexOf('[') + 1, s.length() - 1).split(",")) {
                    String[] p = kv.split("=", 2); if (p.length == 2) st.put(p[0].trim(), p[1].trim());
                }
                states = st;
            }
            if (!id.matches("[a-z0-9_*]{1,64}")) throw new IllegalArgumentException("bad block pattern '" + s0 + "' (ids, * wildcards, [states] or #tags)");
            if (id.contains("*")) { glob = java.util.regex.Pattern.compile(id.replace("*", "[a-z0-9_]*")); return; }
            mat = Material.matchMaterial(id);
            if (mat == null || !mat.isBlock()) throw new IllegalArgumentException("unknown block '" + s0 + "'");
        }
        boolean matches(BlockData d) {
            Material m = d.getMaterial();
            if (tag != null) return tag.isTagged(m);
            if (glob != null) { if (!glob.matcher(m.getKey().getKey()).matches()) return false; }
            else if (m != mat) return false;
            if (states.isEmpty()) return true;
            Map<String, String> have = states(d.getAsString());
            for (Map.Entry<String, String> e : states.entrySet()) if (!e.getValue().equals(have.get(e.getKey()))) return false;
            return true;
        }
    }
    static Map<String, String> states(String full) {
        int a = full.indexOf('[');
        if (a < 0) return Map.of();
        Map<String, String> m = new HashMap<>();
        for (String kv : full.substring(a + 1, full.length() - 1).split(",")) { String[] p = kv.split("=", 2); if (p.length == 2) m.put(p[0], p[1]); }
        return m;
    }
    private static String shortName(Material m) { return m.getKey().getKey(); }

    private static int[] box(World w, int[] f, int[] t, long cap, String what) {
        int minY = w.getMinHeight(), maxY = w.getMaxHeight() - 1;
        int ax = Math.min(f[0], t[0]), bx = Math.max(f[0], t[0]), ay = Math.max(minY, Math.min(f[1], t[1])), by = Math.min(maxY, Math.max(f[1], t[1]));
        int az = Math.min(f[2], t[2]), bz = Math.max(f[2], t[2]);
        if (ay > by) throw new IllegalArgumentException("y range is outside " + minY + ".." + maxY);
        long vol = ((long) bx - ax + 1) * ((long) by - ay + 1) * ((long) bz - az + 1);
        if (vol > cap) throw new IllegalArgumentException(what + " box is " + vol + " blocks; max " + cap);
        chunkBudget(ax, az, bx, bz, what);
        return new int[]{ax, ay, az, bx, by, bz};
    }

    public static JsonObject find(World w, int[] f, int[] t, List<String> pats, int limit, long cap) {
        if (pats.isEmpty() || pats.size() > 16) throw new IllegalArgumentException("'blocks': 1-16 block ids/patterns to find");
        List<Pattern> ps = new ArrayList<>(); for (String s : pats) ps.add(new Pattern(s));
        int[] b = box(w, f, t, cap, "find");
        Map<String, JsonArray> hits = new TreeMap<>();
        Map<String, Integer> counts = new TreeMap<>();
        int total = 0, listed = 0, unloaded = 0;
        for (int x = b[0]; x <= b[3]; x++) for (int z = b[2]; z <= b[5]; z++) {
            if (!Scanner.ensureChunk(w, x >> 4, z >> 4)) { unloaded++; continue; }
            for (int y = b[4]; y >= b[1]; y--) {
                BlockData d = w.getBlockAt(x, y, z).getBlockData();
                if (d.getMaterial().isAir()) continue;
                for (Pattern p : ps) if (p.matches(d)) {
                    String k = shortName(d.getMaterial());
                    counts.merge(k, 1, Integer::sum); total++;
                    if (listed < limit) {
                        JsonArray pos = new JsonArray(); pos.add(x); pos.add(y); pos.add(z);
                        hits.computeIfAbsent(k, q -> new JsonArray()).add(pos); listed++;
                    }
                    break;
                }
            }
        }
        JsonObject o = new JsonObject();
        o.addProperty("mode", "find");
        o.addProperty("total", total);
        if (total > listed) o.addProperty("listed", listed + " of " + total + " (raise limit or narrow the box)");
        JsonObject c = new JsonObject(); counts.forEach(c::addProperty);
        if (counts.size() > 1) o.add("counts", c);
        JsonObject h = new JsonObject(); hits.forEach(h::add);
        o.add("positions", h);
        if (unloaded > 0) o.addProperty("ungenerated_columns", unloaded);
        return o;
    }

    public static JsonObject count(World w, int[] f, int[] t, boolean fullStates, int top, long cap) {
        int[] b = box(w, f, t, cap, "count");
        Map<String, Integer> counts = new HashMap<>();
        int air = 0, unloaded = 0, solid = 0;
        for (int x = b[0]; x <= b[3]; x++) for (int z = b[2]; z <= b[5]; z++) {
            if (!Scanner.ensureChunk(w, x >> 4, z >> 4)) { unloaded++; continue; }
            for (int y = b[1]; y <= b[4]; y++) {
                BlockData d = w.getBlockAt(x, y, z).getBlockData();
                if (d.getMaterial().isAir()) { air++; continue; }
                solid++;
                counts.merge(fullStates ? d.getAsString().replace("minecraft:", "") : shortName(d.getMaterial()), 1, Integer::sum);
            }
        }
        JsonObject o = new JsonObject();
        o.addProperty("mode", "count");
        o.addProperty("box", b[0] + " " + b[1] + " " + b[2] + " .. " + b[3] + " " + b[4] + " " + b[5]);
        o.addProperty("non_air", solid); o.addProperty("air", air);
        JsonObject c = new JsonObject();
        counts.entrySet().stream().sorted((p, q) -> q.getValue() - p.getValue()).limit(top).forEach(e -> c.addProperty(e.getKey(), e.getValue()));
        o.add("counts", c);
        if (counts.size() > top) o.addProperty("more_kinds", counts.size() - top);
        if (unloaded > 0) o.addProperty("ungenerated_columns", unloaded);
        return o;
    }

    /** One y layer as RLE rows (or plain grid). */
    public static JsonObject slice(World w, int[] f, int[] t, int y, boolean rle, long cap) {
        int ax = Math.min(f[0], t[0]), bx = Math.max(f[0], t[0]), az = Math.min(f[2], t[2]), bz = Math.max(f[2], t[2]);
        if (y < w.getMinHeight() || y >= w.getMaxHeight()) throw new IllegalArgumentException("y must be " + w.getMinHeight() + ".." + (w.getMaxHeight() - 1));
        long cols = ((long) bx - ax + 1) * ((long) bz - az + 1);
        if (cols > cap) throw new IllegalArgumentException("slice is " + cols + " cells; max " + cap);
        chunkBudget(ax, az, bx, bz, "slice");
        String cs = rle ? RLE_CHARS : "#abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!$%&*+=<>@^~";
        Map<String, Character> pal = new LinkedHashMap<>();
        StringBuilder g = new StringBuilder();
        for (int z = az; z <= bz; z++) {
            StringBuilder row = new StringBuilder();
            for (int x = ax; x <= bx; x++) {
                if (!Scanner.ensureChunk(w, x >> 4, z >> 4)) { row.append('?'); continue; }
                BlockData d = w.getBlockAt(x, y, z).getBlockData();
                if (d.getMaterial().isAir()) { row.append('.'); continue; }
                String n = d.getAsString().replace("minecraft:", "");
                Character c = pal.get(n);
                if (c == null) {
                    if (pal.size() >= cs.length()) throw new IllegalArgumentException("more than " + cs.length() + " block states in this slice; slice a smaller area");
                    c = cs.charAt(pal.size()); pal.put(n, c);
                }
                row.append(c);
            }
            if (z > az) g.append('\n');
            g.append(rle ? rleChars(row) : row);
        }
        JsonObject o = new JsonObject();
        o.addProperty("mode", "slice");
        o.addProperty("y", y);
        o.addProperty("x_range", ax + ".." + bx); o.addProperty("z_range", az + ".." + bz);
        o.addProperty("reading", "One row per z (north→south), one char per x (west→east). '.' air, '?' ungenerated." + (rle ? " 'a12' = 12 x a." : ""));
        JsonObject p = new JsonObject(); pal.forEach((k, v) -> p.addProperty(String.valueOf(v), k));
        o.add("palette", p);
        o.addProperty("grid", g.toString());
        return o;
    }

    // ── verify ─────────────────────────────────────────────────────────────────
    // Properties that say how a block was placed. Others (connections, power, waterlogged,
    // stair corner shape, leaf distance...) are the game's to change, so they're not compared.
    private static final Set<String> PLACED_PROPS = Set.of("facing", "axis", "half", "type", "rotation", "face", "hinge", "part",
        "attachment", "hanging", "orientation", "open", "lit", "delay", "mode", "bites", "layers", "age", "level", "candles",
        "thickness", "vertical_direction", "tilt", "segment_amount", "flower_amount", "pickles", "eggs", "hatch", "slot_occupied");

    static boolean asPlaced(BlockData have, BlockData want) {
        if (have.getMaterial() != want.getMaterial()) return false;
        Map<String, String> h = states(have.getAsString()), wnt = states(want.getAsString());
        boolean rail = Tag.RAILS.isTagged(want.getMaterial());
        for (Map.Entry<String, String> e : wnt.entrySet()) {
            String k = e.getKey();
            if (!(PLACED_PROPS.contains(k) || (rail && k.equals("shape")))) continue;
            if (k.equals("lit") || k.equals("open") || k.equals("level") || k.equals("age")) continue; // change on their own
            if (!e.getValue().equals(h.get(k))) return false;
        }
        return true;
    }

    public static JsonObject verify(World w, JobManager.Job j, int limit) {
        int checked = 0, bad = 0, notAir = 0, ungen = 0;
        JsonArray sample = new JsonArray();
        Map<String, Integer> byWant = new HashMap<>();
        for (int i = 0; i < j.size(); i++) {
            BlockData want = j.datas[i];
            if (want == null) continue;
            if (!j.applied[i]) {
                if (j.prevDatas[i] == null) { ungen++; continue; }                       // never reached (ungenerated / out of range)
                if (j.onlyAir && !j.prevDatas[i].getMaterial().isAir()) { notAir++; continue; } // left alone on purpose
            }
            if (!Scanner.ensureChunk(w, j.xs[i] >> 4, j.zs[i] >> 4)) { ungen++; continue; }
            checked++;
            BlockData have = w.getBlockAt(j.xs[i], j.ys[i], j.zs[i]).getBlockData();
            if (asPlaced(have, want)) continue;
            bad++;
            byWant.merge(shortName(want.getMaterial()), 1, Integer::sum);
            if (sample.size() < limit) sample.add(new JsonPrimitive(j.xs[i] + " " + j.ys[i] + " " + j.zs[i] + ": want " + want.getAsString().replace("minecraft:", "") + ", found " + have.getAsString().replace("minecraft:", "")));
        }
        JsonObject o = new JsonObject();
        o.addProperty("ok", bad == 0);
        o.addProperty("checked", checked);
        if (bad > 0) {
            o.addProperty("wrong", bad);
            JsonObject bw = new JsonObject(); byWant.entrySet().stream().sorted((p, q) -> q.getValue() - p.getValue()).limit(8).forEach(e -> bw.addProperty(e.getKey(), e.getValue()));
            o.add("wrong_by_block", bw);
            o.add("wrong_sample", sample);
        }
        if (notAir > 0) o.addProperty("left_alone_not_air", notAir);
        if (ungen > 0) o.addProperty("not_checked_ungenerated", ungen);
        return o;
    }

    // ── copy / paste ───────────────────────────────────────────────────────────
    /** Box → template: size, palette (0 = air), data = RLE of palette indices, x fastest, then z, then y. */
    public static JsonObject copy(World w, int[] f, int[] t, long cap) {
        int[] b = box(w, f, t, cap, "copy");
        int sx = b[3] - b[0] + 1, sy = b[4] - b[1] + 1, sz = b[5] - b[2] + 1;
        for (int cx = b[0] >> 4; cx <= b[3] >> 4; cx++) for (int cz = b[2] >> 4; cz <= b[5] >> 4; cz++)
            if (!Scanner.ensureChunk(w, cx, cz)) throw new IllegalArgumentException("part of the box is ungenerated terrain");
        Map<String, Integer> pal = new LinkedHashMap<>();
        pal.put("minecraft:air", 0);
        StringBuilder data = new StringBuilder();
        int run = 0, cur = -1, nonAir = 0, entities = 0;
        Map<Material, Boolean> holdsData = new EnumMap<>(Material.class);   // block entity? checked once per material
        for (int y = b[1]; y <= b[4]; y++) for (int z = b[2]; z <= b[5]; z++) for (int x = b[0]; x <= b[3]; x++) {
            Block bl = w.getBlockAt(x, y, z);
            BlockData d = bl.getBlockData();
            int idx;
            if (d.getMaterial().isAir()) idx = 0;
            else {
                nonAir++;
                if (holdsData.computeIfAbsent(d.getMaterial(), mm -> bl.getState(false) instanceof org.bukkit.block.TileState)) entities++;
                idx = pal.computeIfAbsent(d.getAsString(), k -> pal.size());
            }
            if (idx == cur) { run++; continue; }
            if (run > 0) appendRun(data, cur, run);
            cur = idx; run = 1;
        }
        if (run > 0) appendRun(data, cur, run);
        JsonObject o = new JsonObject();
        JsonArray size = new JsonArray(); size.add(sx); size.add(sy); size.add(sz);
        o.add("size", size);
        JsonArray p = new JsonArray(); for (String s : pal.keySet()) p.add(s);
        o.add("palette", p);
        o.addProperty("data", data.toString());
        o.addProperty("blocks", nonAir);
        if (entities > 0) o.addProperty("block_entities", entities);
        JsonArray from = new JsonArray(); from.add(b[0]); from.add(b[1]); from.add(b[2]);
        o.add("from", from);
        return o;
    }
    private static void appendRun(StringBuilder sb, int idx, int n) {
        if (sb.length() > 0) sb.append(' ');
        sb.append(idx); if (n > 1) sb.append('*').append(n);
    }

    // Bukkit's Mirror/rotation names are easy to get backwards; check them once against a real stair.
    private static Mirror MIRROR_X, MIRROR_Z;   // flip east↔west, flip north↔south
    private static StructureRotation CW90, CCW90;
    private static synchronized void calibrate() {
        if (MIRROR_X != null) return;
        BlockData east = Bukkit.createBlockData("minecraft:oak_stairs[facing=east]");
        BlockData m = east.clone(); m.mirror(Mirror.FRONT_BACK);
        boolean fbFlipsX = m.getAsString().contains("facing=west");
        MIRROR_X = fbFlipsX ? Mirror.FRONT_BACK : Mirror.LEFT_RIGHT;
        MIRROR_Z = fbFlipsX ? Mirror.LEFT_RIGHT : Mirror.FRONT_BACK;
        BlockData north = Bukkit.createBlockData("minecraft:oak_stairs[facing=north]");
        BlockData r = north.clone(); r.rotate(StructureRotation.CLOCKWISE_90);
        boolean cwToEast = r.getAsString().contains("facing=east");
        CW90 = cwToEast ? StructureRotation.CLOCKWISE_90 : StructureRotation.COUNTERCLOCKWISE_90;
        CCW90 = cwToEast ? StructureRotation.COUNTERCLOCKWISE_90 : StructureRotation.CLOCKWISE_90;
    }

    /** Parsed paste request: what to place where. Returns the Ops (deny list + caps applied) and counts. */
    public static final class PasteResult { public Ops ops; public int denied, unknown; public int[] min, max; }

    public static PasteResult paste(JsonObject b, int minY, int maxY, int cap) {
        calibrate();
        int[] at = intArr(b, "at", 3);
        int[] size = intArr(b, "size", 3);
        int sx = size[0], sy = size[1], sz = size[2];
        if (sx < 1 || sy < 1 || sz < 1 || (long) sx * sy * sz > 4_000_000L) throw new IllegalArgumentException("bad template size");
        JsonArray palJ = b.getAsJsonArray("palette");
        if (palJ == null || palJ.size() == 0 || palJ.size() > 4096) throw new IllegalArgumentException("bad template palette");
        int rot = b.has("rotate") ? ((b.get("rotate").getAsInt() % 360) + 360) % 360 : 0;
        if (rot % 90 != 0) throw new IllegalArgumentException("rotate: 0, 90, 180 or 270");
        String mir = b.has("mirror") && !b.get("mirror").isJsonNull() ? b.get("mirror").getAsString() : "none";
        if (!mir.matches("none|x|z")) throw new IllegalArgumentException("mirror: none | x (flip east-west) | z (flip north-south)");
        boolean skipAir = !b.has("skip_air") || b.get("skip_air").getAsBoolean();
        StructureRotation sr = rot == 90 ? CW90 : rot == 180 ? StructureRotation.CLOCKWISE_180 : rot == 270 ? CCW90 : StructureRotation.NONE;
        Mirror mr = mir.equals("x") ? MIRROR_X : mir.equals("z") ? MIRROR_Z : Mirror.NONE;
        PasteResult res = new PasteResult();
        BlockSpec[] pal = new BlockSpec[palJ.size()];
        for (int i = 0; i < pal.length; i++) {
            String s = palJ.get(i).getAsString();
            try {
                BlockSpec spec = BlockSpec.parse(s);
                BlockData d = spec.data.clone();
                if (mr != Mirror.NONE) d.mirror(mr);
                if (sr != StructureRotation.NONE) d.rotate(sr);
                pal[i] = BlockSpec.of(d);
            } catch (IllegalArgumentException e) {
                pal[i] = null;
                if (e.getMessage() != null && e.getMessage().contains("isn't allowed")) res.denied++; else res.unknown++;
            }
        }
        Ops ops = new Ops(cap, minY, maxY);
        String data = b.get("data").getAsString();
        int osx = (rot == 90 || rot == 270) ? sz : sx, osz = (rot == 90 || rot == 270) ? sx : sz;
        long cell = 0, total = (long) sx * sy * sz;
        int ix = 0, iy = 0, iz = 0;
        res.min = new int[]{at[0], at[1], at[2]}; res.max = new int[]{at[0] + osx - 1, at[1] + sy - 1, at[2] + osz - 1};
        int p = 0, n = data.length();
        while (p < n) {
            while (p < n && data.charAt(p) == ' ') p++;
            if (p >= n) break;
            int q = p; while (q < n && data.charAt(q) != ' ') q++;
            String tok = data.substring(p, q); p = q;
            int star = tok.indexOf('*');
            int idx = Integer.parseInt(star < 0 ? tok : tok.substring(0, star));
            int cnt = star < 0 ? 1 : Integer.parseInt(tok.substring(star + 1));
            if (idx < 0 || idx >= pal.length || cnt < 1 || cell + cnt > total) throw new IllegalArgumentException("template data is corrupt");
            for (int k = 0; k < cnt; k++) {
                BlockSpec spec = pal[idx];
                boolean air = idx == 0 || (spec != null && spec.material.isAir());
                if (spec != null && !(air && skipAir)) {
                    int x = ix, z = iz;
                    if (mir.equals("x")) x = sx - 1 - x;
                    if (mir.equals("z")) z = sz - 1 - z;
                    int rx, rz;
                    switch (rot) {
                        case 90: rx = sz - 1 - z; rz = x; break;
                        case 180: rx = sx - 1 - x; rz = sz - 1 - z; break;
                        case 270: rx = z; rz = sx - 1 - x; break;
                        default: rx = x; rz = z;
                    }
                    ops.place(at[0] + rx, at[1] + iy, at[2] + rz, spec);
                }
                cell++;
                if (++ix == sx) { ix = 0; if (++iz == sz) { iz = 0; iy++; } }
            }
        }
        if (cell != total) throw new IllegalArgumentException("template data is incomplete");
        res.ops = ops;
        return res;
    }

    static int[] intArr(JsonObject b, String k, int n) {
        if (!b.has(k) || !b.get(k).isJsonArray() || b.getAsJsonArray(k).size() != n) throw new IllegalArgumentException("'" + k + "' must be " + n + " integers");
        int[] r = new int[n]; for (int i = 0; i < n; i++) r[i] = b.getAsJsonArray(k).get(i).getAsInt();
        if (k.equals("at") && (Math.abs(r[0]) > 29_999_000 || Math.abs(r[2]) > 29_999_000 || r[1] < -64 || r[1] > 1024)) throw new IllegalArgumentException("'at' out of world bounds");
        return r;
    }
}
