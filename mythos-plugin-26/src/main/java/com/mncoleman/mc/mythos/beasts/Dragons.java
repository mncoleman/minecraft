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
    public static final String MODEL = "shadewing";      // default kind
    public static final String EGG = "shadewing_egg";

    /** The dragon kinds: model name = kind id = PDC value; each has an egg and a ridden attack. */
    public enum Kind {
        SHADEWING("shadewing", "Shadewing", NamedTextColor.DARK_AQUA, "fireballs"),
        EMBERWING("emberwing", "Emberwing", NamedTextColor.RED, "fire breath");
        public final String id, title, attack; public final NamedTextColor color;
        Kind(String id, String title, NamedTextColor color, String attack) { this.id = id; this.title = title; this.color = color; this.attack = attack; }
        public String egg() { return id + "_egg"; }
        public static Kind of(String s) {
            for (Kind k : values()) if (k.id.equalsIgnoreCase(s == null ? "" : s)) return k;
            return null;
        }
    }

    public Kind kindOf(Entity e) {
        Kind k = Kind.of(e.getPersistentDataContainer().get(dragonKey, PersistentDataType.STRING));
        return k == null ? Kind.SHADEWING : k;
    }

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
        Kind kind = null;
        for (Kind k : Kind.values()) if (plugin.items().is(it, k.egg())) kind = k;
        if (kind == null) return;
        final Kind hatchKind = kind;
        e.setCancelled(true);
        Block b = e.getClickedBlock();
        if (b == null) return;
        Player p = e.getPlayer();
        Location at = b.getRelative(e.getBlockFace()).getLocation().add(0.5, 0, 0.5);
        if (BetterModel.modelOrNull(kind.id) == null) {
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
        plugin.getServer().getScheduler().runTaskLater(plugin, () -> hatch(p, at, hatchKind), 80L);
    }

    /** A grown, saddled dragon for a player, beside them (Claude's pet tool / console). */
    public String spawnFor(Player owner) { return spawnFor(owner, Kind.SHADEWING); }

    public String spawnFor(Player owner, Kind kind) {
        if (BetterModel.modelOrNull(kind.id) == null) return "The " + kind.title + " model isn't loaded.";
        Location at = owner.getLocation().clone().add(owner.getLocation().getDirection().setY(0).normalize().multiply(-3));
        at.setY(owner.getLocation().getY());
        hatch(owner, at, kind);
        return "Spawned a " + kind.title + " for " + owner.getName() + ".";
    }

    private void hatch(Player owner, Location at, Kind kind) {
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
        w.getPersistentDataContainer().set(dragonKey, PersistentDataType.STRING, kind.id);
        w.customName(Component.text(owner.getName() + "'s " + kind.title, kind.color));
        w.setCustomNameVisible(false);
        attach(w);
        at.getWorld().playSound(at, Sound.ENTITY_ENDER_DRAGON_GROWL, 0.6f, 1.8f);
        at.getWorld().spawnParticle(Particle.END_ROD, at.clone().add(0, 1, 0), 40, 1, 1, 1, 0.05);
        owner.sendMessage(Component.text("Your " + kind.title + " is here! Right-click it to ride. Hold jump to climb, "
            + "look where you want to go, left-click for " + kind.attack + ". Sneak on the ground to get off, or double-tap sneak in the air.", NamedTextColor.AQUA));
    }

    /** Puts the model on a dragon's wolf and makes its hitbox a flying mount. */
    private EntityTracker attach(Wolf w) {
        var renderer = BetterModel.modelOrNull(kindOf(w).id);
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
            p.sendActionBar(Component.text("This dragon only lets its rider on.", NamedTextColor.GRAY));
            return;
        }
        var reg = BetterModel.registryOrNull(w.getUniqueId());
        EntityTracker t = reg == null ? attach(w) : reg.tracker(kindOf(w).id);
        if (t == null) return;
        HitBox hb = t.hitbox(null, bone -> bone.name().rawName().equals("b_body"));
        if (hb == null) return;
        if (hb.mountController() != MountControllers.FLY) hb.mountController(MountControllers.FLY);
        w.setSitting(false);
        attackReady.put(p.getUniqueId(), System.currentTimeMillis() + 800);   // the mounting click isn't a shot
        hb.mount(BukkitAdapter.adapt(p));
    }

    private final java.util.Map<java.util.UUID, Long> lastSneak = new java.util.HashMap<>();

    /** Getting off: sneak near the ground, or double-tap sneak in the air (slow fall). */
    @EventHandler
    public void onSneak(org.bukkit.event.player.PlayerToggleSneakEvent e) {
        if (!e.isSneaking()) return;
        Player p = e.getPlayer();
        if (p.getVehicle() == null) return;
        Wolf dragon = null;
        for (Entity en : p.getNearbyEntities(8, 8, 8)) {
            if (en instanceof Wolf w && isDragon(w)) { dragon = w; break; }
        }
        if (dragon == null) return;
        long now = System.currentTimeMillis();
        Long prev = lastSneak.put(p.getUniqueId(), now);
        boolean doubleTap = prev != null && now - prev < 450;
        var below = dragon.getLocation().clone();
        boolean nearGround = dragon.isOnGround();
        for (int i = 1; i <= 2 && !nearGround; i++) nearGround = !below.clone().subtract(0, i, 0).getBlock().isPassable();
        if (!nearGround && !doubleTap) {
            p.sendActionBar(Component.text("Double-tap sneak to jump off (you'll float down).", NamedTextColor.GRAY));
            return;
        }
        var reg = BetterModel.registryOrNull(dragon.getUniqueId());
        EntityTracker t = reg == null ? null : reg.tracker(kindOf(dragon).id);
        HitBox hb = t == null ? null : t.hitbox(null, bone -> bone.name().rawName().equals("b_body"));
        if (hb != null) hb.dismount(BukkitAdapter.adapt(p));
        p.leaveVehicle();
        if (!nearGround) p.addPotionEffect(new org.bukkit.potion.PotionEffect(org.bukkit.potion.PotionEffectType.SLOW_FALLING, 200, 0, false, false, true));
        lastSneak.remove(p.getUniqueId());
    }

    // ------------------------------------------------------------------ ridden attacks

    private final Map<UUID, Long> attackReady = new HashMap<>();
    private NamespacedKey shotKey;

    /** The dragon this player is riding (their own, within reach of the seat), or null. */
    private Wolf riddenBy(Player p) {
        if (p.getVehicle() == null) return null;
        for (Entity en : p.getNearbyEntities(8, 8, 8)) {
            if (en instanceof Wolf w && isDragon(w) && p.getUniqueId().equals(w.getOwnerUniqueId())) return w;
        }
        return null;
    }

    /** Left-click (an arm swing) while riding: Shadewing shoots a fireball, Emberwing breathes fire. */
    @EventHandler
    public void onSwing(org.bukkit.event.player.PlayerAnimationEvent e) {
        Player p = e.getPlayer();
        Wolf w = riddenBy(p);
        if (w == null) return;
        long now = System.currentTimeMillis();
        if (now < attackReady.getOrDefault(p.getUniqueId(), 0L)) return;
        Kind k = kindOf(w);
        var dir = p.getEyeLocation().getDirection().normalize();
        Location mouth = w.getLocation().clone().add(0, 1.6, 0).add(dir.clone().multiply(3.2));
        if (k == Kind.EMBERWING) { attackReady.put(p.getUniqueId(), now + 2500); breathe(p, w); }
        else { attackReady.put(p.getUniqueId(), now + 1000); fireball(p, mouth, dir); }
    }

    private void fireball(Player p, Location from, org.bukkit.util.Vector dir) {
        if (shotKey == null) shotKey = new NamespacedKey(plugin, "dragon_shot");
        var fb = from.getWorld().spawn(from, org.bukkit.entity.LargeFireball.class, f -> {
            f.setShooter(p);
            f.setDirection(dir.clone().multiply(0.25));
            f.setVelocity(dir.clone().multiply(1.6));
            f.setIsIncendiary(false);
            f.setYield(0f);
            f.getPersistentDataContainer().set(shotKey, PersistentDataType.STRING, p.getUniqueId().toString());
        });
        from.getWorld().playSound(from, Sound.ENTITY_GHAST_SHOOT, 1f, 0.8f);
        plugin.getServer().getScheduler().runTaskLater(plugin, () -> { if (fb.isValid()) fb.remove(); }, 200L);
    }

    /** Our fireballs: a blast that hurts mobs and players but never breaks blocks or lights fires. */
    @EventHandler
    public void onShotHit(org.bukkit.event.entity.ProjectileHitEvent e) {
        if (shotKey == null || !(e.getEntity() instanceof org.bukkit.entity.Fireball f)) return;
        String owner = f.getPersistentDataContainer().get(shotKey, PersistentDataType.STRING);
        if (owner == null) return;
        if (e.getHitEntity() != null && (isDragon(e.getHitEntity()) || e.getHitEntity().getUniqueId().toString().equals(owner)
                || e.getHitEntity() instanceof org.bukkit.entity.Interaction)) { e.setCancelled(true); return; }
        e.setCancelled(true);
        Location at = f.getLocation();
        f.remove();
        Player shooter = plugin.getServer().getPlayer(UUID.fromString(owner));
        at.getWorld().createExplosion(at, 2.5f, false, false, shooter);
    }

    @EventHandler
    public void onShotPrime(org.bukkit.event.entity.ExplosionPrimeEvent e) {
        if (shotKey != null && e.getEntity().getPersistentDataContainer().has(shotKey, PersistentDataType.STRING)) e.setCancelled(true);
    }

    /** A rider is never hurt by their own dragon's attack, and the dragon isn't either. */
    @EventHandler(ignoreCancelled = true)
    public void onOwnFire(org.bukkit.event.entity.EntityDamageByEntityEvent e) {
        if (!(e.getDamager() instanceof Player p)) return;
        Entity v = e.getEntity();
        if (v.equals(p) && riddenBy(p) != null) e.setCancelled(true);
        else if (isDragon(v) && v instanceof Wolf w && p.getUniqueId().equals(w.getOwnerUniqueId())) e.setCancelled(true);
    }

    @EventHandler(ignoreCancelled = true)
    public void onRiderBlast(org.bukkit.event.entity.EntityDamageEvent e) {
        if (e.getCause() != org.bukkit.event.entity.EntityDamageEvent.DamageCause.ENTITY_EXPLOSION
            && e.getCause() != org.bukkit.event.entity.EntityDamageEvent.DamageCause.BLOCK_EXPLOSION) return;
        if (isDragon(e.getEntity()) || (e.getEntity() instanceof Player p && riddenBy(p) != null)) e.setCancelled(true);
    }

    /** About a second of flame from the jaws: burns and hurts what's in the cone, never blocks. */
    private void breathe(Player p, Wolf w) {
        w.getWorld().playSound(w.getLocation(), Sound.ENTITY_BLAZE_SHOOT, 1.2f, 0.6f);
        w.getWorld().playSound(w.getLocation(), Sound.ITEM_FIRECHARGE_USE, 1f, 0.7f);
        for (int i = 0; i < 12; i++) {
            plugin.getServer().getScheduler().runTaskLater(plugin, () -> {
                if (!w.isValid() || !p.isOnline()) return;
                var dir = p.getEyeLocation().getDirection().normalize();
                Location mouth = w.getLocation().clone().add(0, 1.6, 0).add(dir.clone().multiply(3.2));
                var hit = new java.util.HashSet<UUID>();
                for (double d = 0; d <= 10; d += 0.8) {
                    Location pt = mouth.clone().add(dir.clone().multiply(d));
                    double r = 0.25 + d * 0.12;
                    pt.getWorld().spawnParticle(Particle.FLAME, pt, 6, r, r, r, 0.02);
                    if (((int) (d * 10)) % 24 == 0) pt.getWorld().spawnParticle(Particle.LARGE_SMOKE, pt, 1, r, r, r, 0.01);
                    if (!pt.getBlock().isPassable()) break;
                    for (Entity en : pt.getWorld().getNearbyEntities(pt, r + 0.6, r + 0.6, r + 0.6)) {
                        if (!(en instanceof org.bukkit.entity.LivingEntity le) || en.equals(p) || isDragon(en) || !hit.add(en.getUniqueId())) continue;
                        if (en instanceof org.bukkit.entity.Tameable tm && p.getUniqueId().equals(tm.getOwnerUniqueId())) continue;
                        le.setFireTicks(Math.max(le.getFireTicks(), 80));
                        le.damage(2.5, p);
                    }
                }
            }, i * 2L);
        }
    }

    /** Only the owner rides their dragon. */
    public void onMount(MountModelEvent e) {
        Entity src = plugin.getServer().getEntity(e.tracker().registry().uuid());
        if (!(src instanceof Wolf w) || !isDragon(w)) return;
        Entity rider = plugin.getServer().getEntity(e.entity().uuid());
        if (rider instanceof Player p && w.getOwnerUniqueId() != null && !w.getOwnerUniqueId().equals(p.getUniqueId())) {
            e.setCancelled(true);
            p.sendActionBar(Component.text("This dragon only lets its rider on.", NamedTextColor.GRAY));
        }
    }

    // ------------------------------------------------------------------ flight animations

    /** Every few ticks: wing beats while climbing or level flying, a glide while coasting down. */
    public void tick() {
        for (var world : plugin.getServer().getWorlds()) {
            for (Wolf w : world.getEntitiesByClass(Wolf.class)) {
                if (!isDragon(w)) continue;
                var reg = BetterModel.registryOrNull(w.getUniqueId());
                EntityTracker t = reg == null ? null : reg.tracker(kindOf(w).id);
                if (t == null) continue;
                boolean ridden = !w.getPassengers().isEmpty() || hasRider(t);
                boolean esc = !ridden && escort(w);
                String want = null;
                if (esc) want = "fly";
                else if (ridden && !w.isOnGround()) {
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

    // ------------------------------------------------------------------ elytra escort

    private final java.util.Set<UUID> escorting = new java.util.HashSet<>();

    /** While the owner glides with an elytra, an unridden, standing dragon flies at their side. */
    private boolean escort(Wolf w) {
        Player o = w.getOwnerUniqueId() == null ? null : plugin.getServer().getPlayer(w.getOwnerUniqueId());
        boolean go = o != null && o.isGliding() && !w.isSitting() && o.getWorld().equals(w.getWorld());
        if (!go) {
            if (escorting.remove(w.getUniqueId())) { w.setGravity(true); w.setAware(true); w.setFallDistance(0); }
            return false;
        }
        if (escorting.add(w.getUniqueId())) { w.setAware(false); w.setGravity(false); }
        var look = o.getLocation().getDirection().setY(0);
        if (look.lengthSquared() < 1e-4) look = new org.bukkit.util.Vector(0, 0, 1);
        look.normalize();
        var side = new org.bukkit.util.Vector(-look.getZ(), 0, look.getX());       // to the owner's right
        Location target = o.getLocation().clone().add(side.multiply(5)).add(0, 1.5, 0).add(look.multiply(-2));
        double dist = w.getLocation().distance(target);
        if (dist > 48) { w.teleport(target); return true; }
        var v = target.toVector().subtract(w.getLocation().toVector()).multiply(0.3).add(o.getVelocity());
        if (v.length() > 3.0) v.normalize().multiply(3.0);
        w.setVelocity(v);
        w.setRotation(o.getLocation().getYaw(), 0);
        w.setFallDistance(0);
        return true;
    }

    /** Dragons never take fall damage (landing after an escort or a ride). */
    @EventHandler(ignoreCancelled = true)
    public void onDragonFall(org.bukkit.event.entity.EntityDamageEvent e) {
        if (e.getCause() == org.bukkit.event.entity.EntityDamageEvent.DamageCause.FALL && isDragon(e.getEntity())) e.setCancelled(true);
    }

    private static boolean hasRider(EntityTracker t) {
        HitBox hb = t.hitbox(null, bone -> bone.name().rawName().equals("b_body"));
        return hb != null && hb.hasMountDriver();
    }
}
