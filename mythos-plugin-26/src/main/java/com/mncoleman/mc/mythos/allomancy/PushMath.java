package com.mncoleman.mc.mythos.allomancy;

/**
 * Steel push / iron pull vector maths. Pure: plain doubles, no Bukkit types.
 *
 * Rules:
 *  - A block is anchored: the allomancer moves (push = away, pull = toward).
 *  - A light target (coin, item, armoured mob) moves instead, unless the force
 *    would drive it into the ground it is resting on; then it acts as an anchor
 *    (pushing a coin you are standing over launches you: a "steel jump").
 *  - Between two weights the lighter one moves; close weights both move, half each.
 */
public final class PushMath {
    private PushMath() {}

    public record Vec(double x, double y, double z) {
        public Vec minus(Vec o) { return new Vec(x - o.x, y - o.y, z - o.z); }
        public Vec plus(Vec o) { return new Vec(x + o.x, y + o.y, z + o.z); }
        public Vec times(double k) { return new Vec(x * k, y * k, z * k); }
        public double length() { return Math.sqrt(x * x + y * y + z * z); }
        public double dot(Vec o) { return x * o.x + y * o.y + z * o.z; }
        public Vec normalized() {
            double l = length();
            return l < 1e-9 ? new Vec(0, 0, 0) : new Vec(x / l, y / l, z / l);
        }
    }

    public enum Mover { PLAYER, TARGET, BOTH }

    /** Within this ratio the two weights count as equal and both move. */
    public static final double EQUAL_RATIO = 1.25;

    /** A target is pinned when the force on it points this steeply into the ground. */
    public static final double PIN_Y = -0.35;

    public static Mover decide(boolean anchored, double playerWeight, double targetWeight) {
        if (anchored) return Mover.PLAYER;
        double p = Math.max(0.1, playerWeight), t = Math.max(0.1, targetWeight);
        if (t > p * EQUAL_RATIO) return Mover.PLAYER;
        if (p > t * EQUAL_RATIO) return Mover.TARGET;
        return Mover.BOTH;
    }

    /** Direction of the force on the TARGET: push = away from the player, pull = toward. */
    public static Vec forceOnTarget(Vec player, Vec target, boolean push) {
        Vec d = target.minus(player).normalized();
        return push ? d : d.times(-1);
    }

    /** Direction of the force on the PLAYER (always opposite to the force on the target). */
    public static Vec forceOnPlayer(Vec player, Vec target, boolean push) {
        return forceOnTarget(player, target, push).times(-1);
    }

    /** A resting target becomes an anchor if the force would press it into the ground. */
    public static boolean pinned(boolean targetOnGround, Vec forceOnTarget) {
        return targetOnGround && forceOnTarget.normalized().y() < PIN_Y;
    }

    /**
     * Push strength: base, falling off linearly to half at max range, times the
     * flare bonus when flaring.
     */
    public static double strength(double base, double distance, double range, boolean flaring, double flareBonus) {
        double f = range <= 0 ? 1 : Math.min(1, Math.max(0, distance / range));
        double s = base * (1.0 - 0.5 * f);
        return flaring ? s * flareBonus : s;
    }

    /** Clamps a vector's length to {@code max}. */
    public static Vec clamp(Vec v, double max) {
        double l = v.length();
        return l <= max || l < 1e-9 ? v : v.times(max / l);
    }

    /**
     * New velocity: the impulse is added to the current velocity, except that a
     * velocity component opposing the impulse is cancelled first (so pushing
     * off the ground while falling still lifts you), then clamped.
     */
    public static Vec applyImpulse(Vec current, Vec direction, double strength, double max) {
        Vec dir = direction.normalized();
        double against = current.dot(dir);
        Vec base = against < 0 ? current.minus(dir.times(against)) : current;
        return clamp(base.plus(dir.times(strength)), max);
    }

    /** Angle in degrees between the look direction and the direction to a point. */
    public static double angleDeg(Vec look, Vec toTarget) {
        Vec a = look.normalized(), b = toTarget.normalized();
        double c = Math.max(-1, Math.min(1, a.dot(b)));
        return Math.toDegrees(Math.acos(c));
    }
}
