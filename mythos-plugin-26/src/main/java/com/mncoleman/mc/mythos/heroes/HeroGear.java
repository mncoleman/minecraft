package com.mncoleman.mc.mythos.heroes;

import com.destroystokyo.paper.event.player.PlayerArmorChangeEvent;
import com.mncoleman.mc.mythos.Items;
import com.mncoleman.mc.mythos.MythosPlugin;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.text.format.TextColor;
import org.bukkit.Color;
import org.bukkit.FluidCollisionMode;
import org.bukkit.GameMode;
import org.bukkit.Location;
import org.bukkit.NamespacedKey;
import org.bukkit.Particle;
import org.bukkit.Sound;
import org.bukkit.entity.ArmorStand;
import org.bukkit.entity.Entity;
import org.bukkit.entity.ItemDisplay;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Player;
import org.bukkit.entity.Tameable;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.entity.EntityDamageEvent;
import org.bukkit.event.player.PlayerChangedWorldEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerSwapHandItemsEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.PlayerInventory;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;
import org.bukkit.scheduler.BukkitRunnable;
import org.bukkit.util.Transformation;
import org.bukkit.util.Vector;
import org.joml.AxisAngle4f;
import org.joml.Vector3f;

import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Thunder Hammer, the Throwing Shield, the web shooter and the suits. A thrown hammer or shield leaves the hand
 * until it is back. What flies is only a picture: the item itself is kept on the player meanwhile, saved together
 * with the inventory it left, so quitting, dying or a crash can't lose or copy it. Nothing here breaks blocks or
 * lights fires.
 */
public final class HeroGear implements Listener {
    public static final String HAMMER = "stormmaul", SHIELD = "comet_shield", GRAPPLE = "grapple", UZI = "falcon_uzi", CONTROL = "size_control", STORM = "storm_charge", KINETIC = "kinetic_charge";
    /** Ant-Man's sizes: the smallest the game allows (a ninth of a block tall), and twenty blocks. */
    static final double TINY = .0625, GIANT = 20 / 1.8;

    /** BetterModel is optional: without it its classes must not be touched. */
    private static final boolean MODELS = org.bukkit.Bukkit.getServer() != null && org.bukkit.Bukkit.getPluginManager().getPlugin("BetterModel") != null;

    private final MythosPlugin plugin;
    /** Set on a player while their flight is ours to take back; saved with them, so it survives a crash. */
    private final NamespacedKey flightKey;
    /**
     * A hammer that was put down: the item itself and where it stands. Both are kept on the player, so they are saved
     * together with the inventory it left and it can't be lost or copied. What stands in the world is only a picture.
     */
    private final NamespacedKey downKey, downAtKey;
    /** A hammer or shield in the air: the item itself, and the inventory slot it left. */
    private final NamespacedKey awayKey, awaySlotKey;
    /** The Falcon's uzis are out: what they took the place of in both hands, and the hotbar slot. */
    private final NamespacedKey handsKey, handsSlotKey, sizeKey;
    private final Map<UUID, Long> firing = new HashMap<>();                 // until when the trigger counts as held
    private final Map<UUID, ItemDisplay> standing = new HashMap<>();
    /** What people click on to lift a standing hammer: the owner by display, all of them by click box. */
    private final Map<UUID, org.bukkit.entity.Interaction> handles = new HashMap<>();
    /** Being pulled along by the hammer: when it began, and when F or jump last kept it going. */
    private record Pull(long start, long last) {}
    private final Map<UUID, Pull> pulled = new HashMap<>();
    /** The Falcon's jetpack: since when jump has been held, and who is being lifted by it right now. */
    private final Map<UUID, Long> jumpSince = new HashMap<>();
    private final Set<UUID> lifted = new HashSet<>();
    private final Set<UUID> thrown = new HashSet<>();                       // a hammer or shield is in the air
    private final Set<ItemDisplay> flying = new HashSet<>();
    private final Map<UUID, Long> safeFall = new HashMap<>(), ready = new HashMap<>();

    public HeroGear(MythosPlugin plugin) { this.plugin = plugin; this.flightKey = new NamespacedKey(plugin, "suit_flight"); this.downKey = new NamespacedKey(plugin, "hammer_down"); this.downAtKey = new NamespacedKey(plugin, "hammer_down_at"); this.awayKey = new NamespacedKey(plugin, "thrown"); this.awaySlotKey = new NamespacedKey(plugin, "thrown_slot"); this.handsKey = new NamespacedKey(plugin, "uzis"); this.handsSlotKey = new NamespacedKey(plugin, "uzis_slot"); this.sizeKey = new NamespacedKey(plugin, "ant_size"); }

    private String held(Player p) { return plugin.items().idOf(p.getInventory().getItemInMainHand()); }

    private boolean aboardJet(Player p) { return plugin.dropships() != null && plugin.dropships().aboard(p) != null; }

    Suit worn(Player p) {
        PlayerInventory i = p.getInventory(); Items it = plugin.items();
        String head = it.idOf(i.getHelmet());
        return head == null ? null : Suit.worn(head, it.idOf(i.getChestplate()), it.idOf(i.getLeggings()), it.idOf(i.getBoots()));
    }

    /** One cooldown per player and use; true when it is ready (and starts it again). */
    private boolean use(Player p, String what, long ms) {
        UUID k = UUID.nameUUIDFromBytes((p.getUniqueId() + what).getBytes());
        long now = System.currentTimeMillis();
        if (now < ready.getOrDefault(k, 0L)) return false;
        if (ready.size() > 500) ready.values().removeIf(t -> t < now);
        ready.put(k, now + ms);
        return true;
    }

    static boolean foe(Entity e, Player p) {
        if (!(e instanceof LivingEntity le) || e.equals(p) || le.isDead() || e instanceof ArmorStand || e.isInvulnerable() || (MODELS && e instanceof kr.toxicity.model.api.nms.HitBox)) return false;
        if (e instanceof Player q && (q.getGameMode() == GameMode.CREATIVE || q.getGameMode() == GameMode.SPECTATOR)) return false;
        return !(e instanceof Tameable t && p.getUniqueId().equals(t.getOwnerUniqueId()));
    }

    // ------------------------------------------------------------------ clicks

    /** Not ignoreCancelled: a click on the air arrives already cancelled. */
    @EventHandler(priority = EventPriority.NORMAL)
    public void onInteract(PlayerInteractEvent e) {
        if (armed(e.getPlayer())) {                                        // every click shoots: nothing is opened, placed or broken
            if (e.getAction() == Action.PHYSICAL) return;
            e.setCancelled(true);
            if (e.getHand() == EquipmentSlot.HAND) trigger(e.getPlayer(), e.getAction().isRightClick());
            return;
        }
        if (e.getHand() != EquipmentSlot.HAND) {                            // the burst took this click: no pearl or block from the other hand too
            if (e.getAction().isRightClick() && kinetic(e.getPlayer()) && !aboardJet(e.getPlayer()) && e.getItem() != null && e.getItem().getType() != org.bukkit.Material.SHIELD) e.setCancelled(true);
            return;
        }
        if (e.getPlayer().isSneaking() && plugin.force() != null && plugin.force().has(e.getPlayer())) return;       // the Force took this click
        if (e.getAction() != Action.PHYSICAL && stormy(e.getPlayer()) && !aboardJet(e.getPlayer())) {
            e.setCancelled(true);
            if (e.getAction().isRightClick()) blast(e.getPlayer()); else lightning(e.getPlayer());
            return;
        }
        if (e.getAction().isRightClick() && kinetic(e.getPlayer()) && !aboardJet(e.getPlayer())) { e.setCancelled(true); burst(e.getPlayer()); return; }
        if (e.getAction() != Action.PHYSICAL && CONTROL.equals(plugin.items().idOf(e.getItem()))) { control(e); return; }
        Player p = e.getPlayer();
        Action a = e.getAction();
        boolean right = a.isRightClick();
        String id = plugin.items().idOf(e.getItem());
        if (aboardJet(p)) return;
        if (id == null) {
            ItemStack arm = p.getInventory().getItemInOffHand();
            if (a == Action.LEFT_CLICK_AIR && worn(p) != Suit.SKYWRIGHT && SHIELD.equals(plugin.items().idOf(arm))) { throwIt(p, OFF_HAND, false); return; }
            if (a == Action.LEFT_CLICK_AIR && (e.getItem() == null || e.getItem().isEmpty()) && worn(p) == Suit.SKYWRIGHT && use(p, "pulse", 350)) pulse(p);
            return;
        }
        if (right && MythosPlugin.usesBlock(e)) return;
        Suit suit = Suit.ofCase(id);
        if (suit != null && right) { e.setCancelled(true); wear(p, suit, e.getItem()); return; }
        switch (id) {
            case HAMMER -> { if (right) { e.setCancelled(true); throwIt(p, p.getInventory().getHeldItemSlot(), true); } }
            case SHIELD -> { if (a == Action.LEFT_CLICK_AIR) throwIt(p, p.getInventory().getHeldItemSlot(), false); }        // right-click blocks, as a shield does
            case GRAPPLE -> { if (right) { e.setCancelled(true); if (use(p, GRAPPLE, 450)) grapple(p); } }
            default -> { }
        }
    }

