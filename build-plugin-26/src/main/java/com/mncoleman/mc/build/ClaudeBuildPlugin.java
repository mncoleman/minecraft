package com.mncoleman.mc.build;

import org.bukkit.Bukkit;
import org.bukkit.NamespacedKey;
import org.bukkit.boss.BarColor;
import org.bukkit.boss.BarStyle;
import org.bukkit.boss.BossBar;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.plugin.java.JavaPlugin;

import java.security.SecureRandom;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

public final class ClaudeBuildPlugin extends JavaPlugin {
    private JobManager jobs;
    private Avatar avatar;
    private ApiServer api;
    private Hud hud;
    private TorchBow torchBow;
    private final ChatLog chat = new ChatLog();
    public ChatLog chat() { return chat; }

    public JobManager jobs() { return jobs; }
    public Avatar avatar() { return avatar; }

    @Override
    public void onEnable() {
        saveDefaultConfig();
        if (getConfig().getString("api-token", "").isEmpty()) {
            byte[] b = new byte[32];
            new SecureRandom().nextBytes(b);
            StringBuilder sb = new StringBuilder();
            for (byte x : b) sb.append(String.format("%02x", x));
            getConfig().set("api-token", sb.toString());
            saveConfig();
            getLogger().info("Generated a new api-token in config.yml");
        }
        getServer().getPluginManager().registerEvents(chat, this);
        avatar = new Avatar(this);
        jobs = new JobManager(this);
        if (getServer().getPluginManager().getPlugin("BlueMap") != null) {
            try { BlueMapMarkers.init(this); } catch (Throwable t) { getLogger().warning("BlueMap markers unavailable: " + t); }
        }
        hud = new Hud(this);
        getServer().getPluginManager().registerEvents(hud, this);
        getServer().getScheduler().runTaskTimer(this, hud::tick, 20L, 1L);
        torchBow = new TorchBow(this);
        getServer().getPluginManager().registerEvents(torchBow, this);
        try {
            api = new ApiServer(this, getConfig().getInt("api-port", 25581), getConfig().getString("api-token"));
        } catch (Exception e) {
            getLogger().severe("Build API failed to start: " + e);
        }
    }

    @Override
    public void onDisable() {
        if (hud != null) hud.clear();
        if (api != null) api.stop();
        if (avatar != null) avatar.shutdown();
        for (org.bukkit.World w : getServer().getWorlds()) w.removePluginChunkTickets(this);
    }

