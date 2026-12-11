package com.mncoleman.mc.mythos.allomancy;

import com.mncoleman.mc.mythos.Items;
import com.mncoleman.mc.mythos.MythosPlugin;
import com.mncoleman.mc.mythos.Settings;
import io.papermc.paper.event.player.PrePlayerAttackEntityEvent;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.TextComponent;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.text.format.TextColor;
import net.kyori.adventure.title.Title;
import org.bukkit.Color;
import org.bukkit.Location;
import org.bukkit.Particle;
import org.bukkit.block.Block;
import org.bukkit.entity.Boss;
import org.bukkit.entity.Enemy;
import org.bukkit.entity.Entity;
import org.bukkit.entity.EntityType;
import org.bukkit.entity.Item;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Mob;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.entity.EntityDamageEvent;
import org.bukkit.event.entity.EntityTargetLivingEntityEvent;
import org.bukkit.event.entity.PlayerDeathEvent;
import org.bukkit.event.inventory.InventoryClickEvent;
import org.bukkit.event.inventory.InventoryDragEvent;
import org.bukkit.event.player.PlayerChangedWorldEvent;
import org.bukkit.event.player.PlayerDropItemEvent;
import org.bukkit.event.player.PlayerSwapHandItemsEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerItemConsumeEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;

import java.util.ArrayList;
import java.util.EnumSet;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Burning metals: the once-a-second burn tick (reserves, effects, bronze,
 * gold, tin, atium, brass, zinc), the faster steel/iron sight tick, and the
 * player-facing listeners (vials, lerasium, coins, the case, push and pull).
 */
public final class AllomancyEngine implements Listener {
    private static final int EFFECT_TICKS = 50;          // refreshed every 20 ticks; lapses ~1.5 s after stopping
    private static final int NIGHT_VISION_TICKS = 300;   // above 200 so night vision doesn't flicker
    private static final Particle.DustOptions SHADOW = new Particle.DustOptions(Color.fromRGB(0x1E1B24), 1.4f);
    private static final Particle.DustOptions FUTURE = new Particle.DustOptions(Color.fromRGB(0xB9B3C9), 1.0f);

    private final MythosPlugin plugin;
    private final Allomancers store;
    private final Steelpush steelpush;
    /** Mobs soothed (brass) or rioted (zinc), until a time in ms. */
    private final Map<UUID, Long> calmed = new HashMap<>(), rioted = new HashMap<>();
    private long tickCount;

    public AllomancyEngine(MythosPlugin plugin) {
        this.plugin = plugin;
        this.store = plugin.allomancers();
        this.steelpush = new Steelpush(plugin);
    }

    private Settings s() { return plugin.settings(); }

    // =================================================================== burn API

    /** Toggles a metal. Returns a short message for the player. */
    public Component toggle(Player p, Metal m) {
        Allomancers.Session ses = store.session(p);
        if (ses.burning.contains(m)) {
            stop(p, m);
            return Component.text("You stop burning " + m.id() + ".", NamedTextColor.GRAY);
        }
        if (!s().allomancyAllowed(p.getWorld())) return Component.text("Allomancy does not work in this world.", NamedTextColor.RED);
        if (!store.canBurn(p, m)) return Component.text("You cannot burn " + m.id() + ".", NamedTextColor.RED);
        if (!store.reserves(p).has(m)) return Component.text("You have no " + m.id() + " reserve. Drink a " + m.display + " Vial.", NamedTextColor.RED);
        ses.burning.add(m);
        p.playSound(p.getLocation(), "minecraft:block.fire.ambient", 0.5f, 1.8f);
        updateBar(p, ses, store.reserves(p));
        return Component.text("You burn " + m.id() + ".", TextColor.color(m.rgb));
    }

    public Component toggleFlare(Player p) {
        Allomancers.Session ses = store.session(p);
        ses.flare = !ses.flare;
        updateBar(p, ses, store.reserves(p));
        return Component.text(ses.flare ? "You flare your metals: stronger, but they burn " + s().flareMultiplier + "x faster."
            : "You stop flaring.", ses.flare ? NamedTextColor.GOLD : NamedTextColor.GRAY);
    }

