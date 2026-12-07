package com.mncoleman.mc.mythos.allomancy;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class ReservesTest {
    @Test void addIsCapped() {
        Reserves r = new Reserves();
        assertEquals(100, r.add(Metal.STEEL, 100, 300));
        assertEquals(100, r.add(Metal.STEEL, 100, 300));
        assertEquals(100, r.add(Metal.STEEL, 250, 300));
        assertEquals(300, r.get(Metal.STEEL));
        assertEquals(0, r.add(Metal.STEEL, 5, 300));
        assertEquals(0, r.get(Metal.PEWTER));
    }

    @Test void addNeverShrinksAnOverCapReserve() {
        Reserves r = new Reserves(new int[]{500});
        assertEquals(0, r.add(Metal.IRON, 10, 300));
        assertEquals(500, r.get(Metal.IRON));
    }

    @Test void drainStopsAtZero() {
        Reserves r = new Reserves();
        r.add(Metal.TIN, 5, 300);
        assertTrue(r.drain(Metal.TIN, 3));
        assertEquals(2, r.get(Metal.TIN));
        assertFalse(r.drain(Metal.TIN, 3));
        assertEquals(0, r.get(Metal.TIN));
        assertFalse(r.drain(Metal.TIN, 1));
    }

    @Test void drainToExactlyZeroReportsRunOut() {
        Reserves r = new Reserves();
        r.add(Metal.ZINC, 3, 300);
        assertFalse(r.drain(Metal.ZINC, 3));
        assertFalse(r.has(Metal.ZINC));
    }

    @Test void flareMultipliesRate() {
        assertEquals(1, Reserves.rate(1, false, 3));
        assertEquals(3, Reserves.rate(1, true, 3));
        assertEquals(1, Reserves.rate(0, false, 3));
        assertEquals(2, Reserves.rate(2, true, 0));
    }

    @Test void roundTripsAndToleratesShortOrNegativeArrays() {
        Reserves r = new Reserves(new int[]{4, -2});
        assertEquals(4, r.get(Metal.IRON));
        assertEquals(0, r.get(Metal.STEEL));
        assertEquals(Metal.values().length, r.toArray().length);
        assertEquals(4, new Reserves(r.toArray()).get(Metal.IRON));
        assertEquals(0, new Reserves(null).get(Metal.ATIUM));
    }

    @Test void mistbornMaskCoversEveryMetal() {
        int m = Metal.mistbornMask();
        for (Metal x : Metal.values()) assertNotEquals(0, m & x.bit());
        assertEquals(Metal.STEEL, Metal.parse(" steel "));
        assertNull(Metal.parse("mithril"));
    }
}
