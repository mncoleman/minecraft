package com.mncoleman.mc.mythos.heroes;

import com.mncoleman.mc.mythos.MythosPlugin;
import io.papermc.paper.event.player.PrePlayerAttackEntityEvent;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.FluidCollisionMode;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.Particle;
import org.bukkit.Sound;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Item;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Player;
import org.bukkit.entity.Shulker;
import org.bukkit.event.Event;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerSwapHandItemsEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.util.Vector;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * The Force, for anyone with a lightsaber in hand or a Force user's outfit on and an empty hand: push, pull, lift
 * and throw, and lightning for the dark side. Also the blasters. Nothing here breaks blocks or lights fires.
 */
public final class Force implements Listener {
    /** The film sabers of the server pack; the dark ones carry lightning. */
    public static final List<String> SABERS = List.of("vader", "luke", "kenobi", "skywalker", "windu", "yoda", "maul", "dooku", "ren", "ahsoka", "quigon", "rey", "sidious");
    private static final Set<String> DARK = Set.of("vader", "maul", "dooku", "ren", "sidious");
    /** QualityArmory's sabers are crossbows told apart by this number; 47 is the red one. */
    private static final Set<Integer> QA_SABERS = Set.of(46, 47, 70, 71, 72, 73, 74);
    static final double REACH = 12, GRAB = 24, HOLD = 6;

    private enum Gun {
        E11("sw_e11", Material.RED_CONCRETE, .07f, 5, 180), A280("sw_a280", Material.RED_CONCRETE, .08f, 8, 320), PISTOL("sw_pistol", Material.RED_CONCRETE, .08f, 10, 420),
        BOWCASTER("sw_bowcaster", Material.ORANGE_CONCRETE, .2f, 30, 900);
        final String id; final Material glow; final float thick; final double damage; final long pause;
        Gun(String id, Material glow, float thick, double damage, long pause) { this.id = id; this.glow = glow; this.thick = thick; this.damage = damage; this.pause = pause; }
        static Gun of(String id) { for (Gun g : values()) if (g.id.equals(id)) return g; return null; }
    }

    private record Held(Entity what, long until) {}

    private final MythosPlugin plugin;
    private final Bolts bolts;
    private final Map<UUID, Held> held = new HashMap<>();
    private final Map<UUID, Long> storm = new HashMap<>();
    private final Map<String, Long> ready = new HashMap<>();

    public Force(MythosPlugin plugin) { this.plugin = plugin; this.bolts = new Bolts(plugin, p -> p.isSneaking() && saber(p.getInventory().getItemInMainHand()), plugin::hurtVehicle); }

    public Bolts bolts() { return bolts; }

    // ------------------------------------------------------------------ who has it

    private String id(ItemStack it) { return plugin.items().idOf(it); }

    @SuppressWarnings("deprecation")
    private static int model(ItemStack it) {
        if (it == null || it.getType() != Material.CROSSBOW || !it.hasItemMeta() || !it.getItemMeta().hasCustomModelData()) return -1;
        return it.getItemMeta().getCustomModelData();
    }

    boolean saber(ItemStack it) { String id = id(it); return id != null ? id.startsWith("sw_saber_") : QA_SABERS.contains(model(it)); }

    private Suit worn(Player p) { return plugin.heroes().worn(p); }

    /** Whether the Force answers this player's sneak-clicks and F right now. */
    public boolean has(Player p) {
        if (p.getGameMode() == GameMode.SPECTATOR || p.isDead() || p.getVehicle() != null) return false;
        ItemStack main = p.getInventory().getItemInMainHand();
        Suit s = worn(p);
        return saber(main) || main.isEmpty() && s != null && s.force;
    }

    private boolean dark(Player p) {
        ItemStack main = p.getInventory().getItemInMainHand(); String id = id(main); Suit s = worn(p);
        return s == Suit.VADER || s == Suit.PALPATINE || model(main) == 47 || id != null && id.startsWith("sw_saber_") && DARK.contains(id.substring(9));
    }

    /** What it can move: living things it may fight, and dropped items. Lifts, ships and jets are left alone. */
    private static boolean movable(Entity e, Player p) {
        if (e instanceof Item) return true;
        if (e instanceof Shulker || e.isInsideVehicle() || !e.getPassengers().isEmpty() || e instanceof org.bukkit.entity.Boss) return false;
        return HeroGear.foe(e, p) && (!(e instanceof Player) || p.getWorld().getPVP());
    }

    private boolean use(Player p, String what, long ms) {
        long now = System.currentTimeMillis(); String k = p.getUniqueId() + what;
        if (now < ready.getOrDefault(k, 0L)) return false;
        if (ready.size() > 500) ready.values().removeIf(t -> t < now);
        ready.put(k, now + ms);
        return true;
    }

