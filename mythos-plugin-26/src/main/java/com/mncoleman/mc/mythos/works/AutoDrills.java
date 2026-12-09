package com.mncoleman.mc.mythos.works;

import com.mncoleman.mc.mythos.MythosPlugin;
import com.mncoleman.mc.mythos.Settings;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Chunk;
import org.bukkit.Effect;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.World;
import org.bukkit.block.Block;
import org.bukkit.block.BlockFace;
import org.bukkit.block.BlockState;
import org.bukkit.block.BrewingStand;
import org.bukkit.block.Container;
import org.bukkit.block.Furnace;
import org.bukkit.block.TileState;
import org.bukkit.block.data.Directional;
import org.bukkit.entity.Item;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.BlockBreakEvent;
import org.bukkit.event.block.BlockDispenseEvent;
import org.bukkit.event.block.BlockExplodeEvent;
import org.bukkit.event.block.BlockPlaceEvent;
import org.bukkit.event.entity.EntityExplodeEvent;
import org.bukkit.event.inventory.InventoryMoveItemEvent;
import org.bukkit.event.inventory.InventoryOpenEvent;
import org.bukkit.event.world.ChunkLoadEvent;
import org.bukkit.event.world.ChunkUnloadEvent;
import org.bukkit.inventory.InventoryHolder;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;

import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * The Auto-Drill: a dispenser marked in its block-entity data ({@code mythos:autodrill}).
 * The mark lives in the world save, so drills survive restarts; the live set is rebuilt
 * from chunk loads. On a rising redstone edge (and again every repeat-ticks while held
 * powered) it breaks the whitelisted natural stone in front of its face and puts the
 * drops into a container behind it, below it, above it or beside it. With no container
 * next to it the drops fall at the face; with containers that are all full it waits
 * and mines nothing, so a full line never spills onto the floor. It never mines anything off the whitelist, and never a block entity.
 */
public final class AutoDrills implements Listener {
    public static final String ITEM_ID = "auto_drill";

    private record Key(UUID world, int x, int y, int z) {
        static Key of(Block b) { return new Key(b.getWorld().getUID(), b.getX(), b.getY(), b.getZ()); }
    }

    private final MythosPlugin plugin;
    private final NamespacedKey markKey, ownerKey;
    private final Map<Key, DrillLogic.State> drills = new HashMap<>();
    private final ItemStack tool = new ItemStack(Material.DIAMOND_PICKAXE);
    private long mined;

    public AutoDrills(MythosPlugin plugin) {
        this.plugin = plugin;
        this.markKey = new NamespacedKey(plugin, "autodrill");
        this.ownerKey = new NamespacedKey(plugin, "autodrill_owner");
    }

    public int count() { return drills.size(); }
    public long minedSinceStart() { return mined; }

    // ------------------------------------------------------------ marking

    public boolean isDrill(Block b) {
        if (b.getType() != Material.DISPENSER) return false;
        return b.getState(false) instanceof TileState ts && ts.getPersistentDataContainer().has(markKey, PersistentDataType.BYTE);
    }

    private boolean isDrill(InventoryHolder h) {
        return h instanceof org.bukkit.block.Dispenser d && d.getPersistentDataContainer().has(markKey, PersistentDataType.BYTE);
    }

    /** Marks an existing dispenser as a drill. Returns false if the block is not a dispenser. */
    public boolean mark(Block b, UUID owner) {
        if (b.getType() != Material.DISPENSER || !(b.getState(false) instanceof TileState ts)) return false;
        ts.getPersistentDataContainer().set(markKey, PersistentDataType.BYTE, (byte) 1);
        if (owner != null) ts.getPersistentDataContainer().set(ownerKey, PersistentDataType.STRING, owner.toString());
        if (ts instanceof org.bukkit.block.Dispenser d) d.customName(Component.text("Auto-Drill"));
        ts.update(true, false);
        drills.putIfAbsent(Key.of(b), new DrillLogic.State());
        return true;
    }

