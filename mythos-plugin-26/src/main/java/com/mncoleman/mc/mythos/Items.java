package com.mncoleman.mc.mythos;

import com.mncoleman.mc.mythos.allomancy.Metal;
import com.mncoleman.mc.mythos.heroes.Suit;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.text.format.TextColor;
import net.kyori.adventure.text.format.TextDecoration;
import org.bukkit.Color;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.attribute.Attribute;
import org.bukkit.attribute.AttributeModifier;
import org.bukkit.enchantments.Enchantment;
import org.bukkit.inventory.EquipmentSlotGroup;
import org.bukkit.inventory.ItemFlag;
import org.bukkit.inventory.ItemRarity;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;
import org.bukkit.inventory.meta.LeatherArmorMeta;
import org.bukkit.inventory.meta.PotionMeta;
import org.bukkit.inventory.meta.components.FoodComponent;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Supplier;

/**
 * Every Mythos item. Items are vanilla materials re-skinned with components
 * (name, lore, glint, item_model of an existing vanilla model) and tagged in
 * their PersistentDataContainer with {@code mythos:item = <id>}.
 */
public final class Items {
    public enum Domain { ALLOMANCY, LOTR, WORKS, BEASTS, HEROES }

    public record Def(String id, Domain domain, String summary, Supplier<ItemStack> factory) {}

    private final NamespacedKey idKey;
    private final Supplier<Settings> settings;
    private final Map<String, Def> defs = new LinkedHashMap<>();

    public Items(Plugin plugin, Supplier<Settings> settings) {
        this.idKey = new NamespacedKey(plugin, "item");
        this.settings = settings;
        registerAllomancy();
        registerLotr();
        registerWorks();
        registerHeroes();
    }

    // ------------------------------------------------------------------ names

    /** What names.yml says, by item id. Anything it doesn't name keeps the name given in this class. */
    private Map<String, String> names = Map.of();

    /**
     * Reads plugins/Mythos/names.yml, the one place item names are declared (the panel's Admin > Item names edits it),
     * and adds a line for every item it doesn't list yet. Suit pieces follow their suit's name unless they get a line of their own.
     */
    public void loadNames(java.io.File file) throws java.io.IOException {
        var yml = new org.bukkit.configuration.file.YamlConfiguration();
        if (file.exists()) {
            try { yml.load(file); }                                   // a typo must not cost the owner their names: keep the file and the names in use
            catch (org.bukkit.configuration.InvalidConfigurationException e) { throw new java.io.IOException("can't be read, so nothing was changed. " + e.getMessage(), e); }
        }
        Map<String, String> read = new LinkedHashMap<>();
        for (String id : defs.keySet()) {
            String n = yml.getString(id);
            if (n != null && !n.isBlank()) read.put(id, clean(n));
        }
        names = read;
        boolean fresh = !file.exists();
        StringBuilder out = new StringBuilder(!fresh ? "" : "# The name of every Mythos item, as  id: \"Name\". Edit it here and run /mythos reload,\n"
            + "# or on the panel: Admin > Item names. A suit's four pieces follow the suit's name; to name one\n# yourself, add a line such as  skywright_helmet: \"Name\". The ids must stay as they are.\n");
        for (String id : defs.keySet()) {
            if (read.containsKey(id) || yml.contains(id) || pieceOf(id) != null) continue;       // only what the file lacks is added
            out.append(id).append(": \"").append(nameOf(id).replace("\\", "\\\\").replace("\"", "\\\"")).append("\"\n");
        }
        if (out.isEmpty()) return;
        file.getParentFile().mkdirs();
        String had = fresh ? "" : java.nio.file.Files.readString(file.toPath());
        if (!had.isEmpty() && !had.endsWith("\n")) had += "\n";
        var tmp = file.toPath().resolveSibling("names.yml.new");
        java.nio.file.Files.writeString(tmp, had + out);
        java.nio.file.Files.move(tmp, file.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING, java.nio.file.StandardCopyOption.ATOMIC_MOVE);
    }

    private static String clean(String n) { n = n.replaceAll("[\\p{Cntrl}\u00a7]", "").strip(); return n.length() > 40 ? n.substring(0, 40) : n; }

