package com.mncoleman.mc.mythos;

import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.inventory.PrepareItemCraftEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.Recipe;
import org.bukkit.inventory.RecipeChoice;
import org.bukkit.inventory.ShapedRecipe;
import org.bukkit.inventory.ShapelessRecipe;
import org.bukkit.plugin.Plugin;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * Registers the recipes in {@link RecipeBook}, and stops Mythos items from
 * being used up as plain vanilla ingredients (a Clip is not an iron nugget for
 * crafting, a vial is not a water bottle).
 */
public final class Recipes implements Listener {
    private final Plugin plugin;
    private final Items items;
    private final List<NamespacedKey> registered = new ArrayList<>();

    public Recipes(Plugin plugin, Items items) {
        this.plugin = plugin;
        this.items = items;
    }

    public List<NamespacedKey> keys() { return registered; }

    public int registerAll() {
        registered.clear();                                          // also run on reload, for new item names
        for (RecipeBook.Spec s : RecipeBook.ALL) {
            NamespacedKey key = new NamespacedKey(plugin, s.key());
            ItemStack result = items.create(s.resultId(), s.amount());
            if (result == null) { plugin.getLogger().warning("Recipe " + s.key() + ": unknown result " + s.resultId()); continue; }
            result.setAmount(s.amount());
            Recipe r;
            try {
                if (s.shaped()) {
                    ShapedRecipe sr = new ShapedRecipe(key, result);
                    sr.shape(s.shape());
                    for (Map.Entry<Character, String> e : s.keys().entrySet()) sr.setIngredient(e.getKey(), choice(e.getValue()));
                    r = sr;
                } else {
                    ShapelessRecipe sr = new ShapelessRecipe(key, result);
                    for (String ing : s.shapeless()) sr.addIngredient(choice(ing));
                    r = sr;
                }
            } catch (IllegalArgumentException ex) {
                plugin.getLogger().warning("Recipe " + s.key() + " skipped: " + ex.getMessage());
                continue;
            }
            Bukkit.removeRecipe(key, false);
            if (Bukkit.addRecipe(r, false)) registered.add(key);
            else plugin.getLogger().warning("Recipe " + s.key() + " was refused by the server");
        }
        Bukkit.updateRecipes();
        return registered.size();
    }

    public void unregisterAll() {
        for (NamespacedKey k : registered) Bukkit.removeRecipe(k, false);
        registered.clear();
        Bukkit.updateRecipes();
    }

    private static RecipeChoice choice(String token) {
        List<Material> mats = new ArrayList<>();
        for (String name : token.split("\\|")) {
            Material m = Material.matchMaterial(name);
            if (m == null) throw new IllegalArgumentException("unknown material " + name);
            mats.add(m);
        }
        return new RecipeChoice.MaterialChoice(mats);
    }

    /** Mythos items never count as ingredients (our own recipes take plain materials only). */
    @EventHandler
    public void onPrepare(PrepareItemCraftEvent e) {
        for (ItemStack it : e.getInventory().getMatrix()) {
            if (items.idOf(it) != null) { e.getInventory().setResult(null); return; }
        }
    }
}
