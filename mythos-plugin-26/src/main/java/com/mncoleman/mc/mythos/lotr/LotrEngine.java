package com.mncoleman.mc.mythos.lotr;

import com.mncoleman.mc.mythos.MythosPlugin;
import com.mncoleman.mc.mythos.Settings;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.title.Title;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.NamespacedKey;
import org.bukkit.Particle;
import org.bukkit.attribute.Attribute;
import org.bukkit.attribute.AttributeInstance;
import org.bukkit.block.Block;
import org.bukkit.entity.AbstractSkeleton;
import org.bukkit.entity.Enemy;
import org.bukkit.entity.Entity;
import org.bukkit.entity.Mob;
import org.bukkit.entity.Phantom;
import org.bukkit.entity.PiglinAbstract;
import org.bukkit.entity.Pillager;
import org.bukkit.entity.Player;
import org.bukkit.entity.Zombie;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.block.Action;
import org.bukkit.event.entity.EntityDamageByEntityEvent;
import org.bukkit.event.entity.EntityTargetLivingEntityEvent;
import org.bukkit.event.player.PlayerInteractEvent;
import org.bukkit.event.player.PlayerItemConsumeEvent;
import org.bukkit.event.player.PlayerQuitEvent;
import org.bukkit.event.player.PlayerToggleSneakEvent;
import org.bukkit.inventory.EquipmentSlot;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;
import org.bukkit.persistence.PersistentDataType;
import org.bukkit.potion.PotionEffect;
import org.bukkit.potion.PotionEffectType;

import java.util.ArrayList;
import java.util.EnumMap;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ThreadLocalRandom;

/**
 * Lord of the Rings artefacts: Sting, the elven cloak, the One Ring, the
 * dwarven pickaxe (once-a-second tick) and the Phial, Palantir and Athelas
 * (on use).
 */
public final class LotrEngine implements Listener {
    private static final int INVIS_TICKS = 40;
    private static final String[] WHISPERS = {
        "...it wants to go home...", "...my precious...", "...he is looking for it...",
        "...one ring to rule them all...", "...you could wield it...", "...put it on...",
        "...the Eye sees...", "...it is mine, my own...", "...ash nazg durbatulûk..."
    };

    private final MythosPlugin plugin;
    private final NamespacedKey corruptionKey, eyeHunterKey;
    /** Players currently hidden by the cloak or the Ring (their equipment is blanked for others). */
    private final Set<UUID> hidden = new HashSet<>();
    private final Map<UUID, Long> nextEye = new HashMap<>();
    private final Map<UUID, Long> nextWhisper = new HashMap<>();
    /** Phial lights placed in the world, kept on disk for crash cleanup. */
    private final Map<Block, Long> lights = new LinkedHashMap<>();
    /** Players whose phial is lit -> the light block following them. */
    private final Map<UUID, Block> lit = new HashMap<>();

    /** Pending lights on disk, so a crash inside the light window can be cleaned up on the next enable. */
    private final java.io.File lightsFile;

    public LotrEngine(MythosPlugin plugin) {
        this.plugin = plugin;
        corruptionKey = new NamespacedKey(plugin, "corruption");
        eyeHunterKey = new NamespacedKey(plugin, "eye_hunter");
        lightsFile = new java.io.File(plugin.getDataFolder(), "pending-lights.txt");
        sweepStaleLights();
    }

    /** Removes LIGHT blocks left by a phial when the server stopped without disabling the plugin. */
    private void sweepStaleLights() {
        if (!lightsFile.exists()) return;
        int removed = 0;
        try {
            for (String line : java.nio.file.Files.readAllLines(lightsFile.toPath())) {
                String[] f = line.trim().split(" ");
                if (f.length != 4) continue;
                org.bukkit.World w = plugin.getServer().getWorld(f[0]);
                if (w == null) continue;
                Block b = w.getBlockAt(Integer.parseInt(f[1]), Integer.parseInt(f[2]), Integer.parseInt(f[3]));
                if (b.getType() == Material.LIGHT) { b.setType(Material.AIR, false); removed++; }
            }
        } catch (java.io.IOException | NumberFormatException ex) {
            plugin.getLogger().warning("Could not read " + lightsFile + ": " + ex);
        }
        if (removed > 0) plugin.getLogger().info("Removed " + removed + " stray phial light(s) from an unclean shutdown.");
        lightsFile.delete();
    }