    private static Suit pieceOf(String id) { for (Suit s : Suit.values()) for (int i = 0; i < 4; i++) if (s.piece(i).equals(id)) return s; return null; }

    /** The item's name as players see it. */
    public String nameOf(String id) {
        ItemStack it = create(id);
        return it == null ? id : net.kyori.adventure.text.serializer.plain.PlainTextComponentSerializer.plainText().serialize(it.getItemMeta().displayName());
    }

    /** The name as an id people can type: "Captain America's Shield" is captain_americas_shield. The panel shows the same (friendlyId in packs.ts). */
    static String slug(String name) {
        return java.text.Normalizer.normalize(name, java.text.Normalizer.Form.NFD).replaceAll("[\\p{M}'\u2019]", "").toLowerCase(java.util.Locale.ROOT).replaceAll("[^a-z0-9]+", "_").replaceAll("^_|_$", "");
    }

    /** An item id from what someone typed: the id itself, or its name as one. Null if there is none, or if two items share the name. */
    public String resolve(String typed) {
        String t = typed.toLowerCase(java.util.Locale.ROOT);
        if (defs.containsKey(t)) return t;
        List<String> hits = defs.keySet().stream().filter(id -> slug(nameOf(id)).equals(t)).toList();
        return hits.size() == 1 ? hits.getFirst() : null;
    }

    /** What to offer for typing: each item's name as an id where that finds it, else its own id. */
    public List<String> typed() {
        return defs.keySet().stream().map(id -> { String n = slug(nameOf(id)); return id.equals(resolve(n)) ? n : id; }).toList();
    }

    /** "Storm" for "Storm Suit". */
    private String suitName(Suit s) { return names.getOrDefault(s.caseId(), s.title + " Suit").replaceFirst("(?i)\\s+suit$", ""); }

    /** Gives items made under an older name their current one. A name from an anvil isn't marked "not italic", so it stays. */
    public void refresh(org.bukkit.inventory.Inventory inv) {
        for (int i = 0; i < inv.getSize(); i++) { ItemStack it = inv.getItem(i); if (refresh(it)) inv.setItem(i, it); }
    }

    /** True if the name changed. */
    public boolean refresh(ItemStack it) {
        String id = idOf(it);
        if (id == null || !defs.containsKey(id)) return false;
        ItemMeta m = it.getItemMeta();
        Component was = m.displayName(), now = create(id).getItemMeta().displayName();
        if (was == null || was.decoration(TextDecoration.ITALIC) != TextDecoration.State.FALSE || was.equals(now)) return false;
        m.displayName(now);
        it.setItemMeta(m);
        return true;
    }

    // ------------------------------------------------------------------ lookup

    public ItemStack create(String id) {
        Def d = defs.get(id);
        return d == null ? null : d.factory.get();
    }

    public ItemStack create(String id, int amount) {
        ItemStack it = create(id);
        if (it != null) it.setAmount(Math.max(1, Math.min(amount, it.getMaxStackSize())));
        return it;
    }

    public Map<String, Def> all() { return defs; }

    public List<Def> domain(Domain d) { return defs.values().stream().filter(x -> x.domain == d).toList(); }

    /** The Mythos id of a stack, or null. */
    public String idOf(ItemStack it) {
        if (it == null || it.isEmpty() || !it.hasItemMeta()) return null;
        return it.getItemMeta().getPersistentDataContainer().get(idKey, PersistentDataType.STRING);
    }

    public boolean is(ItemStack it, String id) { return id.equals(idOf(it)); }

    public static Metal vialMetal(String id) {
        return id != null && id.startsWith("vial_") ? Metal.parse(id.substring(5)) : null;
    }

    // --------------------------------------------------------------- builders

    private void def(String id, Domain d, String summary, Supplier<ItemStack> f) { defs.put(id, new Def(id, d, summary, f)); }

