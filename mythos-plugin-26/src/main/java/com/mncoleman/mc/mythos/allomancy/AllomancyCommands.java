package com.mncoleman.mc.mythos.allomancy;

import com.mncoleman.mc.mythos.Commands;
import com.mncoleman.mc.mythos.Items;
import com.mncoleman.mc.mythos.MythosPlugin;
import com.mncoleman.mc.mythos.RecipeBook;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import net.kyori.adventure.text.format.TextColor;
import org.bukkit.command.Command;
import org.bukkit.command.CommandSender;
import org.bukkit.command.TabExecutor;
import org.bukkit.entity.Player;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** /allomancy (help, metals, recipes, status, grant, revoke, give, fill) and /burn. */
public final class AllomancyCommands implements TabExecutor {
    private final MythosPlugin plugin;

    public AllomancyCommands(MythosPlugin plugin) { this.plugin = plugin; }

    @Override
    public boolean onCommand(CommandSender s, Command cmd, String label, String[] a) {
        if (cmd.getName().equalsIgnoreCase("burn")) return burn(s, a);
        String sub = a.length == 0 ? "help" : a[0].toLowerCase(Locale.ROOT);
        switch (sub) {
            case "help" -> help(s);
            case "metals" -> metals(s);
            case "recipes" -> recipes(s);
            case "status" -> status(s, a);
            case "grant", "revoke" -> { if (Commands.admin(s)) grant(s, a, sub.equals("grant")); }
            case "give" -> { if (Commands.admin(s)) give(s, a); }
            case "fill" -> { if (Commands.admin(s)) fill(s, a); }
            default -> s.sendMessage(Component.text("Unknown subcommand. /allomancy help", NamedTextColor.RED));
        }
        return true;
    }

    // ------------------------------------------------------------------ /burn

    private boolean burn(CommandSender s, String[] a) {
        if (!(s instanceof Player p)) { s.sendMessage("Run /burn in game."); return true; }
        if (!plugin.allomancers().isAllomancer(p)) {
            p.sendMessage(Component.text("You are not an allomancer. (/allomancy help)", NamedTextColor.GRAY));
            return true;
        }
        if (a.length == 0 || a[0].equalsIgnoreCase("menu")) { plugin.burnMenu().open(p); return true; }
        String arg = a[0].toLowerCase(Locale.ROOT);
        switch (arg) {
            case "flare" -> p.sendMessage(plugin.allomancy().toggleFlare(p));
            case "off", "stop", "none" -> { plugin.allomancy().stopAll(p); p.sendMessage(Component.text("You stop burning.", NamedTextColor.GRAY)); }
            default -> {
                Metal m = Metal.parse(arg);
                if (m == null) p.sendMessage(Component.text("Unknown metal. Try /burn steel, /burn flare, /burn off.", NamedTextColor.RED));
                else p.sendMessage(plugin.allomancy().toggle(p, m));
            }
        }
        return true;
    }

    // ------------------------------------------------------------------ pages

    private static Component h(String t) { return Component.text("== " + t + " ==", NamedTextColor.GOLD); }
    private static Component line(String t) { return Component.text(t, NamedTextColor.GRAY); }

    private void help(CommandSender s) {
        s.sendMessage(h("Allomancy (Mistborn)"));
        s.sendMessage(line("Allomancers swallow metals and 'burn' them for powers. Players are not allomancers"
            + " by default: an admin grants it, or you eat a Lerasium Bead to become Mistborn (every metal)."));
        s.sendMessage(line("1. Drink a metal vial to fill that metal's reserve (cap " + plugin.settings().reserveCap
            + "; gold/atium " + plugin.settings().rareCap + ")."));
        s.sendMessage(line("2. Burn it: /burn <metal>, or /burn alone (or right-click a Metal Vial Case) for the menu. Holding the case (either hand): F = steel, sneak+F = iron, Q = stop all."));
        s.sendMessage(line("3. Reserves burn down every second. /burn flare = stronger, " + plugin.settings().flareMultiplier + "x faster drain."));
        s.sendMessage(line("Steel push / iron pull: with an empty hand (or holding Clips), left-click toward metal."
            + " Blocks move YOU (push = launch away, pull = yank toward). Coins, items and lighter armoured mobs move instead."
            + " Burning both? Sneak + left-click to pull. Throw a Clip (right-click) and push it into the ground to steel-jump."
            + " Fall damage is cancelled for a few seconds after a push."));
        s.sendMessage(line("The action bar shows what you burn and your reserves. Allomancy only works in configured worlds."));
        s.sendMessage(line("More: /allomancy metals, /allomancy recipes, /allomancy status"));
        if (s.hasPermission("mythos.admin")) {
            s.sendMessage(line("Admin: /allomancy grant|revoke <player> <mistborn|all|metal>, /allomancy give <item|metal> [player] [amount],"
                + " /allomancy fill <player> [amount]"));
        }
    }

    private void metals(CommandSender s) {
        s.sendMessage(h("Metals"));
        for (Metal m : Metal.values()) {
            s.sendMessage(Component.text(m.display + ": ", TextColor.color(m.rgb)).append(line(m.power)));
        }
    }

    private void recipes(CommandSender s) {
        s.sendMessage(h("Allomancy recipes"));
        for (RecipeBook.Spec r : RecipeBook.ALL) {
            Items.Def d = plugin.items().all().get(r.resultId());
            if (d == null || d.domain() != Items.Domain.ALLOMANCY) continue;
            s.sendMessage(Component.text(pretty(r.resultId()) + (r.amount() > 1 ? " x" + r.amount() : "") + ": ", NamedTextColor.YELLOW)
                .append(line(r.describeIngredients() + ". " + r.note())));
        }
        s.sendMessage(line("Atium vials cannot be crafted (admin only)."));
    }

