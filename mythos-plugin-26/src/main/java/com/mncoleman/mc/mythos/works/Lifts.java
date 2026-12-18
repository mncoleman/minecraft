package com.mncoleman.mc.mythos.works;

import com.destroystokyo.paper.event.player.PlayerJumpEvent;
import com.mncoleman.mc.mythos.MythosPlugin;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.event.ClickEvent;
import net.kyori.adventure.text.event.HoverEvent;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Bukkit;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.block.data.BlockData;
import org.bukkit.block.data.Openable;
import org.bukkit.block.data.type.Door;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.command.TabExecutor;
import org.bukkit.configuration.ConfigurationSection;
import org.bukkit.configuration.file.YamlConfiguration;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerMoveEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerToggleSneakEvent;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;

import java.io.File;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Plugin-driven lifts (defined in lifts.yml). The car is a flat layer of blocks
 * that moves one block per step, carrying the players standing on it, and stops
 * level with a stop's floor. Each stop has two powered doors (shaft side and
 * building side): both open while the car waits there and close before it moves.
 * Calls: right-click either door of a stop, /lift, or, standing in the car,
 * the clickable floor list, jump (up one stop) and sneak (down one stop).
 */
public final class Lifts implements Listener, TabExecutor {

    record Stop(int y, String name, int[] shaftDoor, int[] keepDoor) {}

    static final class Lift {
        String id, name, worldName;
        int x0, x1, z0, z1;
        BlockData carBlock;
        int chainX, chainZ, chainTop;
        BlockData chainBlock;     // null: no chain
        int ticksPerBlock;
        boolean custom;           // defined at runtime (custom-lifts.yml), not shipped in the jar
        List<Stop> stops = new ArrayList<>();
        // state
        int carY;
        boolean moving;
        int target = -1;          // stop index being travelled to
        int waitTicks;            // countdown before leaving (doors closing)
        final ArrayDeque<Integer> queue = new ArrayDeque<>();
        final Set<UUID> riders = new HashSet<>();   // players who were shown the menu while aboard

        World world() { return Bukkit.getWorld(worldName); }
        int stopAt(int y) { for (int i = 0; i < stops.size(); i++) if (stops.get(i).y == y) return i; return -1; }
        boolean inCarColumn(double x, double z) { return x >= x0 && x < x1 + 1 && z >= z0 && z < z1 + 1; }
        boolean inShaft(double x, double y, double z) {
            return x >= x0 - 1 && x < x1 + 2 && z >= z0 - 1 && z < z1 + 2 && y >= stops.get(0).y && y < stops.get(stops.size() - 1).y + 4;
        }
    }

    private final MythosPlugin plugin;
    private final Map<String, Lift> lifts = new LinkedHashMap<>();
    private final File stateFile;
    private final Map<String, StringBuilder> staged = new java.util.HashMap<>();

    public Lifts(MythosPlugin plugin) {
        this.plugin = plugin;
        stateFile = new File(plugin.getDataFolder(), "lifts-state.yml");
        load();
    }

    public int count() { return lifts.size(); }

    // ------------------------------------------------------------ config

    private File customFile() { return new File(plugin.getDataFolder(), "custom-lifts.yml"); }

    /** Built-in lifts from the jar's lifts.yml, then runtime ones from custom-lifts.yml. */
    private void load() {
        YamlConfiguration state = YamlConfiguration.loadConfiguration(stateFile);
        var in = plugin.getResource("lifts.yml");
        if (in != null) loadAll(YamlConfiguration.loadConfiguration(new InputStreamReader(in, StandardCharsets.UTF_8)), state, false);
        if (customFile().exists()) loadAll(YamlConfiguration.loadConfiguration(customFile()), state, true);
    }

    private void loadAll(YamlConfiguration c, YamlConfiguration state, boolean custom) {
        ConfigurationSection root = c.getConfigurationSection("lifts");
        if (root == null) return;
        for (String id : root.getKeys(false)) {
            try {
                Lift l = parse(id, root.getConfigurationSection(id));
                l.custom = custom;
                l.carY = state.getInt(id + ".car-y", l.stops.get(0).y);
                if (l.stopAt(l.carY) < 0) l.carY = l.stops.get(0).y;
                lifts.put(id, l);
            } catch (RuntimeException ex) {
                plugin.getLogger().warning("Lift '" + id + "' is misconfigured: " + ex);
            }
        }
    }

    static final java.util.regex.Pattern ID = java.util.regex.Pattern.compile("[a-z0-9_-]{1,32}");

