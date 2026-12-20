package com.mncoleman.mc.mythos.beasts;

import com.mncoleman.mc.mythos.MythosPlugin;
import kr.toxicity.model.api.BetterModel;
import kr.toxicity.model.api.bukkit.platform.BukkitAdapter;
import kr.toxicity.model.api.event.MountModelEvent;
import kr.toxicity.model.api.mount.MountControllers;
import kr.toxicity.model.api.nms.HitBox;
import kr.toxicity.model.api.tracker.EntityTracker;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Location;
import org.bukkit.NamespacedKey;
import org.bukkit.Particle;
import org.bukkit.Sound;
import org.bukkit.attribute.Attribute;
import org.bukkit.block.Block;
import org.bukkit.entity.Entity;
import org.bukkit.entity.EntityType;
import org.bukkit.entity.Player;
import org.bukkit.entity.Wolf;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.world.EntitiesLoadEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;

import java.util.HashMap;
import java.util.Map;
import java.util.UUID;

/**
 * Shadewing: an original night dragon you hatch, ride and fly (model and riding by
 * BetterModel; models/shadewing.bbmodel is our own design).
 *
 * The dragon is an invisible, silent tamed wolf carrying the BetterModel model: the
 * wolf gives it an owner, following and sitting for free. BetterModel's model hitbox
 * (bone b_body, seat bone p_seat) is set to its FLY controller, so the owner right-clicks
 * the dragon to mount and steers with the movement keys; jump climbs. Only the owner can
 * ride it. While ridden in the air the model plays "fly" (wing beats) or "glide" when
 * coasting down; on the ground BetterModel's built-in idle and walk take over.
 */
public final class Dragons implements Listener {
    public static final String MODEL = "shadewing";
    public static final String EGG = "shadewing_egg";

    private final MythosPlugin plugin;
    private final NamespacedKey dragonKey;
    /** Current flight animation per dragon, so it's only switched when the state changes. */
    private final Map<UUID, String> state = new HashMap<>();

    public Dragons(MythosPlugin plugin) {
        this.plugin = plugin;
        this.dragonKey = new NamespacedKey(plugin, "dragon");
    }

    public boolean isDragon(Entity e) {
        return e.getPersistentDataContainer().has(dragonKey, PersistentDataType.STRING);
    }

    // ------------------------------------------------------------------ hatching

    @EventHandler(ignoreCancelled = false)
    public void onUseEgg(PlayerInteractEvent e) {
        if (e.getAction() != Action.RIGHT_CLICK_BLOCK || e.getHand() != EquipmentSlot.HAND) return;
        ItemStack it = e.getItem();
        if (!plugin.items().is(it, EGG)) return;
        e.setCancelled(true);
        Block b = e.getClickedBlock();
        if (b == null) return;
        Player p = e.getPlayer();
        Location at = b.getRelative(e.getBlockFace()).getLocation().add(0.5, 0, 0.5);
        if (BetterModel.modelOrNull(MODEL) == null) {
            p.sendActionBar(Component.text("The egg won't hatch here yet (the dragon model isn't loaded).", NamedTextColor.RED));
            return;
        }
        it.setAmount(it.getAmount() - 1);
        p.sendActionBar(Component.text("The egg cracks...", NamedTextColor.AQUA));
        at.getWorld().playSound(at, Sound.BLOCK_SNIFFER_EGG_CRACK, 1f, 0.7f);
        for (int i = 1; i <= 3; i++) {
            int k = i;
            plugin.getServer().getScheduler().runTaskLater(plugin, () -> {
                at.getWorld().spawnParticle(Particle.SMOKE, at.clone().add(0, 0.5, 0), 20 * k, 0.4, 0.4, 0.4, 0.02);
                at.getWorld().playSound(at, Sound.BLOCK_SNIFFER_EGG_CRACK, 1f, 0.6f + 0.1f * k);
            }, 20L * k);
        }
        plugin.getServer().getScheduler().runTaskLater(plugin, () -> hatch(p, at), 80L);
    }

    /** A grown, saddled Shadewing for a player, beside them (Claude's pet tool / console). */
    public String spawnFor(Player owner) {
        if (BetterModel.modelOrNull(MODEL) == null) return "The dragon model isn't loaded.";
        Location at = owner.getLocation().clone().add(owner.getLocation().getDirection().setY(0).normalize().multiply(-3));
        at.setY(owner.getLocation().getY());
        hatch(owner, at);
        return "Spawned a Shadewing for " + owner.getName() + ".";
    }