    public void stop(Player p, Metal m) {
        Allomancers.Session ses = store.peek(p.getUniqueId());
        if (ses == null || !ses.burning.remove(m)) return;
        if (m == Metal.TIN && ses.nightVisionOwned) {
            PotionEffect nv = p.getPotionEffect(PotionEffectType.NIGHT_VISION);
            if (nv != null && nv.getDuration() <= NIGHT_VISION_TICKS) p.removePotionEffect(PotionEffectType.NIGHT_VISION);
            ses.nightVisionOwned = false;
        }
        if (m == Metal.STEEL || m == Metal.IRON) ses.metalCache = new ArrayList<>();
        if (ses.burning.isEmpty()) {
            ses.flare = false;
            plugin.bars().clear(p, "burn");
            plugin.bars().clear(p, "bronze");
            plugin.bars().clear(p, "gold");
        } else updateBar(p, ses, store.reserves(p));
    }

    public void stopAll(Player p) {
        Allomancers.Session ses = store.peek(p.getUniqueId());
        if (ses == null) return;
        for (Metal m : EnumSet.copyOf(ses.burning)) stop(p, m);
        ses.flare = false;
    }

    // ================================================================= ticks

    /** Once a second: drain reserves and apply every burning metal's effect. */
    public void tick() {
        tickCount++;
        long now = System.currentTimeMillis();
        calmed.values().removeIf(t -> t < now);
        rioted.values().removeIf(t -> t < now);
        for (Player p : plugin.getServer().getOnlinePlayers()) {
            Allomancers.Session ses = store.peek(p.getUniqueId());
            if (ses == null || ses.burning.isEmpty()) continue;
            if (!s().allomancyAllowed(p.getWorld())) {
                stopAll(p);
                p.sendMessage(Component.text("Your metals go cold: allomancy does not work in this world.", NamedTextColor.GRAY));
                continue;
            }
            Reserves r = store.reserves(p);
            for (Metal m : EnumSet.copyOf(ses.burning)) {
                int base = m == Metal.GOLD ? s().goldDrain : m == Metal.ATIUM ? s().atiumDrain : s().drainPerSecond;
                if (!r.drain(m, Reserves.rate(base, ses.flare, s().flareMultiplier))) {
                    store.save(p, r);
                    stop(p, m);
                    p.sendMessage(Component.text("Your " + m.id() + " reserve is spent.", TextColor.color(m.rgb)));
                    p.playSound(p.getLocation(), "minecraft:block.fire.extinguish", 0.5f, 1.6f);
                }
            }
            store.save(p, r);
            if (ses.burning.isEmpty()) continue;
            for (Metal m : ses.burning) effect(p, ses, m, now);
            updateBar(p, ses, r);
        }
    }

    /** Every 8 ticks: steel/iron sight lines. Block scans are staggered and cached. */
    public void sightTick(long serverTick) {
        Settings s = s();
        for (Player p : plugin.getServer().getOnlinePlayers()) {
            Allomancers.Session ses = store.peek(p.getUniqueId());
            if (ses == null || !(ses.burning.contains(Metal.STEEL) || ses.burning.contains(Metal.IRON))) continue;
            if (!s.allomancyAllowed(p.getWorld())) continue;
            if (serverTick >= ses.nextScanTick) rescan(p, ses, serverTick);
            Location chest = p.getLocation().add(0, 1.1, 0);
            int lines = 0;
            for (Entity e : p.getNearbyEntities(s.sightRange, s.sightVertical, s.sightRange)) {
                if (lines >= s.sightMaxLines) break;
                if (!MetalSense.isMetalEntity(e)) continue;
                Steelpush.line(p, chest, Steelpush.center(e), s.sightSpacing, Steelpush.lineDust());
                lines++;
            }
            for (Block b : ses.metalCache) {
                if (lines >= s.sightMaxLines) break;
                if (!b.getWorld().equals(p.getWorld())) break;
                Steelpush.line(p, chest, Steelpush.center(b), s.sightSpacing, Steelpush.lineDust());
                lines++;
            }
            pointer(p, ses);
        }
    }


    private static final String[] ARROWS = {"\u2191", "\u2197", "\u2192", "\u2198", "\u2193", "\u2199", "\u2190", "\u2196"};

