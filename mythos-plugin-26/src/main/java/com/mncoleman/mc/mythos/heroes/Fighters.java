package com.mncoleman.mc.mythos.heroes;

import com.mncoleman.mc.mythos.MythosPlugin;
import io.papermc.paper.entity.TeleportFlag;
import io.papermc.paper.event.player.PrePlayerAttackEntityEvent;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.FluidCollisionMode;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.Particle;
import org.bukkit.Sound;
import org.bukkit.World;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Interaction;
import org.bukkit.entity.ItemDisplay;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.entity.EntityDamageEvent;
import org.bukkit.event.entity.EntityDismountEvent;
import org.bukkit.event.player.PlayerAnimationEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerSwapHandItemsEvent;
import org.bukkit.event.world.EntitiesLoadEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;
import org.bukkit.util.BoundingBox;
import org.bukkit.util.Transformation;
import org.bukkit.util.Vector;
import org.joml.Quaternionf;
import org.joml.Vector3f;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * One-seat starfighters: a single item display carrying the whole ship (models/ship_import.py) with the pilot riding
 * on it, moved by us every tick. They fire laser bolts, can be shot down, and explode. Blocks are never harmed.
 */
public final class Fighters implements Listener {
    /** scale: of the model; low: from the ship's middle to its belly; guns: across, up and ahead of the middle. */
    public enum Ship {
        XWING("ship_xwing", 4f, 1.7, 80, 1.5, Material.RED_CONCRETE, 5.2, .9, 2.5),
        TIE("ship_tie", 2.8f, 4.1, 50, 1.75, Material.LIME_CONCRETE, .8, -.3, 1.8),
        INTERCEPTOR("ship_tie_interceptor", 3.2f, 3.1, 45, 2.0, Material.LIME_CONCRETE, 3.4, 2.2, 3);
        public final String id; final float scale; final double low, health, speed, across, up, ahead; final Material glow;
        Ship(String id, float scale, double low, double health, double speed, Material glow, double across, double up, double ahead) {
            this.id = id; this.scale = scale; this.low = low; this.health = health; this.speed = speed; this.glow = glow; this.across = across; this.up = up; this.ahead = ahead;
        }
        static Ship of(String id) { for (Ship s : values()) if (s.id.equals(id)) return s; return null; }
    }

    private static final class State { final Ship ship; Interaction box; Player pilot; double speed; float roll; int shots, age; boolean open; long lastSneak, hurt; State(Ship s) { ship = s; } }

    private final MythosPlugin plugin;
    private final NamespacedKey shipKey, ownerKey, healthKey;
    private final Map<UUID, State> ships = new HashMap<>();
    private final Map<UUID, Long> gunReady = new HashMap<>();
    private boolean letOut;                                                   // we are taking someone off the seat ourselves

    public Fighters(MythosPlugin plugin) {
        this.plugin = plugin; shipKey = new NamespacedKey(plugin, "fighter"); ownerKey = new NamespacedKey(plugin, "fighter_owner"); healthKey = new NamespacedKey(plugin, "fighter_health");
        for (World w : plugin.getServer().getWorlds()) for (ItemDisplay d : w.getEntitiesByClass(ItemDisplay.class)) wake(d);
    }

    // ------------------------------------------------------------------ finding them

    private Ship kind(Entity e) { return e instanceof ItemDisplay ? Ship.of(e.getPersistentDataContainer().getOrDefault(shipKey, PersistentDataType.STRING, "")) : null; }

    /** The ship behind a display or its click box, or null. */
    public ItemDisplay shipOf(Entity e) {
        if (e instanceof ItemDisplay d) return kind(d) == null ? null : d;
        if (e instanceof Interaction) for (var s : ships.entrySet()) if (e.equals(s.getValue().box)) return plugin.getServer().getEntity(s.getKey()) instanceof ItemDisplay d ? d : null;
        return null;
    }
    public ItemDisplay aboard(Player p) { return p.getVehicle() == null ? null : shipOf(p.getVehicle()); }
    private static Player pilot(ItemDisplay d) { for (Entity e : d.getPassengers()) if (e instanceof Player p) return p; return null; }
    private boolean owns(Player p, ItemDisplay d) { return p.getUniqueId().toString().equals(d.getPersistentDataContainer().get(ownerKey, PersistentDataType.STRING)); }
    private static void bar(Player p, String t, NamedTextColor c) { p.sendActionBar(Component.text(t, c)); }

