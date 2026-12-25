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
import org.bukkit.Material;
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
        this.harnessKey = new NamespacedKey(plugin, "dragon_harness");
        this.petShotKey = new NamespacedKey(plugin, "dragon_pet_shot");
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
        owner.sendMessage(Component.text("Sneak + right-click it to sit/stay or stand. Blow a goat horn (or /dragon beckon) to call it to you. "
            + "Right-click it with a harness and a friend can ride behind you. It fights beside you like a wolf, with " + kind.attack + ".", NamedTextColor.GRAY));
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
            if (en instanceof Wolf w && isDragon(w)) {
                // a flight cut short by a restart leaves the wolf weightless and without AI: put both back
                if (!escorting.contains(w.getUniqueId()) && !beckoning.containsKey(w.getUniqueId())) { w.setGravity(true); w.setAware(true); }
                if (BetterModel.registryOrNull(w.getUniqueId()) == null)
                    plugin.getServer().getScheduler().runTask(plugin, () -> { if (w.isValid()) attach(w); });
            }
        }
    }

    /**
     * The owner: right-click climbs on, sneak + right-click sits / stands it (like a wolf),
     * right-click with a harness puts one on, with shears takes it off.
     * Anyone else: right-click a harnessed dragon to ride pillion behind the saddle.
     */
    @EventHandler(priority = org.bukkit.event.EventPriority.LOW)
    public void onClickDragon(org.bukkit.event.player.PlayerInteractEntityEvent e) {
        // A click on the model lands on BetterModel's hitbox (an Interaction) first; BetterModel mounts on it at
        // MONITOR unless cancelled, then forwards the click to the wolf. We decide here and cancel, so neither runs.
        Entity clicked = e.getRightClicked();
        Wolf w = dragonOf(clicked);
        Player p = e.getPlayer();
        if (DEBUG_CLICKS) plugin.getLogger().info("[dragon-click] " + p.getName() + " clicked " + clicked.getType() + " (" + clicked.getClass().getSimpleName()
                + ") hand=" + e.getHand() + " sneak=" + p.isSneaking() + " cancelled=" + e.isCancelled() + " dragon=" + (w != null) + " vehicle=" + (p.getVehicle() != null));
        if (w == null) return;
        if (p.getVehicle() != null) {                   // already riding: leave the hitbox click to BetterModel
            if (clicked instanceof Wolf) e.setCancelled(true);
            return;
        }
        e.setCancelled(true);
        // One action per click: the main-hand event normally; an off-hand event only if no main-hand one came this tick
        // (some clients, and BetterModel hitboxes, can report the click on the off hand).
        long tick = org.bukkit.Bukkit.getCurrentTick();
        Long last = clickTick.get(p.getUniqueId());
        if (last != null && last == tick) return;
        if (e.getHand() != org.bukkit.inventory.EquipmentSlot.HAND && e.getHand() != org.bukkit.inventory.EquipmentSlot.OFF_HAND) return;
        clickTick.put(p.getUniqueId(), tick);
        boolean owner = w.getOwnerUniqueId() == null || w.getOwnerUniqueId().equals(p.getUniqueId());
        if (DEBUG_CLICKS) plugin.getLogger().info("[dragon-click] owner=" + owner + " sitting=" + w.isSitting());
        ItemStack held = p.getInventory().getItemInMainHand();
        if (owner && isHarness(held)) { putHarness(w, p, held); return; }
        if (owner && p.isSneaking()) { setSitting(w, p, !w.isSitting()); return; }
        if (owner && held.getType() == Material.SHEARS && harnessOf(w) != null) { takeHarness(w, p); return; }
        if (!owner) {
            if (p.isSneaking()) return;
            if (harnessOf(w) != null) mountPillion(w, p);
            else p.sendActionBar(Component.text("This dragon only lets its rider on. With a harness it could carry you behind them.", NamedTextColor.GRAY));
            return;
        }
        var reg = BetterModel.registryOrNull(w.getUniqueId());
        EntityTracker t = reg == null ? attach(w) : reg.tracker(kindOf(w).id);
        if (DEBUG_CLICKS) plugin.getLogger().info("[dragon-click] registry=" + (reg != null) + " tracker=" + (t != null));
        if (t == null) return;
        HitBox hb = t.hitbox(null, bone -> bone.name().rawName().equals("b_body"));
        if (DEBUG_CLICKS) plugin.getLogger().info("[dragon-click] body hitbox=" + (hb != null));
        if (hb == null) return;
        if (hb.mountController() != MountControllers.FLY) hb.mountController(MountControllers.FLY);
        w.setSitting(false);
        stopBeckon(w);                                  // gravity and AI back on before BetterModel notes them at mount
        if (escorting.remove(w.getUniqueId())) { w.setGravity(true); w.setAware(true); }
        attackReady.put(p.getUniqueId(), System.currentTimeMillis() + 800);   // the mounting click isn't a shot
        hb.mount(BukkitAdapter.adapt(p));
    }

    private static final boolean DEBUG_CLICKS = false;   // set true to log each dragon click path
    private final java.util.Map<java.util.UUID, Long> clickTick = new java.util.HashMap<>();

    /** The dragon behind a clicked entity: the wolf itself, or one of its BetterModel hitboxes. */
    private Wolf dragonOf(Entity clicked) {
        if (clicked instanceof Wolf w) return isDragon(w) ? w : null;
        if (clicked instanceof HitBox hb && plugin.getServer().getEntity(hb.source().uuid()) instanceof Wolf w && isDragon(w)) return w;
        return null;
    }

    private final java.util.Map<java.util.UUID, Long> lastSneak = new java.util.HashMap<>();

    /** Getting off: sneak near the ground, or double-tap sneak in the air. */
    @EventHandler
    public void onSneak(org.bukkit.event.player.PlayerToggleSneakEvent e) {
        if (!e.isSneaking()) return;
        Player p = e.getPlayer();
        if (p.getVehicle() == null || inJet(p)) return;
        Wolf back = pillionDragon(p);
        Wolf dragon = back;
        if (dragon == null) for (Entity en : p.getNearbyEntities(8, 8, 8)) {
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
            p.sendActionBar(Component.text("Double-tap sneak to jump off.", NamedTextColor.GRAY));
            return;
        }
        if (back != null) { dropPillion(back); lastSneak.remove(p.getUniqueId()); return; }
        var reg = BetterModel.registryOrNull(dragon.getUniqueId());
        EntityTracker t = reg == null ? null : reg.tracker(kindOf(dragon).id);
        HitBox hb = t == null ? null : t.hitbox(null, bone -> bone.name().rawName().equals("b_body"));
        if (hb != null) hb.dismount(BukkitAdapter.adapt(p));
        p.leaveVehicle();
        lastSneak.remove(p.getUniqueId());
    }

    // ------------------------------------------------------------------ ridden attacks

    /** Sitting in a Stealth Jet, not on a dragon that happens to be close by. */
    private boolean inJet(Player p) { return plugin.dropships() != null && plugin.dropships().aboard(p) != null; }

    private final Map<UUID, Long> attackReady = new HashMap<>();
    private NamespacedKey shotKey;

    /** The dragon this player is riding (their own, within reach of the seat), or null. */
    private Wolf riddenBy(Player p) {
        if (p.getVehicle() == null || inJet(p) || pillionDragon(p) != null) return null;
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
        if (!(e.getEntity() instanceof org.bukkit.entity.Fireball f)) return;
        if (f.getPersistentDataContainer().has(petShotKey, PersistentDataType.STRING)) { petShotHit(e, f); return; }
        if (shotKey == null) return;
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
        var pdc = e.getEntity().getPersistentDataContainer();
        if ((shotKey != null && pdc.has(shotKey, PersistentDataType.STRING)) || pdc.has(petShotKey, PersistentDataType.STRING)) e.setCancelled(true);
    }

    /** A rider (or pillion passenger) is never hurt by their own dragon's attack, and the dragon isn't either. */
    @EventHandler(ignoreCancelled = true)
    public void onOwnFire(org.bukkit.event.entity.EntityDamageByEntityEvent e) {
        if (!(e.getDamager() instanceof Player p)) return;
        Entity v = e.getEntity();
        if (v.equals(p) && riddenBy(p) != null) e.setCancelled(true);
        else if (isDragon(v) && v instanceof Wolf w && p.getUniqueId().equals(w.getOwnerUniqueId())) e.setCancelled(true);
        else if (v instanceof Player q && pillionDragon(q) instanceof Wolf w && p.getUniqueId().equals(w.getOwnerUniqueId())) e.setCancelled(true);
    }

    @EventHandler(ignoreCancelled = true)
    public void onRiderBlast(org.bukkit.event.entity.EntityDamageEvent e) {
        if (e.getCause() != org.bukkit.event.entity.EntityDamageEvent.DamageCause.ENTITY_EXPLOSION
            && e.getCause() != org.bukkit.event.entity.EntityDamageEvent.DamageCause.BLOCK_EXPLOSION) return;
        if (isDragon(e.getEntity()) || (e.getEntity() instanceof Player p && (riddenBy(p) != null || pillionDragon(p) != null))) e.setCancelled(true);
    }

    /** About a second of flame from the jaws: burns and hurts what's in the cone, never blocks. */
    private void breathe(Player p, Wolf w) {
        breathe(w, () -> p.isOnline() ? p.getEyeLocation().getDirection().normalize() : null, p, en -> {
            if (en.equals(p)) return false;
            return !(en instanceof org.bukkit.entity.Tameable tm && p.getUniqueId().equals(tm.getOwnerUniqueId()));
        });
    }

    /** The flame itself: aimed by dir (null stops it), hurts what mayHurt allows, credited to attacker. */
    private void breathe(Wolf w, java.util.function.Supplier<org.bukkit.util.Vector> aim, Entity attacker,
                         java.util.function.Predicate<Entity> mayHurt) {
        w.getWorld().playSound(w.getLocation(), Sound.ENTITY_BLAZE_SHOOT, 1.2f, 0.6f);
        w.getWorld().playSound(w.getLocation(), Sound.ITEM_FIRECHARGE_USE, 1f, 0.7f);
        for (int i = 0; i < 12; i++) {
            plugin.getServer().getScheduler().runTaskLater(plugin, () -> {
                if (!w.isValid()) return;
                var dir = aim.get();
                if (dir == null) return;
                Location mouth = w.getLocation().clone().add(0, 1.6, 0).add(dir.clone().multiply(3.2));
                var hit = new java.util.HashSet<UUID>();
                for (double d = 0; d <= 10; d += 0.8) {
                    Location pt = mouth.clone().add(dir.clone().multiply(d));
                    double r = 0.25 + d * 0.12;
                    pt.getWorld().spawnParticle(Particle.FLAME, pt, 6, r, r, r, 0.02);
                    if (((int) (d * 10)) % 24 == 0) pt.getWorld().spawnParticle(Particle.LARGE_SMOKE, pt, 1, r, r, r, 0.01);
                    if (!pt.getBlock().isPassable()) break;
                    for (Entity en : pt.getWorld().getNearbyEntities(pt, r + 0.6, r + 0.6, r + 0.6)) {
                        if (!(en instanceof org.bukkit.entity.LivingEntity le) || isDragon(en) || !mayHurt.test(en) || !hit.add(en.getUniqueId())) continue;
                        le.setFireTicks(Math.max(le.getFireTicks(), 80));
                        le.damage(2.5, attacker);
                    }
                }
            }, i * 2L);
        }
    }

    /** Only the owner rides their dragon; the harness seat takes anyone while a harness is on. */
    public void onMount(MountModelEvent e) {
        Entity src = plugin.getServer().getEntity(e.tracker().registry().uuid());
        if (!(src instanceof Wolf w) || !isDragon(w)) return;
        Entity rider = plugin.getServer().getEntity(e.entity().uuid());
        if (e.bone() != null && PILLION.equals(e.bone().name().rawName())) {
            if (harnessOf(w) == null || !(rider instanceof Player)) unmount(e);
            return;
        }
        if (rider instanceof Player p && w.getOwnerUniqueId() != null && !w.getOwnerUniqueId().equals(p.getUniqueId())) {
            unmount(e);
            p.sendActionBar(Component.text("This dragon only lets its rider on.", NamedTextColor.GRAY));
        }
    }

    /** BetterModel raises MountModelEvent after the rider is already on, so a refusal also takes them off. */
    private void unmount(MountModelEvent e) {
        e.setCancelled(true);
        HitBox hb = e.hitbox();
        var who = e.entity();
        plugin.getServer().getScheduler().runTask(plugin, () -> {
            if (hb != null) hb.dismount(who);
            Entity rider = plugin.getServer().getEntity(who.uuid());
            if (rider != null) rider.leaveVehicle();
        });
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
                if (ridden) stopBeckon(w);
                boolean esc = !ridden && escort(w);
                boolean called = !ridden && !esc && beckonStep(w);
                if (!ridden && !esc && !called) petAttack(w);
                String want = null;
                if (esc || called) want = "fly";
                else if (!ridden && w.isSitting() && w.isOnGround()) want = "sit";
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

    // ------------------------------------------------------------------ sit / stay

    private void setSitting(Wolf w, Player p, boolean sit) {
        stopBeckon(w);
        w.setSitting(sit);
        if (sit) { w.setTarget(null); w.getPathfinder().stopPathfinding(); }
        Kind k = kindOf(w);
        p.sendActionBar(Component.text(sit ? "Your " + k.title + " sits and stays here." : "Your " + k.title + " is up and follows you.", k.color));
        w.getWorld().playSound(w.getLocation(), sit ? Sound.ENTITY_PHANTOM_FLAP : Sound.ENTITY_ENDER_DRAGON_FLAP, 0.6f, sit ? 0.6f : 1.4f);
    }

    /** The owner's own dragons, unridden, within range blocks of them (or anywhere in their world if range <= 0). */
    private java.util.List<Wolf> ownDragons(Player o, double range) {
        var out = new java.util.ArrayList<Wolf>();
        for (Wolf w : o.getWorld().getEntitiesByClass(Wolf.class)) {
            if (!isDragon(w) || !o.getUniqueId().equals(w.getOwnerUniqueId())) continue;
            if (range > 0 && w.getLocation().distanceSquared(o.getLocation()) > range * range) continue;
            out.add(w);
        }
        return out;
    }

    // ------------------------------------------------------------------ harness: a pillion seat

    public static final String PILLION = "sp_pillion";
    private final NamespacedKey harnessKey;
    private final NamespacedKey petShotKey;

    private static boolean isHarness(ItemStack it) {
        return it != null && it.getType().name().endsWith("_HARNESS");
    }

    private String harnessOf(Wolf w) {
        return w.getPersistentDataContainer().get(harnessKey, PersistentDataType.STRING);
    }

    private void putHarness(Wolf w, Player p, ItemStack held) {
        Kind k = kindOf(w);
        if (harnessOf(w) != null) {
            p.sendActionBar(Component.text("Your " + k.title + " already wears a harness. Shears take it off.", NamedTextColor.GRAY));
            return;
        }
        w.getPersistentDataContainer().set(harnessKey, PersistentDataType.STRING, held.getType().name());
        held.setAmount(held.getAmount() - 1);            // even in creative: shears hand it back
        w.getWorld().playSound(w.getLocation(), Sound.ITEM_ARMOR_EQUIP_LEATHER, 1f, 0.8f);
        p.sendMessage(Component.text("Harness on. A friend can right-click your " + k.title + " to ride behind your saddle "
            + "(they sneak to get off). Right-click it with shears to take the harness off.", k.color));
    }

    private void takeHarness(Wolf w, Player p) {
        String mat = harnessOf(w);
        w.getPersistentDataContainer().remove(harnessKey);
        dropPillion(w);
        Material m = mat == null ? null : Material.matchMaterial(mat);
        if (m != null) w.getWorld().dropItemNaturally(w.getLocation().add(0, 1, 0), new ItemStack(m));
        w.getWorld().playSound(w.getLocation(), Sound.ENTITY_SHEEP_SHEAR, 1f, 1f);
        p.sendActionBar(Component.text("Harness off.", NamedTextColor.GRAY));
    }

    @EventHandler
    public void onDragonDeath(org.bukkit.event.entity.EntityDeathEvent e) {
        if (!(e.getEntity() instanceof Wolf w) || !isDragon(w)) return;
        String mat = harnessOf(w);
        Material m = mat == null ? null : Material.matchMaterial(mat);
        if (m != null) e.getDrops().add(new ItemStack(m));
        stopBeckon(w);
    }

    private HitBox seat(Wolf w, String bone) {
        var reg = BetterModel.registryOrNull(w.getUniqueId());
        EntityTracker t = reg == null ? attach(w) : reg.tracker(kindOf(w).id);
        return t == null ? null : t.hitbox(null, b -> b.name().rawName().equals(bone));
    }

    /** The player riding pillion on this dragon, or null. */
    private UUID pillionOf(Wolf w) {
        for (Player q : w.getWorld().getNearbyPlayers(w.getLocation(), 8)) if (w.equals(pillionDragon(q))) return q.getUniqueId();
        return null;
    }

    /** The dragon this player is riding pillion on (their vehicle is its harness-seat hitbox), or null. */
    private Wolf pillionDragon(Player p) {
        if (!(p.getVehicle() instanceof HitBox hb) || !PILLION.equals(hb.groupName().rawName())) return null;
        return plugin.getServer().getEntity(hb.source().uuid()) instanceof Wolf w && isDragon(w) ? w : null;
    }

    private void mountPillion(Wolf w, Player p) {
        if (pillionDragon(p) != null || p.getVehicle() != null) return;
        if (pillionOf(w) != null) {
            p.sendActionBar(Component.text("Someone is already riding behind the saddle.", NamedTextColor.GRAY));
            return;
        }
        HitBox hb = seat(w, PILLION);
        if (hb == null) {
            p.sendActionBar(Component.text("This dragon's harness seat isn't ready yet.", NamedTextColor.RED));
            return;
        }
        hb.mount(BukkitAdapter.adapt(p));
        if (p.getVehicle() != null) {
            p.sendActionBar(Component.text("You're riding behind the saddle. Sneak to get off.", kindOf(w).color));
        }
    }

    private void dropPillion(Wolf w) {
        UUID id = pillionOf(w);
        Player q = id == null ? null : plugin.getServer().getPlayer(id);
        if (q == null) return;
        HitBox hb = seat(w, PILLION);
        if (hb != null) hb.dismount(BukkitAdapter.adapt(q));
        q.leaveVehicle();
    }

    // ------------------------------------------------------------------ beckon

    /** A dragon flying to its owner after a beckon. */
    private static final class Call { final UUID owner; final long until; double best = Double.MAX_VALUE; int stall;
        Call(UUID owner, long until) { this.owner = owner; this.until = until; } }
    private final Map<UUID, Call> beckoning = new HashMap<>();

    /** Calls the owner's unridden dragons in their world: a sitting one gets up. Returns how many come. */
    public int beckon(Player o) {
        int n = 0;
        for (Wolf w : ownDragons(o, 0)) {
            var reg = BetterModel.registryOrNull(w.getUniqueId());
            EntityTracker t = reg == null ? null : reg.tracker(kindOf(w).id);
            if (t != null && hasRider(t)) continue;
            w.setSitting(false);
            w.setTarget(null);
            beckoning.put(w.getUniqueId(), new Call(o.getUniqueId(), System.currentTimeMillis() + 30_000));
            n++;
        }
        return n;
    }

    private void stopBeckon(Wolf w) {
        if (beckoning.remove(w.getUniqueId()) != null) { w.setGravity(true); w.setAware(true); w.setFallDistance(0); }
    }

    /** Beside the owner (3 blocks to their right), on their level. */
    private static Location besideOwner(Player o) {
        var look = o.getLocation().getDirection().setY(0);
        if (look.lengthSquared() < 1e-4) look = new org.bukkit.util.Vector(0, 0, 1);
        look.normalize();
        var side = new org.bukkit.util.Vector(-look.getZ(), 0, look.getX());
        Location at = o.getLocation().clone().add(side.multiply(3));
        boolean open = at.getBlock().isPassable() && at.clone().add(0, 1, 0).getBlock().isPassable();
        return open ? at : o.getLocation().clone();          // a wall or cave side: land on the owner's spot instead
    }

    /** One step of a beckon flight: up over the land, across, then down beside the owner. False when it isn't flying. */
    private boolean beckonStep(Wolf w) {
        Call c = beckoning.get(w.getUniqueId());
        if (c == null) return false;
        Player o = plugin.getServer().getPlayer(c.owner);
        if (o == null || !o.getWorld().equals(w.getWorld()) || w.isSitting()) { stopBeckon(w); return false; }
        Location goal = besideOwner(o);
        if (System.currentTimeMillis() > c.until) { w.teleport(goal); stopBeckon(w); return false; }
        Location at = w.getLocation();
        double horiz = Math.hypot(goal.getX() - at.getX(), goal.getZ() - at.getZ());
        if (horiz < 2.5 && Math.abs(goal.getY() - at.getY()) < 2.5) {           // landed beside them
            stopBeckon(w);
            w.setVelocity(new org.bukkit.util.Vector());
            w.setRotation(yawTo(at, o.getLocation()), 0);
            w.getWorld().playSound(at, Sound.ENTITY_ENDER_DRAGON_FLAP, 0.8f, 1.2f);
            return false;
        }
        if (horiz > 160) {                                                      // too far to fly in time: arrive nearer
            var back = at.toVector().subtract(o.getLocation().toVector()).setY(0).normalize().multiply(40);
            Location near = o.getLocation().clone().add(back);
            near.setY(Math.max(o.getLocation().getY() + 12, w.getWorld().getHighestBlockYAt(near) + 6));
            w.teleport(near);
            c.best = Double.MAX_VALUE; c.stall = 0;
            return true;
        }
        if (w.isAware()) { w.setAware(false); w.setGravity(false); }
        // cruise above the ground until close, then come down to the owner's level
        double cruise = Math.max(o.getLocation().getY() + 6, w.getWorld().getHighestBlockYAt(at) + 4);
        Location target = goal.clone();
        if (horiz > 10) target.setY(cruise);
        else target.setY(goal.getY() + 0.2);
        var v = target.toVector().subtract(at.toVector());
        double speed = Math.min(1.4, Math.max(0.35, v.length() * 0.25));
        v.normalize().multiply(speed);
        w.setVelocity(v);
        w.setRotation(yawTo(at, target), 0);
        w.setFallDistance(0);
        // stuck behind something for 3 seconds: hop to the owner
        double d = at.distance(target);
        if (d < c.best - 0.5) { c.best = d; c.stall = 1; }
        else if (++c.stall > 30) { w.teleport(goal); stopBeckon(w); return false; }
        return true;
    }

    private static float yawTo(Location from, Location to) {
        double dx = to.getX() - from.getX(), dz = to.getZ() - from.getZ();
        return (float) Math.toDegrees(Math.atan2(-dx, dz));
    }

    /** Blowing a goat horn calls your dragons (the horn still sounds as normal). */
    @EventHandler
    public void onHorn(PlayerInteractEvent e) {
        if (e.getAction() != Action.RIGHT_CLICK_AIR && e.getAction() != Action.RIGHT_CLICK_BLOCK) return;
        ItemStack it = e.getItem();
        if (it == null || it.getType() != Material.GOAT_HORN) return;
        Player p = e.getPlayer();
        if (p.hasCooldown(Material.GOAT_HORN) || p.getVehicle() != null) return;
        if (MythosPlugin.usesBlock(e)) return;
        int n = beckon(p);
        if (n > 0) p.sendActionBar(Component.text(n == 1 ? "Your dragon hears the horn and comes." : n + " dragons hear the horn and come.", NamedTextColor.AQUA));
    }

    /** /dragon beckon | sit | stand: for any player with a dragon. */
    public void command(Player p, String op) {
        switch (op) {
            case "beckon", "call", "come" -> {
                int n = beckon(p);
                p.sendMessage(n == 0
                    ? Component.text("No dragon of yours is in this world's loaded area to hear you.", NamedTextColor.GRAY)
                    : Component.text(n == 1 ? "Your dragon is coming." : n + " dragons are coming.", NamedTextColor.AQUA));
            }
            case "sit", "stay" -> {
                var near = ownDragons(p, 32);
                near.removeIf(w -> w.isSitting() || !w.getPassengers().isEmpty());
                for (Wolf w : near) setSitting(w, p, true);
                if (near.isEmpty()) p.sendMessage(Component.text("No standing dragon of yours within 32 blocks.", NamedTextColor.GRAY));
            }
            case "stand", "up", "follow" -> {
                var near = ownDragons(p, 32);
                near.removeIf(w -> !w.isSitting());
                for (Wolf w : near) setSitting(w, p, false);
                if (near.isEmpty()) p.sendMessage(Component.text("No sitting dragon of yours within 32 blocks. (/dragon beckon calls from further.)", NamedTextColor.GRAY));
            }
            default -> p.sendMessage(Component.text("/dragon beckon (or blow a goat horn) calls your dragons to you; /dragon sit | stand for the ones "
                + "near you. Sneak + right-click a dragon also sits or stands it.", NamedTextColor.YELLOW));
        }
    }

    // ------------------------------------------------------------------ fighting unridden

    /** owner -> (who they hit -> when): a dragon only goes for a player or someone's pet the owner attacked. */
    private final Map<UUID, Map<UUID, Long>> ownerHits = new HashMap<>();
    private final Map<UUID, Long> petReady = new HashMap<>();

    @EventHandler(ignoreCancelled = true, priority = org.bukkit.event.EventPriority.MONITOR)
    public void onOwnerHit(org.bukkit.event.entity.EntityDamageByEntityEvent e) {
        Entity d = e.getDamager();
        if (d instanceof org.bukkit.entity.Projectile pr && pr.getShooter() instanceof Player sp) d = sp;
        if (!(d instanceof Player p) || d.equals(e.getEntity())) return;
        var m = ownerHits.computeIfAbsent(p.getUniqueId(), k -> new HashMap<>());
        if (m.size() > 64) m.values().removeIf(v -> System.currentTimeMillis() - v > 30_000);
        m.put(e.getEntity().getUniqueId(), System.currentTimeMillis());
    }

    private boolean ownerHit(Player o, Entity victim) {
        var m = ownerHits.get(o.getUniqueId());
        Long t = m == null ? null : m.get(victim.getUniqueId());
        if (m != null) m.values().removeIf(v -> System.currentTimeMillis() - v > 30_000);
        return t != null && System.currentTimeMillis() - t < 30_000;
    }

    /** May a dragon fire on this target? Mobs yes; players and others' pets only if the owner attacked them. */
    private boolean fairGame(Player o, org.bukkit.entity.LivingEntity tg) {
        if (tg.equals(o) || isDragon(tg) || tg.isDead()) return false;
        if (tg instanceof Player || (tg instanceof org.bukkit.entity.Tameable tm && tm.getOwnerUniqueId() != null)) {
            if (tg instanceof org.bukkit.entity.Tameable tm && o.getUniqueId().equals(tm.getOwnerUniqueId())) return false;
            return ownerHit(o, tg);
        }
        return true;
    }

    /**
     * True if someone it mustn't touch (a player, a pet, a villager, a dragon) stands in the shot's path.
     * The shot would pass through them harmlessly anyway; this just keeps the dragon from firing through
     * a friend. The last 2.5 blocks are left out so the owner fighting beside the target doesn't stop it.
     */
    private boolean lineBlocked(Location from, Location to, org.bukkit.entity.LivingEntity tg) {
        var dir = to.toVector().subtract(from.toVector());
        double len = dir.length();
        dir.normalize();
        for (double s = 0; s < len - 2.5; s += 0.6) {
            Location pt = from.clone().add(dir.clone().multiply(s));
            for (Entity en : pt.getWorld().getNearbyEntities(pt, 0.8, 1.0, 0.8)) {
                if (en.equals(tg)) continue;
                if (en instanceof Player || isDragon(en)
                    || (en instanceof org.bukkit.entity.Tameable tm && tm.getOwnerUniqueId() != null)
                    || en instanceof org.bukkit.entity.Villager) return true;
            }
        }
        return false;
    }

    /** An unridden, standing dragon fighting what its owner fights (the wolf's target): fireballs or breath from range. */
    private void petAttack(Wolf w) {
        if (w.isSitting()) return;
        if (!(w.getTarget() instanceof org.bukkit.entity.LivingEntity tg) || !tg.isValid() || !tg.getWorld().equals(w.getWorld())) return;
        Player o = w.getOwnerUniqueId() == null ? null : plugin.getServer().getPlayer(w.getOwnerUniqueId());
        if (o == null || !fairGame(o, tg)) return;
        long now = System.currentTimeMillis();
        if (now < petReady.getOrDefault(w.getUniqueId(), 0L)) return;
        Kind k = kindOf(w);
        double dist = w.getLocation().distance(tg.getLocation());
        if (dist < 4 || dist > (k == Kind.EMBERWING ? 9 : 28)) return;
        if (!w.hasLineOfSight(tg)) { petReady.put(w.getUniqueId(), now + 500); return; }
        Location aimAt = tg.getLocation().clone().add(0, tg.getHeight() * 0.5, 0);
        var dir = aimAt.toVector().subtract(w.getLocation().clone().add(0, 1.6, 0).toVector()).normalize();
        Location mouth = w.getLocation().clone().add(0, 1.6, 0).add(dir.clone().multiply(3.2));
        if (lineBlocked(mouth, aimAt, tg)) { petReady.put(w.getUniqueId(), now + 500); return; }
        w.setRotation(yawTo(w.getLocation(), tg.getLocation()), 0);
        if (k == Kind.EMBERWING) {
            petReady.put(w.getUniqueId(), now + 4000);
            breathe(w, () -> {
                if (!tg.isValid() || !w.isValid()) return null;
                return tg.getLocation().clone().add(0, tg.getHeight() * 0.5, 0).toVector()
                    .subtract(w.getLocation().clone().add(0, 1.6, 0).toVector()).normalize();
            }, w, en -> en.equals(tg) || (en instanceof org.bukkit.entity.Enemy && !(en instanceof Player)));
        } else {
            petReady.put(w.getUniqueId(), now + 3000);
            var fb = mouth.getWorld().spawn(mouth, org.bukkit.entity.LargeFireball.class, f -> {
                f.setShooter(w);
                f.setDirection(dir.clone().multiply(0.25));
                f.setVelocity(dir.clone().multiply(1.4));
                f.setIsIncendiary(false);
                f.setYield(0f);
                f.getPersistentDataContainer().set(petShotKey, PersistentDataType.STRING, w.getUniqueId() + "|" + tg.getUniqueId());
            });
            mouth.getWorld().playSound(mouth, Sound.ENTITY_GHAST_SHOOT, 1f, 0.8f);
            plugin.getServer().getScheduler().runTaskLater(plugin, () -> { if (fb.isValid()) fb.remove(); }, 100L);
        }
    }

    /**
     * An unridden dragon's fireball: flies through anyone but its target and hostile mobs, and
     * bursts without a real explosion: 8 to the target, 4 to hostile mobs within 2.5 blocks,
     * nothing to players, pets, villagers or blocks.
     */
    private void petShotHit(org.bukkit.event.entity.ProjectileHitEvent e, org.bukkit.entity.Fireball f) {
        String[] v = f.getPersistentDataContainer().get(petShotKey, PersistentDataType.STRING).split("\\|");
        UUID dragonId = UUID.fromString(v[0]), targetId = UUID.fromString(v[1]);
        Entity hit = e.getHitEntity();
        e.setCancelled(true);
        if (hit != null && !hit.getUniqueId().equals(targetId) && !(hit instanceof org.bukkit.entity.Enemy && !(hit instanceof Player))) return;
        Location at = f.getLocation();
        f.remove();
        Entity dragon = plugin.getServer().getEntity(dragonId);
        at.getWorld().spawnParticle(Particle.EXPLOSION, at, 3, 0.4, 0.4, 0.4, 0);
        at.getWorld().spawnParticle(Particle.LARGE_SMOKE, at, 12, 0.6, 0.6, 0.6, 0.02);
        at.getWorld().playSound(at, Sound.ENTITY_GENERIC_EXPLODE, 1f, 1.3f);
        for (var le : at.getNearbyLivingEntities(2.5)) {
            boolean target = le.getUniqueId().equals(targetId);
            if (!target && (!(le instanceof org.bukkit.entity.Enemy) || le instanceof Player || isDragon(le))) continue;
            if (dragon != null) le.damage(target ? 8 : 4, dragon); else le.damage(target ? 8 : 4);
        }
    }

    /** Safety net: whatever happens to a pet fireball, it never hurts anything but its target and hostile mobs. */
    @EventHandler(ignoreCancelled = true, priority = org.bukkit.event.EventPriority.HIGH)
    public void onPetShotDamage(org.bukkit.event.entity.EntityDamageByEntityEvent e) {
        if (!(e.getDamager() instanceof org.bukkit.entity.Fireball f)) return;
        String v = f.getPersistentDataContainer().get(petShotKey, PersistentDataType.STRING);
        if (v == null) return;
        Entity hit = e.getEntity();
        boolean target = v.endsWith("|" + hit.getUniqueId());
        if (!target && (!(hit instanceof org.bukkit.entity.Enemy) || hit instanceof Player)) e.setCancelled(true);
    }

    /** Server stopping: land anything mid-flight so no wolf is saved weightless and without AI. */
    public void shutdown() {
        for (var id : new java.util.ArrayList<>(beckoning.keySet()))
            if (plugin.getServer().getEntity(id) instanceof Wolf w) stopBeckon(w);
        for (var id : new java.util.ArrayList<>(escorting))
            if (plugin.getServer().getEntity(id) instanceof Wolf w) { w.setGravity(true); w.setAware(true); }
        escorting.clear();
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
