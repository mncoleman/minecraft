package com.mncoleman.mc.mythos.works;

import com.mncoleman.mc.mythos.RecipeBook;
import org.bukkit.block.BlockFace;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

class DrillLogicTest {
    @Test void risingEdgeFiresOnce() {
        DrillLogic.State s = new DrillLogic.State();
        assertTrue(DrillLogic.tick(s, true, 100, 4, 0));
        for (long t = 101; t < 200; t++) assertFalse(DrillLogic.tick(s, true, t, 4, 0), "held power with repeat off, t=" + t);
    }

    @Test void neverFasterThanFourTicks() {
        DrillLogic.State s = new DrillLogic.State();
        int fired = 0;
        for (long t = 0; t < 400; t++) if (DrillLogic.tick(s, t % 2 == 0, t, 1, 1)) fired++; // a fast clock, config asking for 1
        assertEquals(100, fired);
    }

    @Test void shortPulseDuringCooldownIsNotLost() {
        DrillLogic.State s = new DrillLogic.State();
        assertTrue(DrillLogic.tick(s, true, 0, 4, 0));
        assertFalse(DrillLogic.tick(s, false, 1, 4, 0));
        assertFalse(DrillLogic.tick(s, true, 2, 4, 0));   // observer pulse inside the cooldown
        assertFalse(DrillLogic.tick(s, false, 3, 4, 0));
        assertTrue(DrillLogic.tick(s, false, 4, 4, 0));   // fired once the cooldown ends
        assertFalse(DrillLogic.tick(s, false, 9, 4, 0));
    }

    @Test void heldPowerRepeats() {
        DrillLogic.State s = new DrillLogic.State();
        int fired = 0;
        for (long t = 0; t < 200; t++) if (DrillLogic.tick(s, true, t, 4, 10)) fired++;
        assertEquals(20, fired);
        assertFalse(DrillLogic.tick(s, false, 300, 4, 10));
    }

    @Test void outputsBehindThenBelowAndNeverTheFace() {
        List<BlockFace> o = DrillLogic.outputOrder(BlockFace.NORTH);
        assertEquals(BlockFace.SOUTH, o.get(0));
        assertEquals(BlockFace.DOWN, o.get(1));
        assertFalse(o.contains(BlockFace.NORTH));
        assertEquals(5, o.size());
        List<BlockFace> down = DrillLogic.outputOrder(BlockFace.DOWN);
        assertEquals(BlockFace.UP, down.get(0));
        assertFalse(down.contains(BlockFace.DOWN));
        assertEquals(5, down.size());
    }

    @Test void whitelistAndHardGuards() {
        Set<String> wl = Set.of("COBBLESTONE", "BASALT", "BEDROCK", "OBSIDIAN");
        assertTrue(DrillLogic.mineable("cobblestone", wl));
        assertTrue(DrillLogic.mineable("BASALT", wl));
        assertFalse(DrillLogic.mineable("STONE_BRICKS", wl));
        assertFalse(DrillLogic.mineable("BEDROCK", wl));
        assertFalse(DrillLogic.mineable("OBSIDIAN", wl));
        assertFalse(DrillLogic.mineable("CHEST", wl));
    }

    @Test void fullOutputsWaitInsteadOfSpilling() {
        assertEquals(DrillLogic.Plan.DROP_AT_FACE, DrillLogic.outputPlan(false, false));
        assertEquals(DrillLogic.Plan.TO_CONTAINERS, DrillLogic.outputPlan(true, true));
        assertEquals(DrillLogic.Plan.WAIT, DrillLogic.outputPlan(true, false));
    }

    @Test void hasARecipe() {
        assertEquals(1, RecipeBook.forResult(AutoDrills.ITEM_ID).size());
        assertTrue(RecipeBook.forResult(AutoDrills.ITEM_ID).get(0).describeIngredients().contains("Diamond Pickaxe"));
    }
}