    private Lift parse(String id, ConfigurationSection s) {
        if (!ID.matcher(id).matches()) throw new IllegalArgumentException("id must be 1-32 of a-z 0-9 _ -");
        Lift l = new Lift();
        l.id = id;
        l.name = s.getString("name", id);
        l.worldName = s.getString("world");
        if (l.worldName == null) throw new IllegalArgumentException("world is required");
        List<Integer> f = s.getIntegerList("car.from"), t = s.getIntegerList("car.to");
        if (f.size() != 3 || t.size() != 3) throw new IllegalArgumentException("car.from and car.to must be [x, y, z]");
        l.x0 = Math.min(f.get(0), t.get(0)); l.x1 = Math.max(f.get(0), t.get(0));
        l.z0 = Math.min(f.get(2), t.get(2)); l.z1 = Math.max(f.get(2), t.get(2));
        if ((l.x1 - l.x0 + 1) * (l.z1 - l.z0 + 1) > 49) throw new IllegalArgumentException("the car may be at most 7x7");
        l.carBlock = Bukkit.createBlockData(s.getString("car.block", "minecraft:oak_trapdoor[half=top]"));
        if (!l.carBlock.getMaterial().isSolid() || l.carBlock.getMaterial().hasGravity() || l.carBlock.getMaterial().isInteractable() && !(l.carBlock instanceof org.bukkit.block.data.type.TrapDoor))
            throw new IllegalArgumentException("car.block must be a solid block without gravity or an inventory (a top-half trapdoor is ideal)");
        if (s.isConfigurationSection("chain")) {
            List<Integer> ch = s.getIntegerList("chain.at");
            l.chainX = ch.get(0); l.chainZ = ch.get(2);
            l.chainTop = s.getInt("chain.top");
            l.chainBlock = Bukkit.createBlockData(s.getString("chain.block", "minecraft:iron_chain[axis=y]"));
        }
        l.ticksPerBlock = Math.max(2, Math.min(20, s.getInt("ticks-per-block", 3)));
        for (Map<?, ?> m : s.getMapList("stops")) {
            Object y = m.get("y");
            if (!(y instanceof Number n)) throw new IllegalArgumentException("every stop needs a y");
            Object nm = m.get("name");
            l.stops.add(new Stop(n.intValue(), nm == null ? "Stop " + (l.stops.size() + 1) : String.valueOf(nm),
                ints(m.get("shaft-door")), ints(m.get("keep-door"))));
        }
        if (l.stops.size() < 2 || l.stops.size() > 32) throw new IllegalArgumentException("a lift needs 2 to 32 stops");
        l.stops.sort((a, b) -> Integer.compare(a.y, b.y));
        for (int i = 1; i < l.stops.size(); i++) if (l.stops.get(i).y - l.stops.get(i - 1).y < 3)
            throw new IllegalArgumentException("stops must be at least 3 blocks apart");
        if (l.stops.get(l.stops.size() - 1).y - l.stops.get(0).y > 384) throw new IllegalArgumentException("the shaft is too tall");
        return l;
    }

    private static int[] ints(Object o) {
        if (!(o instanceof List<?> list) || list.size() != 3) return null;
        return new int[]{((Number) list.get(0)).intValue(), ((Number) list.get(1)).intValue(), ((Number) list.get(2)).intValue()};
    }

    private void saveState() {
        YamlConfiguration st = new YamlConfiguration();
        for (Lift l : lifts.values()) st.set(l.id + ".car-y", l.carY);
        try { plugin.getDataFolder().mkdirs(); st.save(stateFile); }
        catch (java.io.IOException ex) { plugin.getLogger().warning("Could not save " + stateFile + ": " + ex); }
    }

    /** On enable: put every car where the state says, draw its chain and set the doors. */
    public void settle() {
        for (Lift l : lifts.values()) {
            World w = l.world();
            if (w == null) continue;
            // Clear any stray car layer (e.g. after a crash mid-move), then place the car.
            for (Stop s : l.stops) if (s.y != l.carY) clearCarLayerIfCar(l, w, s.y);
            setCarLayer(l, w, l.carY, true);
            drawChain(l, w);
            setDoors(l, w);
        }
    }

