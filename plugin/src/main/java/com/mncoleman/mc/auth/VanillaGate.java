package com.mncoleman.mc.auth;

import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.player.AsyncPlayerPreLoginEvent;

import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Logger;

/**
 * Second gate for plain (non-Eaglercraft) logins. The server is offline-mode, so a
 * vanilla Java login carries any name it likes. Only two kinds of login may pass:
 *   - Eaglercraft logins this plugin just admitted by JWT (recorded by AuthListener), and
 *   - logins from the mc-proxy gateway (Velocity), which verified the Mojang/Xbox account
 *     and mapped it to the panel account (docs/java-bedrock.md).
 * mode: off | log (report what would be denied) | enforce.
 */
public final class VanillaGate implements Listener {
    private static final Map<String, Long> EAGLER = new ConcurrentHashMap<>();
    private static final long WINDOW_MS = 120_000;

    static void eaglerAdmitted(String username) {
        long now = System.currentTimeMillis();
        EAGLER.values().removeIf(t -> now - t > WINDOW_MS);
        EAGLER.put(username.toLowerCase(Locale.ROOT), now);
    }

    private final String mode;
    private final Set<String> proxyIps;
    private final String denyMessage;
    private final Logger log;

    public VanillaGate(String mode, Set<String> proxyIps, String denyMessage, Logger log) {
        this.mode = mode;
        this.proxyIps = proxyIps;
        this.denyMessage = denyMessage;
        this.log = log;
    }

    @EventHandler(priority = EventPriority.LOWEST)
    public void onPreLogin(AsyncPlayerPreLoginEvent e) {
        if ("off".equals(mode)) return;
        String name = e.getName();
        String ip = e.getAddress() == null ? "" : e.getAddress().getHostAddress();
        Long t = EAGLER.get(name.toLowerCase(Locale.ROOT));
        boolean eagler = t != null && System.currentTimeMillis() - t <= WINDOW_MS;
        boolean proxy = proxyIps.contains(ip);
        if (eagler || proxy) {
            log.info("[gate] allow " + name + " from " + ip + (eagler ? " (eaglercraft)" : " (proxy)"));
            return;
        }
        if ("enforce".equals(mode)) {
            log.warning("[gate] DENY " + name + " from " + ip + " (not eaglercraft, not the proxy)");
            e.disallow(AsyncPlayerPreLoginEvent.Result.KICK_OTHER, denyMessage);
        } else {
            log.warning("[gate] would deny " + name + " from " + ip + " (log mode)");
        }
    }
}