    // ------------------------------------------------------------------ unpacking and packing

    @EventHandler(priority = EventPriority.HIGH)
    public void onKit(PlayerInteractEvent e) {
        if (e.getAction() != Action.RIGHT_CLICK_BLOCK || e.getHand() != EquipmentSlot.HAND) return;
        Ship ship = Ship.of(plugin.items().idOf(e.getItem()));
        if (ship == null || MythosPlugin.usesBlock(e)) return;
        e.setCancelled(true);
        Player p = e.getPlayer(); double yaw = Math.toRadians(p.getYaw());
        Location at = e.getClickedBlock().getLocation().add(.5 - Math.sin(yaw) * 5, 1 + ship.low, .5 + Math.cos(yaw) * 5);
        at.setYaw(p.getYaw()); at.setPitch(0);
        if (blocked(at)) { bar(p, "It needs more open space.", NamedTextColor.RED); return; }
        e.getItem().subtract();
        ItemDisplay d = at.getWorld().spawn(at, ItemDisplay.class, s -> {
            var pdc = s.getPersistentDataContainer();
            pdc.set(shipKey, PersistentDataType.STRING, ship.id); pdc.set(ownerKey, PersistentDataType.STRING, p.getUniqueId().toString()); pdc.set(healthKey, PersistentDataType.DOUBLE, ship.health);
            s.setPersistent(true); s.setViewRange(6); s.setTeleportDuration(2); s.setInterpolationDuration(3); s.setDisplayWidth(16); s.setDisplayHeight(16);
            s.setItemStack(look(ship, false));
        });
        wake(d);
        at.getWorld().playSound(at, Sound.BLOCK_IRON_DOOR_OPEN, 1.5f, .6f); at.getWorld().spawnParticle(Particle.CLOUD, at, 50, 3, .5, 3, .05);
        p.sendMessage(Component.text(plugin.items().nameOf(ship.id), NamedTextColor.AQUA).append(Component.text(": right-click it to climb in. W flies where you look, sprint is full speed, S slows down, jump climbs, sneak descends. "
            + "Left-click fires the lasers" + (ship == Ship.XWING ? ", F opens and closes the wings" : "") + ". Sneak on the ground to get out, double-tap it to eject in the air. Sneak + punch packs it up.", NamedTextColor.GRAY)));
    }

    private ItemStack look(Ship ship, boolean open) {
        ItemStack it = new ItemStack(Material.PAPER);
        it.editMeta(m -> m.setItemModel(new NamespacedKey("mythos", open ? "ship_xwing_open" : ship.id)));
        return it;
    }

    private void wake(ItemDisplay d) {
        Ship ship = kind(d);
        if (ship == null || ships.containsKey(d.getUniqueId())) return;
        State s = new State(ship); ships.put(d.getUniqueId(), s);
        s.box = d.getWorld().spawn(box(d, ship), Interaction.class, i -> { i.setInteractionWidth(7); i.setInteractionHeight((float) ship.low + 1.7f); i.setResponsive(true); i.setPersistent(false); });
        pose(d, s);
    }
    private static Location box(ItemDisplay d, Ship ship) { Location l = d.getLocation().subtract(0, ship.low, 0); l.setPitch(0); return l; }

    /** The model, with the pilot's seat at the display's own spot; roll leans into turns. */
    private static void pose(ItemDisplay d, State s) {
        d.setInterpolationDelay(0);
        d.setTransformation(new Transformation(new Vector3f(0, SEAT, 0), new Quaternionf().rotateZ(s.roll), new Vector3f(s.ship.scale), new Quaternionf().rotateY((float) Math.PI)));
    }
    private static final float SEAT = -.8f;

    @EventHandler public void onLoad(EntitiesLoadEvent e) { for (Entity en : e.getEntities()) if (en instanceof ItemDisplay d && kind(d) != null) plugin.getServer().getScheduler().runTask(plugin, () -> { if (d.isValid()) wake(d); }); }

    private void forget(ItemDisplay d) { State s = ships.remove(d.getUniqueId()); if (s != null && s.box != null) s.box.remove(); }

    // ------------------------------------------------------------------ in and out

