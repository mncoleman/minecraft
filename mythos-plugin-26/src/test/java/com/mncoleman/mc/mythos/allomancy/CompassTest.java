package com.mncoleman.mc.mythos.allomancy;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class CompassTest {
    @Test void facingSouth() {
        assertEquals("↑", Compass.arrow(0, 0, 10));     // ahead (south)
        assertEquals("↓", Compass.arrow(0, 0, -10));    // behind
        assertEquals("→", Compass.arrow(0, -10, 0));    // west is on the right when facing south
        assertEquals("←", Compass.arrow(0, 10, 0));     // east is on the left
        assertEquals("↗", Compass.arrow(0, -10, 10));
    }

    @Test void facingEastAndWrappedYaw() {
        assertEquals("↑", Compass.arrow(-90, 10, 0));   // yaw -90 = east
        assertEquals("↑", Compass.arrow(270, 10, 0));
        assertEquals("→", Compass.arrow(270, 0, 10));   // facing east, south is on the right
    }
}