    /** Text stand-in for the blue lines (browser clients don't draw server particles): the nearest metal, its distance and a direction arrow. */
    private void pointer(Player p, Allomancers.Session ses) {
        Settings s = s();
        Location eye = p.getEyeLocation();
        String best = null; double bestD = Double.MAX_VALUE; Location bestAt = null;
        for (Entity e : p.getNearbyEntities(s.sightRange, s.sightVertical, s.sightRange)) {
            if (!MetalSense.isMetalEntity(e)) continue;
            double d = e.getLocation().distance(eye);
            if (d < bestD) { bestD = d; bestAt = Steelpush.center(e); best = e instanceof Item i ? Steelpush.pretty(i.getItemStack().getType().name()) : e.getName(); }
        }
        for (Block b : ses.metalCache) {
            if (!b.getWorld().equals(p.getWorld())) break;
            Location c = Steelpush.center(b);
            double d = c.distance(eye);
            if (d < bestD) { bestD = d; bestAt = c; best = Steelpush.pretty(b.getType().name()); }
        }
        if (best == null) { plugin.bars().put(p, "sight", Component.text("No metal nearby", NamedTextColor.DARK_GRAY), 30, 900); plugin.bars().flush(p); return; }
        double dx = bestAt.getX() - eye.getX(), dz = bestAt.getZ() - eye.getZ(), dy = bestAt.getY() - eye.getY();
        double targetYaw = Math.toDegrees(Math.atan2(-dx, dz));
        double rel = ((targetYaw - eye.getYaw()) % 360 + 540) % 360 - 180;   // -180..180, 0 = straight ahead
        String arrow = ARROWS[(int) Math.round(((rel + 360) % 360) / 45.0) % 8];
        String vert = dy > 2 ? " up" : dy < -2 ? " down" : "";
        plugin.bars().put(p, "sight", Component.text(arrow + " " + best + " " + Math.round(bestD) + "m" + vert, TextColor.color(0x5DA9FF)), 30, 900);
        plugin.bars().flush(p);
    }

    private void rescan(Player p, Allomancers.Session ses, long serverTick) {
        Settings s = s();
        ses.metalCache = MetalSense.scan(p.getLocation(), s.sightRange, s.sightVertical, s.metalBlocks, Math.max(s.sightMaxLines * 2, 32));
        // Stagger players so scans don't all land on the same tick.
        ses.nextScanTick = serverTick + s.sightRescanTicks + (Math.abs(p.getUniqueId().hashCode()) % 8);
    }

    // =============================================================== effects

    private static PotionEffect fx(PotionEffectType t, int ticks, int amp) { return new PotionEffect(t, ticks, amp, true, false, true); }

