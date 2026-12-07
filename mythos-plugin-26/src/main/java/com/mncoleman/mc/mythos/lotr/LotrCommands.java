package com.mncoleman.mc.mythos.lotr;

import com.mncoleman.mc.mythos.Commands;
import com.mncoleman.mc.mythos.Items;
import com.mncoleman.mc.mythos.MythosPlugin;
import com.mncoleman.mc.mythos.RecipeBook;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.command.TabExecutor;
import org.bukkit.entity.Player;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** /lotr list | give <item> [player] [amount] | corruption [player] [value]. */
public final class LotrCommands implements TabExecutor {
    private final MythosPlugin plugin;

    public LotrCommands(MythosPlugin plugin) { this.plugin = plugin; }

    @Override
    public boolean onCommand(CommandSender s, Command cmd, String label, String[] a) {
        String sub = a.length == 0 ? "list" : a[0].toLowerCase(Locale.ROOT);
        switch (sub) {
            case "list", "help" -> list(s);
            case "give" -> { if (Commands.admin(s)) give(s, a); }
            case "corruption" -> corruption(s, a);
            default -> s.sendMessage(Component.text("Usage: /lotr list | give <item> [player] [amount] | corruption [player] [value]", NamedTextColor.RED));
        }
        return true;
    }

    private void list(CommandSender s) {
        s.sendMessage(Component.text("== Lord of the Rings ==", NamedTextColor.GOLD));
        for (Items.Def d : plugin.items().domain(Items.Domain.LOTR)) {
            List<RecipeBook.Spec> rec = RecipeBook.forResult(d.id());
            String how = rec.isEmpty() ? "admin: /lotr give " + d.id()
                : "craft: " + rec.get(0).describeIngredients() + (rec.get(0).amount() > 1 ? " (makes " + rec.get(0).amount() + ")" : "");
            s.sendMessage(Component.text(RecipeBook.pretty(d.id()) + ": ", NamedTextColor.YELLOW)
                .append(Component.text(d.summary() + " [" + how + "]", NamedTextColor.GRAY)));
        }
        s.sendMessage(Component.text("Orcs (for Sting) are zombies, skeletons, piglins and pillagers. The One Ring's corruption"
            + " grows while you hold it in your offhand and fades when you take it off; athelas eases it.", NamedTextColor.GRAY));
    }

    private void give(CommandSender s, String[] a) {
        if (a.length < 2) { s.sendMessage("Usage: /lotr give <item> [player] [amount]"); return; }
        String id = a[1].toLowerCase(Locale.ROOT);
        Items.Def d = plugin.items().all().get(id);
        if (d == null || d.domain() != Items.Domain.LOTR) {
            s.sendMessage(Component.text("Unknown item. One of: " + String.join(", ", ids()), NamedTextColor.RED));
            return;
        }
        Commands.give(plugin, s, id, a.length >= 3 ? a[2] : null, a.length >= 4 ? a[3] : "1");
    }

    private void corruption(CommandSender s, String[] a) {
        Player p;
        if (a.length >= 2) {
            if (!Commands.admin(s)) return;
            p = Commands.online(s, a[1]);
        } else if (s instanceof Player self) p = self;
        else { s.sendMessage("Usage: /lotr corruption <player> [value]"); return; }
        if (p == null) return;
        if (a.length >= 3) plugin.lotr().setCorruption(p, Commands.parseInt(a[2], 0));
        s.sendMessage(Component.text(p.getName() + "'s corruption: " + Math.round(plugin.lotr().corruption(p)) + "%", NamedTextColor.GOLD));
    }

    private List<String> ids() { return plugin.items().domain(Items.Domain.LOTR).stream().map(Items.Def::id).toList(); }

    @Override
    public List<String> onTabComplete(CommandSender s, Command cmd, String label, String[] a) {
        boolean admin = s.hasPermission("mythos.admin");
        if (a.length == 1) {
            List<String> o = new ArrayList<>(List.of("list", "corruption"));
            if (admin) o.add("give");
            return Commands.filter(o, a[0]);
        }
        if (!admin) return List.of();
        String sub = a[0].toLowerCase(Locale.ROOT);
        if (sub.equals("give") && a.length == 2) return Commands.filter(ids(), a[1]);
        if ((sub.equals("give") && a.length == 3) || (sub.equals("corruption") && a.length == 2)) return null;
        return List.of();
    }
}
