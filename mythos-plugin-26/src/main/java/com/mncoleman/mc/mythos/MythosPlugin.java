package com.mncoleman.mc.mythos;

import com.mncoleman.mc.mythos.allomancy.AllomancyCommands;
import com.mncoleman.mc.mythos.allomancy.AllomancyEngine;
import com.mncoleman.mc.mythos.allomancy.Allomancers;
import com.mncoleman.mc.mythos.allomancy.BurnMenu;
import com.mncoleman.mc.mythos.lotr.LotrCommands;
import com.mncoleman.mc.mythos.lotr.LotrEngine;
import com.mncoleman.mc.mythos.works.AutoDrills;
import com.mncoleman.mc.mythos.works.DrillLogic;
import com.mncoleman.mc.mythos.works.Lifts;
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
    private AutoDrills drills;
    private Lifts lifts;
    private com.mncoleman.mc.mythos.beasts.Dragons dragons;
    private com.mncoleman.mc.mythos.heroes.Dropships dropships;
    private com.mncoleman.mc.mythos.heroes.HeroGear heroes;
    private com.mncoleman.mc.mythos.heroes.Force force;
    private com.mncoleman.mc.mythos.heroes.Fighters fighters;

    public Settings settings() { return settings; }
    public Items items() { return items; }
    public ActionBars bars() { return bars; }
    public Allomancers allomancers() { return allomancers; }
    public AllomancyEngine allomancy() { return allomancy; }
    public BurnMenu burnMenu() { return burnMenu; }
    public LotrEngine lotr() { return lotr; }
    public AutoDrills drills() { return drills; }
    /** Null when BetterModel isn't installed. */
    public com.mncoleman.mc.mythos.heroes.Dropships dropships() { return dropships; }
    public com.mncoleman.mc.mythos.heroes.HeroGear heroes() { return heroes; }
    public com.mncoleman.mc.mythos.heroes.Force force() { return force; }
    public com.mncoleman.mc.mythos.heroes.Fighters fighters() { return fighters; }
    /** The Quinjet or starfighter an entity belongs to, or null. */
    public org.bukkit.entity.Entity vehicleOf(org.bukkit.entity.Entity e) {
        var ship = fighters == null ? null : fighters.shipOf(e);
        return ship != null || dropships == null ? ship : dropships.jetOf(e);
    }
    /** Weapons on vehicles; false if this isn't one. */
    public boolean hurtVehicle(org.bukkit.entity.Entity e, double by) {
        var v = vehicleOf(e);
        if (v == null) return false;
        if (v instanceof org.bukkit.entity.Sniffer jet) dropships.hurt(jet, by); else fighters.hurt(v, by);
        return true;
    }

    /** Null when all is well. */
    private String loadNames() {
        try { items.loadNames(new java.io.File(getDataFolder(), "names.yml")); return null; }
        catch (java.io.IOException e) { getLogger().warning("names.yml: " + e.getMessage()); return "names.yml: " + e.getMessage(); }
    }

    @org.bukkit.event.EventHandler
    public void onJoinNames(org.bukkit.event.player.PlayerJoinEvent e) { items.refresh(e.getPlayer().getInventory()); items.refresh(e.getPlayer().getEnderChest()); }

    @Override
    public void onEnable() {
        saveDefaultConfig();
        settings = new Settings(getConfig(), getLogger());
        items = new Items(this, this::settings);
        loadNames();
        List<String> broken = buildEveryItem();
        if (!broken.isEmpty()) getLogger().severe("Items failed to build: " + broken);

        recipes = new Recipes(this, items);
        int recipeCount = recipes.registerAll();

        allomancers = new Allomancers(this);
        allomancy = new AllomancyEngine(this);
        burnMenu = new BurnMenu(this);
        lotr = new LotrEngine(this);
        drills = new AutoDrills(this);
        lifts = new Lifts(this);

        var pm = getServer().getPluginManager();
        pm.registerEvents(recipes, this);
        pm.registerEvents(allomancy, this);
        pm.registerEvents(lotr, this);
        pm.registerEvents(drills, this);
        pm.registerEvents(lifts, this);
        pm.registerEvents(new com.mncoleman.mc.mythos.works.Portals(this), this);
        if (getServer().getPluginManager().isPluginEnabled("BetterModel")) {      // Shadewing needs BetterModel's models
            dragons = new com.mncoleman.mc.mythos.beasts.Dragons(this);
            pm.registerEvents(dragons, this);
            kr.toxicity.model.api.bukkit.BetterModelBukkit.platform().eventBus().subscribe(this, kr.toxicity.model.api.event.MountModelEvent.class, dragons::onMount);
            getServer().getScheduler().runTaskTimer(this, () -> dragons.tick(), 20L, 2L);
            PluginCommand dc = getCommand("dragon");
            if (dc != null) {
                dc.setExecutor((s, c, l, a) -> {
                    if (s instanceof Player p) dragons.command(p, a.length == 0 ? "help" : a[0].toLowerCase(java.util.Locale.ROOT));
                    else s.sendMessage("Players only.");
                    return true;
                });
                dc.setTabCompleter((s, c, l, a) -> a.length == 1 ? Commands.filter(List.of("beckon", "sit", "stand", "help"), a[0]) : List.of());
            }
            dropships = new com.mncoleman.mc.mythos.heroes.Dropships(this);
            pm.registerEvents(dropships, this);
            getServer().getScheduler().runTaskTimer(this, () -> dropships.tick(), 20L, 2L);
            getServer().getScheduler().runTaskTimer(this, () -> dropships.drive(), 20L, 1L);
        } else getLogger().warning("BetterModel isn't installed: no dragons, no jet.");
        PluginCommand qc = getCommand("jet");
        if (qc != null) {
            qc.setExecutor((s, c, l, a) -> {
                if (s instanceof Player p && dropships != null) dropships.command(p, a.length == 0 ? "help" : a[0].toLowerCase(java.util.Locale.ROOT));
                else s.sendMessage(dropships == null ? "The jet needs BetterModel." : "Players only.");
                return true;
            });
            qc.setTabCompleter((s, c, l, a) -> a.length == 1 ? Commands.filter(List.of("ramp", "hover", "cloak", "pack", "help"), a[0]) : List.of());
        }
        heroes = new com.mncoleman.mc.mythos.heroes.HeroGear(this);
        pm.registerEvents(heroes, this);
        getServer().getScheduler().runTaskTimer(this, () -> heroes.tick(), 20L, 2L);
        force = new com.mncoleman.mc.mythos.heroes.Force(this);
        pm.registerEvents(force, this);
        getServer().getScheduler().runTaskTimer(this, () -> force.tick(), 20L, 1L);
        fighters = new com.mncoleman.mc.mythos.heroes.Fighters(this);
        pm.registerEvents(fighters, this);
        getServer().getScheduler().runTaskTimer(this, () -> fighters.tick(), 20L, 1L);
        PluginCommand sc = getCommand("hammer");
        if (sc != null) sc.setExecutor((s, c, l, a) -> { if (s instanceof Player p) heroes.summon(p); else s.sendMessage("Players only."); return true; });
        drills.scanLoaded();
        pm.registerEvents(this, this);

        AllomancyCommands ac = new AllomancyCommands(this);
        bind("allomancy", ac);
        bind("burn", ac);
        bind("lotr", new LotrCommands(this));
        bind("lift", lifts);

        // One task a second for burning, effects and artefacts; an 8-tick task for the steel/iron lines only.
        getServer().getScheduler().runTaskTimer(this, this::secondTick, 20L, 20L);
        getServer().getScheduler().runTaskTimer(this, () -> allomancy.sightTick(getServer().getCurrentTick()), 8L, 8L);
        getServer().getScheduler().runTaskTimer(this, () -> lotr.phialTick(), 4L, 4L);
        // Auto-Drills: a cheap per-tick power check over the drills in loaded chunks.
        getServer().getScheduler().runTaskTimer(this, () -> drills.tick(getServer().getCurrentTick()), 1L, 1L);
        // Lifts: settle cars once the worlds are up, then step them every tick.
        getServer().getScheduler().runTaskLater(this, lifts::settle, 40L);
        getServer().getScheduler().runTaskTimer(this, () -> lifts.tick(getServer().getCurrentTick()), 41L, 1L);

        getLogger().info("Mythos enabled: " + items.all().size() + " items, " + recipeCount + "/" + RecipeBook.ALL.size()
            + " recipes, " + settings.metalBlocks.size() + " metal block types, allomancy worlds: "
            + (settings.worlds.isEmpty() ? "all" : settings.worlds) + ", auto-drills loaded: " + drills.count() + ", lifts: " + lifts.count());
    }

    @Override
    public void onDisable() {
        if (lotr != null) stop(lotr::restoreAll);
        if (dragons != null) stop(dragons::shutdown);
        if (dropships != null) stop(dropships::shutdown);
        if (heroes != null) stop(heroes::shutdown);
        if (force != null) stop(force::shutdown);
        if (fighters != null) stop(fighters::shutdown);
        if (lifts != null) stop(lifts::parkAll);
        if (recipes != null) stop(recipes::unregisterAll);
    }

    /** One part failing to stop must not keep the others from cleaning up. */
    private void stop(Runnable part) {
        try { part.run(); } catch (RuntimeException ex) { getLogger().log(java.util.logging.Level.WARNING, "While stopping", ex); }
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
        heroes.second();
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
                String bad = loadNames();
                if (bad != null) { s.sendMessage(Component.text(bad, NamedTextColor.RED)); return true; }
                recipes.registerAll();
                for (Player p : getServer().getOnlinePlayers()) { items.refresh(p.getInventory()); items.refresh(p.getEnderChest()); }
                s.sendMessage(Component.text("Mythos config reloaded.", NamedTextColor.GREEN));
            }
            case "selftest" -> selftest(s);
            case "give" -> {
                if (a.length < 2 || items.resolve(a[1]) == null) {
                    s.sendMessage(Component.text("Usage: /mythos give <item> [player] [amount]. Items: " + String.join(", ", items.typed()), NamedTextColor.RED));
                } else Commands.give(this, s, items.resolve(a[1]), a.length >= 3 ? a[2] : null, a.length >= 4 ? a[3] : "1");
            }
            case "key" -> {                                                       // /mythos key <player> c, from the panel
                Player who = a.length >= 3 ? getServer().getPlayerExact(a[1]) : null;
                if (who != null && dropships != null && a[2].equals("c")) dropships.cloakKey(who);
            }
            case "portals" -> s.sendMessage("portals: OK");                      // the panel asks before it places one that leads to another world
            case "drill" -> drillCommand(s, a);
            case "dragon" -> {
                if (a.length >= 2 && a[1].equalsIgnoreCase("beckon")) {               // /mythos dragon beckon [player]
                    Player who = a.length >= 3 ? getServer().getPlayerExact(a[2]) : (s instanceof Player pl ? pl : null);
                    if (dragons == null) s.sendMessage(Component.text("Dragons need BetterModel.", NamedTextColor.RED));
                    else if (who == null) s.sendMessage(Component.text("Usage: /mythos dragon beckon [online player]", NamedTextColor.RED));
                    else s.sendMessage(Component.text(who.getName() + ": " + dragons.beckon(who) + " dragon(s) called.", NamedTextColor.GREEN));
                    return true;
                }
                Player target = a.length >= 2 ? getServer().getPlayerExact(a[1]) : (s instanceof Player pl ? pl : null);
                var kind = com.mncoleman.mc.mythos.beasts.Dragons.Kind.of(a.length >= 3 ? a[2] : "shadewing");
                if (dragons == null) s.sendMessage(Component.text("Dragons need BetterModel.", NamedTextColor.RED));
                else if (target == null || kind == null) s.sendMessage(Component.text("Usage: /mythos dragon <online player> [shadewing|emberwing] | /mythos dragon beckon [player]", NamedTextColor.RED));
                else s.sendMessage(Component.text(dragons.spawnFor(target, kind), NamedTextColor.GREEN));
            }
            default -> help(s);
        }
        return true;
    }

    private void help(CommandSender s) {
        s.sendMessage(Component.text("== Mythos admin ==", NamedTextColor.GOLD));
        s.sendMessage(Component.text("/mythos selftest | reload", NamedTextColor.YELLOW));
        s.sendMessage(Component.text("/mythos give <item> [player] [amount]  (e.g. auto_drill)", NamedTextColor.YELLOW));
        s.sendMessage(Component.text("/mythos drill list | mark <x> <y> <z> <world> | unmark <x> <y> <z> <world> | test <x> <y> <z> <world>", NamedTextColor.YELLOW));
        s.sendMessage(Component.text("Auto-Drill (craft: " + RecipeBook.forResult(AutoDrills.ITEM_ID).get(0).describeIngredients()
            + "): on redstone it mines the cobblestone/stone/deepslate/basalt/blackstone/netherrack in front of its face and puts it"
            + " in a chest or hopper behind, below or beside it. Held powered by a lever it mines every "
            + settings.drillRepeatTicks + " ticks.", NamedTextColor.GRAY));
    }

    private void drillCommand(CommandSender s, String[] a) {
        String op = a.length < 2 ? "list" : a[1].toLowerCase(java.util.Locale.ROOT);
        if (op.equals("list")) {
            List<String> all = drills.describeAll();
            s.sendMessage(Component.text(all.size() + " auto-drill(s) loaded, " + drills.minedSinceStart() + " blocks mined since start"
                + (all.isEmpty() ? "" : ": " + String.join("; ", all)), NamedTextColor.GOLD));
            return;
        }
        if (a.length < 6) { s.sendMessage("Usage: /mythos drill " + op + " <x> <y> <z> <world>"); return; }
        org.bukkit.World w = getServer().getWorld(a[5]);
        if (w == null) { s.sendMessage(Component.text("Unknown world " + a[5], NamedTextColor.RED)); return; }
        int x = Commands.parseInt(a[2], Integer.MIN_VALUE), y = Commands.parseInt(a[3], Integer.MIN_VALUE), z = Commands.parseInt(a[4], Integer.MIN_VALUE);
        if (x == Integer.MIN_VALUE || y == Integer.MIN_VALUE || z == Integer.MIN_VALUE) { s.sendMessage("Coordinates must be whole numbers."); return; }
        if (!w.isChunkLoaded(x >> 4, z >> 4)) { s.sendMessage(Component.text("That chunk is not loaded.", NamedTextColor.RED)); return; }
        org.bukkit.block.Block b = w.getBlockAt(x, y, z);
        switch (op) {
            case "mark" -> s.sendMessage(drills.mark(b, s instanceof Player p ? p.getUniqueId() : null)
                ? Component.text("Marked " + x + " " + y + " " + z + " as an Auto-Drill.", NamedTextColor.GREEN)
                : Component.text("Not a dispenser: " + b.getType(), NamedTextColor.RED));
            case "unmark" -> s.sendMessage(drills.unmark(b) ? "Unmarked." : "That was not an Auto-Drill.");
            case "test" -> s.sendMessage(drills.isDrill(b) ? "Auto-Drill test: " + drills.mine(b) : "That is not an Auto-Drill.");
            default -> s.sendMessage("Usage: /mythos drill list | mark | unmark | test");
        }
    }

    @Override
    public List<String> onTabComplete(CommandSender s, Command cmd, String label, String[] a) {
        if (!s.hasPermission("mythos.admin")) return List.of();
        if (a.length == 1) return Commands.filter(List.of("selftest", "reload", "give", "drill", "dragon", "help"), a[0]);
        if (a.length == 2 && a[0].equalsIgnoreCase("give")) return Commands.filter(new ArrayList<>(items.typed()), a[1]);
        if (a.length == 2 && a[0].equalsIgnoreCase("drill")) return Commands.filter(List.of("list", "mark", "unmark", "test"), a[1]);
        if (a.length == 3 && a[0].equalsIgnoreCase("give")) return null;
        return List.of();
    }

    private void selftest(CommandSender s) {
        List<String> broken = buildEveryItem();
        List<String> missing = new ArrayList<>();
        for (RecipeBook.Spec r : RecipeBook.ALL) if (Bukkit.getRecipe(new NamespacedKey(this, r.key())) == null) missing.add(r.key());
        List<String> cmds = new ArrayList<>();
        for (String c : List.of("allomancy", "burn", "lotr", "mythos", "jet", "hammer")) {
            PluginCommand pc = getCommand(c);
            if (pc == null || pc.getExecutor() == null) cmds.add(c);
        }
        // Auto-Drill: the item is tagged, its recipe is live, the whitelist is loaded and the timing rules hold.
        List<String> drill = new ArrayList<>();
        if (!AutoDrills.ITEM_ID.equals(items.idOf(items.create(AutoDrills.ITEM_ID)))) drill.add("item");
        if (Bukkit.getRecipe(new NamespacedKey(this, AutoDrills.ITEM_ID)) == null) drill.add("recipe");
        if (!settings.drillBlocks.contains("COBBLESTONE")) drill.add("whitelist");
        if (DrillLogic.mineable("BEDROCK", java.util.Set.of("BEDROCK"))) drill.add("bedrock guard");
        DrillLogic.State st = new DrillLogic.State();
        if (!DrillLogic.tick(st, true, 100, 4, 0) || DrillLogic.tick(st, false, 101, 4, 0) || DrillLogic.tick(st, true, 102, 4, 0)
            || !DrillLogic.tick(st, false, 104, 4, 0)) drill.add("timing");
        boolean ok = broken.isEmpty() && missing.isEmpty() && cmds.isEmpty() && drill.isEmpty();
        s.sendMessage(Component.text("Mythos selftest: " + (ok ? "OK" : "FAILED") + " - items " + (items.all().size() - broken.size()) + "/" + items.all().size()
            + ", recipes " + (RecipeBook.ALL.size() - missing.size()) + "/" + RecipeBook.ALL.size()
            + ", commands " + (6 - cmds.size()) + "/6"
            + (broken.isEmpty() ? "" : ", broken items " + broken)
            + (missing.isEmpty() ? "" : ", missing recipes " + missing)
            + (cmds.isEmpty() ? "" : ", unbound commands " + cmds)
            + ", auto-drill " + (drill.isEmpty() ? "ok (" + drills.count() + " loaded, " + settings.drillBlocks.size() + " block types)" : "FAILED " + drill),
            ok ? NamedTextColor.GREEN : NamedTextColor.RED));
    }
}