    private void effect(Player p, Allomancers.Session ses, Metal m, long now) {
        Settings s = s();
        boolean flare = ses.flare;
        switch (m) {
            case PEWTER -> {
                int amp = flare ? s.pewterFlareAmp : s.pewterAmp;
                p.addPotionEffect(fx(PotionEffectType.STRENGTH, EFFECT_TICKS, amp));
                p.addPotionEffect(fx(PotionEffectType.SPEED, EFFECT_TICKS, amp));
                p.addPotionEffect(fx(PotionEffectType.HASTE, EFFECT_TICKS, amp));
                p.addPotionEffect(fx(PotionEffectType.JUMP_BOOST, EFFECT_TICKS, amp));
                p.addPotionEffect(fx(PotionEffectType.RESISTANCE, EFFECT_TICKS, amp));
            }
            case TIN -> {
                PotionEffect cur = p.getPotionEffect(PotionEffectType.NIGHT_VISION);
                if (cur == null || ses.nightVisionOwned || cur.getDuration() < NIGHT_VISION_TICKS) {
                    p.addPotionEffect(fx(PotionEffectType.NIGHT_VISION, NIGHT_VISION_TICKS, 0));
                    ses.nightVisionOwned = true;
                }
                // Per-player "glow": Glowing can't be shown to one viewer with the Paper API,
                // so tin marks nearby hostiles with particles only the burner sees.
                double r = s.tinRange * (flare ? 1.5 : 1);
                for (Entity e : p.getNearbyEntities(r, r / 2, r)) {
                    if (!(e instanceof Enemy) || !(e instanceof LivingEntity le)) continue;
                    Location at = le.getEyeLocation().add(0, 0.6, 0);
                    p.spawnParticle(Particle.WAX_OFF, at, 4, 0.25, 0.3, 0.25, 0);
                }
            }
            case BRASS -> {
                for (Mob mob : hostiles(p, flare)) {
                    if (mob.getTarget() != null) mob.setTarget(null);
                    calmed.put(mob.getUniqueId(), now + 3000);
                    rioted.remove(mob.getUniqueId());
                    mob.addPotionEffect(fx(PotionEffectType.SLOWNESS, 60, flare ? 1 : 0));
                    if (tickCount % 2 == 0) mob.getWorld().spawnParticle(Particle.HAPPY_VILLAGER, mob.getEyeLocation().add(0, 0.4, 0), 2, 0.2, 0.2, 0.2, 0);
                }
            }
            case ZINC -> {
                List<Mob> mobs = hostiles(p, flare);
                for (Mob mob : mobs) {
                    Mob other = null;
                    double best = 16 * 16;
                    for (Mob o : mobs) {
                        if (o == mob) continue;
                        double d = o.getLocation().distanceSquared(mob.getLocation());
                        if (d < best) { best = d; other = o; }
                    }
                    if (other == null) continue;
                    if (mob.getTarget() != other) mob.setTarget(other);
                    rioted.put(mob.getUniqueId(), now + 3000);
                    calmed.remove(mob.getUniqueId());
                    if (tickCount % 2 == 0) mob.getWorld().spawnParticle(Particle.ANGRY_VILLAGER, mob.getEyeLocation().add(0, 0.4, 0), 1, 0.2, 0.2, 0.2, 0);
                }
            }
            case BRONZE -> bronze(p);
            case GOLD -> gold(p, flare);
            case ATIUM -> {
                p.addPotionEffect(fx(PotionEffectType.RESISTANCE, EFFECT_TICKS, 4));
                p.addPotionEffect(fx(PotionEffectType.SPEED, EFFECT_TICKS, 1));
                for (Entity e : p.getNearbyEntities(16, 8, 16)) {
                    if (!(e instanceof LivingEntity le) || e instanceof org.bukkit.entity.ArmorStand) continue;
                    Location future = futureOf(le);
                    for (double y = 0.2; y < le.getHeight(); y += 0.35) {
                        p.spawnParticle(Particle.DUST, future.getX(), future.getY() + y, future.getZ(), 2, 0.12, 0.05, 0.12, 0, FUTURE);
                    }
                }
            }
            case STEEL, IRON, COPPER -> { /* sight lines in sightTick; push/pull on click; copper is passive */ }
        }
    }

    /** Where an entity will be in about a second: its path's next point, or its velocity. */
    private static Location futureOf(LivingEntity e) {
        if (e instanceof Mob mob) {
            var path = mob.getPathfinder().getCurrentPath();
            if (path != null && path.getNextPoint() != null) {
                Location next = path.getNextPoint().clone();
                return next.getWorld() == null ? e.getLocation().add(e.getVelocity().multiply(12)) : next.add(0.5, 0, 0.5);
            }
        }
        return e.getLocation().add(e.getVelocity().clone().setY(0).multiply(12));
    }

    private List<Mob> hostiles(Player p, boolean flare) {
        double r = s().mobRange * (flare ? 1.5 : 1);
        List<Mob> out = new ArrayList<>();
        for (Entity e : p.getNearbyEntities(r, r / 2, r)) {
            if (e instanceof Mob mob && e instanceof Enemy && !(e instanceof Boss) && e.getType() != EntityType.WARDEN) out.add(mob);
        }
        return out;
    }

    private void bronze(Player p) {
        int r = s().bronzeRange;
        List<Component> found = new ArrayList<>();
        for (Player o : p.getWorld().getPlayers()) {
            if (o == p || found.size() >= 3) continue;
            Allomancers.Session os = store.peek(o.getUniqueId());
            if (os == null || os.burning.isEmpty() || os.burning.contains(Metal.COPPER)) continue;
            double d = o.getLocation().distance(p.getLocation());
            if (d > r) continue;
            List<String> metals = new ArrayList<>();
            for (Metal m : os.burning) metals.add(m.id());
            Location dl = o.getLocation().subtract(p.getLocation());
            found.add(Component.text(o.getName() + " " + Compass.arrow(p.getLocation().getYaw(), dl.getX(), dl.getZ())
                + " " + Math.round(d) + "m (" + String.join(", ", metals) + ")", NamedTextColor.GOLD));
        }
        Component bar = Component.text("Bronze: ", TextColor.color(Metal.BRONZE.rgb));
        if (found.isEmpty()) bar = bar.append(Component.text("no pulses", NamedTextColor.GRAY));
        else for (int i = 0; i < found.size(); i++) bar = bar.append(i > 0 ? Component.text(", ", NamedTextColor.GRAY) : Component.empty()).append(found.get(i));
        plugin.bars().put(p, "bronze", bar, 15, 1500);
    }

