package com.mncoleman.mc.mythos.heroes;

import com.mncoleman.mc.mythos.MythosPlugin;
import io.papermc.paper.event.player.PrePlayerAttackEntityEvent;
import kr.toxicity.model.api.BetterModel;
import kr.toxicity.model.api.bukkit.platform.BukkitAdapter;
import kr.toxicity.model.api.nms.HitBox;
import io.papermc.paper.entity.TeleportFlag;
import kr.toxicity.model.api.tracker.EntityTracker;
import kr.toxicity.model.api.tracker.ModelRotation;
import kr.toxicity.model.api.tracker.TrackerModifier;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Color;
import org.bukkit.FluidCollisionMode;
import org.bukkit.Location;
import org.bukkit.NamespacedKey;
import org.bukkit.Particle;
import org.bukkit.Sound;
import org.bukkit.World;
import org.bukkit.attribute.Attribute;
import org.bukkit.block.Block;
import org.bukkit.entity.Entity;
import org.bukkit.entity.EntityType;
import org.bukkit.entity.ItemDisplay;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Player;
import org.bukkit.entity.Sniffer;
import org.bukkit.entity.Tameable;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.entity.EntityDamageEvent;
import org.bukkit.event.entity.EntityDeathEvent;
import org.bukkit.event.entity.EntityDismountEvent;
import org.bukkit.event.player.PlayerAnimationEvent;
import org.bukkit.event.player.PlayerInteractEntityEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerSwapHandItemsEvent;
import org.bukkit.event.player.PlayerToggleSneakEvent;
import org.bukkit.event.world.EntitiesLoadEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.scheduler.BukkitRunnable;
import org.bukkit.util.BoundingBox;
import org.bukkit.util.Vector;
import org.joml.Quaternionf;
import org.joml.Vector3f;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * The Stealth Jet: a jet with a pilot's seat, eight seats in a bay, a ramp, guns and homing missiles.
 * The model (models/jet.py) and the seats are BetterModel's; the thing it is attached to is an
 * invisible, invulnerable sniffer without a mind of its own (peaceful, and wide enough to keep the
 * cabin out of walls). In the air it rides on an empty item display that we move every tick, and so does everyone aboard,
 * each on their own: browsers glide displays smoothly from tick to tick, where mobs move in steps. Anyone may fly it or ride in the bay; only the owner packs it up. Weapons never break blocks and
 * never hurt the people aboard.
 */
public final class Dropships implements Listener {
    public static final String MODEL = "kestrel", ITEM = "kestrel", REMOVER = "jet_remover", PILOT = "p_seat", BAY = "sp_bay";
    public static final int SEATS = 8;

    private final MythosPlugin plugin;
    private final NamespacedKey jetKey, rampKey, carKey;
    /** Jets in loaded chunks. */
    private final Set<UUID> loaded = new HashSet<>();
    private final Map<UUID, Flight> flights = new HashMap<>();
    private final Map<UUID, Long> clickTick = new HashMap<>(), lastSneak = new HashMap<>(), gunReady = new HashMap<>(), missileReady = new HashMap<>();

    /** What a jet is doing: its smoothed speed (blocks a tick, in its own frame) and what is animating. */
    private static final class Flight { final Vector3f v = new Vector3f(); boolean air, fly, hover, cloak, down; int sound; volatile float yaw, pitch, roll; ItemDisplay car; EntityTracker dressed; Player pilot; }

    /** Whose seat a display is, and in which jet. */
    private record Seat(UUID jet, String name) {}
    private final Map<UUID, Seat> seats = new HashMap<>();
    private final Set<UUID> leaving = new HashSet<>();
    private boolean letOut;                                         // we are taking someone off a seat ourselves

    /** Who can't see whom, because of a cloak: viewer and rider. */
    private record Unseen(UUID viewer, UUID rider) {}
    private final Set<Unseen> unseen = new HashSet<>();

    public Dropships(MythosPlugin plugin) {
        this.plugin = plugin;
        this.jetKey = new NamespacedKey(plugin, "kestrel");      // value: the owner's UUID
        this.rampKey = new NamespacedKey(plugin, "kestrel_ramp");
        this.carKey = new NamespacedKey(plugin, "kestrel_car");
        for (World w : plugin.getServer().getWorlds()) for (ItemDisplay d : w.getEntitiesByClass(ItemDisplay.class)) uncouple(d);
        for (World w : plugin.getServer().getWorlds()) for (Sniffer s : w.getEntitiesByClass(Sniffer.class)) if (isJet(s)) wake(s);
    }

    public boolean isJet(Entity e) { return e instanceof Sniffer && e.getPersistentDataContainer().has(jetKey, PersistentDataType.STRING); }

    private boolean owns(Player p, Sniffer jet) { return p.getUniqueId().toString().equals(jet.getPersistentDataContainer().get(jetKey, PersistentDataType.STRING)); }

    /** The jet behind an entity: itself, or one of its BetterModel hitboxes. */
    public Sniffer jetOf(Entity e) {
        if (e instanceof Sniffer s) return isJet(s) ? s : null;
        if (e instanceof ItemDisplay d) { Seat at = seats.get(d.getUniqueId()); return at != null && plugin.getServer().getEntity(at.jet) instanceof Sniffer s && isJet(s) ? s : null; }
        return e instanceof HitBox hb && plugin.getServer().getEntity(hb.source().uuid()) instanceof Sniffer s && isJet(s) ? s : null;
    }

    /** The jet this player sits in, or null. */
    public Sniffer aboard(Player p) { return p.getVehicle() == null ? null : jetOf(p.getVehicle()); }

    private String seatName(Player p) { Seat s = p.getVehicle() == null ? null : seats.get(p.getVehicle().getUniqueId()); return s == null ? "" : s.name; }

    private boolean isPilot(Player p) { return PILOT.equals(seatName(p)) && aboard(p) != null; }

    /** Everyone in a jet, by seat. */
    private Map<String, Player> riders(Sniffer jet) {
        Map<String, Player> out = new HashMap<>();
        for (Player p : jet.getWorld().getPlayers()) if (p.getVehicle() != null && jet.equals(aboard(p))) out.put(seatName(p), p);
        return out;
    }

    private EntityTracker tracker(Sniffer jet) {
        var reg = BetterModel.registryOrNull(jet.getUniqueId());
        EntityTracker t = reg == null ? null : reg.tracker(MODEL);
        if (t != null) return t;
        var r = BetterModel.modelOrNull(MODEL);
        // no sight trace: the jet is far bigger than the entity that would be traced
        return r == null ? null : r.getOrCreate(BukkitAdapter.adapt(jet), TrackerModifier.builder().sightTrace(false).damageTint(false).damageAnimation(false).build());
    }

    // ------------------------------------------------------------------ unpacking and packing up

