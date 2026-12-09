package com.mncoleman.mc.mythos;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

/**
 * Every Mythos crafting recipe, as plain data. This one table drives recipe
 * registration, item lore, the help pages and the unit tests. Ingredients are
 * Material names; "A|B" means either material fits the slot.
 */
public final class RecipeBook {
    private RecipeBook() {}

    public record Spec(String key, String resultId, int amount, String[] shape, Map<Character, String> keys,
                       List<String> shapeless, String note) {
        public boolean shaped() { return shape != null; }

        /** Ingredient name to count, for display and duplicate checks. */
        public Map<String, Integer> ingredientCounts() {
            Map<String, Integer> out = new TreeMap<>();
            if (shaped()) {
                for (String row : shape) for (char c : row.toCharArray()) {
                    if (c == ' ') continue;
                    out.merge(keys.get(c), 1, Integer::sum);
                }
            } else {
                for (String s : shapeless) out.merge(s, 1, Integer::sum);
            }
            return out;
        }

        /** "Glass Bottle + 4 Iron Nugget" (shaped recipes also give their grid). */
        public String describeIngredients() {
            List<String> parts = new ArrayList<>();
            for (Map.Entry<String, Integer> e : ingredientCounts().entrySet()) {
                parts.add((e.getValue() > 1 ? e.getValue() + " " : "") + pretty(e.getKey()));
            }
            String s = String.join(" + ", parts);
            if (shaped()) s += "  (shaped: " + String.join(" / ", Arrays.stream(shape).map(r -> "[" + r + "]").toList()) + ")";
            return s;
        }
    }

    public static String pretty(String materialToken) {
        List<String> alts = new ArrayList<>();
        for (String m : materialToken.split("\\|")) {
            StringBuilder b = new StringBuilder();
            for (String w : m.toLowerCase(Locale.ROOT).split("_")) {
                if (w.isEmpty()) continue;
                if (b.length() > 0) b.append(' ');
                b.append(Character.toUpperCase(w.charAt(0))).append(w.substring(1));
            }
            alts.add(b.toString());
        }
        return String.join(" or ", alts);
    }

    private static Spec shapeless(String key, String result, int amount, String note, String... ingredients) {
        return new Spec(key, result, amount, null, null, List.of(ingredients), note);
    }

    private static Spec shaped(String key, String result, int amount, String note, String[] shape, Object... keyPairs) {
        Map<Character, String> keys = new LinkedHashMap<>();
        for (int i = 0; i < keyPairs.length; i += 2) keys.put((Character) keyPairs[i], (String) keyPairs[i + 1]);
        return new Spec(key, result, amount, shape, keys, null, note);
    }

    public static final List<Spec> ALL = List.of(
        // --- Allomancy: metal vials (a glass bottle plus the metal) ---
        shapeless("vial_iron", "vial_iron", 1, "Iron nuggets.",
            "GLASS_BOTTLE", "IRON_NUGGET", "IRON_NUGGET", "IRON_NUGGET", "IRON_NUGGET"),
        shapeless("vial_steel", "vial_steel", 1, "Iron plus carbon (coal or charcoal).",
            "GLASS_BOTTLE", "IRON_NUGGET", "IRON_NUGGET", "COAL|CHARCOAL"),
        shapeless("vial_tin", "vial_tin", 1, "Stand-in: clay balls play tinstone, with an iron nugget.",
            "GLASS_BOTTLE", "CLAY_BALL", "CLAY_BALL", "IRON_NUGGET"),
        shapeless("vial_pewter", "vial_pewter", 1, "Stand-in: tin (clay balls) alloyed with lead (raw iron).",
            "GLASS_BOTTLE", "CLAY_BALL", "CLAY_BALL", "RAW_IRON"),
        shapeless("vial_zinc", "vial_zinc", 1, "Stand-in: pale nether quartz plays zinc, with an iron nugget.",
            "GLASS_BOTTLE", "QUARTZ", "IRON_NUGGET"),
        shapeless("vial_brass", "vial_brass", 1, "Copper plus zinc (nether quartz).",
            "GLASS_BOTTLE", "QUARTZ", "COPPER_INGOT"),
        shapeless("vial_copper", "vial_copper", 1, "A copper ingot.",
            "GLASS_BOTTLE", "COPPER_INGOT"),
        shapeless("vial_bronze", "vial_bronze", 1, "Copper plus an iron nugget.",
            "GLASS_BOTTLE", "COPPER_INGOT", "IRON_NUGGET"),
        shapeless("vial_gold", "vial_gold", 1, "Gold nuggets.",
            "GLASS_BOTTLE", "GOLD_NUGGET", "GOLD_NUGGET", "GOLD_NUGGET"),
        // --- Allomancy: tools ---
        shapeless("metal_vial_case", "metal_vial_case", 1, "Right-click to open the burn menu.",
            "LEATHER", "IRON_INGOT", "GLASS_BOTTLE", "GLASS_BOTTLE", "GLASS_BOTTLE"),
        shapeless("coins", "coin", 9, "Throwable clips to steelpush.",
            "IRON_INGOT", "GOLD_NUGGET"),
        shaped("lerasium_bead", "lerasium_bead", 1, "Rare. Eat it to become Mistborn.",
            new String[]{"GGG", "GNG", "GGG"}, 'G', "GOLD_BLOCK", 'N', "NETHER_STAR"),
        // --- Lord of the Rings ---
        shapeless("lembas", "lembas", 2, "Elven waybread, wrapped in leaves.",
            "WHEAT", "WHEAT", "WHEAT", "HONEY_BOTTLE", "OAK_LEAVES"),
        shapeless("miruvor", "miruvor", 1, "The cordial of Imladris.",
            "HONEY_BOTTLE", "GLOW_BERRIES", "SWEET_BERRIES"),
        shapeless("athelas", "athelas", 2, "Kingsfoil, gathered from the wild.",
            "LILY_OF_THE_VALLEY", "FERN"),
        shaped("dwarven_pickaxe", "dwarven_pickaxe", 1, "Forged in the deeps.",
            new String[]{"GDG", " S ", " S "}, 'G', "GOLD_INGOT", 'D', "DIAMOND_BLOCK", 'S', "STICK"),
        shaped("elven_bow", "elven_bow", 1, "Strung in Lothlorien.",
            new String[]{" BS", "B S", " BS"}, 'B', "BIRCH_PLANKS", 'S', "STRING"),
        // --- Works ---
        shaped("auto_drill", "auto_drill", 1, "Mines generator stone on redstone.",
            new String[]{"IPI", "RDR", "III"}, 'I', "IRON_INGOT", 'P', "DIAMOND_PICKAXE", 'R', "REDSTONE", 'D', "DISPENSER")
    );

    public static List<Spec> forResult(String resultId) {
        return ALL.stream().filter(s -> s.resultId().equals(resultId)).toList();
    }
}
