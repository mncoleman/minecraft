package com.mncoleman.mc.mythos.allomancy;

import java.util.Locale;

/**
 * The allomantic metals. Pure data (no Bukkit types) so it can be unit-tested.
 * {@code icon} is a Material name resolved at runtime for the burn menu.
 */
public enum Metal {
    IRON("Iron", 0xA19D94, "IRON_NUGGET", "Pull on nearby metal. Shows blue metal lines."),
    STEEL("Steel", 0x71829A, "IRON_INGOT", "Push on nearby metal. Shows blue metal lines."),
    TIN("Tin", 0xD6D6D6, "CLAY_BALL", "Night vision; senses hostile mobs around you."),
    PEWTER("Pewter", 0x8E99A4, "GRAY_DYE", "Strength, speed, haste, jump and resistance."),
    ZINC("Zinc", 0x8FB3C4, "QUARTZ", "Riot: nearby hostile mobs turn on each other."),
    BRASS("Brass", 0xD1A93A, "RAW_GOLD", "Soothe: nearby hostile mobs calm and slow down."),
    COPPER("Copper", 0xC0703A, "COPPER_INGOT", "Copperclouding: hides your allomancy from bronze."),
    BRONZE("Bronze", 0xCD8A3B, "RAW_COPPER", "Senses other allomancers burning metals nearby."),
    GOLD("Gold", 0xFFD34D, "GOLD_INGOT", "Shows the shadow of your past self where you last died."),
    ATIUM("Atium", 0x4A4656, "ECHO_SHARD", "Resistance V, speed and shadows of the future. Rare.");

    public final String display;
    public final int rgb;
    public final String icon;
    public final String power;

    Metal(String display, int rgb, String icon, String power) {
        this.display = display;
        this.rgb = rgb;
        this.icon = icon;
        this.power = power;
    }

    public String id() { return name().toLowerCase(Locale.ROOT); }

    public int bit() { return 1 << ordinal(); }

    /** True for gold and atium: rare metals with their own reserve tuning. */
    public boolean rare() { return this == GOLD || this == ATIUM; }

    /** Every power bit set: a Mistborn. */
    public static int mistbornMask() {
        int m = 0;
        for (Metal x : values()) m |= x.bit();
        return m;
    }

    public static Metal parse(String s) {
        if (s == null) return null;
        String k = s.trim().toUpperCase(Locale.ROOT);
        for (Metal m : values()) if (m.name().equals(k)) return m;
        return null;
    }
}
