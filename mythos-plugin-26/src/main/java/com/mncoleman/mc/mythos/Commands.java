package com.mncoleman.mc.mythos;

import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.Bukkit;
import org.bukkit.command.CommandSender;
import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;

import java.util.List;
import java.util.Locale;

/** Small helpers shared by the command handlers. */
public final class Commands {
    private Commands() {}

    public static boolean admin(CommandSender s) {
        if (s.hasPermission("mythos.admin")) return true;
        s.sendMessage(Component.text("Admins only.", NamedTextColor.RED));
        return false;
    }

    /** An online player by exact name, or null after telling the sender. */
    public static Player online(CommandSender s, String name) {
        Player p = Bukkit.getPlayerExact(name);
        if (p == null) s.sendMessage(Component.text("Player " + name + " is not online.", NamedTextColor.RED));
        return p;
    }

    public static int parseInt(String s, int fallback) {
        try { return Integer.parseInt(s); } catch (NumberFormatException e) { return fallback; }
    }

    /** Gives an item to a named player (or the sender); overflow drops at their feet. */
    public static void give(MythosPlugin plugin, CommandSender s, String id, String playerName, String amountStr) {
        Player target;
        if (playerName != null) target = online(s, playerName);
        else if (s instanceof Player p) target = p;
        else { s.sendMessage("Name a player when running this from the console."); return; }
        if (target == null) return;
        int amount = Math.max(1, Math.min(64, parseInt(amountStr, 1)));
        ItemStack it = plugin.items().create(id, amount);
        for (ItemStack left : target.getInventory().addItem(it).values()) target.getWorld().dropItem(target.getLocation(), left);
        s.sendMessage(Component.text("Gave " + it.getAmount() + " " + plugin.items().nameOf(id) + " to " + target.getName() + ".", NamedTextColor.GREEN));
    }

    public static List<String> filter(List<String> options, String prefix) {
        String p = prefix.toLowerCase(Locale.ROOT);
        return options.stream().filter(o -> o.toLowerCase(Locale.ROOT).startsWith(p)).toList();
    }
}