    private ItemStack base(Material m, String id, Component name, ItemRarity rarity, List<String> lore, String recipeId) {
        ItemStack it = new ItemStack(m);
        ItemMeta meta = it.getItemMeta();
        if (names.containsKey(id)) name = Component.text(names.get(id), name.color());
        meta.displayName(name.decoration(TextDecoration.ITALIC, false));
        List<Component> lines = new ArrayList<>();
        for (String l : lore) lines.add(Component.text(l, NamedTextColor.GRAY).decoration(TextDecoration.ITALIC, false));
        for (RecipeBook.Spec s : RecipeBook.forResult(recipeId == null ? id : recipeId)) {
            lines.add(Component.text("Recipe: " + s.describeIngredients(), NamedTextColor.DARK_GRAY).decoration(TextDecoration.ITALIC, false));
        }
        meta.lore(lines);
        meta.setRarity(rarity);
        meta.getPersistentDataContainer().set(idKey, PersistentDataType.STRING, id);
        it.setItemMeta(meta);
        return it;
    }

    private static ItemStack edit(ItemStack it, java.util.function.Consumer<ItemMeta> fn) {
        ItemMeta m = it.getItemMeta();
        fn.accept(m);
        it.setItemMeta(m);
        return it;
    }

    private static void food(ItemMeta m, int nutrition, float saturation, boolean always) {
        FoodComponent f = m.getFood();
        f.setNutrition(nutrition);
        f.setSaturation(saturation);
        f.setCanAlwaysEat(always);
        m.setFood(f);
    }

    private static void armor(ItemMeta m, NamespacedKey key, double armor, double toughness) {
        m.addAttributeModifier(Attribute.ARMOR, new AttributeModifier(new NamespacedKey(key.getNamespace(), key.getKey() + "_armor"),
            armor, AttributeModifier.Operation.ADD_NUMBER, EquipmentSlotGroup.CHEST));
        m.addAttributeModifier(Attribute.ARMOR_TOUGHNESS, new AttributeModifier(new NamespacedKey(key.getNamespace(), key.getKey() + "_toughness"),
            toughness, AttributeModifier.Operation.ADD_NUMBER, EquipmentSlotGroup.CHEST));
    }

    private static Component named(String s, int rgb) { return Component.text(s, TextColor.color(rgb)); }

    // -------------------------------------------------------------- allomancy

    private void registerAllomancy() {
        for (Metal metal : Metal.values()) {
            String id = "vial_" + metal.id();
            def(id, Domain.ALLOMANCY, metal.display + " vial: " + metal.power, () -> vial(metal));
        }
        def("metal_vial_case", Domain.ALLOMANCY, "Right-click: burn menu. F: steel, sneak+F: iron, Q: stop all. Works in either hand.", () -> {
            ItemStack it = base(Material.LEATHER, "metal_vial_case", named("Metal Vial Case", 0xC9A86A), ItemRarity.UNCOMMON,
                List.of("A leather case of metal vials.", "Right-click: open the burn menu."), null);
            return edit(it, m -> { m.setItemModel(Material.BUNDLE.getKey()); m.setMaxStackSize(1); });
        });
        def("coin", Domain.ALLOMANCY, "A throwable clip to steelpush.", () ->
            base(Material.IRON_NUGGET, "coin", named("Clip", 0xB8C4CF), ItemRarity.COMMON,
                List.of("A small coin.", "Right-click: throw one.", "Burning steel: left-click it to push off it."), "coins"));
        def("lerasium_bead", Domain.ALLOMANCY, "Eat it to become Mistborn.", () -> {
            ItemStack it = base(Material.DRIED_KELP, "lerasium_bead", named("Lerasium Bead", 0xF5E6A8), ItemRarity.EPIC,
                List.of("A bead of the god Preservation's own metal.", "Eat it: you become Mistborn,", "able to burn every metal."), null);
            return edit(it, m -> {
                m.setItemModel(Material.GOLD_NUGGET.getKey());
                m.setEnchantmentGlintOverride(true);
                m.setMaxStackSize(1);
                food(m, 1, 0f, true);
            });
        });
    }

