package com.mncoleman.mc.mythos.heroes;

import org.bukkit.FluidCollisionMode;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.Particle;
import org.bukkit.Sound;
import org.bukkit.entity.BlockDisplay;
import org.bukkit.entity.Display;
import org.bukkit.entity.Entity;
import org.bukkit.entity.LivingEntity;
import org.bukkit.entity.Player;
import org.bukkit.plugin.Plugin;
import org.bukkit.scheduler.BukkitRunnable;
import org.bukkit.util.Transformation;
import org.bukkit.util.Vector;
import org.joml.AxisAngle4f;
import org.joml.Vector3f;

import java.util.HashSet;
import java.util.Set;
import java.util.function.Predicate;

/** Laser bolts: glowing streaks that fly, hit what they touch, and never harm blocks. */
public final class Bolts {
    /** Blocks a tick, and the length of the streak. */
    static final double SPEED = 5; static final float LENGTH = 1.6f;

    private final Plugin plugin;
    private final Set<BlockDisplay> flying = new HashSet<>();
    /** Someone who can send a bolt back where it came from. */
    private final Predicate<Player> deflects;

    /** Takes a hit on a ship; false if it isn't one. */
    private final java.util.function.BiPredicate<Entity, Double> machine;

    public Bolts(Plugin plugin, Predicate<Player> deflects, java.util.function.BiPredicate<Entity, Double> machine) { this.plugin = plugin; this.deflects = deflects; this.machine = machine; }

    public void fire(Player by, Location from, Vector way, Material glow, float thick, double damage, double range, Predicate<Entity> target) { fire(by, from, way, glow, thick, damage, range, target, null); }

    /** burst: what happens where it lands, for whoever fired it last (a bolt can be sent back); null for nothing. */
    public void fire(Player by, Location from, Vector way, Material glow, float thick, double damage, double range, Predicate<Entity> target, java.util.function.BiConsumer<Player, Location> burst) {
        Vector dir = way.clone().normalize();
        Location start = from.clone().setDirection(dir);
        BlockDisplay body = start.getWorld().spawn(start, BlockDisplay.class, d -> {
            d.setBlock(glow.createBlockData()); d.setPersistent(false); d.setTeleportDuration(1); d.setBrightness(new Display.Brightness(15, 15)); d.setViewRange(3);
            d.setTransformation(new Transformation(new Vector3f(-thick / 2, -thick / 2, 0), new AxisAngle4f(), new Vector3f(thick, thick, LENGTH * Math.max(1, thick * 6)), new AxisAngle4f()));
        });
        flying.add(body);
        new BukkitRunnable() {
            double left = range; Vector at = start.toVector();
            @Override public void run() {
                if (!body.isValid() || left <= 0 || !start.isChunkLoaded() || !at.toLocation(start.getWorld()).isChunkLoaded()) { end(); return; }
                double step = Math.min(SPEED, left);
                var hit = start.getWorld().rayTrace(at.toLocation(start.getWorld()), dir, step, FluidCollisionMode.NEVER, true, Math.max(.25, thick * 3), e -> !e.equals(by) && target.test(e));
                if (hit == null) { at = at.add(dir.clone().multiply(step)); left -= step; body.teleport(at.toLocation(start.getWorld()).setDirection(dir)); return; }
                Location spot = hit.getHitPosition().toLocation(start.getWorld());
                end();
                if (hit.getHitEntity() instanceof Player p && deflects.test(p)) {
                    p.swingMainHand();
                    spot.getWorld().playSound(spot, "minecraft:saberhit", 1f, 1.2f);
                    spot.getWorld().spawnParticle(Particle.ELECTRIC_SPARK, spot, 12, .1, .1, .1, .2);
                    fire(p, p.getEyeLocation(), p.getEyeLocation().getDirection(), glow, thick, damage, range, target.or(e -> e.equals(by)).and(e -> !(e instanceof Player q) || q.getGameMode() != org.bukkit.GameMode.CREATIVE && q.getGameMode() != org.bukkit.GameMode.SPECTATOR), burst);
                    return;
                }
                if (burst != null) plugin.getServer().getScheduler().runTask(plugin, () -> burst.accept(by, spot));
                spot.getWorld().spawnParticle(Particle.FLAME, spot, 6, .05, .05, .05, .04);
                spot.getWorld().spawnParticle(Particle.SMOKE, spot, 4, .05, .05, .05, .02);
                spot.getWorld().playSound(spot, Sound.BLOCK_FIRE_EXTINGUISH, .3f, 1.8f);
                if (hit.getHitEntity() != null && machine.test(hit.getHitEntity(), damage)) return;
                if (hit.getHitEntity() instanceof LivingEntity le) { le.setNoDamageTicks(0); le.damage(damage, by); }
            }
            private void end() { cancel(); body.remove(); flying.remove(body); }
        }.runTaskTimer(plugin, 1L, 1L);
    }

    /** A straight glowing piece from one point to another, for two ticks. */
    public void spark(Location from, Vector to, Material glow, float thick) {
        Vector way = to.clone().subtract(from.toVector()); float len = (float) way.length();
        if (len < .01) return;
        BlockDisplay body = from.getWorld().spawn(from.clone().setDirection(way), BlockDisplay.class, d -> {
            d.setBlock(glow.createBlockData()); d.setPersistent(false); d.setBrightness(new Display.Brightness(15, 15));
            d.setTransformation(new Transformation(new Vector3f(-thick / 2, -thick / 2, 0), new AxisAngle4f(), new Vector3f(thick, thick, len), new AxisAngle4f()));
        });
        flying.add(body);
        plugin.getServer().getScheduler().runTaskLater(plugin, () -> { body.remove(); flying.remove(body); }, 2L);
    }

    public void shutdown() { for (BlockDisplay d : Set.copyOf(flying)) d.remove(); flying.clear(); }
}