    // ------------------------------------------------------------------ clicks and F

    /** LOWEST, before the other gear and QualityArmory see the click. */
    @EventHandler(priority = EventPriority.LOWEST)
    public void onClick(PlayerInteractEvent e) {
        if (e.getHand() != EquipmentSlot.HAND || e.getAction() == Action.PHYSICAL) return;
        Player p = e.getPlayer(); boolean right = e.getAction().isRightClick();
        Gun gun = Gun.of(id(e.getItem()));
        if (gun != null) {
            if (right && MythosPlugin.usesBlock(e)) return;
            e.setCancelled(true);
            if (right) shoot(p, gun);
            return;
        }
        if (!p.isSneaking() || !has(p)) return;
        if (right && e.getClickedBlock() != null && p.getInventory().getItemInMainHand().isEmpty() && MythosPlugin.usesBlock(e)) return;
        if (e.getAction() == Action.LEFT_CLICK_BLOCK && cone(p).isEmpty()) return;          // nothing to push: they are digging
        e.setCancelled(true); e.setUseItemInHand(Event.Result.DENY);
        if (right) pull(p); else push(p);
    }

    @EventHandler(priority = EventPriority.LOWEST, ignoreCancelled = true)
    public void onHit(PrePlayerAttackEntityEvent e) {
        Player p = e.getPlayer();
        if (Gun.of(id(p.getInventory().getItemInMainHand())) != null) { e.setCancelled(true); return; }
        if (p.isSneaking() && has(p) && movable(e.getAttacked(), p)) { e.setCancelled(true); push(p); }
    }

    @EventHandler(priority = EventPriority.LOWEST, ignoreCancelled = true)
    public void onUse(PlayerInteractEntityEvent e) {
        Player p = e.getPlayer();
        if (e.getHand() != EquipmentSlot.HAND) return;
        Gun gun = Gun.of(id(p.getInventory().getItemInMainHand()));
        if (gun != null && HeroGear.foe(e.getRightClicked(), p)) { e.setCancelled(true); shoot(p, gun); return; }
        if (p.isSneaking() && has(p) && movable(e.getRightClicked(), p)) { e.setCancelled(true); pull(p); }
    }

    /** F lifts, F again throws. Sneak + F is lightning on the dark side. */
    @EventHandler(priority = EventPriority.LOWEST, ignoreCancelled = true)
    public void onSwap(PlayerSwapHandItemsEvent e) {
        Player p = e.getPlayer();
        if (held.containsKey(p.getUniqueId())) { e.setCancelled(true); toss(p); return; }
        if (!has(p) || p.getInventory().getItemInMainHand().isEmpty() && p.getInventory().getItemInOffHand().isEmpty() && plugin.heroes().isDown(p)) return;       // F calls the hammer back
        if (p.isSneaking()) {
            if (!dark(p)) return;
            e.setCancelled(true);
            if (use(p, "storm", 1200)) storm.put(p.getUniqueId(), System.currentTimeMillis() + 1500);
            return;
        }
        e.setCancelled(true);
        lift(p);
    }

    // ------------------------------------------------------------------ powers

    private void push(Player p) {
        if (!use(p, "push", 900)) return;
        Vector look = p.getEyeLocation().getDirection();
        for (Entity e : cone(p)) {
            e.setVelocity(look.clone().multiply(1.9).setY(Math.max(.45, look.getY() * 1.6)));
            if (e instanceof LivingEntity le) le.damage(4, p);
        }
        Location eye = p.getEyeLocation();
        for (int i = 2; i <= 8; i += 2) p.getWorld().spawnParticle(Particle.CLOUD, eye.clone().add(look.clone().multiply(i)), 6, i * .12, i * .12, i * .12, .02);
        p.getWorld().playSound(eye, Sound.ENTITY_WIND_CHARGE_WIND_BURST, 1f, .6f);
    }

    private void pull(Player p) {
        if (!use(p, "pull", 700)) return;
        Entity one = aimed(p);
        for (Entity e : one == null ? cone(p) : List.of(one)) {
            Vector to = p.getEyeLocation().toVector().subtract(e.getLocation().toVector());
            double far = to.length();
            if (far > 2) e.setVelocity(to.normalize().multiply(Math.min(2.2, .35 + far * .14)).add(new Vector(0, .25, 0)));
        }
        p.getWorld().playSound(p.getLocation(), Sound.ENTITY_BREEZE_INHALE, 1f, .8f);
    }