    /** On disable: a car that is between floors jumps to its target with its riders, so no stray layer is left. */
    public void parkAll() {
        for (Lift l : lifts.values()) {
            World w = l.world();
            if (w == null || !l.moving || l.target < 0) continue;
            int goal = l.stops.get(l.target).y, from = l.carY;
            List<Player> riders = ridersOf(l, w);
            setCarLayer(l, w, goal, true);
            setCarLayer(l, w, from, false);
            for (Player p : riders) lift(p, goal - from);
            l.carY = goal;
            l.moving = false;
            l.target = -1;
            drawChain(l, w);
            setDoors(l, w);
        }
        saveState();
    }

    // ------------------------------------------------------------ blocks

    private void setCarLayer(Lift l, World w, int y, boolean car) {
        for (int x = l.x0; x <= l.x1; x++) for (int z = l.z0; z <= l.z1; z++) {
            Block b = w.getBlockAt(x, y, z);
            if (car) b.setBlockData(l.carBlock, false);
            else if (b.getType() == l.carBlock.getMaterial()) b.setType(Material.AIR, false);
        }
    }

    /** True when every cell of the layer is air, a car block or (for chains) the chain. */
    private boolean layerClear(Lift l, World w, int y) {
        for (int x = l.x0; x <= l.x1; x++) for (int z = l.z0; z <= l.z1; z++) {
            Material m = w.getBlockAt(x, y, z).getType();
            if (m.isAir() || m == l.carBlock.getMaterial()) continue;
            if (l.chainBlock != null && m == l.chainBlock.getMaterial() && x == l.chainX && z == l.chainZ) continue;
            return false;
        }
        return true;
    }

    private void clearCarLayerIfCar(Lift l, World w, int y) { setCarLayer(l, w, y, false); }

    private void drawChain(Lift l, World w) {
        if (l.chainBlock == null) return;
        int bottom = l.carY + 3;
        for (int y = l.stops.get(0).y + 1; y <= l.chainTop; y++) {
            Block b = w.getBlockAt(l.chainX, y, l.chainZ);
            if (y >= bottom) { if (b.getType().isAir() || b.getType() == l.chainBlock.getMaterial()) b.setBlockData(l.chainBlock, false); }
            else if (b.getType() == l.chainBlock.getMaterial()) b.setType(Material.AIR, false);
        }
    }

    private static void setDoor(World w, int[] p, boolean open) {
        if (p == null) return;
        for (int dy = 0; dy <= 1; dy++) {
            Block b = w.getBlockAt(p[0], p[1] + dy, p[2]);
            if (b.getBlockData() instanceof Openable o && o.isOpen() != open) {
                o.setOpen(open);
                b.setBlockData(o, false);
            }
        }
    }

    /** Opens the doors of the stop the car waits at; closes every other door. */
    private void setDoors(Lift l, World w) {
        int here = l.moving ? -1 : l.stopAt(l.carY);
        for (int i = 0; i < l.stops.size(); i++) {
            Stop s = l.stops.get(i);
            boolean open = i == here;
            setDoor(w, s.shaftDoor, open);
            setDoor(w, s.keepDoor, open);
        }
    }

    // ------------------------------------------------------------ movement

    private List<Player> ridersOf(Lift l, World w) {
        List<Player> out = new ArrayList<>();
        for (Player p : w.getPlayers()) {
            Location loc = p.getLocation();
            if (!l.inCarColumn(loc.getX(), loc.getZ())) continue;
            double dy = loc.getY() - (l.carY + 1);
            if (dy > -0.6 && dy < 1.2) out.add(p);
        }
        return out;
    }

    /** Asks the car to go to a stop (queued if it is busy). */
    public void call(Lift l, int stop, Player who) {
        if (stop < 0 || stop >= l.stops.size()) return;
        if (!l.moving && l.stopAt(l.carY) == stop && l.queue.isEmpty()) {
            if (who != null) who.sendActionBar(Component.text(l.name + ": here at " + l.stops.get(stop).name, NamedTextColor.GOLD));
            World w = l.world();
            if (w != null) setDoors(l, w);
            return;
        }
        if (l.target == stop || l.queue.contains(stop)) {
            if (who != null) who.sendActionBar(Component.text(l.name + ": already on its way to " + l.stops.get(stop).name, NamedTextColor.GOLD));
            return;
        }
        l.queue.add(stop);
        if (who != null) who.sendActionBar(Component.text(l.name + ": called to " + l.stops.get(stop).name, NamedTextColor.GOLD));
    }

