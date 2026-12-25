package com.mncoleman.mc.mythos.works;

import com.destroystokyo.paper.event.entity.EntityTeleportEndGatewayEvent;
import com.destroystokyo.paper.event.player.PlayerTeleportEndGatewayEvent;
import com.mncoleman.mc.mythos.MythosPlugin;
import org.bukkit.Location;
import org.bukkit.NamespacedKey;
import org.bukkit.Sound;
import org.bukkit.World;
import org.bukkit.block.EndGateway;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.entity.EntityDamageEvent;
import org.bukkit.event.player.PlayerTeleportEvent;
import org.bukkit.persistence.PersistentDataType;

import java.util.HashSet;
import java.util.Set;
import java.util.UUID;

/**
 * End gateways that lead to another world. The panel's `portal` tool places them: the game itself sends players to the
 * gateway's exit in the same world, and the two notes on the block (world and facing) are ours to act on.
 * Also here: worlds with no ground, where falling out of the bottom takes you back to the spawn.
 */
public final class Portals implements Listener {
    private final MythosPlugin plugin;
    private final NamespacedKey worldKey, yawKey;
    private final Set<UUID> going = new HashSet<>(), arriving = new HashSet<>();

    public Portals(MythosPlugin plugin) { this.plugin = plugin; worldKey = new NamespacedKey(plugin, "portal_world"); yawKey = new NamespacedKey(plugin, "portal_yaw"); }

    /** The server raises this for every teleport of someone who stands in a gateway, ours included: only the gateway's own counts. */
    @EventHandler(ignoreCancelled = true)
    public void onPlayer(PlayerTeleportEndGatewayEvent e) {
        EndGateway g = e.getGateway(); Player p = e.getPlayer();
        String to = g.getPersistentDataContainer().get(worldKey, PersistentDataType.STRING);
        Location exit = g.getExitLocation();
        if (to == null || exit == null || arriving.contains(p.getUniqueId())) return;
        Location sent = e.getTo();
        if (!g.getWorld().equals(sent.getWorld()) || sent.getBlockX() != exit.getBlockX() || sent.getBlockZ() != exit.getBlockZ() || Math.abs(sent.getBlockY() - exit.getBlockY()) > 1) return;
        e.setCancelled(true);
        p.setPortalCooldown(40);
        if (!going.add(p.getUniqueId())) return;
        NamespacedKey key = NamespacedKey.fromString(to);
        World w = key == null ? null : plugin.getServer().getWorld(key);
        Location at = w == null ? null : new Location(w, exit.getBlockX() + .5, exit.getBlockY(), exit.getBlockZ() + .5, g.getPersistentDataContainer().getOrDefault(yawKey, PersistentDataType.FLOAT, p.getYaw()), 0);
        plugin.getServer().getScheduler().runTask(plugin, () -> {         // not from inside the block's own tick
            going.remove(p.getUniqueId());
            if (!p.isOnline() || p.isDead()) return;
            if (at == null) { p.sendActionBar(net.kyori.adventure.text.Component.text("This portal leads to a world that isn't there any more.", net.kyori.adventure.text.format.NamedTextColor.RED)); return; }
            boolean there;
            arriving.add(p.getUniqueId());
            try { there = p.teleport(at, PlayerTeleportEvent.TeleportCause.PLUGIN); } finally { arriving.remove(p.getUniqueId()); }
            if (there) { p.setFallDistance(0); p.setPortalCooldown(40); w.playSound(at, Sound.ENTITY_ENDERMAN_TELEPORT, .7f, .8f); }
        });
    }

    /** Animals, carts and dropped things stay on their side: the game would put them at the exit's coordinates in this world. */
    @EventHandler(ignoreCancelled = true)
    public void onEntity(EntityTeleportEndGatewayEvent e) {
        String to = e.getGateway().getPersistentDataContainer().get(worldKey, PersistentDataType.STRING);
        if (to != null && !to.equals(e.getEntity().getWorld().getKey().toString())) { e.setCancelled(true); e.getEntity().setPortalCooldown(100); }
    }

    @EventHandler(ignoreCancelled = true)
    public void onVoid(EntityDamageEvent e) {
        if (e.getCause() != EntityDamageEvent.DamageCause.VOID || !(e.getEntity() instanceof Player p) || !plugin.settings().noGround.contains(p.getWorld().getKey().getKey())) return;
        e.setCancelled(true);
        p.setFallDistance(0); p.setVelocity(new org.bukkit.util.Vector());
        p.teleport(p.getWorld().getSpawnLocation().add(.5, 0, .5));
        p.setFallDistance(0);
        p.sendActionBar(net.kyori.adventure.text.Component.text("You drifted off. Back to the landing pad.", net.kyori.adventure.text.format.NamedTextColor.AQUA));
    }
}