    @EventHandler(priority = EventPriority.LOW)
    public void onClick(PlayerInteractEntityEvent e) {
        ItemDisplay d = shipOf(e.getRightClicked());
        if (d == null) return;
        e.setCancelled(true);
        Player p = e.getPlayer();
        if (e.getHand() != EquipmentSlot.HAND || p.getVehicle() != null) return;
        if (pilot(d) != null) { bar(p, "Someone is flying it.", NamedTextColor.RED); return; }
        p.setSneaking(false);
        if (!d.addPassenger(p)) return;
        State s = ships.get(d.getUniqueId());
        if (s != null) { p.hideEntity(plugin, s.box); s.pilot = p; }
        camera(p, true);
        gunReady.put(p.getUniqueId(), System.currentTimeMillis() + 500);
        d.getWorld().playSound(d.getLocation(), Sound.ITEM_ARMOR_EQUIP_NETHERITE, 1f, 1f);
        bar(p, "Hold jump to take off. Left-click: lasers.", NamedTextColor.AQUA);
    }

    /** Sneak means "down" in the air: only the ground or a double tap lets the pilot out. */
    @EventHandler(ignoreCancelled = true)
    public void onDismount(EntityDismountEvent e) {
        if (letOut || leaving.contains(e.getEntity().getUniqueId()) || !(e.getEntity() instanceof Player p) || !(e.getDismounted() instanceof ItemDisplay d) || kind(d) == null || !p.isOnline() || p.isDead() || !d.isValid()) return;
        State s = ships.get(d.getUniqueId());
        if (s == null) return;
        long now = System.currentTimeMillis(); boolean twice = now - s.lastSneak < 400 && now - s.lastSneak > 60;
        if (now - s.lastSneak > 60) s.lastSneak = now;
        if (!landed(d, s.ship) && !twice) { e.setCancelled(true); return; }
        plugin.getServer().getScheduler().runTask(plugin, () -> out(p, d, s));
    }

    /** From behind you see the whole ship. Not saved with the player, so it can't outlast the flight. */
    private void camera(Player p, boolean far) {
        var a = p.getAttribute(org.bukkit.attribute.Attribute.CAMERA_DISTANCE);
        if (a == null) return;
        a.removeModifier(shipKey);
        if (far) a.addTransientModifier(new org.bukkit.attribute.AttributeModifier(shipKey, 9, org.bukkit.attribute.AttributeModifier.Operation.ADD_NUMBER));
    }

    private void out(Player p, ItemDisplay d, State s) {
        letOut = true;
        try { p.leaveVehicle(); } finally { letOut = false; }
        release(s);
        p.setFallDistance(0);
        if (!p.isOnline() || p.isDead()) return;
        if (!landed(d, s.ship)) { p.setVelocity(new Vector(0, 1.1, 0)); p.addPotionEffect(new PotionEffect(PotionEffectType.SLOW_FALLING, 20 * 45, 0, true, false, false)); return; }
        double y = Math.toRadians(d.getYaw());
        for (double side : new double[]{3.4, -3.4, 5.5, -5.5}) {
            Location to = d.getLocation().add(Math.cos(y) * side, -s.ship.low + .1, Math.sin(y) * side);
            to.setYaw(p.getYaw()); to.setPitch(p.getPitch());
            if (to.getBlock().isPassable() && to.clone().add(0, 1, 0).getBlock().isPassable()) { p.teleport(to); return; }
        }
    }

    @EventHandler public void onQuit(PlayerQuitEvent e) { ItemDisplay d = aboard(e.getPlayer()); gunReady.remove(e.getPlayer().getUniqueId()); if (d != null) ground(e.getPlayer(), d); }

    /** The pilot is gone from the seat, however that happened: camera and click box back to normal. */
    private void release(State s) {
        Player p = s.pilot; s.pilot = null;
        if (p == null || !p.isOnline()) return;
        camera(p, false);
        if (s.box != null) p.showEntity(plugin, s.box);
    }

    /** Logging out or a restart in mid-air: they are saved standing below the ship, or falling slowly where there is nothing below. */
    private void ground(Player p, ItemDisplay d) {
        State s = ships.get(d.getUniqueId());
        letOut = true;
        try { p.leaveVehicle(); } finally { letOut = false; }
        if (s != null) release(s);
        p.setFallDistance(0);
        var floor = d.getWorld().rayTraceBlocks(d.getLocation(), new Vector(0, -1, 0), 400, FluidCollisionMode.ALWAYS, true);
        if (floor != null) { Location to = floor.getHitPosition().toLocation(d.getWorld()).add(0, .1, 0); to.setYaw(p.getYaw()); p.teleport(to); }
        else p.addPotionEffect(new PotionEffect(PotionEffectType.SLOW_FALLING, 20 * 60, 0, true, false, false));
    }