    private void gold(Player p, boolean flare) {
        Location death = p.getLastDeathLocation();
        if (death == null || death.getWorld() == null || !death.getWorld().equals(p.getWorld())) {
            plugin.bars().put(p, "gold", Component.text("Gold: no past self in this world", TextColor.color(Metal.GOLD.rgb)), 12, 1500);
            return;
        }
        double d = death.distance(p.getLocation());
        Location dl = death.clone().subtract(p.getLocation());
        plugin.bars().put(p, "gold", Component.text("Gold: past self " + Compass.arrow(p.getLocation().getYaw(), dl.getX(), dl.getZ())
            + " " + Math.round(d) + "m", TextColor.color(Metal.GOLD.rgb)), 12, 1500);
        if (d > s().goldRange * (flare ? 2 : 1)) return;
        for (double y = 0.1; y < 1.9; y += 0.3) {
            p.spawnParticle(Particle.DUST, death.getX(), death.getY() + y, death.getZ(), 3, 0.15, 0.05, 0.15, 0, SHADOW);
        }
        p.spawnParticle(Particle.SOUL, death.clone().add(0, 1, 0), 2, 0.2, 0.5, 0.2, 0.01);
    }

    private void updateBar(Player p, Allomancers.Session ses, Reserves r) {
        if (ses.burning.isEmpty()) { plugin.bars().clear(p, "burn"); return; }
        TextComponent.Builder b = Component.text();
        boolean first = true;
        for (Metal m : ses.burning) {
            if (!first) b.append(Component.text(" ", NamedTextColor.DARK_GRAY));
            first = false;
            b.append(Component.text("✹" + m.display + " " + r.get(m), TextColor.color(m.rgb)));
        }
        if (ses.flare) b.append(Component.text(" FLARE", NamedTextColor.RED));
        plugin.bars().put(p, "burn", b.build(), 50, 2500);
    }

    // ============================================================= listeners

    @EventHandler(ignoreCancelled = true)
    public void onConsume(PlayerItemConsumeEvent e) {
        Player p = e.getPlayer();
        String id = plugin.items().idOf(e.getItem());
        if (id == null) return;
        if (id.equals("lerasium_bead")) {
            store.setPowers(p, Metal.mistbornMask());
            p.showTitle(Title.title(Component.text("Mistborn", NamedTextColor.GOLD),
                Component.text("You can burn every metal. /allomancy help", NamedTextColor.GRAY)));
            p.playSound(p.getLocation(), "minecraft:ui.toast.challenge_complete", 0.8f, 1.0f);
            return;
        }
        Metal m = Items.vialMetal(id);
        if (m == null) return;
        if (!store.canBurn(p, m)) {
            p.sendMessage(Component.text("The " + m.id() + " sits uselessly in your stomach. You cannot burn it.", NamedTextColor.GRAY));
            return;
        }
        Reserves r = store.reserves(p);
        int cap = m.rare() ? s().rareCap : s().reserveCap;
        int added = r.add(m, m.rare() ? s().rareVialAmount : s().vialAmount, cap);
        if (added == 0) {
            e.setCancelled(true);
            p.sendMessage(Component.text("Your " + m.id() + " reserve is already full.", NamedTextColor.GRAY));
            return;
        }
        store.save(p, r);
        p.sendMessage(Component.text("+" + added + " " + m.id() + " (" + r.get(m) + "/" + cap + ")", TextColor.color(m.rgb)));
        Allomancers.Session ses = store.peek(p.getUniqueId());
        if (ses != null) updateBar(p, ses, r);
    }

