package com.mncoleman.mc.mythos;

import com.mncoleman.mc.mythos.allomancy.Metal;
import org.junit.jupiter.api.Test;

import java.util.HashSet;
import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

class RecipeBookTest {
    @Test void keysAreUnique() {
        Set<String> seen = new HashSet<>();
        for (RecipeBook.Spec s : RecipeBook.ALL) assertTrue(seen.add(s.key()), "duplicate key " + s.key());
    }

    @Test void noTwoShapelessRecipesShareAnIngredientMultiset() {
        Set<Map<String, Integer>> seen = new HashSet<>();
        for (RecipeBook.Spec s : RecipeBook.ALL) {
            if (s.shaped()) continue;
            assertTrue(seen.add(s.ingredientCounts()), "ambiguous shapeless recipe " + s.key());
        }
    }

    @Test void recipesFitTheCraftingGrid() {
        for (RecipeBook.Spec s : RecipeBook.ALL) {
            int n = s.ingredientCounts().values().stream().mapToInt(Integer::intValue).sum();
            assertTrue(n >= 1 && n <= 9, s.key());
            if (s.shaped()) {
                assertTrue(s.shape().length <= 3, s.key());
                for (String row : s.shape()) {
                    assertTrue(row.length() <= 3, s.key());
                    for (char c : row.toCharArray()) if (c != ' ') assertNotNull(s.keys().get(c), s.key() + " key " + c);
                }
            }
            assertTrue(s.amount() >= 1, s.key());
        }
    }

    @Test void everyMetalButAtiumHasAVialRecipe() {
        for (Metal m : Metal.values()) {
            boolean has = !RecipeBook.forResult("vial_" + m.id()).isEmpty();
            assertEquals(m != Metal.ATIUM, has, m.id());
        }
    }

    @Test void describes() {
        assertEquals("Glass Bottle + 4 Iron Nugget", RecipeBook.forResult("vial_iron").get(0).describeIngredients());
        assertEquals("Coal or Charcoal", RecipeBook.pretty("COAL|CHARCOAL"));
    }
}