    public boolean unmark(Block b) {
        drills.remove(Key.of(b));
        if (!(b.getState(false) instanceof TileState ts) || !ts.getPersistentDataContainer().has(markKey, PersistentDataType.BYTE)) return false;
        ts.getPersistentDataContainer().remove(markKey);
        ts.getPersistentDataContainer().remove(ownerKey);
        ts.update(true, false);
        return true;
    }

    public List<String> describeAll() {
        List<String> out = new ArrayList<>();
        for (Key k : drills.keySet()) {
            World w = plugin.getServer().getWorld(k.world());
            out.add((w == null ? "?" : w.getName()) + " " + k.x() + " " + k.y() + " " + k.z());
        }
        out.sort(String::compareTo);
        return out;
    }

    public void scanLoaded() {
        for (World w : plugin.getServer().getWorlds()) for (Chunk c : w.getLoadedChunks()) scan(c);
    }

    private void scan(Chunk c) {
        Collection<BlockState> tiles = c.getTileEntities(b -> b.getType() == Material.DISPENSER, false);
        for (BlockState s : tiles) {
            if (s instanceof TileState ts && ts.getPersistentDataContainer().has(markKey, PersistentDataType.BYTE)) {
                drills.putIfAbsent(Key.of(s.getBlock()), new DrillLogic.State());
            }
        }
    }

    @EventHandler
    public void onChunkLoad(ChunkLoadEvent e) { scan(e.getChunk()); }

    @EventHandler
    public void onChunkUnload(ChunkUnloadEvent e) {
        UUID w = e.getWorld().getUID();
        int cx = e.getChunk().getX(), cz = e.getChunk().getZ();
        drills.keySet().removeIf(k -> k.world().equals(w) && (k.x() >> 4) == cx && (k.z() >> 4) == cz);
    }

    // ------------------------------------------------------------ the drill itself

    /** Runs every tick. */
    public void tick(long now) {
        Settings s = plugin.settings();
        if (!s.drillEnabled || drills.isEmpty()) return;
        var it = drills.entrySet().iterator();
        while (it.hasNext()) {
            var e = it.next();
            Key k = e.getKey();
            World w = plugin.getServer().getWorld(k.world());
            if (w == null || !w.isChunkLoaded(k.x() >> 4, k.z() >> 4)) { it.remove(); continue; }
            Block b = w.getBlockAt(k.x(), k.y(), k.z());
            if (b.getType() != Material.DISPENSER) { it.remove(); continue; }
            boolean powered = b.isBlockIndirectlyPowered() || b.getRelative(BlockFace.UP).isBlockIndirectlyPowered();
            if (DrillLogic.tick(e.getValue(), powered, now, s.drillMinInterval, s.drillRepeatTicks)) mine(b);
        }
    }

    /** Mines the block in front of the drill. Returns what it did, for /mythos drill test. */
    public String mine(Block drill) {
        if (!(drill.getBlockData() instanceof Directional d)) return "not directional";
        BlockFace facing = d.getFacing();
        Block front = drill.getRelative(facing);
        Material type = front.getType();
        if (!DrillLogic.mineable(type.name(), plugin.settings().drillBlocks)) return "nothing to mine (" + type.name().toLowerCase() + ")";
        if (front.getState(false) instanceof TileState) return "refused a block entity";
        Collection<ItemStack> drops = front.getDrops(tool);
        List<Container> outputs = new ArrayList<>();
        List<BlockFace> outFaces = new ArrayList<>();
        for (BlockFace f : DrillLogic.outputOrder(facing)) {
            Block ob = drill.getRelative(f);
            if (ob.getType() == Material.DISPENSER && isDrill(ob)) continue;
            if (!(ob.getState(false) instanceof Container c) || c instanceof Furnace || c instanceof BrewingStand) continue;
            outputs.add(c);
            outFaces.add(f);
        }
        boolean room = true;
        for (ItemStack drop : drops) {
            boolean fits = false;
            for (Container c : outputs) if (hasRoom(c.getInventory(), drop)) { fits = true; break; }
            room &= fits;
        }
        switch (DrillLogic.outputPlan(!outputs.isEmpty(), room)) {
            case WAIT -> { return "output full, waiting (nothing mined)"; }
            default -> {}
        }
        front.getWorld().playEffect(front.getLocation(), Effect.STEP_SOUND, type);
        front.setType(Material.AIR, true);
        mined++;
        List<ItemStack> left = new ArrayList<>(drops);
        String where = "dropped at the face";
        for (int i = 0; i < outputs.size() && !left.isEmpty(); i++) {
            int before = total(left);
            Map<Integer, ItemStack> rest = outputs.get(i).getInventory().addItem(left.toArray(new ItemStack[0]));
            left = new ArrayList<>(rest.values());
            if (total(left) < before) where = "into the " + outputs.get(i).getType().name().toLowerCase() + " " + outFaces.get(i).name().toLowerCase();
        }
        Location at = front.getLocation().add(0.5, 0.5, 0.5);
        for (ItemStack i : left) {
            Item dropped = front.getWorld().dropItem(at, i);
            dropped.setVelocity(new org.bukkit.util.Vector(0, 0, 0));
        }
        return "mined " + type.name().toLowerCase() + ", " + where;
    }

