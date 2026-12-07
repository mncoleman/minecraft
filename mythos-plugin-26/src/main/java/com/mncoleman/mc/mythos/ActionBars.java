package com.mncoleman.mc.mythos;

import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.bukkit.entity.Player;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * One action-bar composer per player. Features post a part under a slot name
 * with a priority and a lifetime; once a second (and on demand) the live parts
 * are joined, highest priority first, and sent. Nothing is sent when there is
 * nothing to show, so other plugins can use the action bar.
 */
public final class ActionBars {
    private record Part(Component text, int priority, long expiresAt) {}

    private final Map<UUID, Map<String, Part>> parts = new HashMap<>();
    private static final Component SEP = Component.text("  │  ", NamedTextColor.DARK_GRAY);

    /** Post (or replace) a part for {@code ttlMs} milliseconds. */
    public void put(Player p, String slot, Component text, int priority, long ttlMs) {
        parts.computeIfAbsent(p.getUniqueId(), k -> new HashMap<>())
            .put(slot, new Part(text, priority, System.currentTimeMillis() + ttlMs));
    }

    public void clear(Player p, String slot) {
        Map<String, Part> m = parts.get(p.getUniqueId());
        if (m != null) m.remove(slot);
    }

    public void forget(UUID id) { parts.remove(id); }

    /** Sends the composed bar now, if there is anything to show. */
    public void flush(Player p) {
        Map<String, Part> m = parts.get(p.getUniqueId());
        if (m == null) return;
        long now = System.currentTimeMillis();
        m.values().removeIf(x -> x.expiresAt < now);
        if (m.isEmpty()) { parts.remove(p.getUniqueId()); return; }
        List<Part> live = new ArrayList<>(m.values());
        live.sort((a, b) -> Integer.compare(b.priority, a.priority));
        Component out = Component.empty();
        for (int i = 0; i < live.size(); i++) {
            if (i > 0) out = out.append(SEP);
            out = out.append(live.get(i).text);
        }
        p.sendActionBar(out);
    }
}