    @EventHandler(priority = EventPriority.HIGH)
    public void onInteract(PlayerInteractEvent e) {
        Player p = e.getPlayer();
        Action a = e.getAction();
        String id = plugin.items().idOf(e.getItem());

        if (a == Action.RIGHT_CLICK_AIR || a == Action.RIGHT_CLICK_BLOCK) {
            if (id == null || MythosPlugin.usesBlock(e)) return;
            if (!"metal_vial_case".equals(id) && !"coin".equals(id)) return;
            // Case in the off hand: let the main hand drink/eat/block/shoot first (vials, food, shields, bows...).
            if (e.getHand() == EquipmentSlot.OFF_HAND && mainHandUsable(p.getInventory().getItemInMainHand())) return;
            e.setCancelled(true);
            // Both hands can fire for one click: act once per tick.
            int tick = plugin.getServer().getCurrentTick();
            Allomancers.Session ses = store.session(p);
            if (ses.lastUseTick == tick) return;
            ses.lastUseTick = tick;
            if ("metal_vial_case".equals(id)) plugin.burnMenu().open(p);
            else throwCoin(p, e.getHand());
            return;
        }
        if ((a != Action.LEFT_CLICK_AIR && a != Action.LEFT_CLICK_BLOCK) || e.getHand() != EquipmentSlot.HAND) return;
        if (!canPushWith(p)) return;
        if (tryPush(p, null)) e.setCancelled(true);   // cancelling stops creative mode breaking the anchor
    }

    /** Punching a metal entity with an empty hand while burning steel/iron pushes it instead. */
    @EventHandler(ignoreCancelled = true)
    public void onAttack(PrePlayerAttackEntityEvent e) {
        Player p = e.getPlayer();
        if (!canPushWith(p)) return;
        if (!MetalSense.isMetalEntity(e.getAttacked())) return;
        Entity t = e.getAttacked();
        if (tryPush(p, new Steelpush.Target(null, t, Steelpush.center(t)))) e.setCancelled(true);
    }

    /** Push (steel) or pull (iron); with both burning, sneak to pull. */
    private boolean tryPush(Player p, Steelpush.Target forced) {
        Allomancers.Session ses = store.peek(p.getUniqueId());
        if (ses == null) return false;
        boolean steel = ses.burning.contains(Metal.STEEL), iron = ses.burning.contains(Metal.IRON);
        if (!steel && !iron) return false;
        if (!s().allomancyAllowed(p.getWorld())) return false;
        long now = System.currentTimeMillis();
        // On cooldown: still swallow a left-click (so creative doesn't break the anchor), but let punches land.
        if (now - ses.lastPushMs < s().pushCooldownMs) return forced == null;
        boolean push = steel && !(iron && p.isSneaking());
        int tick = plugin.getServer().getCurrentTick();
        if (ses.metalCache.isEmpty() && tick >= ses.nextScanTick) rescan(p, ses, tick);
        Steelpush.Target t = forced != null ? forced : steelpush.find(p, ses.metalCache);
        if (t == null) {
            plugin.bars().put(p, "push", Component.text("No metal in sight", NamedTextColor.GRAY), 40, 1200);
            plugin.bars().flush(p);
            return false;
        }
        ses.lastPushMs = now;
        Metal used = push ? Metal.STEEL : Metal.IRON;
        Reserves r = store.reserves(p);
        boolean left = r.drain(used, Reserves.rate(s().pushCost, ses.flare, s().flareMultiplier));
        store.save(p, r);
        steelpush.apply(p, t, push, ses.flare, ses);
        if (!left) {
            stop(p, used);
            p.sendMessage(Component.text("Your " + used.id() + " reserve is spent.", TextColor.color(used.rgb)));
        } else updateBar(p, ses, r);
        plugin.bars().flush(p);
        return true;
    }

    private void throwCoin(Player p, EquipmentSlot slot) {
        if (slot == null) return;
        ItemStack hand = p.getInventory().getItem(slot);
        if (!plugin.items().is(hand, "coin")) return;
        ItemStack one = hand.clone();
        one.setAmount(1);
        hand.setAmount(hand.getAmount() - 1);
        p.getInventory().setItem(slot, hand.getAmount() > 0 ? hand : null);
        Location eye = p.getEyeLocation();
        Item coin = p.getWorld().dropItem(eye.clone().add(eye.getDirection().multiply(0.4)), one);
        coin.setVelocity(eye.getDirection().multiply(s().coinThrowSpeed));
        coin.setPickupDelay(30);
        coin.setThrower(p.getUniqueId());
        p.playSound(eye, "minecraft:entity.snowball.throw", 0.5f, 1.6f);
    }

