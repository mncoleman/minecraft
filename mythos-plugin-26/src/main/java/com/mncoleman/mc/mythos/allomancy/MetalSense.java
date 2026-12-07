package com.mncoleman.mc.mythos.allomancy;

import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.entity.Entity;
import org.bukkit.entity.IronGolem;
import org.bukkit.entity.Item;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Minecart;
import org.bukkit.inventory.EntityEquipment;
import org.bukkit.inventory.ItemStack;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.EnumSet;
import java.util.List;
import java.util.Set;

/** Finds metal: blocks around a player, metal items, entities wearing or holding metal. */
public final class MetalSense {
    private MetalSense() {}

    private static final Set<Material> EXTRA_METAL_ITEMS = EnumSet.noneOf(Material.class);
    static {
        for (String n : new String[]{"ANVIL", "CHIPPED_ANVIL", "DAMAGED_ANVIL", "CAULDRON", "HOPPER", "LANTERN", "SOUL_LANTERN",
            "RAIL", "POWERED_RAIL", "DETECTOR_RAIL", "ACTIVATOR_RAIL", "SHEARS", "FLINT_AND_STEEL", "COMPASS", "RECOVERY_COMPASS",
            "CLOCK", "BELL", "LIGHTNING_ROD", "HEAVY_WEIGHTED_PRESSURE_PLATE", "LIGHT_WEIGHTED_PRESSURE_PLATE", "SPYGLASS", "TRIDENT",
            "MACE", "SHIELD", "CROSSBOW"}) {
            Material m = Material.matchMaterial(n);
            if (m != null) EXTRA_METAL_ITEMS.add(m);
        }
    }

    /** Whether an item is (mostly) metal, by name: iron, gold, copper, netherite, chains, buckets, minecarts... */
    public static boolean isMetal(Material m) {
        if (m == null || m.isAir()) return false;
        if (EXTRA_METAL_ITEMS.contains(m)) return true;
        String n = m.name();
        if (n.startsWith("GOLDEN_APPLE") || n.equals("ENCHANTED_GOLDEN_APPLE") || n.equals("GOLDEN_CARROT")
            || n.equals("GLISTERING_MELON_SLICE") || n.endsWith("_ORE")) return false;
        return n.contains("IRON") || n.contains("GOLD") || n.contains("COPPER") || n.contains("NETHERITE")
            || n.contains("CHAIN") || n.endsWith("BUCKET") || n.contains("MINECART");
    }

    public static boolean isMetal(ItemStack it) { return it != null && !it.isEmpty() && isMetal(it.getType()); }

    /** Metal armour pieces and held metal items. */
    public static int metalPieces(LivingEntity e) {
        EntityEquipment eq = e.getEquipment();
        if (eq == null) return 0;
        int n = 0;
        for (ItemStack a : eq.getArmorContents()) if (isMetal(a)) n++;
        if (isMetal(eq.getItemInMainHand())) n++;
        if (isMetal(eq.getItemInOffHand())) n++;
        return n;
    }

    public static boolean isMetalEntity(Entity e) {
        if (e instanceof Item i) return isMetal(i.getItemStack());
        if (e instanceof IronGolem || e instanceof Minecart) return true;
        if (e instanceof LivingEntity le) return metalPieces(le) > 0;
        return false;
    }

    /** Allomantic weight: a body counts 1, each metal piece adds 1. Loose items are light. */
    public static double weight(Entity e) {
        if (e instanceof Item i) return 0.05 * i.getItemStack().getAmount();
        if (e instanceof IronGolem) return 8;
        if (e instanceof Minecart) return 3;
        if (e instanceof LivingEntity le) return 1 + metalPieces(le);
        return 1;
    }

    /**
     * Metal blocks around a location, nearest first, at most {@code keep}. Skips
     * unloaded chunks so it never loads or generates terrain.
     */
    public static List<Block> scan(Location at, int radius, int vertical, Set<Material> metals, int keep) {
        World w = at.getWorld();
        int cx = at.getBlockX(), cy = at.getBlockY(), cz = at.getBlockZ();
        int minY = Math.max(w.getMinHeight(), cy - vertical), maxY = Math.min(w.getMaxHeight() - 1, cy + vertical);
        int r2 = radius * radius;
        List<Block> found = new ArrayList<>();
        for (int chunkX = (cx - radius) >> 4; chunkX <= (cx + radius) >> 4; chunkX++) {
            for (int chunkZ = (cz - radius) >> 4; chunkZ <= (cz + radius) >> 4; chunkZ++) {
                if (!w.isChunkLoaded(chunkX, chunkZ)) continue;
                int x0 = Math.max(cx - radius, chunkX << 4), x1 = Math.min(cx + radius, (chunkX << 4) + 15);
                int z0 = Math.max(cz - radius, chunkZ << 4), z1 = Math.min(cz + radius, (chunkZ << 4) + 15);
                for (int x = x0; x <= x1; x++) {
                    int dx = x - cx;
                    for (int z = z0; z <= z1; z++) {
                        int dz = z - cz;
                        if (dx * dx + dz * dz > r2) continue;
                        for (int y = minY; y <= maxY; y++) {
                            if (metals.contains(w.getType(x, y, z))) found.add(w.getBlockAt(x, y, z));
                        }
                    }
                }
            }
        }
        found.sort(Comparator.comparingInt(b -> {
            int dx = b.getX() - cx, dy = b.getY() - cy, dz = b.getZ() - cz;
            return dx * dx + dy * dy + dz * dz;
        }));
        return found.size() > keep ? new ArrayList<>(found.subList(0, keep)) : found;
    }
}