    private ItemStack vial(Metal metal) {
        int amount = metal.rare() ? settings.get().rareVialAmount : settings.get().vialAmount;
        List<String> lore = new ArrayList<>();
        lore.add("Metal flakes suspended in alcohol.");
        lore.add("Drink: +" + amount + " " + metal.display.toLowerCase() + " reserve.");
        lore.add(metal.power);
        if (metal == Metal.ATIUM) lore.add("Admin only: it cannot be crafted.");
        ItemStack it = base(Material.POTION, "vial_" + metal.id(), named(metal.display + " Vial", metal.rgb),
            metal.rare() ? ItemRarity.RARE : ItemRarity.COMMON, lore, null);
        PotionMeta pm = (PotionMeta) it.getItemMeta();
        pm.setColor(Color.fromRGB(metal.rgb));
        pm.addItemFlags(ItemFlag.HIDE_ADDITIONAL_TOOLTIP);
        pm.setMaxStackSize(16);
        if (metal == Metal.ATIUM) pm.setEnchantmentGlintOverride(true);
        it.setItemMeta(pm);
        return it;
    }

    // ------------------------------------------------------------------- lotr

    private void registerLotr() {
        NamespacedKey k = idKey;
        def("sting", Domain.LOTR, "Elven blade; glows blue when orcs are within range.", () -> {
            ItemStack it = base(Material.IRON_SWORD, "sting", named("Sting", 0x9FC9FF), ItemRarity.RARE,
                List.of("An elven blade of Gondolin.", "It glows blue when orcs are near", "(zombies, skeletons, piglins, pillagers).", "Bane of orcs: +50% damage to them."), null);
            return edit(it, m -> {
                m.addEnchant(Enchantment.SHARPNESS, 4, true);
                m.addEnchant(Enchantment.LOOTING, 2, true);
                m.setUnbreakable(true);
                m.setEnchantmentGlintOverride(false);
            });
        });
        def("anduril", Domain.LOTR, "Flame of the West, reforged from Narsil.", () -> {
            ItemStack it = base(Material.NETHERITE_SWORD, "anduril", named("Andúril", 0xFF9A3C), ItemRarity.EPIC,
                List.of("Flame of the West.", "Reforged from the shards of Narsil."), null);
            return edit(it, m -> {
                m.addEnchant(Enchantment.SHARPNESS, 5, true);
                m.addEnchant(Enchantment.FIRE_ASPECT, 2, true);
                m.addEnchant(Enchantment.LOOTING, 3, true);
                m.addEnchant(Enchantment.SWEEPING_EDGE, 3, true);
                m.setUnbreakable(true);
            });
        });
        def("glamdring", Domain.LOTR, "Foe-hammer, the sword of Gandalf.", () -> {
            ItemStack it = base(Material.DIAMOND_SWORD, "glamdring", named("Glamdring", 0xCFE3FF), ItemRarity.EPIC,
                List.of("Foe-hammer.", "Forged in Gondolin for the Elven-king,", "later borne by Gandalf."), null);
            return edit(it, m -> {
                m.addEnchant(Enchantment.SHARPNESS, 5, true);
                m.addEnchant(Enchantment.KNOCKBACK, 2, true);
                m.addEnchant(Enchantment.LOOTING, 2, true);
                m.setUnbreakable(true);
            });
        });
        def("mithril_shirt", Domain.LOTR, "Light, unbreakable, strong as diamond.", () -> {
            ItemStack it = base(Material.CHAINMAIL_CHESTPLATE, "mithril_shirt", named("Mithril Shirt", 0xE8F0FF), ItemRarity.EPIC,
                List.of("Light as a feather, hard as dragon-scales.", "Worth more than the whole Shire."), null);
            return edit(it, m -> {
                armor(m, k, 8, 3);
                m.addEnchant(Enchantment.PROTECTION, 4, true);
                m.setUnbreakable(true);
            });
        });
        def("elven_cloak", Domain.LOTR, "Sneak while wearing it to vanish.", () -> {
            ItemStack it = base(Material.LEATHER_CHESTPLATE, "elven_cloak", named("Elven Cloak", 0x8FA77A), ItemRarity.RARE,
                List.of("Woven in Lothlórien.", "Sneak while wearing it: you become invisible."), null);
            LeatherArmorMeta lm = (LeatherArmorMeta) it.getItemMeta();
            lm.setColor(Color.fromRGB(0x4E5B3A));
            lm.addEnchant(Enchantment.PROTECTION, 2, true);
            lm.setUnbreakable(true);
            lm.addItemFlags(ItemFlag.HIDE_DYE);
            it.setItemMeta(lm);
            return it;
        });
        def("phial", Domain.LOTR, "Right-click to light or put out a light that follows you.", () -> {
            ItemStack it = base(Material.GLOWSTONE_DUST, "phial", named("Phial of Galadriel", 0xFFFBE0), ItemRarity.EPIC,
                List.of("The light of Eärendil's star.", "Right-click: light it, or put it out.", "Its light follows you in dark places."), null);
            return edit(it, m -> { m.setItemModel(Material.EXPERIENCE_BOTTLE.getKey()); m.setEnchantmentGlintOverride(true); m.setMaxStackSize(1); });
        });
        def("palantir", Domain.LOTR, "Right-click to see where another player is.", () -> {
            ItemStack it = base(Material.HEART_OF_THE_SEA, "palantir", named("Palantír", 0x6B5B95), ItemRarity.EPIC,
                List.of("A seeing-stone.", "Right-click: glimpse another traveller,", "and where they stand."), null);
            return edit(it, m -> m.setMaxStackSize(1));
        });
        def("one_ring", Domain.LOTR, "Hold in your offhand: invisible, ignored by monsters. It corrupts.", () -> {
            ItemStack it = base(Material.GOLD_NUGGET, "one_ring", named("The One Ring", 0xFFD34D), ItemRarity.EPIC,
                List.of("One Ring to rule them all.", "Offhand: you vanish and monsters ignore you.", "But it corrupts the bearer, and the Eye", "is always searching."), null);
            return edit(it, m -> { m.setEnchantmentGlintOverride(true); m.setMaxStackSize(1); });
        });
        def("lembas", Domain.LOTR, "Elven waybread: one bite fills a grown man.", () -> {
            ItemStack it = base(Material.BREAD, "lembas", named("Lembas", 0xF2E3B3), ItemRarity.UNCOMMON,
                List.of("Elven waybread.", "One small bite is enough", "to fill the stomach of a grown man."), null);
            return edit(it, m -> { food(m, 12, 16f, false); m.setMaxStackSize(16); });
        });
        def("miruvor", Domain.LOTR, "A cordial that gives regeneration.", () -> {
            ItemStack it = base(Material.POTION, "miruvor", named("Miruvor", 0xF2D16B), ItemRarity.UNCOMMON,
                List.of("The cordial of Imladris.", "Drink: Regeneration II for 12 seconds."), null);
            PotionMeta pm = (PotionMeta) it.getItemMeta();
            pm.setColor(Color.fromRGB(0xF2D16B));
            pm.addCustomEffect(new PotionEffect(PotionEffectType.REGENERATION, 240, 1), true);
            pm.setMaxStackSize(16);
            it.setItemMeta(pm);
            return it;
        });
        def("dwarven_pickaxe", Domain.LOTR, "Gives Haste while held.", () -> {
            ItemStack it = base(Material.DIAMOND_PICKAXE, "dwarven_pickaxe", named("Dwarven Pickaxe", 0xC9A227), ItemRarity.RARE,
                List.of("Forged in the deeps of Khazad-dûm.", "Held: Haste II."), null);
            return edit(it, m -> {
                m.addEnchant(Enchantment.EFFICIENCY, 4, true);
                m.addEnchant(Enchantment.UNBREAKING, 3, true);
                m.addEnchant(Enchantment.FORTUNE, 2, true);
            });
        });
        def("elven_bow", Domain.LOTR, "Power III, Infinity, unbreakable.", () -> {
            ItemStack it = base(Material.BOW, "elven_bow", named("Elven Bow", 0xB5D99C), ItemRarity.RARE,
                List.of("A bow of the Galadhrim.", "Never runs out of arrows", "(keep one arrow in your inventory)."), null);
            return edit(it, m -> {
                m.addEnchant(Enchantment.POWER, 3, true);
                m.addEnchant(Enchantment.INFINITY, 1, true);
                m.setUnbreakable(true);
            });
        });
        def("athelas", Domain.LOTR, "Kingsfoil: heals and cleanses.", () -> {
            ItemStack it = base(Material.DRIED_KELP, "athelas", named("Athelas", 0x9ACD68), ItemRarity.UNCOMMON,
                List.of("Kingsfoil, a healing herb.", "Eat: heals 3 hearts and cures poison,", "wither and darkness. Eases the Ring's pull."), null);
            return edit(it, m -> { m.setItemModel(Material.FERN.getKey()); food(m, 1, 1f, true); m.setMaxStackSize(16); });
        });
    }