    /** A command or a portal takes them out of the ship: don't hold them back. */
    @EventHandler(ignoreCancelled = true, priority = EventPriority.MONITOR)
    public void onTeleport(org.bukkit.event.player.PlayerTeleportEvent e) {
        ItemDisplay d = aboard(e.getPlayer());
        if (d == null || letOut) return;
        leaving.add(e.getPlayer().getUniqueId());
        plugin.getServer().getScheduler().runTask(plugin, () -> leaving.remove(e.getPlayer().getUniqueId()));
    }
    private final java.util.Set<UUID> leaving = new java.util.HashSet<>();

    /** The hull takes the knocks while you are inside. */
    @EventHandler(ignoreCancelled = true)
    public void onHurt(EntityDamageEvent e) {
        if (e.getEntity() instanceof Player p && p.getVehicle() != null && aboard(p) != null) switch (e.getCause()) {
            case SUFFOCATION, FALL, FLY_INTO_WALL, CONTACT, CRAMMING, ENTITY_EXPLOSION, BLOCK_EXPLOSION, PROJECTILE -> e.setCancelled(true);
            default -> { }
        }
    }

    // ------------------------------------------------------------------ flying

    private static boolean landed(ItemDisplay d, Ship ship) { return d.getWorld().rayTraceBlocks(d.getLocation(), new Vector(0, -1, 0), ship.low + .6, FluidCollisionMode.ALWAYS, true) != null; }
    private static boolean blocked(Location l) { return l.getWorld().hasCollisionsIn(BoundingBox.of(l.toVector(), 1.3, 1, 1.3)); }

    /** Toward a heading by at most so many degrees, the short way round. */
    static float toward(float from, float to, float most) { float d = ((to - from) % 360 + 540) % 360 - 180; return from + Math.max(-most, Math.min(most, d)); }

    public void tick() {
        for (UUID id : List.copyOf(ships.keySet())) {
            State s = ships.get(id);
            if (!(plugin.getServer().getEntity(id) instanceof ItemDisplay d) || !d.isValid()) { ships.remove(id); release(s); if (s.box != null) s.box.remove(); continue; }
            try { fly(d, s); } catch (RuntimeException ex) { plugin.getLogger().log(java.util.logging.Level.WARNING, "Fighter", ex); }
        }
    }

