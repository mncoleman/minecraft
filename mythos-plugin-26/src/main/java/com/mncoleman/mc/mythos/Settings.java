package com.mncoleman.mc.mythos;

import org.bukkit.Material;
import org.bukkit.configuration.file.FileConfiguration;
import org.bukkit.World;

import java.util.EnumSet;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.logging.Logger;

/** Tunables read from config.yml. Rebuilt on /mythos reload. */
public final class Settings {
    // Allomancy
    public final Set<String> worlds = new HashSet<>();
    public final int vialAmount, reserveCap, drainPerSecond, flareMultiplier;
    public final int rareVialAmount, rareCap, goldDrain, atiumDrain;
    public final int sightRange, sightVertical, sightMaxLines, sightRescanTicks;
    public final double sightSpacing;
    public final int pushRange;
    public final double pushCone, pushStrength, flareBonus, maxVelocity, coinThrowSpeed;
    public final long pushCooldownMs, fallProtectMs;
    public final int pushCost;
    public final Set<Material> metalBlocks = EnumSet.noneOf(Material.class);
    public final int bronzeRange, mobRange, tinRange, goldRange;
    public final int pewterAmp, pewterFlareAmp;

    // Lord of the Rings
    public final int stingRange, palantirCooldownSeconds;
    public final double ringGain, ringDecay, whisperAt, witherAt, eyeAt;
    public final double witherChance;
    public final int eyeCooldownSeconds, eyePhantoms, ringMobRange;

    // Auto-Drill (Material names, upper case)
    public final boolean drillEnabled;
    public final int drillMinInterval, drillRepeatTicks;
    public final Set<String> drillBlocks = new HashSet<>();

    /** Worlds (folder names) where falling into the void takes you back to the spawn. */
    public final Set<String> noGround = new HashSet<>();

    public Settings(FileConfiguration c, Logger log) {
        noGround.addAll(c.getStringList("void-rescue-worlds"));
        for (String w : c.getStringList("allomancy.worlds")) worlds.add(w.toLowerCase(Locale.ROOT));
        vialAmount = c.getInt("allomancy.vial-amount", 100);
        reserveCap = c.getInt("allomancy.reserve-cap", 300);
        drainPerSecond = c.getInt("allomancy.drain-per-second", 1);
        flareMultiplier = c.getInt("allomancy.flare-multiplier", 3);
        rareVialAmount = c.getInt("allomancy.rare.vial-amount", 40);
        rareCap = c.getInt("allomancy.rare.reserve-cap", 80);
        goldDrain = c.getInt("allomancy.rare.gold-drain-per-second", 1);
        atiumDrain = c.getInt("allomancy.rare.atium-drain-per-second", 4);

        sightRange = c.getInt("allomancy.sight.range", 15);
        sightVertical = c.getInt("allomancy.sight.vertical", 8);
        sightMaxLines = c.getInt("allomancy.sight.max-lines", 8);
        sightRescanTicks = Math.max(10, c.getInt("allomancy.sight.rescan-ticks", 40));
        sightSpacing = Math.max(0.3, c.getDouble("allomancy.sight.particle-spacing", 1.2));

        pushRange = c.getInt("allomancy.push.range", 20);
        pushCone = c.getDouble("allomancy.push.cone-degrees", 15);
        pushStrength = c.getDouble("allomancy.push.strength", 1.3);
        flareBonus = c.getDouble("allomancy.push.flare-bonus", 1.5);
        maxVelocity = c.getDouble("allomancy.push.max-velocity", 2.2);
        pushCooldownMs = c.getLong("allomancy.push.cooldown-ms", 350);
        fallProtectMs = c.getLong("allomancy.push.fall-protect-seconds", 6) * 1000L;
        pushCost = c.getInt("allomancy.push.cost", 1);
        coinThrowSpeed = c.getDouble("allomancy.push.coin-throw-speed", 0.9);

        for (String name : c.getStringList("allomancy.metal-blocks")) {
            Material m = Material.matchMaterial(name);
            if (m == null || !m.isBlock()) log.warning("allomancy.metal-blocks: unknown block '" + name + "', skipped");
            else metalBlocks.add(m);
        }
        bronzeRange = c.getInt("allomancy.bronze-range", 40);
        mobRange = c.getInt("allomancy.brass-zinc-range", 12);
        tinRange = c.getInt("allomancy.tin-range", 20);
        goldRange = c.getInt("allomancy.gold-range", 64);
        pewterAmp = c.getInt("allomancy.pewter-amplifier", 0);
        pewterFlareAmp = c.getInt("allomancy.pewter-flare-amplifier", 1);

        stingRange = c.getInt("lotr.sting-range", 24);
        palantirCooldownSeconds = c.getInt("lotr.palantir-cooldown-seconds", 30);
        ringGain = c.getDouble("lotr.ring.gain-per-second", 0.4);
        ringDecay = c.getDouble("lotr.ring.decay-per-second", 0.25);
        whisperAt = c.getDouble("lotr.ring.whisper-at", 10);
        witherAt = c.getDouble("lotr.ring.wither-at", 40);
        eyeAt = c.getDouble("lotr.ring.eye-at", 80);
        witherChance = c.getDouble("lotr.ring.wither-chance-per-second", 0.04);
        eyeCooldownSeconds = c.getInt("lotr.ring.eye-cooldown-seconds", 300);
        eyePhantoms = c.getInt("lotr.ring.eye-phantoms", 2);
        ringMobRange = c.getInt("lotr.ring.mob-range", 24);

        drillEnabled = c.getBoolean("autodrill.enabled", true);
        drillMinInterval = Math.max(4, c.getInt("autodrill.min-interval-ticks", 4));
        drillRepeatTicks = Math.max(0, c.getInt("autodrill.repeat-ticks", 10));
        List<String> blocks = c.isList("autodrill.blocks") ? c.getStringList("autodrill.blocks")
            : List.of("COBBLESTONE", "STONE", "COBBLED_DEEPSLATE", "DEEPSLATE", "BASALT", "SMOOTH_BASALT", "BLACKSTONE", "NETHERRACK");
        for (String name : blocks) {
            Material m = Material.matchMaterial(name);
            if (m == null || !m.isBlock()) log.warning("autodrill.blocks: unknown block '" + name + "', skipped");
            else if (com.mncoleman.mc.mythos.works.DrillLogic.NEVER.contains(m.name())) log.warning("autodrill.blocks: '" + name + "' is never mined, skipped");
            else drillBlocks.add(m.name());
        }
    }

    public boolean allomancyAllowed(World w) {
        return worlds.isEmpty() || worlds.contains(w.getName().toLowerCase(Locale.ROOT));
    }
}
