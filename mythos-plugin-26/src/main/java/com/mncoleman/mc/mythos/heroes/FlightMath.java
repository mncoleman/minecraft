package com.mncoleman.mc.mythos.heroes;

import org.joml.Vector3f;

/** How the Stealth Jet answers the stick. Speeds are blocks a tick in the jet's own frame: x left, y up, z ahead. */
public final class FlightMath {
    public static final float CRUISE = .85f, FULL = 1.35f, LIFT = .45f, TAXI = .18f;
    /** Looking this close to level flies level. */
    public static final float LEVEL_DEGREES = 10;

    private FlightMath() {}

    /** Moves the speed v towards what the keys ask for (each -1, 0 or 1) and returns it. */
    public static Vector3f steer(Vector3f v, Vector3f keys, float pitch, boolean sprint, boolean air) {
        float top = air ? (sprint ? FULL : CRUISE) : TAXI;
        float ahead = keys.z > 0 ? top : keys.z < 0 ? -Math.min(.3f, top) : 0, up = keys.y * LIFT;
        if (air && keys.z > 0 && Math.abs(pitch) > LEVEL_DEGREES) {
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
}