    @Override
    public boolean onCommand(CommandSender s, Command cmd, String label, String[] args) {
        if (cmd.getName().equalsIgnoreCase("id")) {
            if (!(s instanceof Player p)) { s.sendMessage("Run this in game."); return true; }
            org.bukkit.block.Block bl = p.getTargetBlockExact(100, org.bukkit.FluidCollisionMode.ALWAYS);
            if (bl == null || bl.getType().isAir()) { p.sendMessage("You're not looking at a block (within 100 blocks)."); return true; }
            String data = bl.getBlockData().getAsString();          // e.g. minecraft:oak_stairs[facing=east,...]
            String at = bl.getX() + " " + bl.getY() + " " + bl.getZ();
            p.sendMessage(net.kyori.adventure.text.Component.text()
                .append(net.kyori.adventure.text.Component.text(data, net.kyori.adventure.text.format.NamedTextColor.GOLD)
                    .clickEvent(net.kyori.adventure.text.event.ClickEvent.copyToClipboard(data))
                    .hoverEvent(net.kyori.adventure.text.event.HoverEvent.showText(net.kyori.adventure.text.Component.text("Click to copy"))))
                .append(net.kyori.adventure.text.Component.text("  at " + at, net.kyori.adventure.text.format.NamedTextColor.GRAY))
                .build());
            return true;
        }
        if (cmd.getName().equalsIgnoreCase("torchbow")) {
            if (!(s instanceof Player p)) { s.sendMessage("Run this in game."); return true; }
            boolean crossbow = args.length >= 1 && args[0].equalsIgnoreCase("crossbow");
            p.getInventory().addItem(torchBow.item(crossbow)).values()
                .forEach(left -> p.getWorld().dropItem(p.getLocation(), left));
            s.sendMessage((crossbow ? "Torch Crossbow" : "Torch Bow")
                + " added. Each shot uses an arrow and 1 torch; with no torches it fires a normal arrow.");
            return true;
        }
        if (cmd.getName().equalsIgnoreCase("hud")) {
            if (!(s instanceof Player p)) { s.sendMessage("Run this in game."); return true; }
            if (args.length >= 1 && args[0].equalsIgnoreCase("block")) {
                s.sendMessage(hud.toggleBlock(p) ? "HUD now shows the block you're looking at. /hud block hides it." : "HUD block readout off.");
                return true;
            }
            s.sendMessage(hud.toggle(p) ? "HUD on. Type /hud to hide it (/hud block adds the block you're looking at)." : "HUD off. Type /hud to show it again.");
            return true;
        }
        if (args.length >= 2 && args[0].equalsIgnoreCase("avatar") && args[1].equalsIgnoreCase("test")) {
            if (!(s instanceof org.bukkit.entity.Player)) { s.sendMessage("Run this in game."); return true; }
            s.sendMessage(avatar.test((org.bukkit.entity.Player) s));
            return true;
        }
        if (args.length >= 2 && args[0].equalsIgnoreCase("avatar")) {
            boolean on = args[1].equalsIgnoreCase("on");
            avatar.setEnabled(on);
            s.sendMessage("Claude avatar " + (on ? "enabled" : "disabled"));
            return true;
        }
        if (args.length >= 1 && args[0].equalsIgnoreCase("cancel")) {
            s.sendMessage(jobs.cancelCurrent() ? "Cancelled the running build." : "No build is running.");
            return true;
        }
        JobManager.Job c = jobs.current();
        s.sendMessage("ClaudeBuild: " + (c == null ? "idle" : ("running " + c.id + " " + c.cursor + "/" + c.size()))
            + ", queued " + jobs.queued() + ", avatar " + (getConfig().getBoolean("avatar-enabled") ? "on" : "off"));
        return true;
    }

    /**
     * Coordinates-and-time HUD: one boss bar per player across the top of the
     * screen ("x 133  y 83  z 114 · NE · 07:42 Day"), refreshed every tick; a
     * packet only goes out when the text, colour or (coarse) progress changes.
     * The 1.8 Eaglercraft client had this built in; the 26 client does not.
     * On by default; /hud toggles it, remembered on the player.
     */
    static final class Hud implements Listener {
        private final JavaPlugin plugin;
        private final NamespacedKey off, blockOn;
        private final Map<UUID, BossBar> bars = new HashMap<>();
        Hud(JavaPlugin plugin) { this.plugin = plugin; this.off = new NamespacedKey(plugin, "hud_off"); this.blockOn = new NamespacedKey(plugin, "hud_block"); }

        /** Optional "looking at" readout in the bar (off by default, remembered on the player). */
        boolean toggleBlock(Player p) {
            if (p.getPersistentDataContainer().has(blockOn, PersistentDataType.BYTE)) { p.getPersistentDataContainer().remove(blockOn); return false; }
            p.getPersistentDataContainer().set(blockOn, PersistentDataType.BYTE, (byte) 1);
            if (!enabled(p)) toggle(p);
            return true;
        }

        boolean enabled(Player p) { return !p.getPersistentDataContainer().has(off, PersistentDataType.BYTE); }

        boolean toggle(Player p) {
            if (enabled(p)) { p.getPersistentDataContainer().set(off, PersistentDataType.BYTE, (byte) 1); remove(p.getUniqueId()); return false; }
            p.getPersistentDataContainer().remove(off); update(p); return true;
        }

        void tick() { for (Player p : Bukkit.getOnlinePlayers()) { if (enabled(p)) update(p); else remove(p.getUniqueId()); } }