    /** Runs every tick. */
    public void tick(long now) {
        for (Lift l : lifts.values()) {
            World w = l.world();
            if (w == null) continue;
            if (!w.isChunkLoaded(l.x0 >> 4, l.z0 >> 4)) continue;
            if (!l.moving) {
                if (l.queue.isEmpty()) continue;
                l.target = l.queue.poll();
                if (l.stops.get(l.target).y == l.carY) { l.target = -1; continue; }
                l.moving = true;
                l.waitTicks = 10;   // doors close, then the car leaves
                setDoors(l, w);
                w.playSound(new Location(w, l.x0 + 1.5, l.carY + 1, l.z0 + 1.5), "minecraft:block.iron_door.close", 0.8f, 1f);
                continue;
            }
            if (l.waitTicks > 0) { l.waitTicks--; continue; }
            if (now % l.ticksPerBlock != 0) continue;
            int goal = l.stops.get(l.target).y;
            int dir = goal > l.carY ? 1 : -1;
            if (!layerClear(l, w, l.carY + dir)) {
                // Something is in the shaft: stop here rather than overwrite it.
                l.queue.clear();
                l.target = -1;
                l.moving = false;
                for (Player p : ridersOf(l, w)) p.sendActionBar(Component.text(l.name + " is blocked at y " + (l.carY + dir) + ".", NamedTextColor.RED));
                plugin.getLogger().warning("Lift " + l.id + " blocked at y " + (l.carY + dir));
                continue;
            }
            step(l, w, dir);
            int passing = l.stopAt(l.carY);
            List<Player> riders = ridersOf(l, w);
            if (l.carY == goal) arrive(l, w, riders);
            else if (passing >= 0) for (Player p : riders) p.sendActionBar(Component.text(l.stops.get(passing).name + "  " + (goal > l.carY ? "▲" : "▼"), NamedTextColor.YELLOW));
        }
    }

    private void step(Lift l, World w, int dir) {
        List<Player> riders = ridersOf(l, w);
        int from = l.carY, to = l.carY + dir;
        l.carY = to;
        if (dir > 0) {
            drawChain(l, w);   // clears the chain link the riders' heads move into
            for (Player p : riders) lift(p, 1);
            setCarLayer(l, w, to, true);
            setCarLayer(l, w, from, false);
        } else {
            setCarLayer(l, w, to, true);
            setCarLayer(l, w, from, false);
            for (Player p : riders) lift(p, -1);
            drawChain(l, w);
        }
    }

    private static void lift(Player p, int dy) {
        Location loc = p.getLocation().add(0, dy, 0);
        p.teleport(loc);
        p.setFallDistance(0);
        p.setVelocity(p.getVelocity().setY(0));
    }

    private void arrive(Lift l, World w, List<Player> riders) {
        l.moving = false;
        l.target = -1;
        saveState();
        setDoors(l, w);
        Stop s = l.stops.get(l.stopAt(l.carY));
        Location c = new Location(w, (l.x0 + l.x1) / 2.0 + 0.5, l.carY + 1, (l.z0 + l.z1) / 2.0 + 0.5);
        w.playSound(c, "minecraft:block.note_block.bell", 1f, 1.2f);
        w.playSound(c, "minecraft:block.iron_door.open", 0.8f, 1f);
        for (Player p : riders) {
            p.sendActionBar(Component.text(s.name, NamedTextColor.GOLD));
            p.setFallDistance(0);
        }
    }

    // ------------------------------------------------------------ menu

    private void sendMenu(Lift l, Player p) {
        Component line = Component.text(l.name + " - choose a floor: ", NamedTextColor.GOLD);
        for (int i = 0; i < l.stops.size(); i++) {
            Stop s = l.stops.get(i);
            String label = i == 0 ? "G" : i == l.stops.size() - 1 ? "Top" : String.valueOf(i + 1);
            boolean here = !l.moving && l.stopAt(l.carY) == i;
            line = line.append(Component.text("[" + label + "]", here ? NamedTextColor.GREEN : NamedTextColor.AQUA)
                    .hoverEvent(HoverEvent.showText(Component.text(s.name)))
                    .clickEvent(ClickEvent.runCommand("/lift " + l.id + " " + (i + 1))))
                .append(Component.text(" "));
        }
        p.sendMessage(line);
        p.sendMessage(Component.text("Right-click: floor panel. Jump: up one floor. Sneak: down one floor.", NamedTextColor.GRAY));
    }