    /** Pushing works with an empty hand, a coin or the Vial Case in the main hand, or the Vial Case in the off hand (any main item). */
    private boolean canPushWith(Player p) {
        ItemStack main = p.getInventory().getItemInMainHand();
        if (main.isEmpty() || plugin.items().is(main, "coin") || plugin.items().is(main, "metal_vial_case")) return true;
        return plugin.items().is(p.getInventory().getItemInOffHand(), "metal_vial_case");
    }

    private static boolean mainHandUsable(ItemStack it) {
        if (it == null || it.isEmpty()) return false;
        org.bukkit.Material m = it.getType();
        if (m.isEdible()) return true;
        return switch (m) {
            case POTION, SPLASH_POTION, LINGERING_POTION, MILK_BUCKET, HONEY_BOTTLE, SHIELD, BOW, CROSSBOW, TRIDENT,
                 SPYGLASS, GOAT_HORN, ENDER_PEARL, SNOWBALL, EGG, FISHING_ROD, WIND_CHARGE, EXPERIENCE_BOTTLE -> true;
            default -> false;
        };
    }

    private boolean holdsCase(Player p) {
        return plugin.items().is(p.getInventory().getItemInMainHand(), "metal_vial_case")
            || plugin.items().is(p.getInventory().getItemInOffHand(), "metal_vial_case");
    }

    /** F (swap hands) with the Vial Case in either hand: toggle steel; sneak + F toggles iron. */
    @EventHandler(ignoreCancelled = true)
    public void onSwapHands(PlayerSwapHandItemsEvent e) {
        Player p = e.getPlayer();
        if (!holdsCase(p)) return;
        e.setCancelled(true);
        Metal m = p.isSneaking() ? Metal.IRON : Metal.STEEL;
        p.sendActionBar(toggle(p, m));
        plugin.bars().flush(p);
    }

    /** Q with the Vial Case in the main hand: stop burning everything (the case is not dropped). */
    @EventHandler(ignoreCancelled = true)
    public void onDrop(PlayerDropItemEvent e) {
        if (!plugin.items().is(e.getItemDrop().getItemStack(), "metal_vial_case")) return;
        e.setCancelled(true);
        Player p = e.getPlayer();
        stopAll(p);
        p.sendActionBar(Component.text("You stop burning all metals.", NamedTextColor.GRAY));
    }

    @EventHandler(ignoreCancelled = true)
    public void onFall(EntityDamageEvent e) {
        if (e.getCause() != EntityDamageEvent.DamageCause.FALL || !(e.getEntity() instanceof Player p)) return;
        Allomancers.Session ses = store.peek(p.getUniqueId());
        if (ses != null && System.currentTimeMillis() < ses.fallProtectUntilMs) e.setCancelled(true);
    }

    @EventHandler(ignoreCancelled = true)
    public void onTarget(EntityTargetLivingEntityEvent e) {
        if (!(e.getTarget() instanceof Player)) return;
        long now = System.currentTimeMillis();
        UUID id = e.getEntity().getUniqueId();
        Long c = calmed.get(id), r = rioted.get(id);
        if ((c != null && c > now) || (r != null && r > now)) e.setCancelled(true);
    }

    @EventHandler
    public void onMenuClick(InventoryClickEvent e) {
        if (e.getInventory().getHolder(false) instanceof BurnMenu.Holder) {
            e.setCancelled(true);
            if (e.getWhoClicked() instanceof Player p && e.getClickedInventory() == e.getView().getTopInventory()) {
                plugin.burnMenu().click(p, e.getRawSlot());
            }
        }
    }

    @EventHandler
    public void onMenuDrag(InventoryDragEvent e) {
        if (e.getInventory().getHolder(false) instanceof BurnMenu.Holder) e.setCancelled(true);
    }

    @EventHandler
    public void onDeath(PlayerDeathEvent e) { stopAll(e.getPlayer()); }

    @EventHandler
    public void onWorld(PlayerChangedWorldEvent e) {
        Allomancers.Session ses = store.peek(e.getPlayer().getUniqueId());
        if (ses != null) { ses.metalCache = new ArrayList<>(); ses.nextScanTick = 0; }
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent e) { store.forget(e.getPlayer().getUniqueId()); }
}
