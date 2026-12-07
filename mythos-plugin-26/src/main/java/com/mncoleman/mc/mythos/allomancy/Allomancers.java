package com.mncoleman.mc.mythos.allomancy;

import org.bukkit.NamespacedKey;
import org.bukkit.block.Block;
import org.bukkit.entity.Player;
import org.bukkit.persistence.PersistentDataContainer;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.Plugin;

import java.util.ArrayList;
import java.util.EnumSet;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Allomancer state. Powers and reserves live in the player's
 * PersistentDataContainer (saved with the player, so they survive relogs).
 * What is burning right now is session state and resets on logout.
 */
public final class Allomancers {
    public static final class Session {
        public final EnumSet<Metal> burning = EnumSet.noneOf(Metal.class);
        public boolean flare;
        public long lastPushMs;
        public long fallProtectUntilMs;
        public boolean nightVisionOwned;
        public List<Block> metalCache = new ArrayList<>();
        public long nextScanTick;
        public int lastUseTick = -1;
    }

    private final NamespacedKey powersKey, reservesKey;
    private final Map<UUID, Session> sessions = new HashMap<>();

    public Allomancers(Plugin plugin) {
        powersKey = new NamespacedKey(plugin, "powers");
        reservesKey = new NamespacedKey(plugin, "reserves");
    }

    public int powers(Player p) {
        Integer v = p.getPersistentDataContainer().get(powersKey, PersistentDataType.INTEGER);
        return v == null ? 0 : v;
    }

    public void setPowers(Player p, int mask) {
        PersistentDataContainer c = p.getPersistentDataContainer();
        if (mask == 0) c.remove(powersKey);
        else c.set(powersKey, PersistentDataType.INTEGER, mask);
    }

    public boolean canBurn(Player p, Metal m) { return (powers(p) & m.bit()) != 0; }

    public boolean isAllomancer(Player p) { return powers(p) != 0; }

    public boolean isMistborn(Player p) { return powers(p) == Metal.mistbornMask(); }

    public Reserves reserves(Player p) {
        return new Reserves(p.getPersistentDataContainer().get(reservesKey, PersistentDataType.INTEGER_ARRAY));
    }

    public void save(Player p, Reserves r) {
        p.getPersistentDataContainer().set(reservesKey, PersistentDataType.INTEGER_ARRAY, r.toArray());
    }

    public Session session(Player p) { return sessions.computeIfAbsent(p.getUniqueId(), k -> new Session()); }

    /** The session if one exists (never creates). */
    public Session peek(UUID id) { return sessions.get(id); }

    public boolean burning(Player p, Metal m) {
        Session s = sessions.get(p.getUniqueId());
        return s != null && s.burning.contains(m);
    }

    public void forget(UUID id) { sessions.remove(id); }

    /** "Mistborn", "Misting (steel, pewter)" or "not an allomancer". */
    public String describePowers(Player p) {
        int mask = powers(p);
        if (mask == 0) return "not an allomancer";
        if (mask == Metal.mistbornMask()) return "Mistborn";
        List<String> names = new ArrayList<>();
        for (Metal m : Metal.values()) if ((mask & m.bit()) != 0) names.add(m.id());
        return (names.size() == 1 ? "Misting" : "Allomancer") + " (" + String.join(", ", names) + ")";
    }
}