    private Lift carUnder(Player p) {
        for (Lift l : lifts.values()) {
            if (!p.getWorld().getName().equals(l.worldName)) continue;
            Location loc = p.getLocation();
            if (!l.inCarColumn(loc.getX(), loc.getZ())) continue;
            double dy = loc.getY() - (l.carY + 1);
            if (dy > -0.1 && dy < 0.6) return l;
        }
        return null;
    }

    private int nextStop(Lift l, int dir) {
        int cur = l.moving && l.target >= 0 ? l.target : l.stopAt(l.carY);
        if (cur < 0) return -1;
        int n = cur + dir;
        return n >= 0 && n < l.stops.size() ? n : -1;
    }

    // ------------------------------------------------------------ floor panel (inventory menu)

    static final class Panel implements org.bukkit.inventory.InventoryHolder {
        final String liftId;
        org.bukkit.inventory.Inventory inv;
        Panel(String liftId) { this.liftId = liftId; }
        @Override public org.bukkit.inventory.Inventory getInventory() { return inv; }
    }

    private void openPanel(Lift l, Player p) {
        int n = l.stops.size();
        int size = Math.min(54, ((n + 8) / 9) * 9);
        Panel h = new Panel(l.id);
        h.inv = Bukkit.createInventory(h, size, Component.text(l.name, NamedTextColor.DARK_GRAY));
        int here = l.moving ? -1 : l.stopAt(l.carY);
        // Top floor first, like a lift's button panel.
        for (int slot = 0; slot < n; slot++) {
            int i = n - 1 - slot;
            boolean isHere = i == here, isTarget = i == l.target || l.queue.contains(i);
            org.bukkit.inventory.ItemStack it = new org.bukkit.inventory.ItemStack(
                isHere ? Material.LIME_STAINED_GLASS_PANE : isTarget ? Material.YELLOW_STAINED_GLASS_PANE : Material.STONE_BUTTON, Math.min(64, i + 1));
            var m = it.getItemMeta();
            m.displayName(Component.text(l.stops.get(i).name, isHere ? NamedTextColor.GREEN : NamedTextColor.WHITE).decoration(net.kyori.adventure.text.format.TextDecoration.ITALIC, false));
            m.lore(List.of(Component.text(isHere ? "You are here" : isTarget ? "On its way" : "Click to go here", NamedTextColor.GRAY).decoration(net.kyori.adventure.text.format.TextDecoration.ITALIC, false)));
            it.setItemMeta(m);
            h.inv.setItem(slot, it);
        }
        p.openInventory(h.inv);
    }

    @EventHandler
    public void onPanelClick(org.bukkit.event.inventory.InventoryClickEvent e) {
        if (!(e.getInventory().getHolder() instanceof Panel h)) return;
        e.setCancelled(true);
        if (!(e.getWhoClicked() instanceof Player p) || e.getClickedInventory() != e.getInventory()) return;
        Lift l = lifts.get(h.liftId);
        int slot = e.getSlot();
        if (l == null || slot < 0 || slot >= l.stops.size()) return;
        p.closeInventory();
        call(l, l.stops.size() - 1 - slot, p);
    }

    @EventHandler
    public void onPanelDrag(org.bukkit.event.inventory.InventoryDragEvent e) {
        if (e.getInventory().getHolder() instanceof Panel) e.setCancelled(true);
    }

    // ------------------------------------------------------------ events

    @EventHandler(priority = EventPriority.HIGH)
    public void onInteract(PlayerInteractEvent e) {
        if (e.getAction() != Action.RIGHT_CLICK_BLOCK || e.getClickedBlock() == null) return;
        Block b = e.getClickedBlock();
        // (doors are interactable, so onCarClick leaves them to this handler)
        for (Lift l : lifts.values()) {
            if (!b.getWorld().getName().equals(l.worldName)) continue;
            for (int i = 0; i < l.stops.size(); i++) {
                Stop s = l.stops.get(i);
                if (isDoor(b, s.shaftDoor) || isDoor(b, s.keepDoor)) {
                    e.setCancelled(true);
                    if (e.getHand() == org.bukkit.inventory.EquipmentSlot.HAND) call(l, i, e.getPlayer());
                    return;
                }
            }
        }
    }

    /** Right-click anywhere while standing in a car: the floor panel. */
    @EventHandler(priority = EventPriority.LOW)
    public void onCarClick(PlayerInteractEvent e) {
        if (e.getAction() != Action.RIGHT_CLICK_AIR && e.getAction() != Action.RIGHT_CLICK_BLOCK) return;
        if (e.getHand() != org.bukkit.inventory.EquipmentSlot.HAND) return;
        if (e.getClickedBlock() != null && e.getClickedBlock().getType().isInteractable()) return;
        Lift l = carUnder(e.getPlayer());
        if (l == null) return;
        e.setCancelled(true);
        openPanel(l, e.getPlayer());
    }

