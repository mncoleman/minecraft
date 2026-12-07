package com.mncoleman.mc.mythos.lotr;

/** The One Ring's corruption, 0..100. Pure. */
public final class Corruption {
    private Corruption() {}

    public static final double MAX = 100.0;

    public enum Stage { CLEAN, WHISPERS, WITHERING, EYE }

    /** One step: grows while the ring is worn, decays otherwise. Clamped to 0..MAX. */
    public static double step(double current, boolean wearing, double gainPerSecond, double decayPerSecond, double seconds) {
        double next = wearing ? current + gainPerSecond * seconds : current - decayPerSecond * seconds;
        return Math.max(0, Math.min(MAX, next));
    }

    public static Stage stage(double c, double whisperAt, double witherAt, double eyeAt) {
        if (c >= eyeAt) return Stage.EYE;
        if (c >= witherAt) return Stage.WITHERING;
        if (c >= whisperAt) return Stage.WHISPERS;
        return Stage.CLEAN;
    }
}