        private void update(Player p) {
            BossBar bar = bars.computeIfAbsent(p.getUniqueId(), id -> {
                BossBar b = Bukkit.createBossBar("", BarColor.WHITE, BarStyle.SOLID);
                b.addPlayer(p);
                return b;
            });
            if (!bar.getPlayers().contains(p)) bar.addPlayer(p);
            org.bukkit.Location l = p.getLocation();
            long t = Math.floorMod(p.getWorld().getTime(), 24000L);
            int hour = (int) ((t / 1000 + 6) % 24), min = (int) (t % 1000 * 60 / 1000);
            String phase = t < 12000 ? "Day" : t < 13000 ? "Dusk" : t < 23000 ? "Night" : "Dawn";
            String title = String.format("x %d  y %d  z %d  \u00b7  %s  \u00b7  %02d:%02d %s",
                l.getBlockX(), l.getBlockY(), l.getBlockZ(), facing(l.getYaw()), hour, min, phase);
            if (p.getPersistentDataContainer().has(blockOn, PersistentDataType.BYTE)) {
                org.bukkit.block.Block bl = p.getTargetBlockExact(20, org.bukkit.FluidCollisionMode.ALWAYS);
                title += "  \u00b7  " + (bl == null || bl.getType().isAir() ? "looking at: nothing" : "looking at: " + bl.getType().getKey().getKey());
            }
            if (!title.equals(bar.getTitle())) bar.setTitle(title);
            BarColor color = phase.equals("Night") ? BarColor.BLUE : phase.equals("Day") ? BarColor.YELLOW : BarColor.PINK;
            if (bar.getColor() != color) bar.setColor(color);
            double progress = Math.floor(t / 240.0) / 100.0;   // 1% steps, so it isn't resent every tick
            if (Math.abs(bar.getProgress() - progress) > 1e-9) bar.setProgress(progress);
        }

        private static String facing(float yaw) {
            String[] d = {"S", "SW", "W", "NW", "N", "NE", "E", "SE"};
            return d[(int) Math.floorMod(Math.round(yaw / 45f), 8)];
        }

        private void remove(UUID id) { BossBar b = bars.remove(id); if (b != null) b.removeAll(); }

        void clear() { for (BossBar b : bars.values()) b.removeAll(); bars.clear(); }

        @EventHandler public void onQuit(PlayerQuitEvent e) { remove(e.getPlayer().getUniqueId()); }
    }

    /**
     * Torch Bow / Torch Crossbow (/torchbow [bow|crossbow]). A tagged bow fires a
     * tagged arrow and takes 1 torch from the shooter (free in creative; with no
     * torch it fires a normal arrow). Where the arrow lands, a torch is placed on
     * the face it hit: standing on floors, wall torch on walls. Ceilings, water,
     * mobs and protected spots (WorldGuard cancels the BlockPlaceEvent we fire)
     * drop the torch back as an item instead.
     */
    static final class TorchBow implements Listener {
        private final NamespacedKey bowKey, arrowKey;
        TorchBow(JavaPlugin plugin) {
            bowKey = new NamespacedKey(plugin, "torch_bow");
            arrowKey = new NamespacedKey(plugin, "torch_arrow");
        }

        org.bukkit.inventory.ItemStack item(boolean crossbow) {
            org.bukkit.inventory.ItemStack it = new org.bukkit.inventory.ItemStack(
                crossbow ? org.bukkit.Material.CROSSBOW : org.bukkit.Material.BOW);
            it.editMeta(m -> {
                m.displayName(net.kyori.adventure.text.Component.text(crossbow ? "Torch Crossbow" : "Torch Bow",
                        net.kyori.adventure.text.format.NamedTextColor.GOLD)
                    .decoration(net.kyori.adventure.text.format.TextDecoration.ITALIC, false));
                m.lore(java.util.List.of(net.kyori.adventure.text.Component.text("Places a torch where the arrow lands. Uses 1 torch per shot.",
                        net.kyori.adventure.text.format.NamedTextColor.GRAY)
                    .decoration(net.kyori.adventure.text.format.TextDecoration.ITALIC, false)));
                m.setEnchantmentGlintOverride(true);
                m.getPersistentDataContainer().set(bowKey, PersistentDataType.BYTE, (byte) 1);
            });
            return it;
        }

