package com.mncoleman.mc.mythos.heroes;

/** The hero suits. The id is the texture name in the server pack and the prefix of the piece ids (skywright_helmet...). */
public enum Suit {
    SKYWRIGHT("skywright", "Flying", 0xE0AC42, "Fly (double-tap jump). Empty hand: left-click fires a pulse bolt. Fireproof."),
    VANGUARD("vanguard", "Super Soldier", 0x6F9BE8, "Faster, tougher, jumps higher. Pairs with the shield."),
    TEMPEST("tempest", "Storm", 0xC8D2E0, "Stronger and tougher, and lightning never hurts you. Pairs with the hammer."),
    GECKO("gecko", "Wall-Climber", 0x5CAA48, "Climb walls (walk into them), jump high, no fall damage. Pairs with the grapple launcher."),
    DUSKFOX("duskfox", "Night Stalker", 0x9D6BF0, "Very fast, strong claws, sees in the dark, no fall damage.");

    public final String id, title, power; public final int rgb;
    Suit(String id, String title, int rgb, String power) { this.id = id; this.title = title; this.rgb = rgb; this.power = power; }

    /** Head to feet: the piece ids are <suit>_<slot>. */
    public static final String[] SLOTS = {"helmet", "chestplate", "leggings", "boots"};
    public String piece(int slot) { return id + "_" + SLOTS[slot]; }
    public String caseId() { return "suit_" + id; }
    public static Suit ofCase(String itemId) { for (Suit s : values()) if (s.caseId().equals(itemId)) return s; return null; }

    /** The suit whose four pieces (ids from head to feet) these are, or null. */
    public static Suit worn(String head, String chest, String legs, String feet) {
        for (Suit s : values()) if (s.piece(0).equals(head) && s.piece(1).equals(chest) && s.piece(2).equals(legs) && s.piece(3).equals(feet)) return s;
        return null;
    }
}