    private static boolean isDoor(Block b, int[] p) {
        return p != null && b.getX() == p[0] && b.getZ() == p[2] && (b.getY() == p[1] || b.getY() == p[1] + 1);
    }

    @EventHandler(ignoreCancelled = true)
    public void onMove(PlayerMoveEvent e) {
        if (!e.hasChangedBlock() && e.getTo().getY() >= e.getFrom().getY()) return;
        Player p = e.getPlayer();
        for (Lift l : lifts.values()) {
            if (!p.getWorld().getName().equals(l.worldName)) continue;
            Location to = e.getTo();
            if (!l.inShaft(to.getX(), to.getY(), to.getZ())) { l.riders.remove(p.getUniqueId()); continue; }
            boolean aboard = carUnder(p) == l;
            if (aboard) {
                if (l.riders.add(p.getUniqueId()))
                    p.sendMessage(Component.text(l.name + ": right-click to choose a floor. Jump: up one. Sneak: down one.", NamedTextColor.GOLD));
            } else {
                l.riders.remove(p.getUniqueId());
                // Fell off the car or into the shaft: drift down instead of dropping.
                if (p.getVelocity().getY() < -0.3 && !p.isFlying())
                    p.addPotionEffect(new PotionEffect(PotionEffectType.SLOW_FALLING, 60, 0, true, false, true));
            }
        }
    }

    @EventHandler
    public void onJump(PlayerJumpEvent e) {
        Lift l = carUnder(e.getPlayer());
        if (l == null || l.moving) return;
        int n = nextStop(l, 1);
        if (n >= 0) call(l, n, e.getPlayer());
    }

    @EventHandler
    public void onSneak(PlayerToggleSneakEvent e) {
        if (!e.isSneaking()) return;
        Lift l = carUnder(e.getPlayer());
        if (l == null || l.moving) return;
        int n = nextStop(l, -1);
        if (n >= 0) call(l, n, e.getPlayer());
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent e) { for (Lift l : lifts.values()) l.riders.remove(e.getPlayer().getUniqueId()); }

    // ------------------------------------------------------------ /lift

    @Override
    public boolean onCommand(CommandSender s, Command cmd, String label, String[] a) {
        if (a.length == 0) {
            for (Lift l : lifts.values()) s.sendMessage(Component.text(l.id + ": " + l.name + " in " + l.worldName + ", at "
                + (l.stopAt(l.carY) >= 0 ? l.stops.get(l.stopAt(l.carY)).name : "y " + (l.carY + 1)) + (l.moving ? " (moving)" : ""), NamedTextColor.GOLD));
            return true;
        }
        String sub = a[0].toLowerCase(Locale.ROOT);
        if (sub.equals("json")) { s.sendMessage(json()); return true; }
        if (sub.equals("define") || sub.equals("remove") || sub.equals("stage")) {
            if (s instanceof Player) { s.sendMessage(Component.text("Lifts are defined from the console or the panel's Claude tools.", NamedTextColor.RED)); return true; }
            if (sub.equals("remove")) { s.sendMessage(a.length >= 2 ? remove(a[1]) : "Usage: lift remove <id>"); return true; }
            if (sub.equals("stage")) {
                // Long definitions arrive in pieces (RCON commands are short): lift stage <id> <base64 part>
                if (a.length < 3) { s.sendMessage("Usage: lift stage <id> <base64 part>"); return true; }
                StringBuilder sb = staged.computeIfAbsent(a[1].toLowerCase(Locale.ROOT), k -> new StringBuilder());
                if (sb.length() + a[2].length() > 65536) { staged.remove(a[1].toLowerCase(Locale.ROOT)); s.sendMessage("ERROR: definition too long."); return true; }
                sb.append(a[2]);
                s.sendMessage("STAGED " + sb.length());
                return true;
            }
            if (a.length < 2) { s.sendMessage("Usage: lift define <id> [base64 json]  (without the json: use what was staged)"); return true; }
            StringBuilder st = staged.remove(a[1].toLowerCase(Locale.ROOT));
            String b64 = a.length >= 3 ? a[2] : st == null ? null : st.toString();
            if (b64 == null) { s.sendMessage("ERROR: nothing staged for " + a[1]); return true; }
            s.sendMessage(define(a[1], b64));
            return true;
        }
        Lift l = lifts.get(sub);
        if (l == null) { s.sendMessage(Component.text("No lift called " + a[0], NamedTextColor.RED)); return true; }
        if (a.length < 2) { if (s instanceof Player p) sendMenu(l, p); return true; }
        int n;
        try { n = Integer.parseInt(a[1]) - 1; } catch (NumberFormatException ex) { n = -1; }
        if (n < 0 || n >= l.stops.size()) { s.sendMessage(Component.text("Stops are 1 to " + l.stops.size(), NamedTextColor.RED)); return true; }
        if (s instanceof Player p && !s.hasPermission("mythos.admin")) {
            Location loc = p.getLocation();
            double cx = (l.x0 + l.x1) / 2.0 + 0.5, cz = (l.z0 + l.z1) / 2.0 + 0.5;
            if (!p.getWorld().getName().equals(l.worldName) || Math.hypot(loc.getX() - cx, loc.getZ() - cz) > 8) {
                s.sendMessage(Component.text("You need to be at the lift to use it.", NamedTextColor.RED));
                return true;
            }
        }
        call(l, n, s instanceof Player p ? p : null);
        return true;
    }

