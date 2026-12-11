package com.mncoleman.mc.mythos.allomancy;

import com.mncoleman.mc.mythos.MythosPlugin;
import com.mncoleman.mc.mythos.Settings;
import com.mncoleman.mc.mythos.allomancy.PushMath.Mover;
import com.mncoleman.mc.mythos.allomancy.PushMath.Vec;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Color;
import org.bukkit.Location;
import org.bukkit.Particle;
import org.bukkit.block.Block;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Player;
import org.bukkit.util.Vector;

import java.util.List;

/** Steel push and iron pull: target selection and the resulting motion. */
public final class Steelpush {
    private static final Particle.DustOptions LINE = new Particle.DustOptions(Color.fromRGB(0x5DA9FF), 0.55f);
    private static final Particle.DustOptions BURST = new Particle.DustOptions(Color.fromRGB(0x9FD0FF), 0.9f);

    /** A chosen metal source: exactly one of block / entity is set. */
    public record Target(Block block, Entity entity, Location center) {}

    private final MythosPlugin plugin;

    public Steelpush(MythosPlugin plugin) { this.plugin = plugin; }

    public static Vec vec(Location l) { return new Vec(l.getX(), l.getY(), l.getZ()); }

    public static Vec vec(Vector v) { return new Vec(v.getX(), v.getY(), v.getZ()); }

    private static Vector bukkit(Vec v) { return new Vector(v.x(), v.y(), v.z()); }

    public static Location center(Block b) { return b.getLocation().add(0.5, 0.5, 0.5); }

    public static Location center(Entity e) { return e.getLocation().add(0, e.getHeight() / 2, 0); }

    /**
     * The metal source closest to the crosshair: the metal block being looked
     * at, otherwise the cached blocks and nearby metal entities inside the cone,
     * scored by angle with a small distance penalty.
     */
    public Target find(Player p, List<Block> cachedBlocks) {
        Settings s = plugin.settings();
        Location eye = p.getEyeLocation();
        Vec eyeV = vec(eye), look = vec(eye.getDirection());
        Block aimed = p.getTargetBlockExact(s.pushRange);
        if (aimed != null && s.metalBlocks.contains(aimed.getType())) return new Target(aimed, null, center(aimed));

        Target best = null;
        double bestScore = Double.MAX_VALUE;
        for (Block b : cachedBlocks) {
            if (!s.metalBlocks.contains(b.getType())) continue;   // removed since the scan
            double score = score(eyeV, look, center(b), s);
            if (score < bestScore) { bestScore = score; best = new Target(b, null, center(b)); }
        }
        for (Entity e : p.getNearbyEntities(s.pushRange, s.pushRange, s.pushRange)) {
            if (!MetalSense.isMetalEntity(e)) continue;
            double score = score(eyeV, look, center(e), s);
            if (score < bestScore) { bestScore = score; best = new Target(null, e, center(e)); }
        }
        return best;
    }

    private static double score(Vec eye, Vec look, Location c, Settings s) {
        Vec to = vec(c).minus(eye);
        double dist = to.length();
        if (dist > s.pushRange || dist < 0.3) return Double.MAX_VALUE;
        double ang = PushMath.angleDeg(look, to);
        if (ang > s.pushCone) return Double.MAX_VALUE;
        return ang + dist * 0.3;
    }

    /** Applies a push (or pull) between the player and the target. */
    public void apply(Player p, Target t, boolean push, boolean flaring, Allomancers.Session session) {
        Settings s = plugin.settings();
        Location pc = p.getLocation().add(0, 0.9, 0);
        Vec player = vec(pc), target = vec(t.center());
        double dist = player.minus(target).length();
        double strength = PushMath.strength(s.pushStrength, dist, s.pushRange, flaring, s.flareBonus);

        Vec onTarget = PushMath.forceOnTarget(player, target, push);
        boolean anchored = t.block() != null || PushMath.pinned(t.entity().isOnGround(), onTarget);
        double targetWeight = t.block() != null ? Double.MAX_VALUE : MetalSense.weight(t.entity());
        Mover mover = PushMath.decide(anchored, MetalSense.weight(p), targetWeight);

        double share = mover == Mover.BOTH ? 0.6 : 1.0;
        if (mover != Mover.TARGET) {
            Vec v = PushMath.applyImpulse(vec(p.getVelocity()), PushMath.forceOnPlayer(player, target, push),
                strength * share, s.maxVelocity);
            p.setVelocity(bukkit(v));
            p.setFallDistance(0);
            session.fallProtectUntilMs = System.currentTimeMillis() + s.fallProtectMs;
        }
        if (mover != Mover.PLAYER && t.entity() != null) {
            Entity e = t.entity();
            double boost = mover == Mover.TARGET ? 1.3 : share;   // light things fly further
            Vec v = PushMath.applyImpulse(vec(e.getVelocity()), onTarget, strength * boost, s.maxVelocity);
            e.setVelocity(bukkit(v));
            if (e instanceof Player other) {
                other.setFallDistance(0);
                plugin.allomancers().session(other).fallProtectUntilMs = System.currentTimeMillis() + s.fallProtectMs;
            }
        }

        line(p, pc, t.center(), 0.35, BURST);
        p.getWorld().playSound(pc, push ? "minecraft:entity.iron_golem.attack" : "minecraft:item.trident.return", 0.6f, push ? 1.7f : 1.3f);
        String what = t.block() != null ? pretty(t.block().getType().name())
            : (t.entity() instanceof org.bukkit.entity.Item i ? pretty(i.getItemStack().getType().name()) : t.entity().getName());
        String how = switch (mover) {
            case PLAYER -> push ? "pushed off" : "pulled toward";
            case TARGET -> push ? "pushed" : "pulled";
            case BOTH -> push ? "pushed against" : "pulled against";
        };
        plugin.bars().put(p, "push", Component.text((push ? "Steel: " : "Iron: ") + how + " " + what,
            push ? NamedTextColor.AQUA : NamedTextColor.GRAY), 40, 1500);
    }

    /** Draws a dotted particle line, visible to the player only. */
    public static void line(Player viewer, Location from, Location to, double spacing, Particle.DustOptions dust) {
        Vector d = to.toVector().subtract(from.toVector());
        double len = d.length();
        if (len < 0.5) return;
        d.multiply(1.0 / len);
        for (double t = 0.6; t < len; t += spacing) {
            viewer.spawnParticle(Particle.DUST, from.getX() + d.getX() * t, from.getY() + d.getY() * t, from.getZ() + d.getZ() * t,
                1, 0, 0, 0, 0, dust);
        }
    }

    public static Particle.DustOptions lineDust() { return LINE; }

    public static String pretty(String enumName) {
        String s = enumName.toLowerCase().replace('_', ' ');
        return s.isEmpty() ? s : Character.toUpperCase(s.charAt(0)) + s.substring(1);
    }
}
