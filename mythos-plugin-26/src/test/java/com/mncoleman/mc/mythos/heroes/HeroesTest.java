package com.mncoleman.mc.mythos.heroes;

import org.joml.Vector3f;
import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;

import static org.junit.jupiter.api.Assertions.*;

class HeroesTest {
    private static Vector3f fly(Vector3f keys, float pitch, boolean sprint, boolean air) {
        Vector3f v = new Vector3f();
        for (int i = 0; i < 200; i++) FlightMath.steer(v, keys, pitch, sprint, air);
        return v;
    }

    @Test void levelFlightHoldsItsHeight() {
        Vector3f v = fly(new Vector3f(0, 0, 1), 0, false, true);
        assertEquals(0, v.y, 1e-4); assertEquals(FlightMath.CRUISE, v.z, 1e-3);
    }

    @Test void lookingUpClimbsAndDownDives() {
        assertTrue(fly(new Vector3f(0, 0, 1), -40, false, true).y > .4);
        assertTrue(fly(new Vector3f(0, 0, 1), 40, false, true).y < -.4);
    }

    @Test void everySeatIsInsideTheJet() {
        for (int i = 1; i <= Dropships.SEATS; i++) { Vector3f v = Dropships.seatSpot(Dropships.BAY + i); assertEquals(1.19, Math.abs(v.x), .01); assertTrue(v.z < 2 && v.z > -3); }
        assertTrue(FlightMath.atNose(0, Dropships.seatSpot(Dropships.PILOT).z, 0));
    }

    @Test void sprintIsFasterAndTaxiingIsSlow() {
        assertEquals(FlightMath.FULL, fly(new Vector3f(0, 0, 1), 0, true, true).z, 1e-3);
        assertEquals(FlightMath.TAXI, fly(new Vector3f(0, 0, 1), 0, true, false).z, 1e-3);
    }

    @Test void jumpLiftsOffTheGroundAndLettingGoHovers() {
        Vector3f v = fly(new Vector3f(0, 1, 0), 0, false, false);
        assertEquals(FlightMath.LIFT, v.y, 1e-3);
        for (int i = 0; i < 200; i++) FlightMath.steer(v, new Vector3f(), 0, false, true);
        assertEquals(new Vector3f(), v);
    }

    @Test void theNoseIsAheadWhicheverWayTheJetFaces() {
        assertTrue(FlightMath.atNose(2, 5, 0));             // yaw 0 faces south (+z)
        assertTrue(FlightMath.atNose(-5, 2, 90));           // west
        assertTrue(FlightMath.atNose(0, -5, 180));
        assertTrue(FlightMath.atNose(5, 0, -90));
        assertFalse(FlightMath.atNose(3, 1.5, 0));          // beside the front bay seats
        assertFalse(FlightMath.atNose(0, -7, 0));           // behind the ramp
        assertFalse(FlightMath.atNose(5, 0, 90));
    }

    @Test void theJetpackLiftsAndDriftsWhereYouWalk() {
        var up = FlightMath.lift(0, false, false, false, false, 0);
        assertEquals(0, up.getX(), 1e-9); assertEquals(0, up.getZ(), 1e-9); assertTrue(up.getY() > 0);
        assertEquals(.65, FlightMath.lift(0, false, false, false, false, 60_000).getY(), 1e-9);
        assertTrue(FlightMath.lift(0, true, false, false, false, 0).getZ() > .4);         // yaw 0 faces south (+z)
        assertTrue(FlightMath.lift(0, false, false, true, false, 0).getX() > .4);         // and east is on the left
        assertTrue(FlightMath.lift(90, true, false, false, false, 0).getX() < -.4);
        assertEquals(.5, Math.hypot(FlightMath.lift(30, true, false, true, false, 0).getX(), FlightMath.lift(30, true, false, true, false, 0).getZ()), 1e-9);
    }

    @Test void theWingsCruiseAtASteadySpeed() {
        var look = new org.bukkit.util.Vector(0, 0, 1); var v = new org.bukkit.util.Vector();
        for (int i = 0; i < 200; i++) v = FlightMath.cruise(v, look);
        assertEquals(1.7, v.length(), 1e-3);
    }

