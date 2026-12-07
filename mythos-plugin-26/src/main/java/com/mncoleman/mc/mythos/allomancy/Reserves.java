package com.mncoleman.mc.mythos.allomancy;

import java.util.Arrays;

/**
 * Per-metal reserve accounting. Pure: no Bukkit types. Amounts are whole units;
 * one unit burns for one second at normal strength.
 */
public final class Reserves {
    private final int[] amounts;

    public Reserves() { this(new int[0]); }

    public Reserves(int[] stored) {
        amounts = new int[Metal.values().length];
        if (stored != null) System.arraycopy(stored, 0, amounts, 0, Math.min(stored.length, amounts.length));
        for (int i = 0; i < amounts.length; i++) if (amounts[i] < 0) amounts[i] = 0;
    }

    public int get(Metal m) { return amounts[m.ordinal()]; }

    public boolean has(Metal m) { return amounts[m.ordinal()] > 0; }

    /** Adds up to {@code amount}, never beyond {@code cap}. Returns what was actually added. */
    public int add(Metal m, int amount, int cap) {
        if (amount <= 0) return 0;
        int cur = amounts[m.ordinal()];
        int next = (int) Math.min((long) cap, (long) cur + amount);
        if (next < cur) next = cur;               // already over a (lowered) cap: keep, don't add
        amounts[m.ordinal()] = next;
        return next - cur;
    }

    public void set(Metal m, int amount) { amounts[m.ordinal()] = Math.max(0, amount); }

    /**
     * Burns {@code rate} units. Returns false when the metal ran out this step
     * (the reserve is then zero and the caller should stop burning it).
     */
    public boolean drain(Metal m, int rate) {
        int cur = amounts[m.ordinal()];
        if (cur <= 0) return false;
        int next = cur - Math.max(0, rate);
        amounts[m.ordinal()] = Math.max(0, next);
        return next > 0;
    }

    /** Units burned per second for a metal: base rate, times the flare multiplier when flaring. */
    public static int rate(int basePerSecond, boolean flaring, int flareMultiplier) {
        int base = Math.max(1, basePerSecond);
        return flaring ? base * Math.max(1, flareMultiplier) : base;
    }

    public int[] toArray() { return Arrays.copyOf(amounts, amounts.length); }
}
