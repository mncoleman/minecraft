package com.mncoleman.mc.mythos;

import com.mncoleman.mc.mythos.allomancy.AllomancyCommands;
import com.mncoleman.mc.mythos.allomancy.AllomancyEngine;
import com.mncoleman.mc.mythos.allomancy.Allomancers;
import com.mncoleman.mc.mythos.allomancy.BurnMenu;
import com.mncoleman.mc.mythos.lotr.LotrCommands;
import com.mncoleman.mc.mythos.lotr.LotrEngine;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Bukkit;
import org.bukkit.NamespacedKey;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.command.PluginCommand;
import org.bukkit.command.TabExecutor;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.inventory.ItemStack;
import org.bukkit.plugin.java.JavaPlugin;

import java.util.ArrayList;
import java.util.List;

/**
 * Mythos: Mistborn Allomancy and Lord of the Rings artefacts, server-side
 * only, for vanilla (Eaglercraft browser) clients.
 */
public final class MythosPlugin extends JavaPlugin implements Listener {
    private Settings settings;
    private Items items;
    private Recipes recipes;
    private final ActionBars bars = new ActionBars();
    private Allomancers allomancers;
    private AllomancyEngine allomancy;
    private BurnMenu burnMenu;
    private LotrEngine lotr;

    public Settings settings() { return settings; }
    public Items items() { return items; }
    public ActionBars bars() { return bars; }
    public Allomancers allomancers() { return allomancers; }
    public AllomancyEngine allomancy() { return allomancy; }
    public BurnMenu burnMenu() { return burnMenu; }
    public LotrEngine lotr() { return lotr; }

    @Override
    public void onEnable() {
        saveDefaultConfig();
        settings = new Settings(getConfig(), getLogger());
        items = new Items(this, this::settings);
        List<String> broken = buildEveryItem();
        if (!broken.isEmpty()) getLogger().severe("Items failed to build: " + broken);

        recipes = new Recipes(this, items);
        int recipeCount = recipes.registerAll();

        allomancers = new Allomancers(this);
        allomancy = new AllomancyEngine(this);
        burnMenu = new BurnMenu(this);
        lotr = new LotrEngine(this);

        var pm = getServer().getPluginManager();
        pm.registerEvents(recipes, this);
        pm.registerEvents(allomancy, this);
        pm.registerEvents(lotr, this);
        pm.registerEvents(this, this);

        AllomancyCommands ac = new AllomancyCommands(this);
        bind("allomancy", ac);
        bind("burn", ac);
        bind("lotr", new LotrCommands(this));

        // One task a second for burning, effects and artefacts; an 8-tick task for the steel/iron lines only.
        getServer().getScheduler().runTaskTimer(this, this::secondTick, 20L, 20L);
        getServer().getScheduler().runTaskTimer(this, () -> allomancy.sightTick(getServer().getCurrentTick()), 8L, 8L);

        getLogger().info("Mythos enabled: " + items.all().size() + " items, " + recipeCount + "/" + RecipeBook.ALL.size()
            + " recipes, " + settings.metalBlocks.size() + " metal block types, allomancy worlds: "
            + (settings.worlds.isEmpty() ? "all" : settings.worlds));
    }

    @Override
    public void onDisable() {
        if (lotr != null) lotr.restoreAll();
        if (recipes != null) recipes.unregisterAll();
    }

    private void bind(String name, TabExecutor ex) {
        PluginCommand c = getCommand(name);
        if (c == null) { getLogger().severe("Command missing from plugin.yml: " + name); return; }
        c.setExecutor(ex);
        c.setTabCompleter(ex);
    }

    private void secondTick() {
        allomancy.tick();
        lotr.tick();
        for (Player p : getServer().getOnlinePlayers()) bars.flush(p);
    }

    /** Builds every item once, so a bad component shows up in the enable log rather than on first use. */
    private List<String> buildEveryItem() {
        List<String> broken = new ArrayList<>();
        for (Items.Def d : items.all().values()) {
            try {
                ItemStack it = d.factory().get();
                if (!d.id().equals(items.idOf(it))) broken.add(d.id() + " (untagged)");
            } catch (RuntimeException ex) {
                broken.add(d.id() + " (" + ex + ")");
            }
        }
        return broken;
    }

    /** A right-click on a chest, door, button... that should open or press it instead of using our item. */
    public static boolean usesBlock(org.bukkit.event.player.PlayerInteractEvent e) {
        return e.getAction() == org.bukkit.event.block.Action.RIGHT_CLICK_BLOCK && e.getClickedBlock() != null
            && !e.getPlayer().isSneaking() && e.getClickedBlock().getType().isInteractable();
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent e) { bars.forget(e.getPlayer().getUniqueId()); }

    // ------------------------------------------------------------ /mythos

    @Override
    public boolean onCommand(CommandSender s, Command cmd, String label, String[] a) {
        if (!Commands.admin(s)) return true;
        String sub = a.length == 0 ? "selftest" : a[0].toLowerCase(java.util.Locale.ROOT);
        switch (sub) {
            case "reload" -> {
                reloadConfig();
                settings = new Settings(getConfig(), getLogger());
                s.sendMessage(Component.text("Mythos config reloaded.", NamedTextColor.GREEN));
            }
            case "selftest" -> selftest(s);
            default -> s.sendMessage("Usage: /mythos selftest | reload");
        }
        return true;
    }

    @Override
    public List<String> onTabComplete(CommandSender s, Command cmd, String label, String[] a) {
        return a.length == 1 && s.hasPermission("mythos.admin") ? Commands.filter(List.of("selftest", "reload"), a[0]) : List.of();
    }

    private void selftest(CommandSender s) {
        List<String> broken = buildEveryItem();
        List<String> missing = new ArrayList<>();
        for (RecipeBook.Spec r : RecipeBook.ALL) if (Bukkit.getRecipe(new NamespacedKey(this, r.key())) == null) missing.add(r.key());
        List<String> cmds = new ArrayList<>();
        for (String c : List.of("allomancy", "burn", "lotr", "mythos")) {
            PluginCommand pc = getCommand(c);
            if (pc == null || pc.getExecutor() == null) cmds.add(c);
        }
        boolean ok = broken.isEmpty() && missing.isEmpty() && cmds.isEmpty();
        s.sendMessage(Component.text("Mythos selftest: " + (ok ? "OK" : "FAILED") + " - items " + (items.all().size() - broken.size()) + "/" + items.all().size()
            + ", recipes " + (RecipeBook.ALL.size() - missing.size()) + "/" + RecipeBook.ALL.size()
            + ", commands " + (4 - cmds.size()) + "/4"
            + (broken.isEmpty() ? "" : ", broken items " + broken)
            + (missing.isEmpty() ? "" : ", missing recipes " + missing)
            + (cmds.isEmpty() ? "" : ", unbound commands " + cmds), ok ? NamedTextColor.GREEN : NamedTextColor.RED));
    }
}
