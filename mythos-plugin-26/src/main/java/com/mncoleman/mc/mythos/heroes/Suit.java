package com.mncoleman.mc.mythos.heroes;

/** The hero suits. The id is the texture name in the server pack and the prefix of the piece ids (skywright_helmet...). */
public enum Suit {
    SKYWRIGHT("skywright", "Iron Man", 0xE0AC42, "Fly (double-tap jump). Empty hand: left-click fires a pulse bolt. Fireproof."),
    VANGUARD("vanguard", "Captain America", 0x6F9BE8, "Faster, tougher, jumps higher. Pairs with the shield."),
    TEMPEST("tempest", "Thor", 0xC8D2E0, "Stronger and tougher, and lightning never hurts you. Sneak + left-click: lightning. Sneak + right-click: a blast that kills every mob near you. Use an empty hand or the hammer."),
    GECKO("gecko", "Spider-Man", 0x5CAA48, "Climb walls (walk into them), jump high, no fall damage. Pairs with the web shooter."),
    DUSKFOX("duskfox", "Black Panther", 0x9D6BF0, "Very fast, strong claws, sees in the dark, no fall damage. Sneak + right-click with an empty hand or a sword: a burst of energy that throws mobs back."),
    FALCON("falcon", "Falcon", 0xC23B45, "Hold jump: jetpack. Tap jump in the air: open the wings, then hold it to speed up. F: an uzi in each hand. No fall damage."),
    ANTMAN("antman", "Ant-Man", 0xB3262E, "Empty hand: left-click shrinks you to the size of a coin, right-click makes you a giant. The same click again: normal size."),
    VADER("vader", "Darth Vader", 0x8A1C1C, "The Force and lightning, very strong and tough, no fall damage.", true),
    PALPATINE("palpatine", "Emperor Palpatine", 0x7C5CD6, "The Force and lightning. Tougher, no fall damage.", true),
    JEDI("jedi", "Jedi", 0xD9B679, "The Force. Fast, jumps high, no fall damage.", true),
    STORMTROOPER("stormtrooper", "Stormtrooper", 0xE6EAF0, "Plastoid armor: much tougher. Pairs with the E-11.", false),
    HANSOLO("hansolo", "Han Solo", 0xC9A26B, "Quick on your feet. Pairs with the blaster pistol.", false),
    CHEWBACCA("chewbacca", "Chewbacca", 0x9A6A3C, "Very strong and tough. Fires the bowcaster twice as fast.", false),
    XWING_PILOT("xwing_pilot", "X-Wing Pilot", 0xF07A28, "Tougher, no fall damage.", false),
    TIE_PILOT("tie_pilot", "TIE Pilot", 0x8C96A3, "Tougher, no fall damage.", false);

    public final String id, title, power; public final int rgb;
    /** Has the Force with an empty hand. */
    public final boolean force;
    Suit(String id, String title, int rgb, String power) { this(id, title, rgb, power, false); }
    Suit(String id, String title, int rgb, String power, boolean force) { this.id = id; this.title = title; this.rgb = rgb; this.power = power; this.force = force; }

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