    private void fly(ItemDisplay d, State s) {
        Player p = pilot(d); Location at = d.getLocation(); boolean down = landed(d, s.ship); s.age++;
        if (s.pilot != null && !s.pilot.equals(p)) release(s);
        Vector move; float yaw = at.getYaw(), pitch = at.getPitch();
        if (p == null) {
            s.speed = 0; if (down && pitch == 0 && s.roll == 0) return;
            move = down ? new Vector() : new Vector(0, -.3, 0); pitch = toward(pitch, 0, 4);
        } else {
            var in = p.getCurrentInput();
            double want = in.isForward() ? s.ship.speed * (in.isSprint() ? 1 : .55) : in.isBackward() ? -.15 : 0;
            s.speed += Math.max(-.05, Math.min(.04, want - s.speed));
            if (!down || in.isForward()) yaw = toward(yaw, p.getYaw(), 6);
            pitch = toward(pitch, down && !in.isForward() ? 0 : Math.max(-60, Math.min(60, p.getPitch())), 4);
            Location nose = at.clone(); nose.setYaw(yaw); nose.setPitch(pitch);
            move = nose.getDirection().multiply(s.speed);
            if (in.isJump()) move.setY(move.getY() + .35); else if (in.isSneak()) move.setY(move.getY() - .3);
            if (down && move.getY() < 0) move.setY(0);
        }
        float lean = Math.max(-.7f, Math.min(.7f, (((yaw - at.getYaw()) % 360 + 540) % 360 - 180) * .12f));
        if (Math.abs(lean - s.roll) > .01f) { s.roll += (lean - s.roll) * .2f; if (Math.abs(s.roll) < .01f && lean == 0) s.roll = 0; pose(d, s); }
        Location to = at.clone().add(move); to.setYaw(yaw); to.setPitch(pitch);
        if (move.lengthSquared() > 0) {
            boolean hit = !to.isChunkLoaded() || to.getY() > to.getWorld().getMaxHeight() + 60 || blocked(to);
            if (!hit && move.length() > 1) hit = at.getWorld().rayTraceBlocks(at, move, move.length() + 1.3, FluidCollisionMode.NEVER, true) != null;
            if (hit) {
                double speed = move.length(); s.speed *= -.2;
                to = at.clone(); to.setYaw(yaw); to.setPitch(pitch);
                if (speed > .7) { hurt(d, 25 * speed); if (!d.isValid()) return; }
                else if (p != null && blocked(at)) to.add(0, .3, 0);                       // stuck in the ground: let it climb out
            }
        }
        d.teleport(to, TeleportFlag.EntityState.RETAIN_PASSENGERS);
        if (s.box != null && s.box.isValid()) s.box.teleport(box(d, s.ship)); else if (s.box != null) { ships.remove(d.getUniqueId()); wake(d); return; }
        if (p == null) return;
        p.setFallDistance(0);
        double left = health(d) / s.ship.health;
        if (left < .4 && s.age % 3 == 0) at.getWorld().spawnParticle(Particle.LARGE_SMOKE, at, 3, .5, .3, .5, .02);
        if (s.age % 8 == 0 && Math.abs(s.speed) > .1) at.getWorld().playSound(at, Sound.ENTITY_MINECART_RIDING, .5f, (float) (s.ship == Ship.XWING ? .8 + s.speed * .4 : 1.3 + s.speed * .35));
        if (s.age % 10 == 0 && System.currentTimeMillis() - s.hurt > 1500) bar(p, "Hull " + Math.max(1, Math.round(left * 100)) + "%   Speed " + Math.round(Math.abs(s.speed) / s.ship.speed * 100) + "%", left < .4 ? NamedTextColor.RED : NamedTextColor.AQUA);
    }

    // ------------------------------------------------------------------ lasers

    @EventHandler
    public void onSwing(PlayerAnimationEvent e) {
        Player p = e.getPlayer();
        if (p.getVehicle() == null) return;
        ItemDisplay d = aboard(p);
        if (d == null) return;
        long now = System.currentTimeMillis();
        if (now < gunReady.getOrDefault(p.getUniqueId(), 0L)) return;
        gunReady.put(p.getUniqueId(), now + 400);
        for (int i = 0; i < 4; i++) plugin.getServer().getScheduler().runTaskLater(plugin, () -> { if (d.isValid() && d.equals(aboard(p))) shoot(p, d); }, i * 2L);
    }

    private void shoot(Player p, ItemDisplay d) {
        State s = ships.get(d.getUniqueId());
        if (s == null) return;
        int n = s.shots++; Ship k = s.ship; Location at = d.getLocation();
        Vector ahead = at.getDirection(), side = new Vector(0, 1, 0).crossProduct(ahead).normalize(), top = ahead.clone().crossProduct(side);
        Location from = at.clone().add(side.multiply(n % 2 == 0 ? k.across : -k.across)).add(top.multiply(n % 4 < 2 ? k.up : k == Ship.TIE ? k.up : -k.up)).add(ahead.clone().multiply(k.ahead));
        java.util.function.Predicate<Entity> prey = e -> !d.equals(shipOf(e)) && (plugin.vehicleOf(e) != null || HeroGear.foe(e, p) && !(e instanceof Player q && q.getVehicle() != null && plugin.vehicleOf(q.getVehicle()) != null));
        Location eye = p.getEyeLocation(); Vector look = eye.getDirection();
        var seen = eye.getWorld().rayTrace(eye.clone().add(look.clone().multiply(6)), look, 170, FluidCollisionMode.NEVER, true, 1.5, prey);       // the guns meet on what is in the crosshair
        Vector aim = seen == null ? eye.toVector().add(look.multiply(120)) : seen.getHitEntity() != null ? seen.getHitEntity().getBoundingBox().getCenter() : seen.getHitPosition();
        plugin.force().bolts().fire(p, from, aim.subtract(from.toVector()), k.glow, .16f, 9, 180, prey);
        d.getWorld().playSound(from, "minecraft:bulletswblaster", 2f, k == Ship.XWING ? .7f : 1.25f);
    }

