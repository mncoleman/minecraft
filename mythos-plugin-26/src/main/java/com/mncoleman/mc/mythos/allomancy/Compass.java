package com.mncoleman.mc.mythos.allomancy;

/** Relative direction arrows for the action bar. Pure. */
public final class Compass {
    private Compass() {}

    private static final String[] ARROWS = {"↑", "↗", "→", "↘", "↓", "↙", "←", "↖"};

    /**
     * Arrow from a viewer (Minecraft yaw: 0 = south/+z, 90 = west/-x) toward an
     * offset (dx, dz). Up = straight ahead, right = to the viewer's right.
     */
    public static String arrow(double viewerYaw, double dx, double dz) {
        double targetYaw = Math.toDegrees(Math.atan2(-dx, dz));
        double rel = ((targetYaw - viewerYaw) % 360 + 360) % 360;
        int idx = (int) Math.round(rel / 45.0) % 8;
        return ARROWS[idx];
    }
}