        private boolean isTorchBow(org.bukkit.inventory.ItemStack it) {
            return it != null && it.hasItemMeta()
                && it.getItemMeta().getPersistentDataContainer().has(bowKey, PersistentDataType.BYTE);
        }

        @EventHandler(ignoreCancelled = true)
        public void onShoot(org.bukkit.event.entity.EntityShootBowEvent e) {
            if (!(e.getEntity() instanceof Player p) || !isTorchBow(e.getBow())) return;
            if (!(e.getProjectile() instanceof org.bukkit.entity.AbstractArrow arrow)) return;
            if (p.getGameMode() != org.bukkit.GameMode.CREATIVE) {
                org.bukkit.inventory.ItemStack torch = new org.bukkit.inventory.ItemStack(org.bukkit.Material.TORCH, 1);
                if (!p.getInventory().containsAtLeast(torch, 1)) return;   // no torches: a normal arrow
                p.getInventory().removeItem(torch);
            }
            arrow.getPersistentDataContainer().set(arrowKey, PersistentDataType.STRING, p.getUniqueId().toString());
            arrow.setPickupStatus(org.bukkit.entity.AbstractArrow.PickupStatus.DISALLOWED);
        }

        @EventHandler
        public void onHit(org.bukkit.event.entity.ProjectileHitEvent e) {
            if (!(e.getEntity() instanceof org.bukkit.entity.AbstractArrow arrow)) return;
            String owner = arrow.getPersistentDataContainer().get(arrowKey, PersistentDataType.STRING);
            if (owner == null) return;
            arrow.getPersistentDataContainer().remove(arrowKey);
            org.bukkit.block.Block hit = e.getHitBlock();
            org.bukkit.block.BlockFace face = e.getHitBlockFace();
            Player shooter = Bukkit.getPlayer(UUID.fromString(owner));
            boolean placed = hit != null && face != null && place(hit, face, shooter);
            if (!placed && (shooter == null || shooter.getGameMode() != org.bukkit.GameMode.CREATIVE)) {
                arrow.getWorld().dropItemNaturally(arrow.getLocation(),
                    new org.bukkit.inventory.ItemStack(org.bukkit.Material.TORCH, 1));
            }
            if (hit != null) arrow.remove();
        }

        private boolean place(org.bukkit.block.Block against, org.bukkit.block.BlockFace face, Player shooter) {
            org.bukkit.block.Block target = against.getRelative(face);
            if (target.isLiquid() || !(target.getType().isAir() || target.isReplaceable())) return false;
            org.bukkit.block.data.BlockData data;
            if (face == org.bukkit.block.BlockFace.UP) {
                data = org.bukkit.Material.TORCH.createBlockData();
            } else if (face == org.bukkit.block.BlockFace.NORTH || face == org.bukkit.block.BlockFace.SOUTH
                    || face == org.bukkit.block.BlockFace.EAST || face == org.bukkit.block.BlockFace.WEST) {
                org.bukkit.block.data.Directional d =
                    (org.bukkit.block.data.Directional) org.bukkit.Material.WALL_TORCH.createBlockData();
                d.setFacing(face);
                data = d;
            } else {
                return false;   // ceilings can't hold a torch
            }
            if (!data.isSupported(target)) return false;
            if (shooter == null) return false;
            org.bukkit.block.BlockState before = target.getState();
            target.setBlockData(data, true);
            org.bukkit.event.block.BlockPlaceEvent ev = new org.bukkit.event.block.BlockPlaceEvent(
                target, before, against, new org.bukkit.inventory.ItemStack(org.bukkit.Material.TORCH, 1),
                shooter, true, org.bukkit.inventory.EquipmentSlot.HAND);
            Bukkit.getPluginManager().callEvent(ev);
            if (ev.isCancelled() || !ev.canBuild()) { before.update(true, false); return false; }
            target.getWorld().playSound(target.getLocation().add(0.5, 0.5, 0.5),
                org.bukkit.Sound.BLOCK_WOOD_PLACE, 1f, 1f);
            return true;
        }
    }
}