    /** F with the hammer launches you, sneak + F puts it down, and F with empty hands calls it back. */
    @EventHandler(ignoreCancelled = true, priority = EventPriority.LOW)
    public void onSwap(PlayerSwapHandItemsEvent e) {
        Player p = e.getPlayer();
        if (aboardJet(p)) return;
        PlayerInventory inv = p.getInventory();
        if (armed(p)) { e.setCancelled(true); holster(p); return; }
        if (worn(p) == Suit.ANTMAN && !p.isSneaking() && (CONTROL.equals(held(p)) || inv.getItemInMainHand().isEmpty() && inv.getItemInOffHand().isEmpty() && !isDown(p))) {
            e.setCancelled(true);
            if (!handsFree.remove(p.getUniqueId())) handsFree.add(p.getUniqueId());
            sizes(p);
            return;
        }
        if (CONTROL.equals(held(p))) { e.setCancelled(true); return; }
        if (STORM.equals(held(p)) || KINETIC.equals(held(p))) inv.setItemInMainHand(null);              // only there while sneaking: the hand counts as empty
        if (inv.getItemInMainHand().isEmpty() && inv.getItemInOffHand().isEmpty() && isDown(p)) { e.setCancelled(true); summon(p); return; }
        if (!HAMMER.equals(held(p))) {
            if (worn(p) == Suit.FALCON && !p.isSneaking()) { e.setCancelled(true); draw(p); }        // sneak + F still swaps hands
            return;
        }
        e.setCancelled(true);
        if (thrown.contains(p.getUniqueId())) return;
        if (p.isSneaking()) { putDown(p); return; }
        if (pulled.containsKey(p.getUniqueId())) { pulled.compute(p.getUniqueId(), (k, v) -> new Pull(v.start, System.currentTimeMillis())); return; }       // F held down repeats
        if (!use(p, "launch", 900)) return;
        pulled.put(p.getUniqueId(), new Pull(System.currentTimeMillis(), System.currentTimeMillis()));
        flight(p, true);
        p.setVelocity(p.getEyeLocation().getDirection().multiply(1.9).add(new Vector(0, .25, 0)));
        safeFall.put(p.getUniqueId(), System.currentTimeMillis() + 12_000);
        p.getWorld().playSound(p.getLocation(), Sound.ITEM_TRIDENT_RIPTIDE_2, 1f, .8f);
        p.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, p.getLocation(), 30, .4, .4, .4, .3);
    }

    // ------------------------------------------------------------------ putting the hammer down

    boolean isDown(Player p) { return p.getPersistentDataContainer().has(downKey, PersistentDataType.BYTE_ARRAY); }

    private void putDown(Player p) {
        if (isDown(p)) { p.sendActionBar(Component.text("You already have one standing. Call it back first.", NamedTextColor.GRAY)); return; }
        double y = Math.toRadians(p.getYaw());
        Location from = p.getLocation().add(0, 1, 0);
        var wall = p.getWorld().rayTraceBlocks(from, new Vector(-Math.sin(y), 0, Math.cos(y)), 1.4, FluidCollisionMode.NEVER, true);
        Location at = wall == null ? from.clone().add(-Math.sin(y) * 1.1, 0, Math.cos(y) * 1.1) : from.clone();
        var floor = p.getWorld().rayTraceBlocks(at, new Vector(0, -1, 0), 4, FluidCollisionMode.NEVER, true);
        if (floor == null) { p.sendActionBar(Component.text("There is nothing to stand it on.", NamedTextColor.GRAY)); return; }
        at.setY(floor.getHitPosition().getY());
        ItemStack item = p.getInventory().getItemInMainHand();
        var pdc = p.getPersistentDataContainer();
        pdc.set(downKey, PersistentDataType.BYTE_ARRAY, item.asOne().serializeAsBytes());
        pdc.set(downAtKey, PersistentDataType.STRING, at.getWorld().getUID() + " " + at.getX() + " " + at.getY() + " " + at.getZ() + " " + p.getYaw());
        item.subtract();
        show(p);
        at.getWorld().playSound(at, Sound.ITEM_MACE_SMASH_GROUND, 1f, .7f);
        at.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, at, 25, .4, .1, .4, .1);
        p.sendMessage(Component.text(plugin.items().nameOf(HAMMER), TextColor.color(0xF4B046)).append(Component.text(" stays here. Press F with empty hands, or type /hammer, to call it back from anywhere.", NamedTextColor.GRAY)));
    }

    private Location downAt(Player p) {
        String v = p.getPersistentDataContainer().get(downAtKey, PersistentDataType.STRING);
        if (v == null) return null;
        String[] a = v.split(" ");
        var w = plugin.getServer().getWorld(UUID.fromString(a[0]));
        return w == null ? null : new Location(w, Double.parseDouble(a[1]), Double.parseDouble(a[2]), Double.parseDouble(a[3]), Float.parseFloat(a[4]), 0);
    }

    /** Draws the standing hammer if its place is loaded and it isn't drawn yet. */
    private void show(Player p) {
        ItemDisplay old = standing.get(p.getUniqueId());
        if (!isDown(p) || thrown.contains(p.getUniqueId()) || (old != null && old.isValid())) return;
        Location at = downAt(p);
        if (at == null || !at.isChunkLoaded()) return;
        ItemStack item = ItemStack.deserializeBytes(p.getPersistentDataContainer().get(downKey, PersistentDataType.BYTE_ARRAY));
        var stale = handles.put(p.getUniqueId(), at.getWorld().spawn(at, org.bukkit.entity.Interaction.class, i -> { i.setInteractionWidth(.9f); i.setInteractionHeight(1.4f); i.setResponsive(true); i.setPersistent(false); }));
        if (stale != null) stale.remove();
        standing.put(p.getUniqueId(), at.getWorld().spawn(at.add(0, .7, 0), ItemDisplay.class, d -> {
            d.setItemStack(item); d.setPersistent(false);
            d.setTransformation(new Transformation(new Vector3f(), new AxisAngle4f((float) Math.PI, 1, 0, 0), new Vector3f(1), new AxisAngle4f()));     // head down, haft up
        }));
    }

    private void hide(Player p) { ItemDisplay d = standing.remove(p.getUniqueId()); if (d != null) d.remove(); var h = handles.remove(p.getUniqueId()); if (h != null) h.remove(); }

    /** Only its owner can lift a standing hammer. Everyone else may try. */
    @EventHandler
    public void onLift(org.bukkit.event.player.PlayerInteractEntityEvent e) {
        if (e.getHand() != EquipmentSlot.HAND || !(e.getRightClicked() instanceof org.bukkit.entity.Interaction box)) return;
        UUID owner = null;
        for (var h : handles.entrySet()) if (h.getValue().equals(box)) owner = h.getKey();
        if (owner == null) return;
        e.setCancelled(true);
        Player p = e.getPlayer();
        if (owner.equals(p.getUniqueId())) { summon(p); return; }
        if (!use(p, "lift", 700)) return;
        Player o = plugin.getServer().getPlayer(owner);
        p.sendActionBar(Component.text("It won't budge. Only " + (o == null ? "its owner" : o.getName()) + " can lift it.", NamedTextColor.GRAY));
        p.addPotionEffect(new PotionEffect(PotionEffectType.SLOWNESS, 20, 3, true, false, false));
        p.swingMainHand();
        box.getWorld().playSound(box.getLocation(), Sound.BLOCK_ANVIL_PLACE, .5f, .5f);
        box.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, box.getLocation().add(0, .3, 0), 12, .3, .1, .3, .05);
    }

    /** Flies the hammer back to the hand. It is only handed over, and forgotten as standing, when it arrives. */
    public void summon(Player p) {
        if (!isDown(p)) { p.sendActionBar(Component.text("You have no " + plugin.items().nameOf(HAMMER) + " standing anywhere.", NamedTextColor.GRAY)); return; }
        if (p.isDead() || thrown.contains(p.getUniqueId())) return;
        ItemStack item = ItemStack.deserializeBytes(p.getPersistentDataContainer().get(downKey, PersistentDataType.BYTE_ARRAY));
        plugin.items().refresh(item);
        thrown.add(p.getUniqueId());
        Location at = downAt(p), eye = p.getEyeLocation();
        hide(p);
        // from where it stands if that is close, otherwise out of the sky
        Location from = at != null && at.getWorld().equals(p.getWorld()) && at.distanceSquared(eye) < 48 * 48 ? at.add(0, .7, 0) : eye.clone().subtract(eye.getDirection().setY(0).multiply(12)).add(0, 26, 0);
        ItemDisplay body = from.getWorld().spawn(from, ItemDisplay.class, d -> { d.setItemStack(item); d.setPersistent(false); d.setTeleportDuration(1); });
        flying.add(body);
        p.getWorld().playSound(p.getLocation(), Sound.ITEM_TRIDENT_RETURN, 1f, .6f);
        new BukkitRunnable() {
            int age;
            @Override public void run() {
                if (!p.isOnline() || p.isDead()) { end(); return; }           // still standing: it can be called again
                Vector home = p.getEyeLocation().subtract(0, .4, 0).toVector().subtract(body.getLocation().toVector());
                if (++age > 80 || !body.isValid() || !p.getWorld().equals(body.getWorld()) || home.length() < 1.9) { end(); arrive(p, item); return; }
                Location to = body.getLocation().add(home.normalize().multiply(1.8));
                body.teleport(to);
                body.setTransformation(new Transformation(new Vector3f(), new AxisAngle4f(age * .9f, 1, 0, 0), new Vector3f(1), new AxisAngle4f()));
                to.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, to, 4, .1, .1, .1, .05);
            }
            private void end() { cancel(); body.remove(); flying.remove(body); thrown.remove(p.getUniqueId()); }
        }.runTaskTimer(plugin, 1L, 1L);
    }

    private void arrive(Player p, ItemStack item) {
        PlayerInventory inv = p.getInventory();
        if (inv.getItemInMainHand().isEmpty()) inv.setItemInMainHand(item);
        else if (!inv.addItem(item).isEmpty()) { p.sendActionBar(Component.text("No room for it. Free a slot and call again.", NamedTextColor.RED)); return; }
        p.getPersistentDataContainer().remove(downKey); p.getPersistentDataContainer().remove(downAtKey);
        p.getWorld().playSound(p.getLocation(), Sound.ITEM_MACE_SMASH_GROUND, .8f, 1.3f);
        p.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, p.getLocation().add(0, 1.2, 0), 25, .3, .3, .3, .2);
    }

    // ------------------------------------------------------------------ throwing

    private static final int OFF_HAND = 40;

    /** Takes one out of the slot and keeps it on the player until giveBack. */
    private ItemStack takeOut(Player p, int slot) {
        ItemStack item = p.getInventory().getItem(slot), one = item.asOne();
        var pdc = p.getPersistentDataContainer();
        pdc.set(awayKey, PersistentDataType.BYTE_ARRAY, one.serializeAsBytes());
        pdc.set(awaySlotKey, PersistentDataType.INTEGER, slot);
        p.getInventory().setItem(slot, item.getAmount() > 1 ? item.asQuantity(item.getAmount() - 1) : null);
        return one;
    }

    /** What was thrown, taken off the player's record; null when nothing is away. */
    private ItemStack away(Player p) {
        var pdc = p.getPersistentDataContainer();
        byte[] saved = pdc.get(awayKey, PersistentDataType.BYTE_ARRAY);
        if (saved == null) return null;
        pdc.remove(awayKey); pdc.remove(awaySlotKey);
        ItemStack item = ItemStack.deserializeBytes(saved);
        plugin.items().refresh(item);
        return item;
    }

    /** Back into the slot it left. Whatever was put there meanwhile moves over, or drops at the feet when there is no room. */
    private void giveBack(Player p) {
        int slot = p.getPersistentDataContainer().getOrDefault(awaySlotKey, PersistentDataType.INTEGER, 0);
        ItemStack item = away(p);
        if (item == null) return;
        PlayerInventory inv = p.getInventory();
        ItemStack there = inv.getItem(slot);
        inv.setItem(slot, item);
        if (there != null && !there.isEmpty()) for (ItemStack left : inv.addItem(there).values()) p.getWorld().dropItem(p.getLocation(), left);
    }

    /** Dying with it in the air: it stays with you, or drops with the rest of your things. */
    @EventHandler(ignoreCancelled = true, priority = EventPriority.LOWEST)
    public void onDeath(org.bukkit.event.entity.PlayerDeathEvent e) {
        if (armed(e.getEntity())) {
            if (e.getKeepInventory()) holster(e.getEntity());
            else {
                e.getDrops().removeIf(i -> UZI.equals(plugin.items().idOf(i)));
                for (ItemStack i : hands(e.getEntity())) if (i != null && !i.isEmpty()) e.getDrops().add(i);
            }
        }
        e.getDrops().removeIf(i -> lent(plugin.items().idOf(i)));
        normal(e.getEntity());
        if (e.getKeepInventory()) { giveBack(e.getEntity()); return; }
        ItemStack item = away(e.getEntity());
        if (item != null) e.getDrops().add(item);
    }

    private void throwIt(Player p, int slot, boolean hammer) {
        if (p.getPersistentDataContainer().has(awayKey, PersistentDataType.BYTE_ARRAY) || !thrown.add(p.getUniqueId())) return;
        Location from = p.getEyeLocation().add(p.getEyeLocation().getDirection().multiply(.8)).subtract(0, .3, 0);
        ItemStack picture = takeOut(p, slot);
        ItemDisplay body = from.getWorld().spawn(from, ItemDisplay.class, d -> { d.setItemStack(picture); d.setPersistent(false); d.setTeleportDuration(1); d.setInterpolationDuration(1); });
        flying.add(body);
        p.getWorld().playSound(from, hammer ? Sound.ITEM_TRIDENT_THROW : Sound.ENTITY_PLAYER_ATTACK_SWEEP, 1f, hammer ? .7f : 1.4f);
        new BukkitRunnable() {
            Vector dir = p.getEyeLocation().getDirection();
            boolean back; int age, bounces, walls; double far;
            final Set<UUID> hit = new HashSet<>();
            @Override public void run() {
                if (!p.isOnline() || p.isDead() || !body.isValid() || !p.getWorld().equals(body.getWorld()) || ++age > 90) { done(); return; }
                Location at = body.getLocation();
                double step = 1.4;
                if (back) {
                    Vector home = p.getEyeLocation().subtract(0, .4, 0).toVector().subtract(at.toVector());
                    if (home.length() < 1.6) { p.getWorld().playSound(p.getLocation(), hammer ? Sound.ITEM_TRIDENT_RETURN : Sound.ITEM_SHIELD_BLOCK, 1f, 1.1f); done(); return; }
                    dir = home.normalize(); step = 1.7;
                } else {
                    var r = at.getWorld().rayTrace(at, dir, step, FluidCollisionMode.NEVER, true, .45, en -> foe(en, p) && !hit.contains(en.getUniqueId()));
                    far += step;
                    if (r != null) {
                        at = r.getHitPosition().toLocation(at.getWorld());
                        if (r.getHitEntity() instanceof LivingEntity le) {
                            hit.add(le.getUniqueId());
                            le.damage(hammer ? 14 : 9 + 2 * Math.min(walls, 3), p);        // a bank shot hits harder
                            le.setVelocity(le.getVelocity().add(dir.clone().multiply(hammer ? .9 : .6).setY(.3)));
                            if (hammer) { at.getWorld().strikeLightningEffect(le.getLocation()); back = true; }
                            else { ring(at); if (++bounces >= 8 || !next(at, -1)) back = true; }
                        } else if (hammer || ++bounces >= 8) { ring(at); back = true; }
                        else {                                        // the shield glances off walls
                            ring(at);
                            var n = r.getHitBlockFace() == null ? new Vector(0, 1, 0) : r.getHitBlockFace().getDirection();
                            dir.subtract(n.clone().multiply(2 * dir.dot(n)));
                            at.add(n.multiply(.3));
                            walls++;
                            next(at, .8);                              // only a nudge: the angle you threw it at decides
                        }
                    } else at.add(dir.clone().multiply(step));
                    if (far > (hammer ? 40 : 60)) back = true;
                    if (r != null) step = 0;
                }
                if (back) at.add(dir.clone().multiply(Math.min(step, 1.7)));
                at.setYaw((float) Math.toDegrees(Math.atan2(-dir.getX(), dir.getZ()))); at.setPitch(0);
                body.teleport(at);
                float turn = age * (hammer ? .9f : 1.1f);
                body.setInterpolationDelay(0);
                body.setTransformation(new Transformation(new Vector3f(), hammer ? new AxisAngle4f(turn, 1, 0, 0) : new AxisAngle4f((float) Math.PI / 2, 1, 0, 0), new Vector3f(.95f), hammer ? new AxisAngle4f() : new AxisAngle4f(turn, 0, 0, 1)));
                if (hammer) at.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, at, 3, .1, .1, .1, .05);
            }
            /** Turns towards the nearest foe not hit yet that it can see and that is within the angle (a cosine); false when there is none. */
            private boolean next(Location at, double cos) {
                LivingEntity best = null; double d = 144;
                for (Entity en : at.getWorld().getNearbyEntities(at, 12, 8, 12)) {
                    if (!(en instanceof LivingEntity le) || !foe(en, p) || hit.contains(en.getUniqueId()) || en instanceof Player) continue;
                    double q = le.getLocation().distanceSquared(at);
                    if (q < d && le.getBoundingBox().getCenter().subtract(at.toVector()).normalize().dot(dir) >= cos && le.hasLineOfSight(at)) { d = q; best = le; }
                }
                if (best == null) return false;
                dir = best.getBoundingBox().getCenter().subtract(at.toVector()).normalize();
                return true;
            }
            private void ring(Location at) {
                at.getWorld().playSound(at, hammer ? Sound.ITEM_MACE_SMASH_GROUND : Sound.BLOCK_ANVIL_LAND, .7f, hammer ? 1.2f : 2f);
                at.getWorld().spawnParticle(Particle.CRIT, at, 12, .1, .1, .1, .3);
            }
            private void done() {
                cancel(); body.remove(); flying.remove(body); thrown.remove(p.getUniqueId());
                if (p.isOnline()) { giveBack(p); p.setCooldown(picture, 4); }
            }
        }.runTaskTimer(plugin, 1L, 1L);
    }

    // ------------------------------------------------------------------ the Falcon's uzis

    private boolean armed(Player p) { return p.getPersistentDataContainer().has(handsKey, PersistentDataType.BYTE_ARRAY); }

    /** An uzi in each hand. What was there is kept on the player, saved with the inventory it left, until they are put away. */
    private void draw(Player p) {
        if (thrown.contains(p.getUniqueId()) || armed(p)) return;            // the shield comes back to a hand
        PlayerInventory inv = p.getInventory();
        var pdc = p.getPersistentDataContainer();
        pdc.set(handsKey, PersistentDataType.BYTE_ARRAY, ItemStack.serializeItemsAsBytes(new ItemStack[]{inv.getItemInMainHand(), inv.getItemInOffHand()}));
        pdc.set(handsSlotKey, PersistentDataType.INTEGER, inv.getHeldItemSlot());
        inv.setItemInMainHand(plugin.items().create(UZI));
        inv.setItemInOffHand(plugin.items().create(UZI));
        p.getWorld().playSound(p.getLocation(), Sound.ITEM_ARMOR_EQUIP_IRON, 1f, 1.4f);
        p.sendActionBar(Component.text("Hold right-click to fire. F puts them away.", NamedTextColor.GRAY));
    }

    /** What the uzis replaced (main hand, off hand), taken off the player's record. */
    private ItemStack[] hands(Player p) {
        var pdc = p.getPersistentDataContainer();
        ItemStack[] was = ItemStack.deserializeItemsFromBytes(pdc.get(handsKey, PersistentDataType.BYTE_ARRAY));
        pdc.remove(handsKey); pdc.remove(handsSlotKey);
        firing.remove(p.getUniqueId());
        return was;
    }

    private void holster(Player p) {
        if (!armed(p)) return;
        int slot = p.getPersistentDataContainer().getOrDefault(handsSlotKey, PersistentDataType.INTEGER, 0);
        ItemStack[] was = hands(p);
        PlayerInventory inv = p.getInventory();
        disarm(p);
        int[] to = {slot, OFF_HAND};
        for (int i = 0; i < 2; i++) {
            if (was[i] == null || was[i].isEmpty()) continue;
            plugin.items().refresh(was[i]);
            ItemStack there = inv.getItem(to[i]);                         // something may have been put there meanwhile
            inv.setItem(to[i], was[i]);
            if (there != null && !there.isEmpty()) for (ItemStack left : inv.addItem(there).values()) p.getWorld().dropItem(p.getLocation(), left);
        }
        p.getWorld().playSound(p.getLocation(), Sound.ITEM_ARMOR_EQUIP_IRON, .8f, 1f);
    }

    /** The uzis are part of the suit: none may be left over once they are put away. */
    private void disarm(Player p) {
        PlayerInventory inv = p.getInventory();
        for (int i = 0; i <= OFF_HAND; i++) if (UZI.equals(plugin.items().idOf(inv.getItem(i)))) inv.setItem(i, null);
    }

    /** A held right-click repeats every four ticks, so each one keeps the guns going until the next. A left-click is a short burst. */
    private void trigger(Player p, boolean right) { firing.merge(p.getUniqueId(), System.currentTimeMillis() + (right ? 280 : 450), Math::max); }

    private void guns(Player p) {
        if (!armed(p)) return;
        if (worn(p) != Suit.FALCON || aboardJet(p)) { holster(p); return; }
        if (p.isDead() || System.currentTimeMillis() > firing.getOrDefault(p.getUniqueId(), 0L)) return;
        Location eye = p.getEyeLocation();
        var rnd = java.util.concurrent.ThreadLocalRandom.current();
        Vector dir = eye.getDirection().add(new Vector(rnd.nextGaussian(), rnd.nextGaussian(), rnd.nextGaussian()).multiply(.012)).normalize();
        double yaw = Math.toRadians(p.getYaw()), side = p.getTicksLived() % 4 < 2 ? .4 : -.4;                 // right, left, right...
        Vector muzzle = eye.toVector().add(new Vector(-Math.cos(yaw) * side, -.3, -Math.sin(yaw) * side)).add(dir.clone().multiply(.9));
        var hit = p.getWorld().rayTrace(eye, dir, 60, FluidCollisionMode.NEVER, true, .3, en -> foe(en, p));
        Vector end = hit == null ? eye.toVector().add(dir.clone().multiply(60)) : hit.getHitPosition();
        Vector path = end.clone().subtract(muzzle); double len = path.length(); path.normalize();
        var tracer = new Particle.DustOptions(Color.fromRGB(255, 217, 60), .9f);
        for (double d = 0; d < len; d += 1.2) p.getWorld().spawnParticle(Particle.DUST, muzzle.clone().add(path.clone().multiply(d)).toLocation(p.getWorld()), 1, 0, 0, 0, 0, tracer);
        p.getWorld().spawnParticle(Particle.SMOKE, muzzle.toLocation(p.getWorld()), 1, 0, 0, 0, 0);
        p.getWorld().playSound(eye, "minecraft:bulletsmallauto", 1f, .95f + rnd.nextFloat() * .1f);          // the uzi's own sound, from the server pack
        if (hit == null) return;
        if (hit.getHitEntity() instanceof LivingEntity le) {
            Vector v = le.getVelocity();
            le.setNoDamageTicks(0);                                       // or only every fifth bullet would count
            le.damage(2, p);
            le.setNoDamageTicks(0);
            le.setVelocity(v.add(dir.multiply(.04)));
        } else p.getWorld().spawnParticle(Particle.CRIT, end.toLocation(p.getWorld()), 2, .05, .05, .05, .1);
    }

    @EventHandler public void onSlot(org.bukkit.event.player.PlayerItemHeldEvent e) { holster(e.getPlayer()); }
    @EventHandler(ignoreCancelled = true) public void onDropGun(org.bukkit.event.player.PlayerDropItemEvent e) { String id = plugin.items().idOf(e.getItemDrop().getItemStack()); if (UZI.equals(id) || lent(id)) e.setCancelled(true); }
    /** Moving things around puts the uzis away first. */
    @EventHandler(priority = EventPriority.LOWEST) public void onGunClick(org.bukkit.event.inventory.InventoryClickEvent e) { stow(e); }
    @EventHandler(priority = EventPriority.LOWEST) public void onGunDrag(org.bukkit.event.inventory.InventoryDragEvent e) { stow(e); }
    private void stow(org.bukkit.event.inventory.InventoryInteractEvent e) {
        if (!(e.getWhoClicked() instanceof Player p) || !armed(p)) return;
        e.setCancelled(true);
        plugin.getServer().getScheduler().runTask(plugin, () -> { if (p.isOnline() && !p.isDead()) { holster(p); p.updateInventory(); } });
    }
    /** So they never end up in an item frame or on an armour stand. */
    @EventHandler(priority = EventPriority.LOWEST) public void onGunFrame(org.bukkit.event.player.PlayerInteractEntityEvent e) {
        frame(e);
        if (kinetic(e.getPlayer()) && !aboardJet(e.getPlayer()) && blastable(e.getRightClicked(), e.getPlayer())) { e.setCancelled(true); burst(e.getPlayer()); return; }       // aimed right at a mob
        if (armed(e.getPlayer())) { e.setCancelled(true); trigger(e.getPlayer(), true); }
    }
    @EventHandler(priority = EventPriority.LOWEST) public void onGunStand(org.bukkit.event.player.PlayerInteractAtEntityEvent e) { frame(e); if (armed(e.getPlayer())) { e.setCancelled(true); trigger(e.getPlayer(), true); } }
    @EventHandler public void onGunPunch(io.papermc.paper.event.player.PrePlayerAttackEntityEvent e) {
        if (armed(e.getPlayer())) { e.setCancelled(true); trigger(e.getPlayer(), false); }
        else if (stormy(e.getPlayer()) && !aboardJet(e.getPlayer())) { e.setCancelled(true); lightning(e.getPlayer()); }
    }

    // ------------------------------------------------------------------ Ant-Man

    /** How big he is and wants to be. Only here and in modifiers that are never saved, so nobody can get stuck in a size. */
    private final Map<UUID, double[]> size = new HashMap<>();
    private final Map<UUID, Long> lastRight = new HashMap<>();
    /** Has the size control in hand now and then / put it away with F to use the bare hand. */
    private final Set<UUID> controls = new HashSet<>(), handsFree = new HashSet<>();

    /** Things a suit lends an empty hand, so that clicks in the air arrive (the game keeps a bare right-click to itself). */
    private static boolean lent(String id) { return CONTROL.equals(id) || STORM.equals(id) || KINETIC.equals(id); }

    private void control(PlayerInteractEvent e) {
        Player p = e.getPlayer();
        boolean right = e.getAction().isRightClick();
        if (right && MythosPlugin.usesBlock(e) && !keeps(e.getClickedBlock())) return;      // doors and chests still open
        e.setCancelled(true);
        if (worn(p) != Suit.ANTMAN || aboardJet(p) || p.getVehicle() != null) return;
        if (right) {                                                        // held down it repeats; only the press counts
            long now = System.currentTimeMillis(); Long was = lastRight.put(p.getUniqueId(), now);
            if (was != null && now - was < 320) return;
        } else if (!use(p, "size", 400)) return;
        double[] s = size.computeIfAbsent(p.getUniqueId(), k -> new double[]{1, 1});
        double to = right ? (s[1] == GIANT ? 1 : GIANT) : (s[1] == TINY ? 1 : TINY);
        if (to > s[0] && !room(p, to)) { p.sendActionBar(Component.text("There is no room to grow here.", NamedTextColor.GRAY)); return; }
        s[1] = to;
        p.getWorld().playSound(p.getLocation(), to > s[0] ? Sound.ENTITY_PUFFER_FISH_BLOW_UP : Sound.ENTITY_PUFFER_FISH_BLOW_OUT, 1f, to == GIANT ? .5f : 1.4f);
        p.getWorld().spawnParticle(Particle.DUST, p.getLocation().add(0, p.getHeight() / 2, 0), 25, .3, .5, .3, 0, new Particle.DustOptions(Color.fromRGB(214, 40, 48), 1f));
    }

    /** Blocks that take the item in your hand: pots and shelves. */
    private static boolean keeps(org.bukkit.block.Block b) { return b != null && (b.getType() == org.bukkit.Material.DECORATED_POT || b.getType().name().endsWith("SHELF")); }

    /** Takes back whatever a suit lent. */
    private void takeBack(Player p) {
        PlayerInventory inv = p.getInventory();
        for (int i = 0; i <= OFF_HAND; i++) if (lent(plugin.items().idOf(inv.getItem(i)))) inv.setItem(i, null);
    }

    /** Headroom above him. A giant only needs it over his middle: he may stand among trees. */
    private static boolean room(Player p, double to) {
        double half = to == 1 ? .28 : 1, from = to == 1 ? .05 : 1.5;
        Location l = p.getLocation();
        return !p.getWorld().hasCollisionsIn(new org.bukkit.util.BoundingBox(l.getX() - half, l.getY() + from, l.getZ() - half, l.getX() + half, l.getY() + 1.8 * to, l.getZ() + half));
    }

    /** Every two ticks: keeps the size control in his empty hand and nowhere else, and brings him nearer the size he wants. */
    private void sizes(Player p) {
        UUID id = p.getUniqueId();
        Suit suit = worn(p);
        boolean on = suit == Suit.ANTMAN && !p.isDead();
        if (!on) handsFree.remove(id);
        PlayerInventory inv = p.getInventory();
        String lend = p.isDead() || aboardJet(p) || p.getVehicle() != null || thrown.contains(id) ? null
            : on && !handsFree.contains(id) ? CONTROL : suit == Suit.TEMPEST && p.isSneaking() ? STORM : suit == Suit.DUSKFOX && p.isSneaking() ? KINETIC : null;
        if (lend != null || controls.contains(id)) {
            for (int i = 0; i <= OFF_HAND; i++) {
                String has = plugin.items().idOf(inv.getItem(i));
                if (lent(has) && (i != inv.getHeldItemSlot() || !has.equals(lend))) inv.setItem(i, null);
            }
            if (lend != null && inv.getItemInMainHand().isEmpty()) inv.setItemInMainHand(plugin.items().create(lend));
            if (lend != null) controls.add(id); else controls.remove(id);
        }
        double[] s = size.get(id);
        if (s == null) return;
        if (!on && !p.isDead() && s[0] < 1 && !room(p, 1)) return;           // suit off in a mouse hole: small until there is room
        if (!on || aboardJet(p) || p.getVehicle() != null) { normal(p); return; }
        if (s[0] == s[1]) { if (s[0] == 1) normal(p); return; }
        s[0] = FlightMath.resize(s[0], s[1]);
        apply(p, s[0]);
    }

    private void apply(Player p, double s) {
        double big = Math.max(0, (s - 1) / (GIANT - 1)), small = Math.max(0, 1 - s);
        modify(p, org.bukkit.attribute.Attribute.SCALE, s - 1, true);
        modify(p, org.bukkit.attribute.Attribute.MOVEMENT_SPEED, 1.2 * big - .3 * small, true);
        modify(p, org.bukkit.attribute.Attribute.STEP_HEIGHT, 3 * big, false);
        modify(p, org.bukkit.attribute.Attribute.JUMP_STRENGTH, .5 * big, false);
        modify(p, org.bukkit.attribute.Attribute.BLOCK_INTERACTION_RANGE, 20 * big, false);          // his eyes are 18 blocks up
        modify(p, org.bukkit.attribute.Attribute.ENTITY_INTERACTION_RANGE, 20 * big, false);
        modify(p, org.bukkit.attribute.Attribute.ATTACK_DAMAGE, 10 * big, false);
    }

    private void modify(Player p, org.bukkit.attribute.Attribute a, double by, boolean share) {
        var at = p.getAttribute(a);
        if (at == null) return;
        at.removeModifier(sizeKey);
        if (by != 0) at.addTransientModifier(new org.bukkit.attribute.AttributeModifier(sizeKey, by, share ? org.bukkit.attribute.AttributeModifier.Operation.ADD_SCALAR : org.bukkit.attribute.AttributeModifier.Operation.ADD_NUMBER));
    }

    private void normal(Player p) { if (size.remove(p.getUniqueId()) != null) apply(p, 1); }

    /** The control can't be moved, thrown away, or put in a frame. */
    @EventHandler(priority = EventPriority.LOWEST) public void onControlClick(org.bukkit.event.inventory.InventoryClickEvent e) {
        boolean its = lent(plugin.items().idOf(e.getCurrentItem())) || lent(plugin.items().idOf(e.getCursor()))
            || e.getHotbarButton() >= 0 && lent(plugin.items().idOf(e.getWhoClicked().getInventory().getItem(e.getHotbarButton())));
        if (its) e.setCancelled(true);
    }
    private void frame(org.bukkit.event.player.PlayerInteractEntityEvent e) {
        if ((e.getRightClicked() instanceof org.bukkit.entity.ItemFrame || e.getRightClicked() instanceof ArmorStand || e.getRightClicked() instanceof org.bukkit.entity.Allay) && lent(held(e.getPlayer()))) e.setCancelled(true);
    }

    // ------------------------------------------------------------------ the storm: with the hammer, or with an empty hand in the Thor suit

    private boolean stormy(Player p) {
        ItemStack main = p.getInventory().getItemInMainHand(); String id = plugin.items().idOf(main);
        return p.isSneaking() && (HAMMER.equals(id) || worn(p) == Suit.TEMPEST && (main.isEmpty() || STORM.equals(id)));
    }

    /** Sneak + left-click: lightning where you look. Our own damage, so no fires and nothing turned into a witch. */
    private void lightning(Player p) {
        if (!use(p, "lightning", 600)) return;
        var hit = p.getWorld().rayTrace(p.getEyeLocation(), p.getEyeLocation().getDirection(), 80, FluidCollisionMode.NEVER, true, .6, en -> foe(en, p));
        if (hit == null) { p.sendActionBar(Component.text("Look at something closer.", NamedTextColor.GRAY)); return; }
        Location at = hit.getHitPosition().toLocation(p.getWorld());
        at.getWorld().strikeLightningEffect(at);
        at.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, at, 60, 1.5, .5, 1.5, .4);
        for (Entity en : at.getWorld().getNearbyEntities(at, 3.5, 3.5, 3.5)) if (foe(en, p)) { ((LivingEntity) en).setNoDamageTicks(0); ((LivingEntity) en).damage(20, p); }
    }

    private static final double BLAST = 10;

    /** Mobs the blast may kill: not players, anyone's pets or dragons, mobs with a name, what you ride, jets, or the shulkers that ships and lifts are made of. */
    private boolean blastable(Entity en, Player p) {
        return foe(en, p) && en instanceof org.bukkit.entity.Mob m && !(en instanceof Tameable t && t.isTamed()) && en.customName() == null && !en.equals(p.getVehicle())
            && !(plugin.dropships() != null && plugin.dropships().isJet(en)) && !(m instanceof org.bukkit.entity.Shulker && (m.isInsideVehicle() || m.isInvisible()));
    }

    /** Sneak + right-click: a blast that kills every mob within ten blocks. */
    private void blast(Player p) {
        if (!use(p, "blast", 2500)) return;
        Location c = p.getLocation(); var w = p.getWorld();
        w.playSound(c, Sound.ENTITY_LIGHTNING_BOLT_THUNDER, 1.2f, 1.2f);
        w.playSound(c, Sound.ITEM_MACE_SMASH_GROUND_HEAVY, 1.2f, .7f);
        w.strikeLightningEffect(c);
        new BukkitRunnable() {                                               // a ring of sparks running outwards
            double r = 1;
            @Override public void run() {
                for (int i = 0, n = (int) (r * 7); i < n; i++) {
                    double a = Math.PI * 2 * i / n;
                    w.spawnParticle(Particle.ELECTRIC_SPARK, c.getX() + Math.cos(a) * r, c.getY() + .4, c.getZ() + Math.sin(a) * r, 2, .1, .25, .1, .05);
                }
                if ((r += 1.5) > BLAST) cancel();
            }
        }.runTaskTimer(plugin, 0L, 1L);
        int bolts = 0;
        for (Entity en : w.getNearbyEntities(c, BLAST, BLAST, BLAST)) {
            if (!blastable(en, p) || en.getLocation().distanceSquared(c) > BLAST * BLAST) continue;
            LivingEntity le = (LivingEntity) en;
            if (bolts++ < 8) w.strikeLightningEffect(le.getLocation());
            le.setNoDamageTicks(0);
            le.damage(100_000, p);                                          // through any armour, and it counts as your kill
        }
    }

    // ------------------------------------------------------------------ the Black Panther suit's kinetic burst

    /** Sneaking in the suit with an empty hand or an ordinary sword. */
    private boolean kinetic(Player p) {
        if (!p.isSneaking() || worn(p) != Suit.DUSKFOX) return false;
        ItemStack main = p.getInventory().getItemInMainHand(); String id = plugin.items().idOf(main);
        return main.isEmpty() || KINETIC.equals(id) || id == null && org.bukkit.Tag.ITEMS_SWORDS.isTagged(main.getType());
    }

    /** Sneak + right-click: throws every mob within ten blocks about ten blocks back, and hurts it. Spares what the hammer's blast spares. */
    private void burst(Player p) {
        if (!use(p, "burst", 3000)) return;
        Location c = p.getLocation(); var w = p.getWorld();
        p.swingMainHand();
        w.playSound(c, Sound.ENTITY_WARDEN_SONIC_BOOM, 1f, 1.3f);
        w.playSound(c, Sound.ITEM_MACE_SMASH_GROUND, 1f, .8f);
        var glow = new Particle.DustOptions(Color.fromRGB(Suit.DUSKFOX.rgb), 1.6f);
        w.spawnParticle(Particle.DUST, c.clone().add(0, 1, 0), 60, .4, .6, .4, 0, glow, true);
        new BukkitRunnable() {                                               // a ring of energy running outwards
            double r = 1;
            @Override public void run() {
                for (int i = 0, n = (int) (r * 7); i < n; i++) {
                    double a = Math.PI * 2 * i / n;
                    w.spawnParticle(Particle.DUST, c.getX() + Math.cos(a) * r, c.getY() + .7, c.getZ() + Math.sin(a) * r, 2, .1, .3, .1, 0, glow, true);        // true: also for players with few particles
                }
                if ((r += 1.5) > BLAST) cancel();
            }
        }.runTaskTimer(plugin, 0L, 1L);
        for (Entity en : w.getNearbyEntities(c, BLAST, BLAST, BLAST)) {
            if (!blastable(en, p) || en.getLocation().distanceSquared(c) > BLAST * BLAST) continue;
            LivingEntity le = (LivingEntity) en;
            le.setNoDamageTicks(0);
            le.damage(8, p);
            if (!le.isDead()) le.setVelocity(FlightMath.shove(c.toVector(), le.getLocation().toVector(), p.getLocation().getYaw()));       // after the hit, whose own knockback it replaces
        }
    }

    // ------------------------------------------------------------------ web shooter

    private static final double WEB_RANGE = 100, WEB_SPEED = 2.4;
    /** Whose web is pulling them; a new web takes over from the old one. */
    private final Map<UUID, Object> webbed = new HashMap<>();

    private void grapple(Player p) {
        Location eye = p.getEyeLocation();
        var hit = p.getWorld().rayTrace(eye, eye.getDirection(), WEB_RANGE, FluidCollisionMode.NEVER, true, .4, en -> foe(en, p));
        p.getWorld().playSound(p.getLocation(), Sound.ENTITY_FISHING_BOBBER_THROW, 1f, 1.5f);
        if (hit == null) return;
        Vector line = hit.getHitPosition().subtract(eye.toVector());
        double len = line.length();
        Vector dir = line.clone().normalize();
        var web = new Particle.DustOptions(Color.fromRGB(244, 247, 255), .7f);
        for (double d = 1, step = Math.max(.3, len / 150); d < len; d += step) p.getWorld().spawnParticle(Particle.DUST, eye.clone().add(dir.clone().multiply(d)).subtract(0, .3 * (1 - d / len), 0), 1, 0, 0, 0, 0, web);
        p.getWorld().spawnParticle(Particle.ITEM_COBWEB, eye.clone().add(line), 8, .15, .15, .15, .02);
        if (hit.getHitEntity() instanceof LivingEntity le) {              // hooked: held still and yanked towards you
            le.addPotionEffect(new PotionEffect(PotionEffectType.SLOWNESS, 80, 4));
            le.damage(3, p);
            le.setVelocity(dir.clone().multiply(-Math.min(3.5, len * .12)).setY(Math.min(.9, .35 + len * .008)));
            return;
        }
        var face = hit.getHitBlockFace();
        reel(p, eye.toVector().add(line).add(new Vector(0, face == org.bukkit.block.BlockFace.DOWN ? -2.2 : 1.5, 0)), dir, len);
    }

    /** Pulls you all the way to the web, up any wall in between, and lets go with enough speed to carry you past it. Sneak lets go early. */
    private void reel(Player p, Vector to, Vector dir, double len) {
        UUID id = p.getUniqueId(); Object me = new Object(); var w = p.getWorld();
        webbed.put(id, me);
        new BukkitRunnable() {
            int t = 0, still = 0; Vector last = p.getLocation().toVector();
            @Override public void run() {
                if (webbed.get(id) != me) { cancel(); return; }
                if (!p.isOnline() || p.isDead() || p.getWorld() != w || p.isInsideVehicle() || p.isSneaking() && t > 4 || t++ > len / WEB_SPEED + 40) { webbed.remove(id); cancel(); return; }
                safeFall.put(id, System.currentTimeMillis() + 10_000);
                Vector at = p.getLocation().toVector(), left = to.clone().subtract(at);
                still = t > 6 && at.distanceSquared(last) < .01 ? still + 1 : 0; last = at;
                boolean there = left.length() < WEB_SPEED * 1.3 || left.dot(dir) <= 0 && left.getY() < 1;
                if (there || still > 8) {
                    webbed.remove(id); cancel();
                    if (there) carry(p, flung(dir));
                    return;
                }
                Vector go = left.clone().normalize().multiply(WEB_SPEED);
                if (still > 1) go.setY(Math.max(go.getY(), 1.1));                 // a ledge or the wall itself is in the way: climb it
                p.setVelocity(go);
            }
        }.runTaskTimer(plugin, 0L, 1L);
    }

    /** Keeps up the forward push for a moment: a wall you rise along would eat it before you clear the top. */
    private void carry(Player p, Vector v) {
        UUID id = p.getUniqueId(); Object me = new Object(); webbed.put(id, me);
        new BukkitRunnable() {
            int t = 0;
            @Override public void run() {
                if (webbed.get(id) != me) { cancel(); return; }
                if (!p.isOnline() || p.isDead() || p.isInsideVehicle() || p.isSneaking() && t > 0 || t++ > 11) { webbed.remove(id); cancel(); return; }
                p.setVelocity(v);
                v.setX(v.getX() * .95).setZ(v.getZ() * .95).setY((v.getY() - .08) * .98);
            }
        }.runTaskTimer(plugin, 0L, 1L);
    }

    /** The speed you leave the web with: onwards the way you were going, and always up. */
    static Vector flung(Vector dir) { return new Vector(dir.getX() * 1.9, Math.max(.95, Math.min(1.5, dir.getY() * 1.6)), dir.getZ() * 1.9); }

    // ------------------------------------------------------------------ suits

    /** The case dresses you: what you were wearing goes to your inventory (or your feet if it is full). */
    private void wear(Player p, Suit suit, ItemStack box) {
        PlayerInventory inv = p.getInventory();
        for (ItemStack old : inv.getArmorContents()) if (old != null && old.containsEnchantment(org.bukkit.enchantments.Enchantment.BINDING_CURSE)) {
            p.sendActionBar(Component.text("Something you wear won't come off.", NamedTextColor.RED)); return;
        }
        Suit was = worn(p);
        box.subtract();
        ItemStack[] on = new ItemStack[4];                               // armour contents run feet to head
        for (int s = 0; s < 4; s++) on[3 - s] = plugin.items().create(suit.piece(s));
        ItemStack[] before = inv.getArmorContents();
        if (was != null && java.util.Arrays.stream(before).allMatch(HeroGear::plain)) before = new ItemStack[]{plugin.items().create(was.caseId())};       // the suit you had on goes back in its case
        inv.setArmorContents(on);
        // never into the hand: the click that opened the case may still be held, and would put the old piece straight back on
        for (ItemStack old : before) {
            if (old == null || old.isEmpty()) continue;
            int to = -1;
            for (int i = 0; i < 36 && to < 0; i++) if (i != inv.getHeldItemSlot() && (inv.getItem(i) == null || inv.getItem(i).isEmpty())) to = i;
            if (to >= 0) inv.setItem(to, old); else p.getWorld().dropItem(p.getLocation(), old);
        }
        p.getWorld().playSound(p.getLocation(), Sound.ITEM_ARMOR_EQUIP_NETHERITE, 1f, .9f);
        p.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, p.getLocation().add(0, 1, 0), 40, .4, .8, .4, .1);
        p.sendMessage(Component.text(plugin.items().nameOf(suit.caseId()), TextColor.color(suit.rgb)).append(Component.text(": " + suit.power, NamedTextColor.GRAY)));
        powers(p);
    }

    /** A piece as it came out of the case. One with enchantments stays a piece: the case would forget them. */
    private static boolean plain(ItemStack it) { return it.getEnchantments().isEmpty(); }

    /** A suit that was taken off goes back in its case once all four pieces are in the inventory. */
    private void pack(Player p) {
        PlayerInventory inv = p.getInventory();
        for (Suit suit : Suit.values()) {
            int[] at = {-1, -1, -1, -1};
            for (int i = 0; i < 36; i++) {
                String id = plugin.items().idOf(inv.getItem(i));
                if (id != null) for (int s = 0; s < 4; s++) if (at[s] < 0 && suit.piece(s).equals(id) && plain(inv.getItem(i))) at[s] = i;
            }
            if (java.util.Arrays.stream(at).anyMatch(i -> i < 0)) continue;
            for (int i : at) { ItemStack it = inv.getItem(i); inv.setItem(i, it.getAmount() > 1 ? it.asQuantity(it.getAmount() - 1) : null); }
            // not into the hand if it can be helped: a click still held would open it again
            int to = at[0] == inv.getHeldItemSlot() ? at[1] : at[0];
            inv.setItem(to, plugin.items().create(suit.caseId()));
            p.playSound(p.getLocation(), Sound.ITEM_ARMOR_EQUIP_LEATHER, .8f, 1.1f);
        }
    }

    /** The last piece may have been on the cursor when it came off. */
    @EventHandler public void onClose(org.bukkit.event.inventory.InventoryCloseEvent e) { if (e.getPlayer() instanceof Player p) plugin.getServer().getScheduler().runTask(plugin, () -> { if (p.isOnline() && !p.isDead()) pack(p); }); }

    /** Once a second for everyone online. */
    public void second() { for (Player p : plugin.getServer().getOnlinePlayers()) {
        try { powers(p); show(p); }                                       // one player's bad data must not stop the others
        catch (RuntimeException ex) { plugin.getLogger().warning("Hero gear for " + p.getName() + ": " + ex); }
    } }

    private void powers(Player p) {
        Suit s = worn(p);
        flight(p, s == Suit.SKYWRIGHT || pulled.containsKey(p.getUniqueId()) || lifted.contains(p.getUniqueId()));
        if (s == null) return;
        switch (s) {
            case SKYWRIGHT -> give(p, PotionEffectType.FIRE_RESISTANCE, 0);
            case VANGUARD -> { give(p, PotionEffectType.SPEED, 0); give(p, PotionEffectType.JUMP_BOOST, 0); give(p, PotionEffectType.RESISTANCE, 0); }
            case TEMPEST -> { give(p, PotionEffectType.STRENGTH, 1); give(p, PotionEffectType.RESISTANCE, 0); }
            case GECKO -> { give(p, PotionEffectType.JUMP_BOOST, 2); give(p, PotionEffectType.SPEED, 0); }
            case DUSKFOX -> { give(p, PotionEffectType.SPEED, 1); give(p, PotionEffectType.STRENGTH, 0); p.addPotionEffect(new PotionEffect(PotionEffectType.NIGHT_VISION, 300, 0, true, false, false)); }
            case FALCON -> { give(p, PotionEffectType.SPEED, 0); give(p, PotionEffectType.RESISTANCE, 0); }
            case ANTMAN, XWING_PILOT, TIE_PILOT -> give(p, PotionEffectType.RESISTANCE, 0);
            case VADER, CHEWBACCA -> { give(p, PotionEffectType.STRENGTH, 1); give(p, PotionEffectType.RESISTANCE, 1); }
            case PALPATINE -> give(p, PotionEffectType.RESISTANCE, 1);
            case JEDI -> { give(p, PotionEffectType.SPEED, 1); give(p, PotionEffectType.JUMP_BOOST, 2); }
            case STORMTROOPER -> give(p, PotionEffectType.RESISTANCE, 1);
            case HANSOLO -> { give(p, PotionEffectType.SPEED, 1); give(p, PotionEffectType.JUMP_BOOST, 0); }
        }
    }

    private static void give(Player p, PotionEffectType t, int level) { p.addPotionEffect(new PotionEffect(t, 50, level, true, false, false)); }

    /** Grants or takes back the Skywright's flight. Creative and spectator flight is never ours to touch. */
    private void flight(Player p, boolean on) {
        boolean free = p.getGameMode() == GameMode.CREATIVE || p.getGameMode() == GameMode.SPECTATOR;
        var pdc = p.getPersistentDataContainer();
        boolean ours = pdc.has(flightKey, PersistentDataType.BYTE);
        if (on && !free) {
            if (!p.getAllowFlight()) { p.setAllowFlight(true); pdc.set(flightKey, PersistentDataType.BYTE, (byte) 1); }
        } else if (ours) {
            pdc.remove(flightKey);
            if (free) return;
            if (p.isFlying()) safeFall.put(p.getUniqueId(), System.currentTimeMillis() + 10_000);
            p.setFlying(false); p.setAllowFlight(false);
        }
    }

    @EventHandler public void onArmor(PlayerArmorChangeEvent e) { plugin.getServer().getScheduler().runTask(plugin, () -> { if (e.getPlayer().isOnline() && !e.getPlayer().isDead()) { powers(e.getPlayer()); pack(e.getPlayer()); } }); }
    @EventHandler public void onJoin(PlayerJoinEvent e) { controls.add(e.getPlayer().getUniqueId()); holster(e.getPlayer()); giveBack(e.getPlayer()); flight(e.getPlayer(), false); powers(e.getPlayer()); pack(e.getPlayer()); }
    @EventHandler public void onWorld(PlayerChangedWorldEvent e) { powers(e.getPlayer()); }
    @EventHandler public void onQuit(PlayerQuitEvent e) { UUID gone = e.getPlayer().getUniqueId(); webbed.remove(gone); normal(e.getPlayer()); takeBack(e.getPlayer()); controls.remove(gone); handsFree.remove(gone); lastRight.remove(gone); holster(e.getPlayer()); giveBack(e.getPlayer()); hide(e.getPlayer()); pulled.remove(e.getPlayer().getUniqueId()); lifted.remove(e.getPlayer().getUniqueId()); jumpSince.remove(e.getPlayer().getUniqueId()); flight(e.getPlayer(), false); safeFall.remove(e.getPlayer().getUniqueId()); }

    public void shutdown() {
        for (Player p : plugin.getServer().getOnlinePlayers()) { normal(p); takeBack(p); holster(p); giveBack(p); hide(p); flight(p, false); }
        for (ItemDisplay d : flying) d.remove();
        flying.clear();
    }

    /** Every two ticks: boots flames for a flying Skywright, and the Gecko going up the wall he walks into. */
    public void tick() {
        for (Player p : plugin.getServer().getOnlinePlayers()) {
            if (pulled.containsKey(p.getUniqueId())) pull(p);
            jetpack(p);
            guns(p);
            sizes(p);
            if (p.getVehicle() != null) continue;
            if (p.isFlying() && worn(p) == Suit.SKYWRIGHT) {
                p.getWorld().spawnParticle(Particle.SMALL_FLAME, p.getLocation(), 3, .12, 0, .12, .01);
            } else if (!p.isFlying() && p.getCurrentInput().isForward() && worn(p) == Suit.GECKO) {
                double y = Math.toRadians(p.getYaw());
                Vector ahead = new Vector(-Math.sin(y), 0, Math.cos(y)).multiply(.55);
                boolean low = !p.getLocation().add(ahead).add(0, .3, 0).getBlock().isPassable(), high = !p.getLocation().add(ahead).add(0, 1.3, 0).getBlock().isPassable();
                if (low || high) p.setVelocity(p.getVelocity().setY(p.isSneaking() ? 0 : high ? .32 : .42));
            }
        }
    }

    /** The Falcon's jetpack: held jump lifts you, and with the wings open it drives you where you look. */
    private void jetpack(Player p) {
        UUID id = p.getUniqueId();
        var in = p.getCurrentInput();
        if (!in.isJump() || p.getVehicle() != null || p.isDead() || p.isFlying() || pulled.containsKey(id) || worn(p) != Suit.FALCON) {
            jumpSince.remove(id);
            if (lifted.remove(id)) flight(p, worn(p) == Suit.SKYWRIGHT || pulled.containsKey(id));
            return;
        }
        long now = System.currentTimeMillis(), held = now - jumpSince.computeIfAbsent(id, k -> now);
        if (held < 300) return;                                           // a plain jump stays a plain jump
        if (p.isGliding()) {
            if (lifted.remove(id)) flight(p, false);
            p.setVelocity(FlightMath.cruise(p.getVelocity(), p.getEyeLocation().getDirection()));
        } else {
            if (lifted.add(id)) flight(p, true);                         // or the server takes it for cheating
            p.setVelocity(FlightMath.lift(p.getYaw(), in.isForward(), in.isBackward(), in.isLeft(), in.isRight(), held - 300));
        }
        p.setFallDistance(0);
        double y = Math.toRadians(p.getYaw());
        Location pack = p.getLocation().add(Math.sin(y) * .35, p.isGliding() ? .4 : .9, -Math.cos(y) * .35);
        p.getWorld().spawnParticle(Particle.FLAME, pack, 3, .1, .05, .1, .01);
        p.getWorld().spawnParticle(Particle.SMOKE, pack, 2, .1, .05, .1, .01);
        if (p.getTicksLived() % 10 < 2) p.getWorld().playSound(p.getLocation(), Sound.ENTITY_BLAZE_SHOOT, .25f, .6f);
    }

    /** Hammer flight: it goes where you look for as long as F or jump is held. */
    private void pull(Player p) {
        Pull at = pulled.get(p.getUniqueId());
        long now = System.currentTimeMillis(), since = now - at.last;
        boolean jump = p.getCurrentInput().isJump();
        if (!HAMMER.equals(held(p)) || p.getVehicle() != null || p.isDead() || p.isFlying() || (since > 700 && (!jump || p.isOnGround()))) {
            pulled.remove(p.getUniqueId());
            flight(p, worn(p) == Suit.SKYWRIGHT);
            return;
        }
        if (jump) pulled.put(p.getUniqueId(), new Pull(at.start, Math.max(at.last, now - 500)));
        safeFall.put(p.getUniqueId(), System.currentTimeMillis() + 12_000);
        p.setFallDistance(0);
        if (now - at.start > 350) p.setVelocity(p.getVelocity().multiply(.6).add(p.getEyeLocation().getDirection().multiply(.5)));
        p.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, p.getLocation().add(0, 1, 0), 3, .2, .3, .2, .05);
    }

    /** While the hammer or the jetpack carries you, a double tap of jump is not a request to fly like in creative. */
    @EventHandler
    public void onToggleFlight(org.bukkit.event.player.PlayerToggleFlightEvent e) {
        Player p = e.getPlayer();
        if (e.isFlying() && (pulled.containsKey(p.getUniqueId()) || lifted.contains(p.getUniqueId())) && worn(p) != Suit.SKYWRIGHT && p.getGameMode() != GameMode.CREATIVE) e.setCancelled(true);
    }

    private void pulse(Player p) {
        Location eye = p.getEyeLocation(); Vector dir = eye.getDirection();
        var hit = p.getWorld().rayTrace(eye, dir, 40, FluidCollisionMode.NEVER, true, .35, en -> foe(en, p));
        double len = hit == null ? 40 : hit.getHitPosition().distance(eye.toVector());
        var beam = new Particle.DustOptions(Color.fromRGB(255, 176, 90), .9f);
        for (double d = 1.2; d < len; d += .8) p.getWorld().spawnParticle(Particle.DUST, eye.clone().add(dir.clone().multiply(d)).subtract(0, .25 * (1 - d / len), 0), 1, 0, 0, 0, 0, beam);
        p.getWorld().playSound(eye, Sound.ENTITY_WARDEN_SONIC_BOOM, .35f, 2f);
        if (hit == null) return;
        p.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, hit.getHitPosition().toLocation(p.getWorld()), 14, .1, .1, .1, .2);
        if (hit.getHitEntity() instanceof LivingEntity le) { le.damage(7, p); le.setVelocity(le.getVelocity().add(dir.multiply(.8).setY(.25))); }
    }

    @EventHandler(ignoreCancelled = true)
    public void onHurt(EntityDamageEvent e) {
        if (!(e.getEntity() instanceof Player p)) return;
        switch (e.getCause()) {
            case FALL -> {
                Suit s = worn(p);
                if (s == Suit.GECKO || s == Suit.DUSKFOX || s == Suit.SKYWRIGHT || s == Suit.FALCON || s == Suit.ANTMAN || s != null && s.force || s == Suit.XWING_PILOT || s == Suit.TIE_PILOT || System.currentTimeMillis() < safeFall.getOrDefault(p.getUniqueId(), 0L)) e.setCancelled(true);
            }
            case FLY_INTO_WALL -> { if (worn(p) == Suit.FALCON) e.setCancelled(true); }
            case SUFFOCATION -> { if (size.containsKey(p.getUniqueId())) e.setCancelled(true); }              // a giant head in a tree
            case LIGHTNING -> { if (worn(p) == Suit.TEMPEST) e.setCancelled(true); }
            default -> { }
        }
    }

}