    @EventHandler(priority = EventPriority.HIGH)
    public void onKit(PlayerInteractEvent e) {
        if (e.getAction() != Action.RIGHT_CLICK_BLOCK || e.getHand() != EquipmentSlot.HAND || !plugin.items().is(e.getItem(), ITEM)) return;
        if (e.useInteractedBlock() != org.bukkit.event.Event.Result.DENY && MythosPlugin.usesBlock(e)) return;
        e.setCancelled(true);
        Player p = e.getPlayer();
        if (BetterModel.modelOrNull(MODEL) == null) { bar(p, "The " + name() + " model isn't loaded on this server yet.", NamedTextColor.RED); return; }
        Location at = e.getClickedBlock().getRelative(e.getBlockFace()).getLocation().add(.5, 0, .5);
        at.setYaw(p.getYaw());
        double yaw = Math.toRadians(p.getYaw());                  // tail towards them, a step or two away, when there is room there
        Location ahead = at.clone().add(-Math.sin(yaw) * 7, 0, Math.cos(yaw) * 7);
        for (int dy : new int[]{0, 1, -1, 2}) {
            Location a = ahead.clone().add(0, dy, 0);
            if (roomFor(a) && !a.clone().add(0, -1, 0).getBlock().isPassable()) { at = a; break; }
        }
        if (!roomFor(at)) { bar(p, "It needs open space: about 7 blocks around and 4 up.", NamedTextColor.RED); return; }
        e.getItem().subtract();
        spawn(p, at);
    }

    /** The cabin has to fit (the wings may overlap a tree). */
    private static boolean roomFor(Location at) {
        for (int x = -2; x <= 2; x++) for (int z = -2; z <= 2; z++) for (int y = 1; y <= 3; y++) if (!at.clone().add(x, y, z).getBlock().isPassable()) return false;
        return true;
    }

    public Sniffer spawn(Player owner, Location at) {
        Sniffer jet = at.getWorld().spawn(at, Sniffer.class, s -> {
            s.getPersistentDataContainer().set(jetKey, PersistentDataType.STRING, owner.getUniqueId().toString());
            s.setAdult();
            s.setInvisible(true); s.setSilent(true); s.setInvulnerable(true); s.setPersistent(true); s.setRemoveWhenFarAway(false); s.setCollidable(false);
            s.setAware(false);
            var speed = s.getAttribute(Attribute.MOVEMENT_SPEED);
            if (speed != null) speed.setBaseValue(1);            // BetterModel multiplies by this: our numbers are blocks a tick
            s.customName(Component.text(owner.getName() + "'s " + name(), NamedTextColor.AQUA));
            s.setCustomNameVisible(false);
        });
        jet.setRotation(at.getYaw(), 0);
        wake(jet);
        setRamp(jet, true);
        at.getWorld().playSound(at, Sound.BLOCK_IRON_DOOR_OPEN, 1.5f, .6f);
        at.getWorld().spawnParticle(Particle.CLOUD, at, 60, 3, .3, 3, .05);
        help(owner);
        return jet;
    }

    public void help(Player p) {
        p.sendMessage(Component.text(name(), NamedTextColor.AQUA).append(Component.text(": right-click it to fly. Friends right-click the nose to fly it, or further back to sit in the bay (" + SEATS + " seats).", NamedTextColor.GRAY)));
        p.sendMessage(Component.text("W flies where you look, S slows and backs up, jump climbs, sneak descends, sprint is full speed. Left-click fires the guns, F fires a homing missile.", NamedTextColor.GRAY));
        p.sendMessage(Component.text("Sneak on the ground to get out; double-tap sneak to bail out in the air. The ramp opens when you land: /jet ramp, or sneak + right-click from outside, works it by hand. "
            + "Sneak + punch (or /jet pack) packs it up. C (or /jet cloak) hides it, /jet hover parks it in the air. Open the ramp in flight and double-tap sneak to jump out of the back; a chute opens near the ground.", NamedTextColor.GRAY));
    }

    private boolean pack(Player p, Sniffer jet) {
        if (!owns(p, jet) && !p.hasPermission("mythos.admin")) { bar(p, "Only its owner can pack up this " + name() + ".", NamedTextColor.GRAY); return false; }
        if (!riders(jet).isEmpty()) { bar(p, "Someone is still aboard.", NamedTextColor.RED); return false; }
        Location at = jet.getLocation();
        close(jet);
        jet.remove();
        for (ItemStack left : p.getInventory().addItem(plugin.items().create(ITEM)).values()) p.getWorld().dropItem(p.getLocation(), left);
        at.getWorld().spawnParticle(Particle.CLOUD, at.add(0, 1, 0), 60, 3, 1, 3, .05);
        at.getWorld().playSound(at, Sound.BLOCK_IRON_DOOR_CLOSE, 1.5f, .6f);
        bar(p, name() + " packed up.", NamedTextColor.AQUA);
        return true;
    }

    // ------------------------------------------------------------------ the remover: anyone's jet, near or far, for good

    private static final double REMOVER_REACH = 100;
    private final Map<UUID, Long> removed = new HashMap<>();

    private boolean remover(Player p) { return plugin.items().is(p.getInventory().getItemInMainHand(), REMOVER); }

    @EventHandler(priority = EventPriority.LOW)
    public void onRemover(PlayerInteractEvent e) {
        if (e.getHand() != EquipmentSlot.HAND || e.getAction() == Action.PHYSICAL || !plugin.items().is(e.getItem(), REMOVER)) return;
        e.setCancelled(true);
        remove(e.getPlayer(), null);
    }

    /** Takes a jet away for good: the one clicked, or the nearest one they point at. Walls don't matter, since stuck jets are what it is for. */
    private void remove(Player p, Sniffer jet) {
        if (p.getVehicle() != null) return;
        long now = System.currentTimeMillis();                    // one click can arrive as several events
        Long last = removed.put(p.getUniqueId(), now);
        if (last != null && now - last < 400) return;
        if (jet == null) {
            Vector eye = p.getEyeLocation().toVector(), dir = p.getEyeLocation().getDirection();
            double best = REMOVER_REACH;
            for (UUID id : loaded) {
                if (!(plugin.getServer().getEntity(id) instanceof Sniffer s) || !s.isValid() || !s.getWorld().equals(p.getWorld())) continue;
                double along = FlightMath.pointedAt(eye, dir, s.getLocation().toVector().add(new Vector(0, 2, 0)), 5);
                if (along >= 0 && along < best) { best = along; jet = s; }
            }
        }
        if (jet == null) { bar(p, "Point at a " + name() + " and click.", NamedTextColor.GRAY); return; }
        if (!riders(jet).isEmpty()) { bar(p, "Someone is aboard.", NamedTextColor.RED); return; }
        Location at = jet.getLocation().add(0, 2, 0);
        close(jet);
        jet.remove();
        at.getWorld().spawnParticle(Particle.EXPLOSION, at, 12, 3, 1, 3, 0);
        at.getWorld().spawnParticle(Particle.LARGE_SMOKE, at, 80, 3, 1, 3, .05);
        at.getWorld().playSound(at, Sound.ENTITY_GENERIC_EXPLODE, 1.5f, 1f);
        bar(p, name() + " destroyed.", NamedTextColor.AQUA);
    }