    private void status(CommandSender s, String[] a) {
        Player target;
        if (a.length >= 2) {
            if (!Commands.admin(s)) return;
            target = Commands.online(s, a[1]);
        } else if (s instanceof Player p) target = p;
        else { s.sendMessage("Usage: /allomancy status <player>"); return; }
        if (target == null) return;
        Allomancers st = plugin.allomancers();
        Reserves r = st.reserves(target);
        s.sendMessage(h(target.getName() + ": " + st.describePowers(target)));
        Component c = Component.empty();
        for (Metal m : Metal.values()) {
            if (r.get(m) == 0 && !st.canBurn(target, m)) continue;
            c = c.append(Component.text(m.display + " " + r.get(m) + (st.burning(target, m) ? "*" : "") + "  ", TextColor.color(m.rgb)));
        }
        s.sendMessage(c);
    }

    // ------------------------------------------------------------------ admin

    private void grant(CommandSender s, String[] a, boolean grant) {
        if (a.length < 3) { s.sendMessage("Usage: /allomancy " + (grant ? "grant" : "revoke") + " <player> <mistborn|all|metal>"); return; }
        Player p = Commands.online(s, a[1]);
        if (p == null) return;
        String what = a[2].toLowerCase(Locale.ROOT);
        int mask;
        if (what.equals("mistborn") || what.equals("all")) mask = Metal.mistbornMask();
        else {
            Metal m = Metal.parse(what);
            if (m == null) { s.sendMessage(Component.text("Unknown metal: " + what, NamedTextColor.RED)); return; }
            mask = m.bit();
        }
        Allomancers st = plugin.allomancers();
        int next = grant ? st.powers(p) | mask : st.powers(p) & ~mask;
        st.setPowers(p, next);
        if (!grant) for (Metal m : Metal.values()) if ((mask & m.bit()) != 0) plugin.allomancy().stop(p, m);
        s.sendMessage(Component.text(p.getName() + " is now " + st.describePowers(p) + ".", NamedTextColor.GREEN));
        if (s != p) p.sendMessage(Component.text(grant ? "You feel metal in your blood: you are " + st.describePowers(p) + ". /allomancy help"
            : "Your allomancy fades: you are " + st.describePowers(p) + ".", NamedTextColor.GOLD));
    }

    private void give(CommandSender s, String[] a) {
        if (a.length < 2) { s.sendMessage("Usage: /allomancy give <item|metal> [player] [amount]"); return; }
        String id = a[1].toLowerCase(Locale.ROOT);
        if (Metal.parse(id) != null) id = "vial_" + id;
        Items.Def d = plugin.items().all().get(id);
        if (d == null || d.domain() != Items.Domain.ALLOMANCY) {
            s.sendMessage(Component.text("Unknown item. One of: " + String.join(", ", ids()), NamedTextColor.RED));
            return;
        }
        Commands.give(plugin, s, id, a.length >= 3 ? a[2] : null, a.length >= 4 ? a[3] : "1");
    }

    private void fill(CommandSender s, String[] a) {
        if (a.length < 2) { s.sendMessage("Usage: /allomancy fill <player> [amount]"); return; }
        Player p = Commands.online(s, a[1]);
        if (p == null) return;
        int amount = a.length >= 3 ? Commands.parseInt(a[2], plugin.settings().reserveCap) : Integer.MAX_VALUE;
        Allomancers st = plugin.allomancers();
        Reserves r = st.reserves(p);
        for (Metal m : Metal.values()) {
            if (!st.canBurn(p, m)) continue;
            r.add(m, amount, m.rare() ? plugin.settings().rareCap : plugin.settings().reserveCap);
        }
        st.save(p, r);
        s.sendMessage(Component.text("Filled " + p.getName() + "'s reserves.", NamedTextColor.GREEN));
    }

    private List<String> ids() {
        return plugin.items().domain(Items.Domain.ALLOMANCY).stream().map(Items.Def::id).toList();
    }

    static String pretty(String id) { return RecipeBook.pretty(id); }

    // -------------------------------------------------------------- completion

    @Override
    public List<String> onTabComplete(CommandSender s, Command cmd, String label, String[] a) {
        List<String> metals = new ArrayList<>();
        for (Metal m : Metal.values()) metals.add(m.id());
        if (cmd.getName().equalsIgnoreCase("burn")) {
            if (a.length != 1) return List.of();
            List<String> o = new ArrayList<>(metals);
            o.addAll(List.of("flare", "off", "menu"));
            return Commands.filter(o, a[0]);
        }
        boolean admin = s.hasPermission("mythos.admin");
        if (a.length == 1) {
            List<String> o = new ArrayList<>(List.of("help", "metals", "recipes", "status"));
            if (admin) o.addAll(List.of("grant", "revoke", "give", "fill"));
            return Commands.filter(o, a[0]);
        }
        String sub = a[0].toLowerCase(Locale.ROOT);
        if (!admin) return List.of();
        if (a.length == 2 && List.of("grant", "revoke", "fill", "status").contains(sub)) return null;   // player names
        if (a.length == 3 && (sub.equals("grant") || sub.equals("revoke"))) {
            List<String> o = new ArrayList<>(metals);
            o.add("mistborn");
            if (sub.equals("revoke")) o.add("all");
            return Commands.filter(o, a[2]);
        }
        if (sub.equals("give")) {
            if (a.length == 2) { List<String> o = new ArrayList<>(ids()); o.addAll(metals); return Commands.filter(o, a[1]); }
            if (a.length == 3) return null;
        }
        return List.of();
    }
}