    private void lift(Player p) {
        Entity e = aimed(p);
        if (e == null) { p.sendActionBar(Component.text("Look at something to lift it.", NamedTextColor.GRAY)); return; }
        for (Held h : held.values()) if (h.what.equals(e)) return;
        held.put(p.getUniqueId(), new Held(e, System.currentTimeMillis() + (e instanceof Player ? 3000 : 15_000)));
        p.getWorld().playSound(p.getLocation(), Sound.BLOCK_BEACON_AMBIENT, 1f, 1.6f);
        p.sendActionBar(Component.text("F: throw", NamedTextColor.AQUA));
    }

    private void toss(Player p) {
        Held h = held.remove(p.getUniqueId());
        if (h == null || !h.what.isValid()) return;
        h.what.setVelocity(p.getEyeLocation().getDirection().multiply(2.4));
        p.getWorld().playSound(p.getLocation(), Sound.ENTITY_WIND_CHARGE_THROW, 1f, .6f);
    }

    /** Things in front, close enough, and not behind a wall. */
    private static List<Entity> cone(Player p) {
        Location eye = p.getEyeLocation(); Vector look = eye.getDirection();
        return p.getNearbyEntities(REACH, REACH, REACH).stream().filter(e -> movable(e, p) && inCone(look, e.getLocation().add(0, e.getHeight() / 2, 0).toVector().subtract(eye.toVector()), REACH) && p.hasLineOfSight(e)).toList();
    }

    /** Within reach and about 35 degrees of where they look. */
    static boolean inCone(Vector look, Vector to, double reach) { double far = to.length(); return far <= reach && (far < 1.2 || look.dot(to) / far > .82); }

    private static Entity aimed(Player p) {
        var hit = p.getWorld().rayTrace(p.getEyeLocation(), p.getEyeLocation().getDirection(), GRAB, FluidCollisionMode.NEVER, true, .5, e -> movable(e, p));
        return hit == null ? null : hit.getHitEntity();
    }

    /** The speed that carries something to its place in the air: quick when far, still when there. */
    static Vector carry(Vector from, Vector to) { Vector v = to.clone().subtract(from).multiply(.35); return v.length() > 1.3 ? v.normalize().multiply(1.3) : v; }

    /** Every tick: what is held floats ahead of its holder, and the lightning runs. */
    public void tick() {
        long now = System.currentTimeMillis();
        for (UUID id : List.copyOf(held.keySet())) {
            Player p = plugin.getServer().getPlayer(id); Held h = held.get(id); Entity e = h.what;
            if (p == null || !has(p) || now > h.until || !e.isValid() || !e.getWorld().equals(p.getWorld()) || e.getLocation().distanceSquared(p.getLocation()) > 40 * 40 || !movable(e, p)) { held.remove(id); continue; }
            Location eye = p.getEyeLocation();
            e.setVelocity(carry(e.getLocation().add(0, e.getHeight() / 2, 0).toVector(), eye.toVector().add(eye.getDirection().multiply(HOLD))));
            e.setFallDistance(0);
            if (e.getTicksLived() % 4 == 0) e.getWorld().spawnParticle(Particle.END_ROD, e.getLocation().add(0, e.getHeight() / 2, 0), 1, .3, .4, .3, .01);
        }
        for (UUID id : List.copyOf(storm.keySet())) {
            Player p = plugin.getServer().getPlayer(id);
            if (p == null || now > storm.get(id) || !has(p) || !dark(p)) { storm.remove(id); continue; }
            if (p.getTicksLived() % 2 == 0) arcs(p);
        }
    }

    private void arcs(Player p) {
        Location eye = p.getEyeLocation(); Vector look = eye.getDirection();
        Location hand = eye.clone().add(look.clone().multiply(.7)).subtract(0, .35, 0);
        List<Entity> hit = cone(p).stream().filter(e -> e instanceof LivingEntity).limit(4).toList();
        if (hit.isEmpty()) {
            var wall = p.getWorld().rayTraceBlocks(eye, look, REACH, FluidCollisionMode.NEVER, true);
            for (int i = 0; i < 2; i++) bolt(hand, wall == null ? eye.clone().add(look.clone().multiply(REACH)) : wall.getHitPosition().toLocation(p.getWorld()));
        }
        for (Entity e : hit) {
            bolt(hand, e.getLocation().add(0, e.getHeight() * .6, 0));
            if (p.getTicksLived() % 6 == 0) { ((LivingEntity) e).setNoDamageTicks(0); ((LivingEntity) e).damage(4, p); }
        }
        if (p.getTicksLived() % 6 == 0) p.getWorld().playSound(eye, Sound.ENTITY_LIGHTNING_BOLT_IMPACT, .35f, 1.8f);
    }