    @Test void theRemoverFindsWhatYouPointAt() {
        var eye = new org.bukkit.util.Vector(0, 0, 0); var south = new org.bukkit.util.Vector(0, 0, 1);
        assertEquals(40, FlightMath.pointedAt(eye, south, new org.bukkit.util.Vector(3, 2, 40), 5), 1e-9);
        assertEquals(-1, FlightMath.pointedAt(eye, south, new org.bukkit.util.Vector(9, 0, 40), 5));      // beside it
        assertEquals(-1, FlightMath.pointedAt(eye, south, new org.bukkit.util.Vector(0, 0, -40), 5));     // behind you
        assertEquals(0, FlightMath.pointedAt(eye, south, new org.bukkit.util.Vector(0, 2, -2), 5));       // standing in it
    }

    @Test void namesReadAsIds() throws Exception {
        var slug = com.mncoleman.mc.mythos.Items.class.getDeclaredMethod("slug", String.class); slug.setAccessible(true);
        assertEquals("captain_americas_shield", slug.invoke(null, "Captain America's Shield"));
        assertEquals("palantir", slug.invoke(null, "Palant\u00edr"));
        assertEquals("ant_man_suit", slug.invoke(null, "Ant-Man Suit"));
    }

    @Test void antManReachesEverySizeWithinASecond() {
        for (double[] way : new double[][]{{1, HeroGear.TINY}, {1, HeroGear.GIANT}, {HeroGear.TINY, 1}, {HeroGear.GIANT, 1}}) {
            double s = way[0];
            for (int i = 0; i < 10; i++) s = FlightMath.resize(s, way[1]);     // every other tick
            assertEquals(way[1], s, 1e-9);
        }
        assertEquals(20, 1.8 * HeroGear.GIANT, .1);
    }

    @Test void aSuitCountsOnlyWhole() {
        assertEquals(Suit.TEMPEST, Suit.worn("tempest_helmet", "tempest_chestplate", "tempest_leggings", "tempest_boots"));
        assertNull(Suit.worn("tempest_helmet", "tempest_chestplate", "tempest_leggings", "gecko_boots"));
        assertNull(Suit.worn("tempest_helmet", null, null, null));
    }

    /** Every item model and worn texture the plugin names is in the pack folder. */
    @Test void thePackHasTheArt() {
        Path a = Path.of("pack/assets/mythos");
        for (String id : new String[]{"kestrel", "stormmaul", "comet_shield", "grapple", "missile"}) assertTrue(Files.exists(a.resolve("items/" + id + ".json")), id);
        for (Suit s : Suit.values()) {
            assertTrue(Files.exists(a.resolve("items/" + s.caseId() + ".json")), s.id);
            assertTrue(Files.exists(a.resolve("equipment/" + s.id + ".json")), s.id);
            for (String layer : new String[]{"humanoid", "humanoid_leggings"}) assertTrue(Files.exists(a.resolve("textures/entity/equipment/" + layer + "/" + s.id + ".png")), s.id + layer);
            for (int i = 0; i < 4; i++) assertTrue(Files.exists(a.resolve("items/" + s.piece(i) + ".json")), s.piece(i));
        }
    }

    @Test void theForceReachesAheadAndCarriesGently() {
        var look = new org.bukkit.util.Vector(0, 0, 1);
        assertTrue(Force.inCone(look, new org.bukkit.util.Vector(1, 0, 8), 12));
        assertFalse(Force.inCone(look, new org.bukkit.util.Vector(0, 0, -5), 12));
        assertFalse(Force.inCone(look, new org.bukkit.util.Vector(0, 0, 13), 12));
        assertEquals(0, Force.carry(look, look).length(), 1e-9);
        assertEquals(1.3, Force.carry(look, new org.bukkit.util.Vector(0, 40, 0)).length(), 1e-9);
    }

    @Test void fightersTurnTheShortWayRound() {
        assertEquals(176, Fighters.toward(170, -170, 6), 1e-3);
        assertEquals(-176, Fighters.toward(-170, 170, 6), 1e-3);
        assertEquals(12, Fighters.toward(10, 12, 6), 1e-3);
    }

    @Test void theBurstThrowsAwayFromYouAndUp() {
        var o = new org.bukkit.util.Vector();
        var v = FlightMath.shove(o, new org.bukkit.util.Vector(-3, 2, 0), 0);
        assertTrue(v.getX() < -1 && v.getY() > .4); assertEquals(0, v.getZ(), 1e-9);
        assertTrue(FlightMath.shove(o, o, 0).getZ() > 1);                    // right on top of you: where you look
    }

    @Test void theWebFlingsYouOnAndUp() {
        var v = HeroGear.flung(new org.bukkit.util.Vector(1, 0, 0));
        assertTrue(v.getX() > 1.5 && v.getY() > .9);
        assertTrue(HeroGear.flung(new org.bukkit.util.Vector(0, -1, 0)).getY() > .9);
    }
}