    /** F works the X-Wing's wings; in any ship it never swaps hands. */
    @EventHandler(priority = EventPriority.LOWEST)
    public void onSwap(PlayerSwapHandItemsEvent e) {
        ItemDisplay d = aboard(e.getPlayer());
        if (d == null) return;
        e.setCancelled(true);
        State s = ships.get(d.getUniqueId());
        if (s == null || s.ship != Ship.XWING) return;
        s.open = !s.open; d.setItemStack(look(s.ship, s.open));
        d.getWorld().playSound(d.getLocation(), s.open ? Sound.BLOCK_PISTON_EXTEND : Sound.BLOCK_PISTON_CONTRACT, 1.2f, .7f);
    }

    // ------------------------------------------------------------------ damage

    private double health(ItemDisplay d) { return d.getPersistentDataContainer().getOrDefault(healthKey, PersistentDataType.DOUBLE, 1.0); }

    /** Damage to whatever ship this is part of. */
    public void hurt(Entity part, double by) {
        ItemDisplay d = shipOf(part); State s = d == null ? null : ships.get(d.getUniqueId());
        if (s == null) return;
        double left = health(d) - by; Location at = d.getLocation(); Player p = pilot(d);
        d.getPersistentDataContainer().set(healthKey, PersistentDataType.DOUBLE, left);
        if (left > 0) {
            at.getWorld().playSound(at, Sound.ENTITY_IRON_GOLEM_HURT, 1.2f, .7f); at.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, at, 25, 1, .6, 1, .2);
            if (p != null) { s.hurt = System.currentTimeMillis(); bar(p, "Hit! Hull " + Math.max(1, Math.round(left / s.ship.health * 100)) + "%", NamedTextColor.RED); }
            return;
        }
        if (p != null) out(p, d, s);
        forget(d); d.remove();
        at.getWorld().spawnParticle(Particle.EXPLOSION, at, 14, 2.5, 1.2, 2.5, 0); at.getWorld().spawnParticle(Particle.FLAME, at, 120, 1.5, 1, 1.5, .18); at.getWorld().spawnParticle(Particle.LARGE_SMOKE, at, 90, 2, 1, 2, .06);
        at.getWorld().playSound(at, Sound.ENTITY_GENERIC_EXPLODE, 4f, .8f);
        if (p != null && p.getGameMode() != GameMode.CREATIVE) p.damage(6);
    }

    /** Creepers, TNT and the like: ships and Quinjets take it too. */
    @EventHandler(ignoreCancelled = true, priority = EventPriority.MONITOR)
    public void onBlast(org.bukkit.event.entity.EntityExplodeEvent e) {
        Location at = e.getLocation(); Map<Entity, Double> near = new HashMap<>();
        for (Entity en : at.getWorld().getNearbyEntities(at, 7, 7, 7)) {
            Entity v = plugin.vehicleOf(en);
            if (v != null) near.merge(v, Math.sqrt(Math.max(0, en.getBoundingBox().getCenter().distanceSquared(at.toVector()))), Math::min);
        }
        near.forEach((v, d) -> { if (d < 7) plugin.hurtVehicle(v, 45 * (1 - d / 8)); });
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void onPunch(PrePlayerAttackEntityEvent e) {
        ItemDisplay d = shipOf(e.getAttacked());
        if (d == null) return;
        e.setCancelled(true);
        Player p = e.getPlayer();
        if (p.getVehicle() != null || !p.isSneaking()) return;
        if (!owns(p, d) && !p.hasPermission("mythos.admin")) { bar(p, "Only its owner can pack it up.", NamedTextColor.GRAY); return; }
        if (pilot(d) != null) { bar(p, "Someone is flying it.", NamedTextColor.RED); return; }
        Ship ship = kind(d); Location at = d.getLocation();
        forget(d); d.remove();
        for (ItemStack left : p.getInventory().addItem(plugin.items().create(ship.id)).values()) p.getWorld().dropItem(p.getLocation(), left);
        at.getWorld().spawnParticle(Particle.CLOUD, at, 50, 3, .8, 3, .05); at.getWorld().playSound(at, Sound.BLOCK_IRON_DOOR_CLOSE, 1.5f, .6f);
    }

    public void shutdown() {
        letOut = true;
        for (UUID id : List.copyOf(ships.keySet())) { if (plugin.getServer().getEntity(id) instanceof ItemDisplay d) { Player p = pilot(d); if (p != null) ground(p, d); } State s = ships.remove(id); if (s.box != null) s.box.remove(); }
    }
}
