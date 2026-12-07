package com.mncoleman.mc.mythos.allomancy;

import com.mncoleman.mc.mythos.MythosPlugin;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.text.format.TextColor;
import net.kyori.adventure.text.format.TextDecoration;
import org.bukkit.Bukkit;
import org.bukkit.Material;
import org.bukkit.entity.Player;
import org.bukkit.inventory.Inventory;
import org.bukkit.inventory.InventoryHolder;
import org.bukkit.inventory.ItemStack;
import org.bukkit.inventory.meta.ItemMeta;

import java.util.ArrayList;
import java.util.List;

/**
 * The burn menu: one icon per metal (click to burn or stop), a flare toggle
 * and a stop-all button. Opened by /burn or by right-clicking a Metal Vial Case.
 */
public final class BurnMenu {
    public static final int SIZE = 18, FLARE_SLOT = 16, STOP_SLOT = 17;

    /** Marks the inventory as ours. */
    public static final class Holder implements InventoryHolder {
        private Inventory inv;
        @Override public Inventory getInventory() { return inv; }
    }

    private final MythosPlugin plugin;

    public BurnMenu(MythosPlugin plugin) { this.plugin = plugin; }

    public void open(Player p) {
        Holder h = new Holder();
        h.inv = Bukkit.createInventory(h, SIZE, Component.text("Burn metals", NamedTextColor.DARK_GRAY));
        render(p, h.inv);
        p.openInventory(h.inv);
    }

    public void click(Player p, int slot) {
        Metal[] metals = Metal.values();
        Component msg = null;
        if (slot >= 0 && slot < metals.length) msg = plugin.allomancy().toggle(p, metals[slot]);
        else if (slot == FLARE_SLOT) msg = plugin.allomancy().toggleFlare(p);
        else if (slot == STOP_SLOT) { plugin.allomancy().stopAll(p); msg = Component.text("You stop burning.", NamedTextColor.GRAY); }
        if (msg != null) p.sendMessage(msg);
        render(p, p.getOpenInventory().getTopInventory());
    }

    private void render(Player p, Inventory inv) {
        Allomancers store = plugin.allomancers();
        Reserves r = store.reserves(p);
        Allomancers.Session ses = store.session(p);
        Metal[] metals = Metal.values();
        for (int i = 0; i < metals.length; i++) {
            Metal m = metals[i];
            boolean can = store.canBurn(p, m), on = ses.burning.contains(m);
            int cap = m.rare() ? plugin.settings().rareCap : plugin.settings().reserveCap;
            Material icon = can ? Material.matchMaterial(m.icon) : Material.GRAY_STAINED_GLASS_PANE;
            List<String> lore = new ArrayList<>();
            lore.add(m.power);
            if (can) {
                lore.add("Reserve: " + r.get(m) + " / " + cap);
                lore.add(on ? "Burning. Click to stop." : "Click to burn.");
            } else lore.add("You cannot burn " + m.id() + ".");
            inv.setItem(i, icon(icon == null ? Material.IRON_NUGGET : icon,
                Component.text(m.display + (on ? " (burning)" : ""), TextColor.color(can ? m.rgb : 0x777777)), lore, on));
        }
        inv.setItem(FLARE_SLOT, icon(Material.BLAZE_POWDER, Component.text(ses.flare ? "Flaring" : "Flare", NamedTextColor.GOLD),
            List.of("Stronger effects; metals burn " + plugin.settings().flareMultiplier + "x faster.", ses.flare ? "Click to stop flaring." : "Click to flare."), ses.flare));
        inv.setItem(STOP_SLOT, icon(Material.BARRIER, Component.text("Stop burning", NamedTextColor.RED), List.of("Extinguish every metal."), false));
    }

    private static ItemStack icon(Material mat, Component name, List<String> lore, boolean glint) {
        ItemStack it = new ItemStack(mat);
        ItemMeta m = it.getItemMeta();
        m.displayName(name.decoration(TextDecoration.ITALIC, false));
        m.lore(lore.stream().map(l -> (Component) Component.text(l, NamedTextColor.GRAY).decoration(TextDecoration.ITALIC, false)).toList());
        m.setEnchantmentGlintOverride(glint);
        it.setItemMeta(m);
        return it;
    }
}
