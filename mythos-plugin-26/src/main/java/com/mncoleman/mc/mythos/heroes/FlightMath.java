package com.mncoleman.mc.mythos.heroes;

import org.joml.Vector3f;

/** How the Stealth Jet answers the stick. Speeds are blocks a tick in the jet's own frame: x left, y up, z ahead. */
public final class FlightMath {
    public static final float CRUISE = .85f, FULL = 1.35f, LIFT = .45f, TAXI = .18f;
    /** The nose goes no further up or down than this. */
    public static final float STEEPEST = 50;

    /** Blocks ahead of the jet's middle where the nose starts: between the pilot's seat (3.75) and the first bay seats (1.5). */
    public static final double NOSE = 2.6;

    private FlightMath() {}

    /** Whether someone this far from the jet's middle (world x and z) stands by its nose rather than its bay. */
    public static boolean atNose(double dx, double dz, float yaw) {
        double y = Math.toRadians(yaw);
        return -Math.sin(y) * dx + Math.cos(y) * dz >= NOSE;
    }

    /** Moves the speed v towards what the keys ask for (each -1, 0 or 1) and returns it. */
    public static Vector3f steer(Vector3f v, Vector3f keys, float pitch, boolean sprint, boolean air) {
        float top = air ? (sprint ? FULL : CRUISE) : TAXI;
        float ahead = keys.z > 0 ? top : keys.z < 0 ? -Math.min(.3f, top) : 0, up = keys.y * LIFT;
        if (air && keys.z > 0) {
            double a = Math.toRadians(pitch);
            up += (float) (-Math.sin(a) * top);
            ahead *= (float) Math.cos(a);
        }
        if (!air && keys.y < 0) up = 0;
        Vector3f want = new Vector3f(air ? keys.x * .35f : 0, up, ahead);
        boolean slowing = want.lengthSquared() < v.lengthSquared();
        v.lerp(want, slowing ? .12f : .08f);
        if (want.lengthSquared() == 0 && v.lengthSquared() < 9e-4f) v.set(0);
        return v;
    }

    /** How far along a line of sight a thing of this radius lies, or -1 when it isn't on it. */
    public static double pointedAt(org.bukkit.util.Vector eye, org.bukkit.util.Vector dir, org.bukkit.util.Vector at, double radius) {
        var to = at.clone().subtract(eye);
        if (to.lengthSquared() <= radius * radius) return 0;
        double along = to.dot(dir);
        return along > 0 && to.subtract(dir.clone().multiply(along)).lengthSquared() <= radius * radius ? along : -1;
    }

    /** Ant-Man's size one step nearer the size he wants: the same share every step, so shrinking looks as quick as growing. */
    public static double resize(double now, double want) { return want > now ? Math.min(want, now * 1.35) : Math.max(want, now / 1.35); }

    /** Jetpack lift with the wings folded: climbs faster the longer jump is held, and drifts the way you walk. */
    public static org.bukkit.util.Vector lift(float yaw, boolean w, boolean s, boolean a, boolean d, long millis) {
        double y = Math.toRadians(yaw), f = (w ? 1 : 0) - (s ? 1 : 0), l = (a ? 1 : 0) - (d ? 1 : 0), n = Math.max(1, Math.hypot(f, l));
        double vx = (-Math.sin(y) * f + Math.cos(y) * l) / n, vz = (Math.cos(y) * f + Math.sin(y) * l) / n;
        return new org.bukkit.util.Vector(vx * .5, Math.min(.65, .3 + millis / 2000.0), vz * .5);
    }

    /** Jetpack thrust with the wings open: settles at 1.7 blocks a tick the way you look. */
    public static org.bukkit.util.Vector cruise(org.bukkit.util.Vector v, org.bukkit.util.Vector look) { return v.clone().multiply(.8).add(look.clone().multiply(.34)); }

    /** The throw of the kinetic burst: away from the middle and up, about ten blocks on flat ground. Someone standing in the middle goes where you look. */
    static org.bukkit.util.Vector shove(org.bukkit.util.Vector from, org.bukkit.util.Vector to, float yaw) {
        var away = to.clone().subtract(from).setY(0);
        if (away.lengthSquared() < 1e-4) { double y = Math.toRadians(yaw); away = new org.bukkit.util.Vector(-Math.sin(y), 0, Math.cos(y)); }
        return away.normalize().multiply(1.77).setY(.5);
    }
}