    private void saveLights() {
        try {
            if (lights.isEmpty()) { lightsFile.delete(); return; }
            plugin.getDataFolder().mkdirs();
            List<String> out = new ArrayList<>();
            for (Block b : lights.keySet()) out.add(b.getWorld().getName() + " " + b.getX() + " " + b.getY() + " " + b.getZ());
            java.nio.file.Files.write(lightsFile.toPath(), out);
        } catch (java.io.IOException ex) {
            plugin.getLogger().warning("Could not write " + lightsFile + ": " + ex);
        }
    }

    private Settings s() { return plugin.settings(); }

    /** "Zombie Villager", "Wither Skeleton", "Piglin Brute"... (a custom name wins). */
    static String threatName(Entity e) {
        if (e.customName() != null) return net.kyori.adventure.text.serializer.plain.PlainTextComponentSerializer.plainText().serialize(e.customName());
        String[] w = e.getType().name().toLowerCase(java.util.Locale.ROOT).split("_");
        StringBuilder b = new StringBuilder();
        for (String x : w) { if (b.length() > 0) b.append(' '); b.append(Character.toUpperCase(x.charAt(0))).append(x.substring(1)); }
        return b.toString();
    }

    private static String plural(String n) { return n.endsWith("s") ? n : n + "s"; }

    public static boolean isOrc(Entity e) {
        return e instanceof Zombie || e instanceof AbstractSkeleton || e instanceof PiglinAbstract || e instanceof Pillager;
    }

    public double corruption(Player p) {
        Double v = p.getPersistentDataContainer().get(corruptionKey, PersistentDataType.DOUBLE);
        return v == null ? 0 : v;
    }

    public void setCorruption(Player p, double v) {
        double c = Math.max(0, Math.min(Corruption.MAX, v));
        if (c == 0) p.getPersistentDataContainer().remove(corruptionKey);
        else p.getPersistentDataContainer().set(corruptionKey, PersistentDataType.DOUBLE, c);
    }

    private boolean ringWorn(Player p) { return plugin.items().is(p.getInventory().getItemInOffHand(), "one_ring"); }

    private boolean cloakHidden(Player p) { return p.isSneaking() && plugin.items().is(p.getInventory().getChestplate(), "elven_cloak"); }

    // ================================================================== tick

    public void tick() {
        long now = System.currentTimeMillis();
        for (Player p : plugin.getServer().getOnlinePlayers()) {
            sting(p);
            ring(p, now);
            boolean hide = ringWorn(p) || cloakHidden(p);
            if (hide) {
                p.addPotionEffect(new PotionEffect(PotionEffectType.INVISIBILITY, INVIS_TICKS, 0, true, false, true));
                blankEquipment(p);
                hidden.add(p.getUniqueId());
            } else if (hidden.remove(p.getUniqueId())) reveal(p);
            if (plugin.items().is(p.getInventory().getItemInMainHand(), "dwarven_pickaxe")) {
                p.addPotionEffect(new PotionEffect(PotionEffectType.HASTE, 50, 1, true, false, true));
            }
        }
    }

    private void sting(Player p) {
        ItemStack main = p.getInventory().getItemInMainHand(), off = p.getInventory().getItemInOffHand();
        ItemStack sting = plugin.items().is(main, "sting") ? main : plugin.items().is(off, "sting") ? off : null;
        if (sting == null) return;
        int r = s().stingRange, orcs = 0;
        // Per type: count and nearest distance, e.g. "2 Zombies 6m, Skeleton 11m".
        java.util.Map<String, double[]> seen = new java.util.HashMap<>();
        for (Entity e : p.getNearbyEntities(r, r, r)) {
            if (!isOrc(e)) continue;
            double d2 = e.getLocation().distanceSquared(p.getLocation());
            if (d2 > r * r) continue;
            orcs++;
            String name = threatName(e);
            double[] v = seen.computeIfAbsent(name, k -> new double[]{0, Double.MAX_VALUE});
            v[0]++;
            v[1] = Math.min(v[1], Math.sqrt(d2));
        }
        boolean glow = orcs > 0;
        ItemMeta m = sting.getItemMeta();
        if (!Boolean.valueOf(glow).equals(m.getEnchantmentGlintOverride())) {
            m.setEnchantmentGlintOverride(glow);
            sting.setItemMeta(m);
        }
        if (glow) {
            StringBuilder sb = new StringBuilder("Sting glows blue: ");
            List<java.util.Map.Entry<String, double[]>> list = new ArrayList<>(seen.entrySet());
            list.sort(java.util.Comparator.comparingDouble(en -> en.getValue()[1]));
            for (int i = 0; i < list.size() && i < 3; i++) {
                if (i > 0) sb.append(", ");
                int n = (int) list.get(i).getValue()[0];
                String nm = list.get(i).getKey();
                sb.append(n > 1 ? n + " " + plural(nm) : nm).append(" ").append(Math.round(list.get(i).getValue()[1])).append("m");
            }
            if (list.size() > 3) sb.append(" +").append(list.size() - 3).append(" more");
            plugin.bars().put(p, "sting", Component.text(sb.toString(), NamedTextColor.AQUA), 30, 1500);
            p.spawnParticle(Particle.DUST, p.getLocation().add(0, 1, 0), 3, 0.4, 0.3, 0.4, 0,
                new Particle.DustOptions(org.bukkit.Color.fromRGB(0x6FB6FF), 0.7f));
        }
    }