    /** One crooked line of light, made of short glowing pieces that are gone two ticks later. */
    private void bolt(Location a, Location b) {
        var r = java.util.concurrent.ThreadLocalRandom.current();
        Vector way = b.toVector().subtract(a.toVector()), from = a.toVector(); int n = Math.max(2, (int) (way.length() / 1.4));
        for (int i = 1; i <= n; i++) {
            Vector to = a.toVector().add(way.clone().multiply((double) i / n));
            if (i < n) to.add(new Vector(r.nextDouble(-.45, .45), r.nextDouble(-.45, .45), r.nextDouble(-.45, .45)));
            bolts.spark(from.toLocation(a.getWorld()), to, i % 3 == 0 ? Material.WHITE_CONCRETE : Material.LIGHT_BLUE_CONCRETE, .035f);
            from = to;
        }
    }

    // ------------------------------------------------------------------ blasters

    private void shoot(Player p, Gun g) {
        if (p.getVehicle() != null && plugin.dropships() != null && plugin.dropships().aboard(p) != null || !use(p, "gun", g == Gun.BOWCASTER && worn(p) == Suit.CHEWBACCA ? g.pause / 2 : g.pause)) return;
        Location eye = p.getEyeLocation(); Vector dir = eye.getDirection();
        Vector side = dir.clone().crossProduct(new Vector(0, 1, 0));
        if (side.lengthSquared() > 1e-6) side.normalize().multiply(.25); else side = new Vector();
        Location muzzle = eye.clone().add(dir.clone().multiply(.9)).add(side).subtract(0, .18, 0);
        if (p.getWorld().rayTraceBlocks(eye, dir, 1.3, FluidCollisionMode.NEVER, true) != null) muzzle = eye;       // pressed against a wall
        Vector far = eye.toVector().add(dir.clone().multiply(60));                                                   // the bolt meets the crosshair
        java.util.function.Predicate<Entity> prey = e -> plugin.vehicleOf(e) != null || HeroGear.foe(e, p) && !(e instanceof Player q && q.getVehicle() != null && plugin.vehicleOf(q.getVehicle()) != null);
        Vector way = far.subtract(muzzle.toVector());
        if (g == Gun.BOWCASTER) {
            for (int fan : p.isSneaking() ? new int[]{-7, 0, 7} : new int[]{0}) bolts.fire(p, muzzle, way.clone().rotateAroundY(Math.toRadians(fan)), g.glow, g.thick, g.damage, 130, prey, this::burst);
            p.getWorld().playSound(eye, "minecraft:bulletswblaster", 2f, .55f); p.getWorld().playSound(eye, Sound.ITEM_CROSSBOW_SHOOT, 1.4f, .6f);
            return;
        }
        bolts.fire(p, muzzle, way, g.glow, g.thick, g.damage, 90, prey);
        p.getWorld().playSound(eye, "minecraft:bulletswblaster", 1.2f, g == Gun.E11 ? 1.1f : g == Gun.A280 ? .95f : .8f);
    }

    private static final double BURST = 4;

    /** Where a bowcaster bolt lands: a blast that throws everyone near it. Blocks, items and pets are left alone. */
    private void burst(Player by, Location at) {
        at.getWorld().spawnParticle(Particle.EXPLOSION, at, 4, .8, .6, .8, 0); at.getWorld().spawnParticle(Particle.FLAME, at, 40, .4, .4, .4, .12);
        at.getWorld().playSound(at, Sound.ENTITY_GENERIC_EXPLODE, 1.6f, 1.3f);
        java.util.Set<Entity> ships = new java.util.HashSet<>();
        for (Entity e : at.getWorld().getNearbyEntities(at, BURST, BURST, BURST)) {
            Entity ship = plugin.vehicleOf(e);
            if (ship != null) { if (ships.add(ship)) plugin.hurtVehicle(ship, 15); continue; }
            Vector away = e.getBoundingBox().getCenter().subtract(at.toVector()); double d = away.length();
            if (d > BURST || !HeroGear.foe(e, by) || e instanceof org.bukkit.entity.Tameable t && t.isTamed() || e instanceof Player q && (!q.getWorld().getPVP() || q.getVehicle() != null)) continue;
            LivingEntity le = (LivingEntity) e; le.setNoDamageTicks(0); le.damage(20 * (1 - d / (BURST * 1.5)), by);
            if (d > .1) e.setVelocity(e.getVelocity().add(away.multiply(.9 / d).setY(.5)));
        }
    }

    // ------------------------------------------------------------------ ends

    private void drop(UUID id) { held.remove(id); storm.remove(id); held.values().removeIf(h -> h.what.getUniqueId().equals(id)); }
    @EventHandler public void onQuit(PlayerQuitEvent e) { drop(e.getPlayer().getUniqueId()); }
    @EventHandler public void onDeath(PlayerDeathEvent e) { drop(e.getEntity().getUniqueId()); }

    public void shutdown() { held.clear(); storm.clear(); bolts.shutdown(); }
}