    private void hatch(Player owner, Location at) {
        Wolf w = (Wolf) at.getWorld().spawnEntity(at, EntityType.WOLF);
        w.setTamed(true);
        w.setOwner(owner);
        w.setInvisible(true);
        w.setSilent(true);
        w.setPersistent(true);
        w.setRemoveWhenFarAway(false);
        w.setCollarColor(org.bukkit.DyeColor.BLACK);
        var hp = w.getAttribute(Attribute.MAX_HEALTH);
        if (hp != null) hp.setBaseValue(120);
        w.setHealth(120);
        var spd = w.getAttribute(Attribute.MOVEMENT_SPEED);
        if (spd != null) spd.setBaseValue(0.42);
        var fly = w.getAttribute(Attribute.FLYING_SPEED);
        if (fly != null) fly.setBaseValue(0.9);
        w.getPersistentDataContainer().set(dragonKey, PersistentDataType.STRING, MODEL);
        w.customName(Component.text(owner.getName() + "'s Shadewing", NamedTextColor.DARK_AQUA));
        w.setCustomNameVisible(false);
        attach(w);
        at.getWorld().playSound(at, Sound.ENTITY_ENDER_DRAGON_GROWL, 0.6f, 1.8f);
        at.getWorld().spawnParticle(Particle.END_ROD, at.clone().add(0, 1, 0), 40, 1, 1, 1, 0.05);
        owner.sendMessage(Component.text("Your Shadewing is here! Right-click it to ride. Hold jump to climb, "
            + "look where you want to go, and press sneak on the ground to get off.", NamedTextColor.AQUA));
    }

    /** Puts the model on a dragon's wolf and makes its hitbox a flying mount. */
    private EntityTracker attach(Wolf w) {
        var renderer = BetterModel.modelOrNull(MODEL);
        if (renderer == null) return null;
        EntityTracker t = renderer.getOrCreate(BukkitAdapter.adapt(w));
        HitBox hb = t.hitbox(null, bone -> bone.name().rawName().equals("b_body"));
        if (hb != null) hb.mountController(MountControllers.FLY);
        return t;
    }

    /** After a restart or chunk load: make sure every dragon still wears its model. */
    @EventHandler
    public void onLoad(EntitiesLoadEvent e) {
        for (Entity en : e.getEntities()) {
            if (en instanceof Wolf w && isDragon(w) && BetterModel.registryOrNull(w.getUniqueId()) == null) {
                plugin.getServer().getScheduler().runTask(plugin, () -> { if (w.isValid()) attach(w); });
            }
        }
    }

    /** Right-click (holding anything) climbs on; sneak + right-click keeps the wolf's sit/stand. */
    @EventHandler(ignoreCancelled = false)
    public void onClickDragon(org.bukkit.event.player.PlayerInteractEntityEvent e) {
        if (!(e.getRightClicked() instanceof Wolf w) || !isDragon(w)) return;
        Player p = e.getPlayer();
        if (p.isSneaking()) return;
        e.setCancelled(true);
        if (e.getHand() != org.bukkit.inventory.EquipmentSlot.HAND) return;
        if (w.getOwnerUniqueId() != null && !w.getOwnerUniqueId().equals(p.getUniqueId())) {
            p.sendActionBar(Component.text("This Shadewing only lets its rider on.", NamedTextColor.GRAY));
            return;
        }
        var reg = BetterModel.registryOrNull(w.getUniqueId());
        EntityTracker t = reg == null ? attach(w) : reg.tracker(MODEL);
        if (t == null) return;
        HitBox hb = t.hitbox(null, bone -> bone.name().rawName().equals("b_body"));
        if (hb == null) return;
        if (hb.mountController() != MountControllers.FLY) hb.mountController(MountControllers.FLY);
        w.setSitting(false);
        hb.mount(BukkitAdapter.adapt(p));
    }

    /** Only the owner rides their dragon. */
    public void onMount(MountModelEvent e) {
        Entity src = plugin.getServer().getEntity(e.tracker().registry().uuid());
        if (!(src instanceof Wolf w) || !isDragon(w)) return;
        Entity rider = plugin.getServer().getEntity(e.entity().uuid());
        if (rider instanceof Player p && w.getOwnerUniqueId() != null && !w.getOwnerUniqueId().equals(p.getUniqueId())) {
            e.setCancelled(true);
            p.sendActionBar(Component.text("This Shadewing only lets its rider on.", NamedTextColor.GRAY));
        }
    }

    // ------------------------------------------------------------------ flight animations

    /** Every few ticks: wing beats while climbing or level flying, a glide while coasting down. */
    public void tick() {
        for (var world : plugin.getServer().getWorlds()) {
            for (Wolf w : world.getEntitiesByClass(Wolf.class)) {
                if (!isDragon(w)) continue;
                var reg = BetterModel.registryOrNull(w.getUniqueId());
                EntityTracker t = reg == null ? null : reg.tracker(MODEL);
                if (t == null) continue;
                boolean ridden = !w.getPassengers().isEmpty() || hasRider(t);
                String want = null;
                if (ridden && !w.isOnGround()) {
                    double vy = w.getVelocity().getY();
                    want = vy < -0.12 ? "glide" : "fly";
                }
                String cur = state.get(w.getUniqueId());
                if (java.util.Objects.equals(cur, want)) continue;
                if (cur != null) t.stopAnimation(cur);
                if (want != null) t.animate(want);
                if (want == null) state.remove(w.getUniqueId()); else state.put(w.getUniqueId(), want);
            }
        }
    }

    private static boolean hasRider(EntityTracker t) {
        HitBox hb = t.hitbox(null, bone -> bone.name().rawName().equals("b_body"));
        return hb != null && hb.hasMountDriver();
    }
}