    private void ring(Player p, long now) {
        boolean worn = ringWorn(p);
        double before = corruption(p);
        if (!worn && before == 0) return;
        double c = Corruption.step(before, worn, s().ringGain, s().ringDecay, 1.0);
        setCorruption(p, c);
        if (!worn) return;

        // Monsters ignore the bearer: drop any existing targeting too (the event only stops new ones).
        int r = s().ringMobRange;
        for (Entity e : p.getNearbyEntities(r, r, r)) {
            if (e instanceof Mob mob && e instanceof Enemy && mob.getTarget() == p && !isEyeHunter(e)) mob.setTarget(null);
        }
        plugin.bars().put(p, "ring", Component.text("The Ring: corruption " + Math.round(c) + "%", NamedTextColor.GOLD), 25, 1500);

        Corruption.Stage stage = Corruption.stage(c, s().whisperAt, s().witherAt, s().eyeAt);
        ThreadLocalRandom rnd = ThreadLocalRandom.current();
        if (stage != Corruption.Stage.CLEAN && now >= nextWhisper.getOrDefault(p.getUniqueId(), 0L)) {
            nextWhisper.put(p.getUniqueId(), now + 5000 + rnd.nextInt(5000));
            plugin.bars().put(p, "whisper", Component.text(WHISPERS[rnd.nextInt(WHISPERS.length)], NamedTextColor.DARK_GRAY)
                .decorate(net.kyori.adventure.text.format.TextDecoration.ITALIC), 26, 3000);
        }
        if ((stage == Corruption.Stage.WITHERING || stage == Corruption.Stage.EYE) && rnd.nextDouble() < s().witherChance) {
            p.addPotionEffect(new PotionEffect(PotionEffectType.WITHER, 60, 0));
        }
        if (stage == Corruption.Stage.EYE && now >= nextEye.getOrDefault(p.getUniqueId(), 0L)) {
            nextEye.put(p.getUniqueId(), now + s().eyeCooldownSeconds * 1000L);
            eye(p);
        }
    }

    private void eye(Player p) {
        p.showTitle(Title.title(Component.text("The Eye has noticed you", NamedTextColor.DARK_RED),
            Component.text("Take off the Ring.", NamedTextColor.GRAY)));
        p.playSound(p.getLocation(), "minecraft:entity.elder_guardian.curse", 0.8f, 0.6f);
        ThreadLocalRandom rnd = ThreadLocalRandom.current();
        for (int i = 0; i < s().eyePhantoms; i++) {
            Location at = p.getLocation().add(rnd.nextDouble(-6, 6), 10 + rnd.nextDouble(4), rnd.nextDouble(-6, 6));
            if (!at.getBlock().isPassable()) at = p.getLocation().add(0, 3, 0);
            p.getWorld().spawn(at, Phantom.class, ph -> {
                ph.getPersistentDataContainer().set(eyeHunterKey, PersistentDataType.BYTE, (byte) 1);
                ph.setShouldBurnInDay(false);
                ph.setTarget(p);
            });
        }
    }

    private boolean isEyeHunter(Entity e) { return e.getPersistentDataContainer().has(eyeHunterKey, PersistentDataType.BYTE); }

    // ======================================================= equipment hiding

    private void blankEquipment(Player p) {
        Map<EquipmentSlot, ItemStack> blank = new EnumMap<>(EquipmentSlot.class);
        for (EquipmentSlot slot : new EquipmentSlot[]{EquipmentSlot.HAND, EquipmentSlot.OFF_HAND, EquipmentSlot.HEAD,
            EquipmentSlot.CHEST, EquipmentSlot.LEGS, EquipmentSlot.FEET}) blank.put(slot, ItemStack.empty());
        for (Player o : p.getWorld().getPlayers()) if (o != p) o.sendEquipmentChange(p, blank);
    }