    private static boolean hasRoom(org.bukkit.inventory.Inventory inv, ItemStack item) {
        for (ItemStack slot : inv.getStorageContents()) {
            if (slot == null || slot.isEmpty()) return true;
            if (slot.isSimilar(item) && slot.getAmount() + item.getAmount() <= slot.getMaxStackSize()) return true;
        }
        return false;
    }

    private static int total(List<ItemStack> items) {
        int n = 0;
        for (ItemStack i : items) n += i.getAmount();
        return n;
    }

    // ------------------------------------------------------------ guards

    @EventHandler(ignoreCancelled = true, priority = EventPriority.MONITOR)
    public void onPlace(BlockPlaceEvent e) {
        if (!plugin.items().is(e.getItemInHand(), ITEM_ID)) return;
        if (mark(e.getBlockPlaced(), e.getPlayer().getUniqueId())) {
            e.getPlayer().sendMessage(Component.text("Auto-Drill placed. Power it with redstone: it mines the stone in front of its face"
                + " and puts it in a chest or hopper behind, below or beside it. A lever keeps it running.", NamedTextColor.GOLD));
        }
    }

    @EventHandler(ignoreCancelled = true, priority = EventPriority.HIGH)
    public void onBreak(BlockBreakEvent e) {
        Block b = e.getBlock();
        if (!isDrill(b)) return;
        drills.remove(Key.of(b));
        e.setDropItems(false);
        if (e.getPlayer().getGameMode() != GameMode.CREATIVE) {
            ItemStack it = plugin.items().create(ITEM_ID);
            if (it != null) b.getWorld().dropItemNaturally(b.getLocation().add(0.5, 0.5, 0.5), it);
        }
    }

    @EventHandler(ignoreCancelled = true)
    public void onEntityExplode(EntityExplodeEvent e) { e.blockList().removeIf(this::isDrill); }

    @EventHandler(ignoreCancelled = true)
    public void onBlockExplode(BlockExplodeEvent e) { e.blockList().removeIf(this::isDrill); }

    @EventHandler(ignoreCancelled = true)
    public void onDispense(BlockDispenseEvent e) { if (isDrill(e.getBlock())) e.setCancelled(true); }

    @EventHandler(ignoreCancelled = true)
    public void onMove(InventoryMoveItemEvent e) {
        if (isDrill(e.getDestination().getHolder(false))) e.setCancelled(true);
    }

    @EventHandler(ignoreCancelled = true)
    public void onOpen(InventoryOpenEvent e) {
        if (!isDrill(e.getInventory().getHolder(false))) return;
        e.setCancelled(true);
        e.getPlayer().sendMessage(Component.text("Auto-Drill: mines cobblestone, stone, deepslate, basalt, blackstone or netherrack"
            + " in front of its face whenever it gets redstone power (a lever keeps it going). Drops go to a chest or hopper"
            + " behind, below or beside it.", NamedTextColor.GOLD));
    }
}
