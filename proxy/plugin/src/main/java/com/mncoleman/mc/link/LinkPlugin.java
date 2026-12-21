package com.mncoleman.mc.link;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.inject.Inject;
import com.velocitypowered.api.event.EventTask;
import com.velocitypowered.api.event.PostOrder;
import com.velocitypowered.api.event.ResultedEvent;
import com.velocitypowered.api.event.Subscribe;
import com.velocitypowered.api.event.connection.LoginEvent;
import com.velocitypowered.api.event.player.GameProfileRequestEvent;
import com.velocitypowered.api.event.proxy.ProxyInitializeEvent;
import com.velocitypowered.api.plugin.Plugin;
import com.velocitypowered.api.plugin.PluginManager;
import com.velocitypowered.api.util.GameProfile;
import net.kyori.adventure.text.Component;
import net.kyori.adventure.text.format.NamedTextColor;
import org.slf4j.Logger;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Pattern;

/**
 * mc-link: the only door for Java Edition and Bedrock players (docs/java-bedrock.md).
 *
 * Velocity runs online-mode, so a Java player's Mojang account is verified before
 * GameProfileRequestEvent; Floodgate verifies Bedrock (Xbox) players and gives them a
 * UUID whose high 64 bits are zero and low 64 bits are the XUID. Here we ask the panel
 * which account that external identity is linked to and rewrite the profile to
 * {panel username, offline UUID of it}: exactly the identity the browser client uses on
 * the offline-mode game server, so it is the same player. Everything else is denied in
 * LoginEvent (deny by default).
 */
@Plugin(id = "mc-link", name = "mc-link", version = "1.0.0",
        description = "Links Java/Bedrock accounts to minecraft.mncoleman.com accounts",
        dependencies = {@com.velocitypowered.api.plugin.Dependency(id = "floodgate", optional = true)})
public final class LinkPlugin {
    private static final Pattern PANEL_NAME = Pattern.compile("^[A-Za-z0-9_]{3,16}$");
    private static final String SITE = "minecraft.mncoleman.com";

    private final Logger log;
    private final PluginManager plugins;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();
    private final String panelUrl = env("PANEL_URL", "http://mc-auth:7900");
    private final String secret = env("LINK_SECRET", "");
    /** Final profile UUID -> null (admit) or the deny message. */
    private final Map<UUID, Component> verdicts = new ConcurrentHashMap<>();

    @Inject
    public LinkPlugin(Logger log, PluginManager plugins) {
        this.log = log;
        this.plugins = plugins;
    }

    private static String env(String k, String d) {
        String v = System.getenv(k);
        return v == null || v.isBlank() ? d : v.trim();
    }

    @Subscribe
    public void onInit(ProxyInitializeEvent e) {
        log.info("mc-link ready: panel {}, secret {}, floodgate {}", panelUrl,
                secret.length() >= 24 ? "set" : "MISSING (everyone will be denied)",
                plugins.isLoaded("floodgate") ? "loaded" : "not loaded (Java only)");
    }

    /** Runs after Velocity (and Floodgate) built the profile, so it has the last word. */
    @Subscribe(order = PostOrder.LAST)
    public EventTask onProfile(GameProfileRequestEvent e) {
        return EventTask.async(() -> {
            GameProfile current = e.getGameProfile();
            UUID id = current.getId();
            boolean bedrock = id.getMostSignificantBits() == 0L && plugins.isLoaded("floodgate");
            String kind, externalId;
            if (bedrock) {
                kind = "bedrock";
                externalId = Long.toUnsignedString(id.getLeastSignificantBits()); // the XUID
            } else if (e.isOnlineMode()) {
                kind = "java";
                externalId = id.toString();
            } else {
                deny(e, current, Component.text("This server only accepts verified accounts.", NamedTextColor.RED));
                return;
            }
            String externalName = current.getName();
            Component denyMsg;
            try {
                JsonObject req = new JsonObject();
                req.addProperty("kind", kind);
                req.addProperty("id", externalId);
                req.addProperty("name", externalName);
                HttpResponse<String> res = http.send(HttpRequest.newBuilder(URI.create(panelUrl + "/internal/link/resolve"))
                                .timeout(Duration.ofSeconds(5))
                                .header("content-type", "application/json")
                                .header("x-link-secret", secret)
                                .POST(HttpRequest.BodyPublishers.ofString(req.toString(), StandardCharsets.UTF_8)).build(),
                        HttpResponse.BodyHandlers.ofString());
                if (res.statusCode() != 200) throw new IllegalStateException("panel answered " + res.statusCode());
                JsonObject body = JsonParser.parseString(res.body()).getAsJsonObject();
                if (body.has("ok") && body.get("ok").getAsBoolean()) {
                    String username = body.get("username").getAsString();
                    if (!PANEL_NAME.matcher(username).matches()) throw new IllegalStateException("bad panel name");
                    UUID offline = UUID.nameUUIDFromBytes(("OfflinePlayer:" + username).getBytes(StandardCharsets.UTF_8));
                    e.setGameProfile(new GameProfile(offline, username, List.of()));
                    verdicts.put(offline, Component.empty());
                    log.info("{} {} ({}) -> {}", kind, externalName, externalId, username);
                    return;
                }
                String code = body.get("code").getAsString();
                denyMsg = Component.text()
                        .append(Component.text("Link this account to play\n\n", NamedTextColor.GOLD))
                        .append(Component.text("Sign in at " + SITE + ", open Profile, and enter this code:\n\n"))
                        .append(Component.text(code + "\n\n", NamedTextColor.GREEN))
                        .append(Component.text("The code works for 10 minutes. Then join again.", NamedTextColor.GRAY))
                        .build();
                log.info("{} {} ({}) not linked, code issued", kind, externalName, externalId);
            } catch (Exception ex) {
                log.warn("link lookup failed for {} {}: {}", kind, externalName, ex.toString());
                denyMsg = Component.text("Can't check your account right now. Try again in a minute.", NamedTextColor.RED);
            }
            deny(e, current, denyMsg);
        });
    }

    /** Park the player under a throwaway identity that LoginEvent will refuse. */
    private void deny(GameProfileRequestEvent e, GameProfile current, Component msg) {
        UUID tmp = UUID.randomUUID();
        verdicts.put(tmp, msg);
        e.setGameProfile(new GameProfile(tmp, "unlinked", List.of()));
    }

    @Subscribe(order = PostOrder.LAST)
    public void onLogin(LoginEvent e) {
        Component v = verdicts.remove(e.getPlayer().getUniqueId());
        if (v == null) {
            e.setResult(ResultedEvent.ComponentResult.denied(Component.text("Login not verified. Try again.", NamedTextColor.RED)));
        } else if (!v.equals(Component.empty())) {
            e.setResult(ResultedEvent.ComponentResult.denied(v));
        }
    }
}