    // ----------------------------------------------------------------- heroes

    /** Models and worn textures come from pack/assets/mythos in the server pack (models/hero_art.py). */
    private static NamespacedKey art(String id) { return new NamespacedKey("mythos", id); }

    private void registerHeroes() {
        def("kestrel", Domain.HEROES, "Unpacks into a jet: you fly, eight friends ride in the bay.", () ->
            edit(base(Material.PAPER, "kestrel", named("Quinjet", 0x8FD8F0), ItemRarity.EPIC,
                List.of("Right-click open ground to unpack it.", "Right-click the nose to fly, the back to ride.", "Guns, homing missiles, and a ramp."), null),
                m -> { m.setItemModel(art("kestrel")); m.setMaxStackSize(1); }));
        def("stormmaul", Domain.HEROES, "Throw it and it comes back; call lightning; F launches you.", () ->
            edit(base(Material.MACE, "stormmaul", named("Mjolnir", 0xC8D2E0), ItemRarity.EPIC,
                List.of("Right-click: throw it. It comes back.", "Sneak + left-click: lightning where you look.", "Sneak + right-click: kill every mob within 10 blocks.", "F: launch. Hold F or jump: fly.", "Sneak + F: put it down; only you can lift it.", "F with empty hands calls it back."), null),
                m -> { m.setItemModel(art("stormmaul")); m.setUnbreakable(true); m.addEnchant(Enchantment.DENSITY, 3, true); m.setEnchantmentGlintOverride(false); }));
        def("comet_shield", Domain.HEROES, "Blocks like a shield; left-click the air to throw it.", () ->
            edit(base(Material.SHIELD, "comet_shield", named("Captain America's Shield", 0x6F9BE8), ItemRarity.EPIC,
                List.of("Right-click: block.", "Left-click the air: throw it. It bounces off", "walls and between foes, and comes back.", "Works from your off hand too."), null),
                m -> { m.setItemModel(art("comet_shield")); m.setUnbreakable(true); }));
        def("grapple", Domain.HEROES, "Pulls you to walls and past them, and reels in mobs.", () ->
            edit(base(Material.PAPER, "grapple", named("Web Shooter", 0xE0454B), ItemRarity.RARE,
                List.of("Right-click a wall: it pulls you there and flings you past.", "Sneak: let go early.", "Right-click a mob: reel it in."), null),
                m -> { m.setItemModel(art("grapple")); m.setMaxStackSize(1); }));
        Material[] metal = {Material.NETHERITE_HELMET, Material.NETHERITE_CHESTPLATE, Material.NETHERITE_LEGGINGS, Material.NETHERITE_BOOTS};
        String[] part = {"Mask", "Chest", "Legs", "Boots"};
        var on = new org.bukkit.inventory.EquipmentSlot[]{org.bukkit.inventory.EquipmentSlot.HEAD, org.bukkit.inventory.EquipmentSlot.CHEST, org.bukkit.inventory.EquipmentSlot.LEGS, org.bukkit.inventory.EquipmentSlot.FEET};
        def("falcon_uzi", Domain.HEROES, "the Falcon suit's uzi: F takes out a pair", () ->
            edit(base(Material.PAPER, "falcon_uzi", named("Uzi", 0xC23B45), ItemRarity.RARE, List.of("Part of the Falcon suit. Hold right-click to fire.", "F puts them away."), null),
                m -> { m.setItemModel(art("falcon_uzi")); m.setMaxStackSize(1); }));
        def("jet_remover", Domain.HEROES, "destroys a jet: point and click", () ->
            edit(base(Material.PAPER, "jet_remover", named("Quinjet Remover", 0xE2483C), ItemRarity.UNCOMMON, List.of("Point at a jet and click: destroyed permanently.", "Works from 100 blocks, through walls.", "Not while someone is aboard."), null),
                m -> { m.setItemModel(art("jet_remover")); m.setMaxStackSize(1); }));
        def("size_control", Domain.HEROES, "the Ant-Man suit's size control: in the empty hand while the suit is on", () ->
            edit(base(Material.PAPER, "size_control", named("Size Control", 0xB3262E), ItemRarity.RARE, List.of("Part of the Ant-Man suit.", "Left-click: tiny. Right-click: giant. Again: normal.", "F puts it away."), null),
                m -> { m.setItemModel(art("size_control")); m.setMaxStackSize(1); }));
        def("storm_charge", Domain.HEROES, "the Thor suit's lightning: in the empty hand while sneaking", () ->
            edit(base(Material.PAPER, "storm_charge", named("Lightning", 0x9FD4FF), ItemRarity.RARE, List.of("Part of the Thor suit.", "Left-click: lightning where you look.", "Right-click: kill every mob within 10 blocks."), null),
                m -> { m.setItemModel(art("storm_charge")); m.setMaxStackSize(1); }));
        def("kinetic_charge", Domain.HEROES, "the Black Panther suit's energy: in the empty hand while sneaking", () ->
            edit(base(Material.PAPER, "kinetic_charge", named("Kinetic Energy", 0x9D6BF0), ItemRarity.RARE, List.of("Part of the Black Panther suit.", "Right-click: throw every mob near you back."), null),
                m -> { m.setItemModel(NamespacedKey.minecraft("amethyst_shard")); m.setMaxStackSize(1); }));
        // the film weapons: models from the downloaded SWRP pack (models/sw_import.py)
        String[][] sabers = {{"vader", "Darth Vader's Lightsaber"}, {"luke", "Luke's Lightsaber"}, {"kenobi", "Obi-Wan's Lightsaber"}, {"skywalker", "Anakin's Lightsaber"}, {"windu", "Mace Windu's Lightsaber"},
            {"yoda", "Yoda's Lightsaber"}, {"maul", "Darth Maul's Lightsaber"}, {"dooku", "Count Dooku's Lightsaber"}, {"ren", "Kylo Ren's Lightsaber"}, {"ahsoka", "Ahsoka's Lightsaber"},
            {"quigon", "Qui-Gon's Lightsaber"}, {"rey", "Rey's Lightsaber"}, {"sidious", "Darth Sidious's Lightsaber"}};
        for (String[] s : sabers) {
            String id = "sw_saber_" + s[0]; boolean dark = List.of("vader", "maul", "dooku", "ren", "sidious").contains(s[0]);
            List<String> lore = new java.util.ArrayList<>(List.of("Sneak + left-click: push. Sneak + right-click: pull.", "F: lift what you look at. F again: throw it.", "Sneak: send blaster bolts back."));
            if (dark) lore.add("Sneak + F: lightning.");
            def(id, Domain.HEROES, "a lightsaber with the Force" + (dark ? " and lightning" : ""), () ->
                edit(base(Material.NETHERITE_SWORD, id, named(s[1], dark ? 0xE0433C : 0x7FC4FF), ItemRarity.EPIC, lore, null),
                    m -> { m.setItemModel(art(id)); m.setUnbreakable(true); }));
        }
        String[][] ships = {{"ship_xwing", "X-Wing", "Four lasers and wings that open: F."}, {"ship_tie", "TIE Fighter", "Quick, with green lasers."}, {"ship_tie_interceptor", "TIE Interceptor", "The fastest, and the most fragile."}};
        for (String[] s : ships) def(s[0], Domain.HEROES, "unpacks into a starfighter you fly", () ->
            edit(base(Material.PAPER, s[0], named(s[1], 0x8FD8F0), ItemRarity.EPIC, List.of("Right-click open ground to unpack it.", "Right-click it to fly. Left-click: lasers.", s[2], "It can be shot down."), null),
                m -> { m.setItemModel(art(s[0])); m.setMaxStackSize(1); }));
        String[][] guns = {{"sw_e11", "E-11 Blaster", "Stormtrooper rifle: hold right-click for rapid fire."}, {"sw_a280", "A280 Blaster Rifle", "Rebel rifle: hold right-click to fire."}, {"sw_pistol", "Han Solo's Blaster", "Heavy pistol: right-click to fire."},
            {"sw_bowcaster", "Chewbacca's Bowcaster", "Exploding bolts: hold right-click. Sneak: three at once."}};
        for (String[] g : guns) def(g[0], Domain.HEROES, g[2], () ->
            edit(base(Material.PAPER, g[0], named(g[1], 0xE0584A), ItemRarity.RARE, List.of(g[2], "Unlimited ammo."), null),
                m -> { m.setItemModel(art(g[0])); m.setMaxStackSize(1); }));
        for (Suit suit : Suit.values()) {
            def(suit.caseId(), Domain.HEROES, suit.title + " suit: " + suit.power, () ->
                edit(base(Material.PAPER, suit.caseId(), named(suit.title + " Suit", suit.rgb), ItemRarity.EPIC,
                    List.of("Right-click to suit up.", suit.power), null),
                    m -> { m.setItemModel(art(suit.caseId())); m.setMaxStackSize(1); }));
            for (int i = 0; i < 4; i++) {
                int slot = i;
                def(suit.piece(i), Domain.HEROES, suit.title + " " + part[i].toLowerCase(java.util.Locale.ROOT), () ->
                    edit(base(metal[slot], suit.piece(slot), named(suitName(suit) + " " + part[slot], suit.rgb), ItemRarity.EPIC,
                        List.of("Whole suit: " + suit.power), null), m -> {
                        m.setItemModel(art(suit.piece(slot)));
                        m.setUnbreakable(true);
                        var worn = m.getEquippable();
                        worn.setSlot(on[slot]);                         // a fresh component says "head" for every piece
                        worn.setEquipSound(org.bukkit.Sound.ITEM_ARMOR_EQUIP_NETHERITE);
                        worn.setModel(art(suit.id));
                        m.setEquippable(worn);
                        if (suit == Suit.FALCON && slot == 1) m.setGlider(true);          // its wings glide like an elytra
                    }));
            }
        }
    }