    // ------------------------------------------------------------------ damage

    private static final double HULL = 200;

    /** Our own hull points: the sniffer inside stays invulnerable, so nothing else can hurt it. Packing it up repairs it. */
    public void hurt(Sniffer jet, double by) {
        if (!jet.isValid()) return;
        var pdc = jet.getPersistentDataContainer(); NamespacedKey key = new NamespacedKey(plugin, "kestrel_hull");
        double left = pdc.getOrDefault(key, PersistentDataType.DOUBLE, HULL) - by;
        pdc.set(key, PersistentDataType.DOUBLE, left);
        Location at = jet.getLocation().add(0, 2, 0);
        if (left > 0) {
            at.getWorld().playSound(at, Sound.ENTITY_IRON_GOLEM_HURT, 1.2f, .6f);
            at.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, at, 25, 2, .8, 2, .2);
            for (Player p : riders(jet).values()) bar(p, "Hit! Hull " + Math.max(1, Math.round(left / HULL * 100)) + "%", NamedTextColor.RED);
            return;
        }
        for (Player p : riders(jet).values()) { leave(p, jet); bar(p, "Your " + name() + " was shot down!", NamedTextColor.RED); }
        close(jet);
        jet.remove();
        at.getWorld().spawnParticle(Particle.EXPLOSION, at, 16, 3.5, 1.2, 3.5, 0);
        at.getWorld().spawnParticle(Particle.FLAME, at, 140, 2.5, 1, 2.5, .15);
        at.getWorld().spawnParticle(Particle.LARGE_SMOKE, at, 100, 3, 1, 3, .06);
        at.getWorld().playSound(at, Sound.ENTITY_GENERIC_EXPLODE, 4f, .8f);
    }

    private void close(Sniffer jet) {
        loaded.remove(jet.getUniqueId()); gone(jet.getUniqueId());
        var reg = BetterModel.registryOrNull(jet.getUniqueId());
        if (reg != null) reg.close();
    }

    /** /kill or the void: it still gives its kit back. */
    @EventHandler
    public void onDeath(EntityDeathEvent e) {
        if (!(e.getEntity() instanceof Sniffer s) || !isJet(s)) return;
        e.getDrops().clear(); e.setDroppedExp(0);
        var kit = plugin.items().create(ITEM);
        if (s.getY() >= s.getWorld().getMinHeight()) e.getDrops().add(kit);
        else {                                                      // lost over the edge of a world: nobody could pick it up down there
            String id = s.getPersistentDataContainer().get(jetKey, PersistentDataType.STRING);
            Player o = id == null ? null : plugin.getServer().getPlayer(UUID.fromString(id));
            if (o != null && o.getInventory().addItem(kit).isEmpty()) bar(o, "Your Quinjet fell off the world. Its kit is back in your inventory.", NamedTextColor.AQUA);
            else { Location at = s.getWorld().getSpawnLocation().add(.5, 1, .5); at.getChunk(); s.getWorld().dropItem(at, kit); }
        }
        for (Player p : riders(s).values()) leave(p, s);
        loaded.remove(s.getUniqueId()); gone(s.getUniqueId());
    }

    /** No more flight, and nothing left behind of it. */
    private void gone(UUID jet) {
        Flight f = flights.remove(jet);
        if (f != null && f.car != null) f.car.remove();
        if (f != null && f.pilot != null && f.pilot.isOnline()) camera(f.pilot, false);
        for (var s : Map.copyOf(seats).entrySet()) if (s.getValue().jet.equals(jet)) unseat(s.getKey());
    }

    private void unseat(UUID seat) { seats.remove(seat); if (plugin.getServer().getEntity(seat) instanceof ItemDisplay d) d.remove(); }

    /** A jet saved in mid-air (a crash) is still on the display that carried it. */
    private void uncouple(Entity d) {
        if (!(d instanceof ItemDisplay) || !d.getPersistentDataContainer().has(carKey, PersistentDataType.BYTE)) return;
        Location at = d.getLocation();
        for (Entity e : d.getPassengers()) { e.leaveVehicle(); e.teleport(at); }
        d.remove();
    }

    // ------------------------------------------------------------------ loading

    @EventHandler
    public void onLoad(EntitiesLoadEvent e) {
        for (Entity en : e.getEntities()) if (en instanceof ItemDisplay) plugin.getServer().getScheduler().runTask(plugin, () -> { if (en.isValid() && flights.values().stream().noneMatch(f -> en.equals(f.car))) uncouple(en); });
        for (Entity en : e.getEntities()) if (en instanceof Sniffer s && isJet(s)) plugin.getServer().getScheduler().runTask(plugin, () -> { if (s.isValid()) wake(s); });
    }

    /** A new jet, or one back from disk (a flight cut short by a restart leaves it without gravity). */
    private void wake(Sniffer jet) {
        jet.setAI(true); jet.setAware(false); jet.setGravity(true);
        loaded.add(jet.getUniqueId());
        gone(jet.getUniqueId());
        Flight f = new Flight(); f.yaw = jet.getYaw(); flights.put(jet.getUniqueId(), f);
        EntityTracker t = tracker(jet);
        if (t != null && rampOpen(jet)) t.animate("ramp_open");
    }

    public void shutdown() {
        letOut = true;
        for (Unseen u : unseen) sight(u, true);
        unseen.clear();
        for (UUID id : List.copyOf(loaded)) if (plugin.getServer().getEntity(id) instanceof Sniffer s) {
            for (Player p : riders(s).values()) { p.leaveVehicle(); p.setFallDistance(0); }
            Flight f = flights.get(id);
            if (f != null && f.car != null) park(s, f);
            gone(id);
        }
    }

    // ------------------------------------------------------------------ getting in and out

    /** LOW, like the dragons: we decide and cancel before BetterModel would mount someone itself. */
    @EventHandler(priority = EventPriority.LOW)
    public void onClick(PlayerInteractEntityEvent e) {
        Sniffer jet = jetOf(e.getRightClicked());
        if (jet == null) return;
        e.setCancelled(true);
        Player p = e.getPlayer();
        long now = org.bukkit.Bukkit.getCurrentTick();
        Long last = clickTick.put(p.getUniqueId(), now);          // both hands and nested hitboxes report the same click
        if ((last != null && Math.abs(now - last) < 2) || p.getVehicle() != null) return;
        if (remover(p)) { remove(p, jet); return; }
        if (p.isSneaking()) { setRamp(jet, !rampOpen(jet)); return; }
        Map<String, Player> in = riders(jet);
        // the owner flies from any side; anyone else takes the stick at the nose and a bay seat further back
        Location at0 = jet.getLocation(), from = p.getLocation();
        boolean nose = FlightMath.atNose(from.getX() - at0.getX(), from.getZ() - at0.getZ(), jet.getYaw()), taken = in.containsKey(PILOT);
        if (!taken && (nose || owns(p, jet))) { board(p, jet, PILOT); return; }
        Flight f = flights.computeIfAbsent(jet.getUniqueId(), k -> new Flight());
        String best = null; double bestD = Double.MAX_VALUE;
        for (int i = 1; i <= SEATS; i++) {                          // the free seat nearest to them
            if (in.containsKey(BAY + i)) continue;
            double d = p.getLocation().distanceSquared(place(jet, f, seatSpot(BAY + i)));
            if (d < bestD) { bestD = d; best = BAY + i; }
        }
        if (best == null) bar(p, "The bay is full.", NamedTextColor.RED); else if (board(p, jet, best))
            bar(p, taken ? "Strapped in. Sneak to get out." : "Strapped in. To fly, get out (sneak) and right-click the nose.", NamedTextColor.AQUA);
    }

    private boolean board(Player p, Sniffer jet, String bone) {
        Flight f = flights.get(jet.getUniqueId());
        if (f == null || tracker(jet) == null) { bar(p, "The " + name() + " isn't ready yet, try again.", NamedTextColor.RED); return false; }
        if (bone.equals(PILOT)) gunReady.put(p.getUniqueId(), System.currentTimeMillis() + 600);
        p.setSneaking(false);
        ItemDisplay seat = jet.getWorld().spawn(place(jet, f, seatSpot(bone)), ItemDisplay.class, d -> { d.setPersistent(false); d.setTeleportDuration(GLIDE); });
        seats.put(seat.getUniqueId(), new Seat(jet.getUniqueId(), bone));
        if (!seat.addPassenger(p)) { unseat(seat.getUniqueId()); return false; }
        jet.getWorld().playSound(jet.getLocation(), Sound.ITEM_ARMOR_EQUIP_NETHERITE, 1f, 1f);
        if (bone.equals(PILOT)) bar(p, "Hold jump to take off. Left-click: guns. F: missile.", NamedTextColor.AQUA);
        return true;
    }

    /** Off the seat; on the ground they step out behind the ramp. */
    private void leave(Player p, Sniffer jet) {
        UUID seat = p.getVehicle() == null ? null : p.getVehicle().getUniqueId();
        boolean before = letOut; letOut = true;
        try { p.leaveVehicle(); } finally { letOut = before; }
        if (seat != null && seats.containsKey(seat)) unseat(seat);
        camera(p, false);
        p.setFallDistance(0);
        lastSneak.remove(p.getUniqueId());
        if (!p.isOnline() || p.isDead()) return;
        if (!nearGround(jet)) { drop(p, jet); return; }
        Vector back = forward(jet).multiply(-7.5);
        for (double dy : new double[]{0, 1, -1}) {
            Location out = jet.getLocation().add(back).add(0, dy + .1, 0);
            out.setYaw(p.getYaw()); out.setPitch(p.getPitch());
            if (out.getBlock().isPassable() && out.clone().add(0, 1, 0).getBlock().isPassable() && !out.clone().add(0, -1.2, 0).getBlock().isPassable()) { p.teleport(out); return; }
        }
    }

    /** Out in the air: off the end of the ramp if it is open, and a chute opens near the ground. */
    private void drop(Player p, Sniffer jet) {
        if (rampOpen(jet)) {
            Location out = jet.getLocation().add(forward(jet).multiply(-8)).subtract(0, .5, 0);
            out.setYaw(p.getYaw()); out.setPitch(p.getPitch());
            if (out.getBlock().isPassable() && out.clone().add(0, 1, 0).getBlock().isPassable()) {
                p.teleport(out);
                p.setVelocity(forward(jet).multiply(-.35));
            }
        }
        new BukkitRunnable() {
            int age; boolean open;
            @Override public void run() {
                if (!p.isOnline() || p.isDead() || ++age > 900 || p.getVehicle() != null || p.isFlying() || p.isGliding() || p.isInWater() || (age > 3 && p.isOnGround())) { cancel(); return; }
                p.setFallDistance(0);
                if (!open && p.getWorld().rayTraceBlocks(p.getLocation(), new Vector(0, -1, 0), 18, FluidCollisionMode.ALWAYS, true) == null) return;
                if (!open) { open = true; p.setVelocity(p.getVelocity().multiply(.3)); p.getWorld().playSound(p.getLocation(), Sound.ITEM_ARMOR_EQUIP_ELYTRA, 1f, .8f); }
                p.addPotionEffect(new org.bukkit.potion.PotionEffect(org.bukkit.potion.PotionEffectType.SLOW_FALLING, 15, 0, true, false, false));
            }
        }.runTaskTimer(plugin, 1L, 1L);
    }

    private static Vector forward(Entity e) { double y = Math.toRadians(e.getYaw()); return new Vector(-Math.sin(y), 0, Math.cos(y)); }

    /** Standing on something: we know best while we carry it. */
    private boolean grounded(Sniffer jet) { Flight f = flights.get(jet.getUniqueId()); return f != null && f.car != null ? f.down : jet.isOnGround(); }

    private boolean nearGround(Sniffer jet) {
        if (grounded(jet)) return true;
        Block b = jet.getLocation().getBlock();
        return !b.getRelative(0, -1, 0).isPassable() || !b.getRelative(0, -2, 0).isPassable();
    }

    @EventHandler
    public void onSneak(PlayerToggleSneakEvent e) {
        Player p = e.getPlayer();
        if (!e.isSneaking()) return;
        Sniffer jet = aboard(p);
        if (jet == null) return;
        long now = System.currentTimeMillis();
        Long prev = lastSneak.put(p.getUniqueId(), now);
        boolean twice = prev != null && now - prev < 400;
        // a pilot coming down holds sneak: only the ground itself lets them out on one press
        if (isPilot(p) ? grounded(jet) || twice : nearGround(jet) || twice) leave(p, jet);
        else bar(p, "Double-tap sneak to jump out.", NamedTextColor.GRAY);
    }

    /** Sneak is "down" for the pilot: only we decide when someone gets off. */
    @EventHandler(ignoreCancelled = true)
    public void onDismount(EntityDismountEvent e) {
        if (letOut || !(e.getEntity() instanceof Player p) || !seats.containsKey(e.getDismounted().getUniqueId()) || leaving.contains(p.getUniqueId()) || !p.isOnline() || p.isDead() || !e.getDismounted().isValid() || jetOf(e.getDismounted()) == null) return;
        e.setCancelled(true);
    }

    /** A command or a portal takes them out of the jet: don't hold them back. */
    @EventHandler(ignoreCancelled = true, priority = EventPriority.MONITOR)
    public void onTeleport(org.bukkit.event.player.PlayerTeleportEvent e) {
        Player p = e.getPlayer();
        if (letOut || aboard(p) == null) return;
        leaving.add(p.getUniqueId());
        plugin.getServer().getScheduler().runTask(plugin, () -> leaving.remove(p.getUniqueId()));
    }

    /** From behind, the pilot sees the whole jet. Not saved with the player. */
    private void camera(Player p, boolean far) {
        var a = p.getAttribute(Attribute.CAMERA_DISTANCE);
        if (a == null) return;
        a.removeModifier(jetKey);
        if (far) a.addTransientModifier(new org.bukkit.attribute.AttributeModifier(jetKey, 9, org.bukkit.attribute.AttributeModifier.Operation.ADD_NUMBER));
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent e) {
        Player p = e.getPlayer();
        Sniffer jet = aboard(p);
        if (jet != null) leave(p, jet);
        for (var m : List.of(clickTick, lastSneak, gunReady, missileReady)) m.remove(p.getUniqueId());
    }

    @EventHandler(ignoreCancelled = true)
    public void onHurt(EntityDamageEvent e) {
        if (!(e.getEntity() instanceof Player p) || p.getVehicle() == null) return;
        switch (e.getCause()) {
            case SUFFOCATION, FALL, FLY_INTO_WALL, CONTACT, CRAMMING, ENTITY_EXPLOSION, BLOCK_EXPLOSION -> { if (aboard(p) != null) e.setCancelled(true); }
            default -> { }
        }
    }

    // ------------------------------------------------------------------ the ramp

    private boolean rampOpen(Sniffer jet) { return jet.getPersistentDataContainer().getOrDefault(rampKey, PersistentDataType.BYTE, (byte) 0) == 1; }

    private void setRamp(Sniffer jet, boolean open) {
        if (rampOpen(jet) == open) return;
        jet.getPersistentDataContainer().set(rampKey, PersistentDataType.BYTE, (byte) (open ? 1 : 0));
        EntityTracker t = tracker(jet);
        if (t == null) return;
        t.stopAnimation(open ? "ramp_close" : "ramp_open");
        t.animate(open ? "ramp_open" : "ramp_close");
        jet.getWorld().playSound(jet.getLocation(), open ? Sound.BLOCK_PISTON_EXTEND : Sound.BLOCK_PISTON_CONTRACT, 1.2f, .6f);
    }

    // ------------------------------------------------------------------ flying

    /** Ticks a display takes to glide to each new spot. The jet and everyone in it use the same, so nothing shakes against anything else. */
    private static final int GLIDE = 2;
    /** Where the hull turns, above the jet's feet. */
    private static final float PIVOT = 11 / 16f;

    /** Seats in the jet's own frame, in blocks: x left, y up, z ahead (models/kestrel.py). */
    static Vector3f seatSpot(String bone) {
        if (bone.equals(PILOT)) return new Vector3f(0, 1.25f, 3.75f);
        int i = Integer.parseInt(bone.substring(BAY.length())) - 1;
        return new Vector3f(i % 2 == 0 ? -19 / 16f : 19 / 16f, 1.25f, -new int[]{-24, -5, 22, 41}[i / 2] / 16f);
    }

    private static Location base(Sniffer jet, Flight f) { return f.car != null ? f.car.getLocation() : jet.getLocation(); }

    /** A spot in the jet's own frame, as the jet lies in the air now. */
    private static Location place(Sniffer jet, Flight f, Vector3f spot) {
        Vector3f v = new Vector3f(spot).sub(0, PIVOT, 0).rotateZ(f.roll).add(0, PIVOT, 0).rotateX((float) Math.toRadians(f.pitch)).rotateY((float) -Math.toRadians(f.yaw));
        Location l = base(jet, f).add(v.x, v.y, v.z); l.setYaw(f.yaw); l.setPitch(0);
        return l;
    }

    private static BoundingBox cabin(Location l) { return new BoundingBox(l.getX() - 1.2, l.getY() + .05, l.getZ() - 1.2, l.getX() + 1.2, l.getY() + 3.2, l.getZ() + 1.2); }
    private static boolean free(Location l) { return l.isChunkLoaded() && l.getY() >= l.getWorld().getMinHeight() && l.getY() < l.getWorld().getMaxHeight() + 60 && !l.getWorld().hasCollisionsIn(cabin(l)); }

    /** Every tick: moves the jets that have a pilot, and everyone's seats with them. */
    public void drive() {
        for (UUID id : List.copyOf(loaded)) {
            Flight f = flights.get(id);
            if (f == null || !(plugin.getServer().getEntity(id) instanceof Sniffer jet) || !jet.isValid()) continue;
            try { drive(jet, f); } catch (RuntimeException ex) { plugin.getLogger().log(java.util.logging.Level.WARNING, "Jet", ex); }
        }
        for (var s : Map.copyOf(seats).entrySet()) {
            Flight f = flights.get(s.getValue().jet);
            if (f == null || !(plugin.getServer().getEntity(s.getKey()) instanceof ItemDisplay d) || d.getPassengers().isEmpty() || !(plugin.getServer().getEntity(s.getValue().jet) instanceof Sniffer jet)) { unseat(s.getKey()); continue; }
            d.teleport(place(jet, f, seatSpot(s.getValue().name)), TeleportFlag.EntityState.RETAIN_PASSENGERS);
        }
    }

    private void drive(Sniffer jet, Flight f) {
        EntityTracker t = tracker(jet);
        if (t != null && t != f.dressed) {                         // the model lies the way we fly, not the way a mob looks
            f.dressed = t;
            t.rotation(() -> new ModelRotation(f.pitch, f.yaw));
            var body = t.bone(b -> b.name().rawName().equals("b_body"));
            if (body != null) body.addLocalRotModifier(b -> b == body, q -> f.roll == 0 ? q : new Quaternionf(q).rotateZ(f.roll));
        }
        Player p = riders(jet).get(PILOT);
        if (p != f.pilot) {                                        // however they got in or out
            if (f.pilot != null && f.pilot.isOnline()) camera(f.pilot, false);
            f.pilot = p;
            if (p != null) camera(p, true);
        }
        if (p == null) {
            if (f.car != null) park(jet, f);
            f.yaw = jet.getYaw(); f.pitch = Fighters.toward(f.pitch, 0, 3); f.roll = Math.abs(f.roll) < .01f ? 0 : f.roll * .8f;
            return;
        }
        if (f.car == null) {
            f.yaw = jet.getYaw(); f.down = jet.isOnGround();
            f.car = jet.getWorld().spawn(jet.getLocation(), ItemDisplay.class, d -> { d.getPersistentDataContainer().set(carKey, PersistentDataType.BYTE, (byte) 1); d.setTeleportDuration(GLIDE); });
            if (!f.car.addPassenger(jet)) { f.car.remove(); f.car = null; return; }
        }
        Location at = f.car.getLocation();
        f.down = at.getWorld().hasCollisionsIn(cabin(at).shift(0, -.2, 0)) && !at.getWorld().hasCollisionsIn(cabin(at));
        var in = p.getCurrentInput(); float yaw = f.yaw;
        if (f.hover) { f.v.lerp(new Vector3f(), .2f); f.pitch = Fighters.toward(f.pitch, 0, 3); }
        else {
            if (!f.down || in.isForward()) yaw = Fighters.toward(yaw, p.getYaw(), 6);
            f.pitch = Fighters.toward(f.pitch, f.down ? 0 : Math.max(-FlightMath.STEEPEST, Math.min(FlightMath.STEEPEST, p.getPitch())), 4);
            FlightMath.steer(f.v, new Vector3f((in.isLeft() ? 1 : 0) - (in.isRight() ? 1 : 0), (in.isJump() ? 1 : 0) - (in.isSneak() ? 1 : 0), (in.isForward() ? 1 : 0) - (in.isBackward() ? 1 : 0)), f.pitch, in.isSprint(), !f.down);
        }
        float lean = f.down ? 0 : Math.max(-.5f, Math.min(.5f, (((yaw - f.yaw) % 360 + 540) % 360 - 180) * .1f));
        f.roll += (lean - f.roll) * .2f; if (lean == 0 && Math.abs(f.roll) < .005f) f.roll = 0;
        f.yaw = yaw;
        Vector3f w = new Vector3f(f.v).rotateY((float) -Math.toRadians(yaw));
        Location to = at.clone().add(w.x, w.y, w.z);
        if (!free(to)) to = free(at) ? slide(at, w, f) : at.clone().add(0, Math.max(.2, w.y), 0);       // stuck in something: let it climb out
        to.setYaw(yaw); to.setPitch(0);
        f.car.teleport(to, TeleportFlag.EntityState.RETAIN_PASSENGERS);
        jet.setRotation(yaw, 0); jet.setFallDistance(0); p.setFallDistance(0);
    }

    /** Along whatever is in the way: up a step on the ground, else each direction that is still open. */
    private static Location slide(Location at, Vector3f w, Flight f) {
        if (f.down) for (double up : new double[]{.5, 1}) { Location step = at.clone().add(w.x, up, w.z); if (w.x * w.x + w.z * w.z > 1e-4 && free(step)) return step; }
        Location to = at.clone(); boolean hit = false;
        for (int i = 0; i < 3; i++) {
            Location next = to.clone().add(i == 1 ? w.x : 0, i == 0 ? w.y : 0, i == 2 ? w.z : 0);
            if (free(next)) to = next;
            else if (i > 0) hit = true;
            else {                                                  // down to the ground itself, not to a little above it
                for (double part = .5; part > .02; part /= 2) { Location near = to.clone().add(0, w.y * part, 0); if (free(near)) to = near; }
                f.v.y = 0;
            }
        }
        if (hit) f.v.mul(.7f, 1, .7f);
        return to;
    }

    /** Back on its own feet, where it is. */
    private void park(Sniffer jet, Flight f) {
        Location at = f.car.getLocation(); at.setYaw(f.yaw); at.setPitch(0);
        jet.leaveVehicle(); f.car.remove(); f.car = null;
        jet.teleport(at); jet.setRotation(f.yaw, 0); jet.setVelocity(new Vector()); jet.setFallDistance(0);
        f.v.set(0);
    }

    /** Every two ticks: animations, ramp, engine, and bringing down a jet whose pilot has gone. */
    public void tick() {
        Set<Unseen> hide = new HashSet<>();
        try { fly(hide); }
        catch (RuntimeException ex) { plugin.getLogger().log(java.util.logging.Level.WARNING, "Jets", ex); hide.clear(); }        // better seen than stuck unseen
        for (Unseen u : List.copyOf(unseen)) if (!hide.contains(u)) { unseen.remove(u); sight(u, true); }
        for (Unseen u : hide) if (unseen.add(u)) sight(u, false);
    }

    /** Nobody starts a session unseen, or unable to see someone, because of a cloak from before. */
    @EventHandler
    public void onJoin(org.bukkit.event.player.PlayerJoinEvent e) {
        Player p = e.getPlayer();
        unseen.removeIf(u -> u.viewer.equals(p.getUniqueId()) || u.rider.equals(p.getUniqueId()));
        for (Player o : plugin.getServer().getOnlinePlayers()) if (!o.equals(p)) { o.showEntity(plugin, p); p.showEntity(plugin, o); }
    }

    private void sight(Unseen u, boolean show) {
        Player v = plugin.getServer().getPlayer(u.viewer), r = plugin.getServer().getPlayer(u.rider);
        if (v == null || r == null) return;
        if (show) v.showEntity(plugin, r); else v.hideEntity(plugin, r);
    }

    /** A cloaked jet and the people in it are drawn only for its owner and for those aboard. */
    private void veil(Sniffer jet, Flight f, EntityTracker t, Set<Unseen> hide) {
        Map<String, Player> in = f.cloak ? riders(jet) : Map.of();
        for (Player v : jet.getWorld().getPlayers()) {
            var pp = BukkitAdapter.adapt(v);
            boolean blind = f.cloak && !owns(v, jet) && !in.containsValue(v);
            if (blind) for (Player r : in.values()) hide.add(new Unseen(v.getUniqueId(), r.getUniqueId()));
            if (blind != t.isHide(pp)) { if (blind) t.hide(pp); else t.show(pp); }
        }
    }

    private void cloak(Sniffer jet, boolean on) {
        Flight f = flights.computeIfAbsent(jet.getUniqueId(), k -> new Flight());
        if (f.cloak == on) return;
        f.cloak = on;
        jet.getWorld().playSound(jet.getLocation(), on ? Sound.BLOCK_BEACON_DEACTIVATE : Sound.BLOCK_BEACON_ACTIVATE, 1f, 1.6f);
        jet.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, jet.getLocation().add(0, 1.5, 0), 80, 3, 1, 3, .05);
        for (Player p : riders(jet).values()) bar(p, on ? "Cloaked. Firing drops the cloak." : "Cloak off.", NamedTextColor.AQUA);
    }

    private void fly(Set<Unseen> hide) {
        for (UUID id : List.copyOf(loaded)) {
            if (!(plugin.getServer().getEntity(id) instanceof Sniffer jet) || !jet.isValid()) { loaded.remove(id); gone(id); continue; }
            Flight f = flights.computeIfAbsent(id, k -> new Flight());
            EntityTracker t = tracker(jet);
            if (t == null) continue;
            veil(jet, f, t, hide);
            boolean air = !grounded(jet), high = !nearGround(jet);
            Player pilot = null;
            for (Player p : jet.getWorld().getPlayers()) if (isPilot(p) && jet.equals(aboard(p))) { pilot = p; break; }
            if (pilot == null) {
                f.v.set(0);
                jet.setGravity(!f.hover);
                if (air) { jet.setVelocity(new Vector(0, f.hover ? 0 : -.28, 0)); jet.setFallDistance(0); }
            }
            boolean fly = pilot != null && air || high;
            if (fly != f.fly) { f.fly = fly; if (fly) t.animate("fly"); else t.stopAnimation("fly"); }
            if (high && !f.air) { f.air = true; setRamp(jet, false); }
            else if (!air && f.air) {
                f.air = false; f.hover = false; setRamp(jet, true);
                jet.getWorld().playSound(jet.getLocation(), Sound.BLOCK_HEAVY_CORE_PLACE, 1.2f, .6f);
                jet.getWorld().spawnParticle(Particle.CLOUD, jet.getLocation(), 40, 3, .2, 3, .04);
            }
            if (pilot == null && !air) continue;
            if (f.hover && pilot != null && f.sound % 10 == 0) bar(pilot, "Hovering. /jet hover to fly on.", NamedTextColor.AQUA);
            float speed = f.v.length();
            if (f.cloak) { ++f.sound; continue; }                 // no engine noise, no flames
            if (++f.sound % 9 == 0) jet.getWorld().playSound(jet.getLocation(), Sound.ENTITY_MINECART_RIDING, .5f + speed * .4f, .7f + speed * .5f);
            for (int s = -1; s <= 1; s += 2) {                     // out of both nozzles, or down from the wings when it hangs still
                if (speed > .5) jet.getWorld().spawnParticle(Particle.SMALL_FLAME, place(jet, f, new Vector3f(1.5f * s, 3.55f, -5)), 2, .15, .15, .15, .01);
                else if (air && f.sound % 3 == 0) jet.getWorld().spawnParticle(Particle.CLOUD, place(jet, f, new Vector3f(2.5f * s, 1.2f, 0)), 0, 0, -1, 0, .35);
            }
        }
    }

    // ------------------------------------------------------------------ weapons

    /** Punches: aboard they do nothing to the jet; from outside, the owner's sneak + punch packs it up. */
    @EventHandler(priority = EventPriority.LOWEST)
    public void onPunch(PrePlayerAttackEntityEvent e) {
        Sniffer jet = jetOf(e.getAttacked());
        if (jet == null) return;
        e.setCancelled(true);
        Player p = e.getPlayer();
        if (remover(p)) remove(p, jet); else if (p.getVehicle() == null && p.isSneaking()) pack(p, jet);
    }

    @EventHandler
    public void onSwing(PlayerAnimationEvent e) {
        Player p = e.getPlayer();
        if (p.getVehicle() == null || !isPilot(p)) return;
        long now = System.currentTimeMillis();
        if (now < gunReady.getOrDefault(p.getUniqueId(), 0L)) return;
        gunReady.put(p.getUniqueId(), now + 300);
        Sniffer jet = aboard(p);
        cloak(jet, false);
        for (int i = 0; i < 4; i++) { int k = i; plugin.getServer().getScheduler().runTaskLater(plugin, () -> { if (jet.isValid() && jet.equals(aboard(p))) shoot(p, jet, k % 2 == 0 ? 1 : -1); }, i * 2L); }
    }

    /** LOWEST and cancelled, so a metal vial case or a gun in hand doesn't also act on F. */
    @EventHandler(priority = EventPriority.LOWEST)
    public void onSwap(PlayerSwapHandItemsEvent e) {
        Player p = e.getPlayer();
        if (p.getVehicle() == null || !isPilot(p)) return;
        e.setCancelled(true);
        if (p.isSneaking() || p.getCurrentInput().isSneak()) { cloakKey(p); return; }      // for games other than the browser one, which has C
        long now = System.currentTimeMillis(), ready = missileReady.getOrDefault(p.getUniqueId(), 0L);
        if (now < ready) { bar(p, "Missile loading: " + ((ready - now) / 1000 + 1) + " s", NamedTextColor.GRAY); return; }
        missileReady.put(p.getUniqueId(), now + 3000);
        cloak(aboard(p), false);
        missile(p, aboard(p));
    }

    /** Something the jet's weapons may hit: alive, not aboard, not a model's hitbox, not the pilot's own pet. */
    private boolean target(Entity e, Player pilot, Sniffer jet) {
        Entity v = plugin.vehicleOf(e);
        if (v != null) return !v.equals(jet);
        if (!(e instanceof LivingEntity le) || e instanceof HitBox || isJet(e) || le.isDead() || e instanceof org.bukkit.entity.ArmorStand) return false;
        if (e instanceof Player q && (q.equals(pilot) || jet.equals(aboard(q)) || q.getGameMode() == org.bukkit.GameMode.CREATIVE || q.getGameMode() == org.bukkit.GameMode.SPECTATOR)) return false;
        return !(e instanceof Tameable tm && pilot.getUniqueId().equals(tm.getOwnerUniqueId()));
    }

    private Location muzzle(Sniffer jet, double side, double up) {
        return place(jet, flights.computeIfAbsent(jet.getUniqueId(), k -> new Flight()), new Vector3f((float) side, (float) up, 6.8f));
    }

    /** Where the pilot is aiming: the first thing on their line of sight past the jet's nose. */
    private Location aim(Player p, Sniffer jet, double range) {
        Vector dir = p.getEyeLocation().getDirection();
        Location from = p.getEyeLocation().add(dir.clone().multiply(4));
        var hit = p.getWorld().rayTrace(from, dir, range, FluidCollisionMode.NEVER, true, .5, en -> target(en, p, jet));
        return hit == null ? from.add(dir.multiply(range)) : hit.getHitPosition().toLocation(p.getWorld());
    }

    private void shoot(Player p, Sniffer jet, int side) {
        Location from = muzzle(jet, side * .22, .45);
        Vector dir = aim(p, jet, 90).toVector().subtract(from.toVector());
        if (dir.lengthSquared() < 1) return;
        dir.normalize();
        var hit = from.getWorld().rayTrace(from, dir, 96, FluidCollisionMode.NEVER, true, .5, en -> target(en, p, jet));
        double len = hit == null ? 96 : hit.getHitPosition().distance(from.toVector());
        from.getWorld().playSound(from, Sound.ENTITY_FIREWORK_ROCKET_BLAST, 1.2f, 1.6f);
        var dust = new Particle.DustOptions(Color.fromRGB(255, 196, 90), .8f);
        for (double d = 0; d < Math.min(len, 60); d += 2.5) from.getWorld().spawnParticle(Particle.DUST, from.clone().add(dir.clone().multiply(d)), 1, 0, 0, 0, 0, dust);
        if (hit == null) return;
        Location at = hit.getHitPosition().toLocation(from.getWorld());
        at.getWorld().spawnParticle(Particle.CRIT, at, 6, .1, .1, .1, .1);
        if (hit.getHitEntity() != null && plugin.hurtVehicle(hit.getHitEntity(), 3)) return;
        if (hit.getHitEntity() instanceof LivingEntity le) { le.setNoDamageTicks(0); le.damage(3, p); }
    }

    /** Homes on the living thing nearest the crosshair when it was fired; otherwise flies straight. */
    private void missile(Player p, Sniffer jet) {
        Location from = muzzle(jet, 0, .2);
        Vector look = p.getEyeLocation().getDirection();
        Entity prey = null; double best = Math.cos(Math.toRadians(14));
        for (Entity en : p.getNearbyEntities(80, 80, 80)) {
            if (!target(en, p, jet)) continue;
            Vector to = en.getBoundingBox().getCenter().subtract(p.getEyeLocation().toVector());
            double dot = to.clone().normalize().dot(look);
            if (dot > best && to.length() < 80 && p.hasLineOfSight(en)) { best = dot; prey = en; }
        }
        Entity locked = prey, lockedShip = prey == null ? null : plugin.vehicleOf(prey);
        String lockedName = lockedShip instanceof Sniffer ? name() : lockedShip != null ? "fighter" : prey == null ? "" : prey.getName();
        Vector v = aim(p, jet, 120).toVector().subtract(from.toVector()).normalize();
        from.setDirection(v);
        ItemDisplay body = from.getWorld().spawn(from, ItemDisplay.class, d -> {
            ItemStack it = new ItemStack(org.bukkit.Material.FIREWORK_ROCKET);
            it.editMeta(m -> m.setItemModel(new NamespacedKey("mythos", "missile")));
            d.setItemStack(it); d.setPersistent(false); d.setTeleportDuration(1);
        });
        from.getWorld().playSound(from, Sound.ENTITY_FIREWORK_ROCKET_LAUNCH, 2f, .6f);
        bar(p, locked == null ? "Missile away" : "Missile away: locked on " + lockedName, NamedTextColor.GOLD);
        new BukkitRunnable() {
            final Vector dir = v; int age;
            @Override public void run() {
                if (!body.isValid() || ++age > 100) { if (body.isValid()) boom(body, p, jet); cancel(); return; }
                Location at = body.getLocation();
                if (locked != null && locked.isValid() && locked.getWorld().equals(at.getWorld()) && age > 4)
                    dir.add(locked.getBoundingBox().getCenter().subtract(at.toVector()).normalize().multiply(.28)).normalize();
                var hit = at.getWorld().rayTrace(at, dir, 1.8, FluidCollisionMode.NEVER, true, .6, en -> target(en, p, jet));
                if (hit != null) { body.teleport(hit.getHitPosition().toLocation(at.getWorld())); boom(body, p, jet); cancel(); return; }
                at.getWorld().spawnParticle(Particle.CAMPFIRE_COSY_SMOKE, at, 0, 0, 0, 0, 0);
                at.getWorld().spawnParticle(Particle.FLAME, at, 2, .05, .05, .05, .01);
                at.add(dir.clone().multiply(1.8)).setDirection(dir);
                if (!at.isChunkLoaded()) { body.remove(); cancel(); return; }
                body.teleport(at);
            }
        }.runTaskTimer(plugin, 1L, 1L);
    }

    /** Our own blast, not an explosion: that would also break item frames, dropped items, boats and people's pets. */
    private void boom(ItemDisplay body, Player p, Sniffer jet) {
        Location at = body.getLocation();
        body.remove();
        at.getWorld().spawnParticle(Particle.EXPLOSION_EMITTER, at, 1);
        at.getWorld().playSound(at, Sound.ENTITY_GENERIC_EXPLODE, 3f, 1f);
        double reach = 5;
        Set<Entity> vehicles = new HashSet<>();
        for (Entity en : at.getWorld().getNearbyEntities(at, reach, reach, reach)) {
            if (!target(en, p, jet) || (en instanceof Tameable tm && tm.isTamed())) continue;
            Vector away = en.getBoundingBox().getCenter().subtract(at.toVector());
            double d = away.length();
            if (d > reach) continue;
            Entity v = plugin.vehicleOf(en);
            if (v != null) { if (vehicles.add(v)) plugin.hurtVehicle(v, 45); continue; }
            ((LivingEntity) en).damage(24 * (1 - d / (reach * 1.4)), p);
            if (d > .1) en.setVelocity(en.getVelocity().add(away.multiply(.7 / d).setY(.35)));
        }
    }

    // ------------------------------------------------------------------ /jet

    /** C in the browser client: the game never sends that key, so the page passes it on through the panel. */
    public void cloakKey(Player p) { if (p.getVehicle() != null && isPilot(p)) command(p, "cloak"); }

    public void command(Player p, String sub) {
        Sniffer jet = aboard(p);
        if (jet == null) {
            double best = Double.MAX_VALUE; boolean mine = false;
            for (Sniffer s : p.getWorld().getEntitiesByClass(Sniffer.class)) {
                double d = s.getLocation().distanceSquared(p.getLocation());
                boolean own = owns(p, s);                                  // your own jet first, then one close by
                if (!isJet(s) || (!own && (mine || d >= 144)) || (own == mine && d >= best)) continue;
                best = d; jet = s; mine = own;
            }
        }
        switch (sub) {
            case "ramp" -> { if (jet == null) none(p); else setRamp(jet, !rampOpen(jet)); }
            case "hover", "cloak" -> {
                if (jet == null) { none(p); return; }
                if (!owns(p, jet) && !isPilot(p)) { bar(p, "Only its owner can do that.", NamedTextColor.GRAY); return; }
                Flight f = flights.computeIfAbsent(jet.getUniqueId(), k -> new Flight());
                if (sub.equals("cloak")) { cloak(jet, !f.cloak); if (aboard(p) == null) bar(p, f.cloak ? "Cloaked. Only you can see it." : "Cloak off.", NamedTextColor.AQUA); return; }
                if (!f.hover && nearGround(jet)) { bar(p, "Take off first.", NamedTextColor.GRAY); return; }
                f.hover = !f.hover;
                bar(p, f.hover ? "Hovering: it stays here, even if you get out." : "Hover off.", NamedTextColor.AQUA);
            }
            case "pack" -> { if (jet == null) none(p); else pack(p, jet); }
            default -> help(p);
        }
    }

    private String name() { return plugin.items().nameOf(ITEM); }

    private void none(Player p) { bar(p, "No " + name() + " of yours nearby.", NamedTextColor.GRAY); }

    private static void bar(Player p, String s, NamedTextColor c) { p.sendActionBar(Component.text(s, c)); }
}