    // ------------------------------------------------------------ runtime definitions

    /** Defines (or replaces) a custom lift from base64 JSON. Returns one line starting with OK or ERROR. */
    String define(String id, String b64) {
        id = id.toLowerCase(Locale.ROOT);
        Lift old = lifts.get(id);
        if (old != null && !old.custom) return "ERROR: '" + id + "' is a built-in lift.";
        if (old != null && old.moving) return "ERROR: '" + id + "' is moving; try again when it stops.";
        Map<String, Object> map;
        try {
            String text = new String(java.util.Base64.getDecoder().decode(b64), StandardCharsets.UTF_8);
            @SuppressWarnings("unchecked") Map<String, Object> m = new com.google.gson.Gson().fromJson(text, Map.class);
            map = m;
        } catch (RuntimeException ex) { return "ERROR: bad definition (" + ex.getMessage() + ")"; }
        YamlConfiguration tmp = new YamlConfiguration();
        ConfigurationSection sec = tmp.createSection("lift", normalise(map));
        Lift l;
        try { l = parse(id, sec); } catch (RuntimeException ex) { return "ERROR: " + ex.getMessage(); }
        World w = l.world();
        if (w == null) return "ERROR: world '" + l.worldName + "' is not loaded.";
        for (Lift o : lifts.values()) if (o != old && o.worldName.equals(l.worldName) && overlaps(o, l)) return "ERROR: overlaps lift '" + o.id + "'.";
        // The shaft must be clear between the lowest and highest stop (the car layer at the bottom may already be there).
        int bottom = l.stops.get(0).y, top = l.stops.get(l.stops.size() - 1).y;
        int cx = (l.x0 + l.x1) >> 1, cz = (l.z0 + l.z1) >> 1;
        boolean forced = w.isChunkForceLoaded(cx >> 4, cz >> 4);
        if (!forced) w.setChunkForceLoaded(cx >> 4, cz >> 4, true);
        try {
            if (old != null) for (Stop st : old.stops) setCarLayer(old, w, st.y, false);
            for (int y = bottom + 1; y <= top + 2; y++) if (!layerClear(l, w, y)) return "ERROR: the shaft is not clear at y " + y + " (x " + l.x0 + ".." + l.x1 + ", z " + l.z0 + ".." + l.z1 + ").";
            if (!layerClear(l, w, bottom)) return "ERROR: the bottom stop's car layer (y " + bottom + ") must be air or car blocks.";
            for (Stop st : l.stops) for (int[] d : new int[][]{st.shaftDoor, st.keepDoor})
                if (d != null && !(w.getBlockAt(d[0], d[1], d[2]).getBlockData() instanceof Door)) return "ERROR: no door at " + d[0] + " " + d[1] + " " + d[2] + " (place an iron door first).";
            l.custom = true;
            l.carY = bottom;
            lifts.put(id, l);
            saveCustom();
            saveState();
            setCarLayer(l, w, bottom, true);
            drawChain(l, w);
            setDoors(l, w);
        } finally {
            if (!forced) w.setChunkForceLoaded(cx >> 4, cz >> 4, false);
        }
        return "OK: lift '" + id + "' (" + l.name + ") with " + l.stops.size() + " stops; the car is at " + l.stops.get(0).name + ".";
    }

