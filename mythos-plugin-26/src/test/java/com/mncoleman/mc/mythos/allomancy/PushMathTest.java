package com.mncoleman.mc.mythos.allomancy;

import com.mncoleman.mc.mythos.allomancy.PushMath.Mover;
import com.mncoleman.mc.mythos.allomancy.PushMath.Vec;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

class PushMathTest {
    private static final double E = 1e-9;

    @Test void anchoredAlwaysMovesThePlayer() {
        assertEquals(Mover.PLAYER, PushMath.decide(true, 10, 0));
    }

    @Test void lighterSideMoves() {
        assertEquals(Mover.TARGET, PushMath.decide(false, 1, 0));    // coin
        assertEquals(Mover.PLAYER, PushMath.decide(false, 1, 5));    // mob in full iron
        assertEquals(Mover.BOTH, PushMath.decide(false, 3, 3.5));    // close weights
    }

    @Test void pushPointsAwayPullPointsToward() {
        Vec p = new Vec(0, 0, 0), t = new Vec(10, 0, 0);
        assertEquals(1, PushMath.forceOnTarget(p, t, true).x(), E);
        assertEquals(-1, PushMath.forceOnTarget(p, t, false).x(), E);
        assertEquals(-1, PushMath.forceOnPlayer(p, t, true).x(), E);
        assertEquals(1, PushMath.forceOnPlayer(p, t, false).x(), E);
    }

    @Test void coinUnderfootIsPinnedSoPushLaunchesPlayerUp() {
        Vec player = new Vec(0, 65, 0), coin = new Vec(0.2, 64, 0.1);
        Vec onCoin = PushMath.forceOnTarget(player, coin, true);
        assertTrue(PushMath.pinned(true, onCoin));
        assertFalse(PushMath.pinned(false, onCoin));                 // mid-air coin just flies
        Vec onPlayer = PushMath.forceOnPlayer(player, coin, true);
        assertTrue(onPlayer.y() > 0.9);
    }

    @Test void pullingAGroundedCoinUpwardIsNotPinned() {
        Vec player = new Vec(0, 70, 0), coin = new Vec(0, 64, 1);
        assertFalse(PushMath.pinned(true, PushMath.forceOnTarget(player, coin, false)));
    }

    @Test void strengthFallsOffToHalfAndFlareBoosts() {
        assertEquals(2.0, PushMath.strength(2, 0, 20, false, 1.5), E);
        assertEquals(1.0, PushMath.strength(2, 20, 20, false, 1.5), E);
        assertEquals(1.0, PushMath.strength(2, 99, 20, false, 1.5), E);
        assertEquals(3.0, PushMath.strength(2, 0, 20, true, 1.5), E);
    }

    @Test void velocityIsClamped() {
        Vec v = PushMath.applyImpulse(new Vec(0, 0, 0), new Vec(0, 1, 0), 10, 2.5);
        assertEquals(2.5, v.length(), E);
    }

    @Test void fallingVelocityIsCancelledBeforeAnUpwardImpulse() {
        Vec v = PushMath.applyImpulse(new Vec(0.3, -1.5, 0), new Vec(0, 1, 0), 1.2, 3);
        assertEquals(1.2, v.y(), E);
        assertEquals(0.3, v.x(), E);
    }

    @Test void sameDirectionVelocityStacks() {
        Vec v = PushMath.applyImpulse(new Vec(0, 0.5, 0), new Vec(0, 1, 0), 1, 3);
        assertEquals(1.5, v.y(), E);
    }

    @Test void angles() {
        assertEquals(0, PushMath.angleDeg(new Vec(1, 0, 0), new Vec(5, 0, 0)), 1e-6);
        assertEquals(90, PushMath.angleDeg(new Vec(1, 0, 0), new Vec(0, 0, 3)), 1e-6);
        assertEquals(180, PushMath.angleDeg(new Vec(1, 0, 0), new Vec(-1, 0, 0)), 1e-6);
    }
}
