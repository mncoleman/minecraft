package com.mncoleman.mc.mythos.lotr;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class CorruptionTest {
    @Test void growsWhileWornDecaysAfter() {
        double c = 0;
        for (int i = 0; i < 10; i++) c = Corruption.step(c, true, 0.5, 0.25, 1);
        assertEquals(5.0, c, 1e-9);
        for (int i = 0; i < 4; i++) c = Corruption.step(c, false, 0.5, 0.25, 1);
        assertEquals(4.0, c, 1e-9);
    }

    @Test void clamped() {
        assertEquals(0, Corruption.step(0.1, false, 1, 5, 1), 1e-9);
        assertEquals(100, Corruption.step(99.9, true, 5, 1, 1), 1e-9);
    }

    @Test void stages() {
        assertEquals(Corruption.Stage.CLEAN, Corruption.stage(5, 10, 40, 80));
        assertEquals(Corruption.Stage.WHISPERS, Corruption.stage(10, 10, 40, 80));
        assertEquals(Corruption.Stage.WITHERING, Corruption.stage(50, 10, 40, 80));
        assertEquals(Corruption.Stage.EYE, Corruption.stage(80, 10, 40, 80));
    }
}