    private void reveal(Player p) {
        Map<EquipmentSlot, ItemStack> real = new EnumMap<>(EquipmentSlot.class);
        for (EquipmentSlot slot : new EquipmentSlot[]{EquipmentSlot.HAND, EquipmentSlot.OFF_HAND, EquipmentSlot.HEAD,
            EquipmentSlot.CHEST, EquipmentSlot.LEGS, EquipmentSlot.FEET}) real.put(slot, p.getInventory().getItem(slot));
        for (Player o : p.getWorld().getPlayers()) if (o != p) o.sendEquipmentChange(p, real);
        PotionEffect inv = p.getPotionEffect(PotionEffectType.INVISIBILITY);
        if (inv != null && inv.getDuration() <= INVIS_TICKS && inv.isAmbient()) p.removePotionEffect(PotionEffectType.INVISIBILITY);
    }

    // ================================================================ phial

    /** Right-click toggles the phial's light; while lit, it follows the bearer. */
    private void phial(Player p, ItemStack item) {
        if (p.hasCooldown(item)) return;
        p.setCooldown(item, 6); // one click, one toggle (both hands fire)
        Location eye = p.getEyeLocation();
        if (lit.containsKey(p.getUniqueId())) {
            phialOff(p.getUniqueId());
            p.getWorld().playSound(eye, "minecraft:block.beacon.deactivate", 0.6f, 1.8f);
            p.sendActionBar(Component.text("The phial's light fades.", NamedTextColor.GRAY));
            return;
        }
        lit.put(p.getUniqueId(), null);
        moveLight(p);
        p.getWorld().spawnParticle(Particle.END_ROD, eye, 40, 1.2, 1.0, 1.2, 0.02);
        p.getWorld().playSound(eye, "minecraft:block.beacon.activate", 0.7f, 1.8f);
        p.sendActionBar(Component.text("A light in dark places, when all other lights go out.", NamedTextColor.WHITE));
    }

    private boolean carriesPhial(Player p) {
        for (ItemStack it : p.getInventory().getContents()) if (plugin.items().is(it, "phial")) return true;
        return false;
    }

    /** Puts the light in the air block at the bearer's eyes (or feet), removing the old one. */
    private void moveLight(Player p) {
        Block cur = lit.get(p.getUniqueId());
        Block b = p.getEyeLocation().getBlock();
        if (!(isAir(b) || b.equals(cur)) || (lights.containsKey(b) && !b.equals(cur))) b = p.getLocation().getBlock();
        if (b.equals(cur)) return;
        boolean ok = isAir(b) && !lights.containsKey(b);
        if (cur != null) {
            if (cur.getType() == Material.LIGHT) cur.setType(Material.AIR, false);
            lights.remove(cur);
        }
        if (ok) {
            b.setType(Material.LIGHT, false);
            lights.put(b, Long.MAX_VALUE);
            lit.put(p.getUniqueId(), b);
        } else lit.put(p.getUniqueId(), null);
        saveLights();
    }

    private static boolean isAir(Block b) { return b.getType() == Material.AIR || b.getType() == Material.CAVE_AIR; }

    private void phialOff(UUID id) {
        Block cur = lit.remove(id);
        if (cur == null) return;
        if (cur.getType() == Material.LIGHT) cur.setType(Material.AIR, false);
        lights.remove(cur);
        saveLights();
    }

    /** Every few ticks: lit phials follow their bearer and go out when no longer carried. */
    public void phialTick() {
        for (UUID id : new ArrayList<>(lit.keySet())) {
            Player p = plugin.getServer().getPlayer(id);
            if (p == null || !p.isOnline() || p.isDead() || !carriesPhial(p)) { phialOff(id); continue; }
            moveLight(p);
        }
    }

    /** Removes every pending phial light now (plugin disable). */
    public void restoreAll() {
        for (Block b : new ArrayList<>(lights.keySet())) if (b.getType() == Material.LIGHT) b.setType(Material.AIR, false);
        lights.clear();
        lit.clear();
        saveLights();
        for (UUID id : new ArrayList<>(hidden)) {
            Player p = plugin.getServer().getPlayer(id);
            if (p != null) reveal(p);
        }
        hidden.clear();
    }

    // ============================================================= palantir

