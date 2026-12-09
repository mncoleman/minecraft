package com.mncoleman.mc.mythos.works;

import org.bukkit.block.BlockFace;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** Pure Auto-Drill rules (no server needed), so the unit tests can pin them down. */
public final class DrillLogic {
    private DrillLogic() {}

    /** The fastest a drill may mine, whatever the config says. */
    public static final int MIN_INTERVAL_FLOOR = 4;

    /** Blocks a drill never mines, even if someone adds them to the config. */
    public static final Set<String> NEVER = Set.of(
        "BEDROCK", "BARRIER", "END_PORTAL_FRAME", "REINFORCED_DEEPSLATE", "SPAWNER", "TRIAL_SPAWNER", "VAULT",
        "COMMAND_BLOCK", "CHAIN_COMMAND_BLOCK", "REPEATING_COMMAND_BLOCK", "STRUCTURE_BLOCK", "JIGSAW", "LIGHT",
        "OBSIDIAN", "CRYING_OBSIDIAN", "AIR", "CAVE_AIR", "VOID_AIR", "WATER", "LAVA");

    /** Per-drill timing state. */
    public static final class State {
        public boolean wasPowered;
        public boolean pending;
        public long lastFire = Long.MIN_VALUE / 2;
    }

    /**
     * One tick of a drill. A rising redstone edge queues one mine, fired as soon as the
     * rate limit allows (even if a short pulse has already ended, so observer pulses are
     * never lost); a drill held powered mines again every {@code repeatTicks}
     * (0 = rising edges only). Returns true when it should mine now.
     */
    public static boolean tick(State s, boolean powered, long now, int minInterval, int repeatTicks) {
        int min = Math.max(MIN_INTERVAL_FLOOR, minInterval);
        if (powered && !s.wasPowered) s.pending = true;
        s.wasPowered = powered;
        if (now - s.lastFire < min) return false;
        boolean repeat = powered && repeatTicks > 0 && now - s.lastFire >= Math.max(min, repeatTicks);
        if (s.pending || repeat) {
            s.pending = false;
            s.lastFire = now;
            return true;
        }
        return false;
    }

    /** Where mined items go, in order: behind the drill, below, above, then the sides. Never the face. */
    public static List<BlockFace> outputOrder(BlockFace facing) {
        List<BlockFace> out = new ArrayList<>();
        out.add(facing.getOppositeFace());
        for (BlockFace f : List.of(BlockFace.DOWN, BlockFace.UP, BlockFace.NORTH, BlockFace.EAST, BlockFace.SOUTH, BlockFace.WEST)) {
            if (f != facing && !out.contains(f)) out.add(f);
        }
        return out;
    }

    public enum Plan { TO_CONTAINERS, DROP_AT_FACE, WAIT }

    /** No container: drop at the face. Containers but no room: wait (never spill a full line). */
    public static Plan outputPlan(boolean hasContainer, boolean room) {
        if (!hasContainer) return Plan.DROP_AT_FACE;
        return room ? Plan.TO_CONTAINERS : Plan.WAIT;
    }

    /** Whether a block type (Material name) may be mined, given the configured whitelist. */
    public static boolean mineable(String materialName, Set<String> whitelist) {
        String m = materialName.toUpperCase(Locale.ROOT);
        return !NEVER.contains(m) && whitelist.contains(m);
    }
}