    // ------------------------------------------------------------------ works

    private void registerWorks() {
        def("shadewing_egg", Domain.BEASTS, "Hatch your own Shadewing: a night dragon you can saddle and fly.", () -> {
            ItemStack it = base(Material.SNIFFER_EGG, "shadewing_egg", named("Shadewing Egg", 0x46E6CD), ItemRarity.EPIC,
                List.of("A cool, dark egg that hums faintly.", "Right-click the ground to hatch it.", "The dragon will be yours alone."), null);
            return edit(it, m -> { m.setEnchantmentGlintOverride(true); m.setMaxStackSize(1); });
        });
        def("emberwing_egg", Domain.BEASTS, "Hatch your own Emberwing: a red fire-breathing dragon you can saddle and fly.", () -> {
            ItemStack it = base(Material.SNIFFER_EGG, "emberwing_egg", named("Emberwing Egg", 0xFF6A2B), ItemRarity.EPIC,
                List.of("A hot, cracked egg that glows like coals.", "Right-click the ground to hatch it.", "The dragon will be yours alone."), null);
            return edit(it, m -> { m.setEnchantmentGlintOverride(true); m.setMaxStackSize(1); });
        });
        def("auto_drill", Domain.WORKS, "Mines the stone in front of it on redstone; drops go to a chest/hopper behind or below.", () -> {
            ItemStack it = base(Material.DISPENSER, "auto_drill", named("Auto-Drill", 0xD9A441), ItemRarity.UNCOMMON,
                List.of("Place it facing a cobblestone or basalt generator.",
                    "Redstone power: it mines the block in front", "(cobblestone, stone, deepslate, basalt,",
                    "blackstone, netherrack) - nothing else.",
                    "A lever keeps it mining every half second.",
                    "Drops go into a chest or hopper behind,", "below or beside it."), null);
            return edit(it, m -> m.setEnchantmentGlintOverride(true));
        });
    }
}