    private void palantir(Player p, ItemStack item) {
        if (p.hasCooldown(item)) return;
        p.setCooldown(item, Math.max(1, s().palantirCooldownSeconds) * 20);
        List<Player> others = new ArrayList<>(plugin.getServer().getOnlinePlayers());
        others.remove(p);
        p.addPotionEffect(new PotionEffect(PotionEffectType.DARKNESS, 50, 0, true, false, false));
        p.playSound(p.getLocation(), "minecraft:block.respawn_anchor.charge", 0.6f, 0.5f);
        if (others.isEmpty()) {
            p.showTitle(Title.title(Component.text("The stone is clouded", NamedTextColor.DARK_PURPLE),
                Component.text("No other traveller walks the world.", NamedTextColor.GRAY)));
            return;
        }
        Player seen = others.get(ThreadLocalRandom.current().nextInt(others.size()));
        Location l = seen.getLocation();
        String where = l.getWorld().getName() + "  " + l.getBlockX() + " " + l.getBlockY() + " " + l.getBlockZ();
        p.showTitle(Title.title(Component.text("You see " + seen.getName(), NamedTextColor.LIGHT_PURPLE),
            Component.text(where, NamedTextColor.GRAY)));
        p.sendMessage(Component.text("The palantír shows " + seen.getName() + " at " + where + ".", NamedTextColor.LIGHT_PURPLE));
    }

    // ============================================================ listeners

    @EventHandler(priority = EventPriority.HIGH)
    public void onUse(PlayerInteractEvent e) {
        if (e.getAction() != Action.RIGHT_CLICK_AIR && e.getAction() != Action.RIGHT_CLICK_BLOCK) return;
        ItemStack it = e.getItem();
        String id = plugin.items().idOf(it);
        if (id == null || MythosPlugin.usesBlock(e)) return;
        switch (id) {
            case "phial" -> { e.setCancelled(true); phial(e.getPlayer(), it); }
            case "palantir" -> { e.setCancelled(true); palantir(e.getPlayer(), it); }
            default -> { }
        }
    }

    @EventHandler(ignoreCancelled = true)
    public void onConsume(PlayerItemConsumeEvent e) {
        if (!plugin.items().is(e.getItem(), "athelas")) return;
        Player p = e.getPlayer();
        AttributeInstance max = p.getAttribute(Attribute.MAX_HEALTH);
        p.setHealth(Math.min(max == null ? 20 : max.getValue(), p.getHealth() + 6));
        for (PotionEffectType t : new PotionEffectType[]{PotionEffectType.POISON, PotionEffectType.WITHER, PotionEffectType.DARKNESS,
            PotionEffectType.BLINDNESS, PotionEffectType.NAUSEA, PotionEffectType.WEAKNESS}) p.removePotionEffect(t);
        p.addPotionEffect(new PotionEffect(PotionEffectType.REGENERATION, 100, 0));
        setCorruption(p, corruption(p) - 10);
        p.getWorld().spawnParticle(Particle.HAPPY_VILLAGER, p.getLocation().add(0, 1, 0), 12, 0.4, 0.5, 0.4, 0);
        p.sendMessage(Component.text("The scent of athelas clears your head.", NamedTextColor.GREEN));
    }

    @EventHandler(ignoreCancelled = true)
    public void onTarget(EntityTargetLivingEntityEvent e) {
        if (!(e.getTarget() instanceof Player p) || !(e.getEntity() instanceof Enemy)) return;
        if (ringWorn(p) && !isEyeHunter(e.getEntity())) e.setCancelled(true);
    }

    /** Sting: +50% damage to orcs. */
    @EventHandler(ignoreCancelled = true)
    public void onHit(EntityDamageByEntityEvent e) {
        if (e.getDamager() instanceof Player p && isOrc(e.getEntity()) && plugin.items().is(p.getInventory().getItemInMainHand(), "sting")) {
            e.setDamage(e.getDamage() * 1.5);
        }
    }

    /** Cloak: vanish the moment you sneak, reappear when you stand. */
    @EventHandler(ignoreCancelled = true)
    public void onSneak(PlayerToggleSneakEvent e) {
        Player p = e.getPlayer();
        if (!plugin.items().is(p.getInventory().getChestplate(), "elven_cloak") || ringWorn(p)) return;
        if (e.isSneaking()) {
            p.addPotionEffect(new PotionEffect(PotionEffectType.INVISIBILITY, INVIS_TICKS, 0, true, false, true));
            blankEquipment(p);
            hidden.add(p.getUniqueId());
        } else if (hidden.remove(p.getUniqueId())) reveal(p);
    }

    @EventHandler
    public void onQuit(PlayerQuitEvent e) {
        UUID id = e.getPlayer().getUniqueId();
        hidden.remove(id);
        nextWhisper.remove(id);
        phialOff(id);
    }
}