    /** Gson reads every number as a double; YAML lists of ints need ints. */
    private static Map<String, Object> normalise(Map<String, Object> m) {
        Map<String, Object> out = new LinkedHashMap<>();
        for (var e : m.entrySet()) out.put(e.getKey(), norm(e.getValue()));
        return out;
    }
    @SuppressWarnings("unchecked")
    private static Object norm(Object v) {
        if (v instanceof Double d && d == Math.rint(d)) return d.intValue();
        if (v instanceof Map<?, ?> mm) return normalise((Map<String, Object>) mm);
        if (v instanceof List<?> ll) { List<Object> o = new ArrayList<>(); for (Object x : ll) o.add(norm(x)); return o; }
        return v;
    }

    private static boolean overlaps(Lift a, Lift b) {
        return a.x0 <= b.x1 + 1 && b.x0 <= a.x1 + 1 && a.z0 <= b.z1 + 1 && b.z0 <= a.z1 + 1
            && a.stops.get(0).y <= b.stops.get(b.stops.size() - 1).y + 3 && b.stops.get(0).y <= a.stops.get(a.stops.size() - 1).y + 3;
    }

    String remove(String id) {
        Lift l = lifts.get(id.toLowerCase(Locale.ROOT));
        if (l == null) return "ERROR: no lift '" + id + "'.";
        if (!l.custom) return "ERROR: '" + id + "' is a built-in lift.";
        if (l.moving) return "ERROR: it is moving; try again when it stops.";
        lifts.remove(l.id);
        saveCustom();
        World w = l.world();
        if (w != null) for (Stop st : l.stops) { setDoor(w, st.shaftDoor, false); setDoor(w, st.keepDoor, false); }
        return "OK: removed lift '" + l.id + "'. Its car stays at y " + l.carY + " as plain blocks.";
    }

    private void saveCustom() {
        YamlConfiguration c = new YamlConfiguration();
        for (Lift l : lifts.values()) {
            if (!l.custom) continue;
            String k = "lifts." + l.id + ".";
            c.set(k + "name", l.name);
            c.set(k + "world", l.worldName);
            c.set(k + "car.from", List.of(l.x0, 0, l.z0));
            c.set(k + "car.to", List.of(l.x1, 0, l.z1));
            c.set(k + "car.block", l.carBlock.getAsString());
            c.set(k + "ticks-per-block", l.ticksPerBlock);
            if (l.chainBlock != null) {
                c.set(k + "chain.at", List.of(l.chainX, 0, l.chainZ));
                c.set(k + "chain.top", l.chainTop);
                c.set(k + "chain.block", l.chainBlock.getAsString());
            }
            List<Map<String, Object>> stops = new ArrayList<>();
            for (Stop st : l.stops) {
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("y", st.y); m.put("name", st.name);
                if (st.shaftDoor != null) m.put("shaft-door", List.of(st.shaftDoor[0], st.shaftDoor[1], st.shaftDoor[2]));
                if (st.keepDoor != null) m.put("keep-door", List.of(st.keepDoor[0], st.keepDoor[1], st.keepDoor[2]));
                stops.add(m);
            }
            c.set(k + "stops", stops);
        }
        try { plugin.getDataFolder().mkdirs(); c.save(customFile()); }
        catch (java.io.IOException ex) { plugin.getLogger().warning("Could not save custom lifts: " + ex); }
    }

    /** Every lift as one JSON line (for the panel and Claude). */
    String json() {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Lift l : lifts.values()) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", l.id); m.put("name", l.name); m.put("world", l.worldName); m.put("custom", l.custom);
            m.put("car", Map.of("from", List.of(l.x0, l.z0), "to", List.of(l.x1, l.z1), "block", l.carBlock.getAsString()));
            int here = l.stopAt(l.carY);
            m.put("at", here >= 0 ? l.stops.get(here).name : "y " + (l.carY + 1));
            m.put("moving", l.moving);
            List<Map<String, Object>> st = new ArrayList<>();
            for (Stop s : l.stops) st.add(Map.of("y", s.y, "name", s.name));
            m.put("stops", st);
            out.add(m);
        }
        return "LIFTS " + new com.google.gson.Gson().toJson(out);
    }

    @Override
    public List<String> onTabComplete(CommandSender s, Command cmd, String label, String[] a) {
        if (a.length == 1) return new ArrayList<>(lifts.keySet());
        return List.of();
    }
}
