# Java and Bedrock players (spec)

Matthew, 2026-12-20: "available to play both in browser and locally downloaded with builds and
everything syncing since it's connected to the server" — Java Edition (for Distant Horizons,
Iris shaders, Sodium) plus Bedrock (consoles, phones) via Geyser. Browser play stays as it is.

## Goal

A player who owns Minecraft Java or Bedrock joins the same 26 server, as the same person
(same inventory, ender chest, world rights, homes, pets, stats) as their browser account.
Builds sync because there is one server.

## Shape

```
browser ──wss──> nginx ──> mc-eagler26:25565 (EaglerXPaper, EaglerJwtAuth)   unchanged
Java    ──tcp 25565──> mc-proxy (Velocity, online-mode) ──┐
Bedrock ──udp 19132──> mc-proxy (Geyser + Floodgate) ─────┴──> mc-eagler26:25565 (docker net only)
```

- **Paper stays offline-mode.** Its port stays private (127.0.0.1 + the docker network), and
  EaglerJwtAuth gets a second gate: an `AsyncPlayerPreLoginEvent` check that denies every
  non-Eaglercraft login not coming from the proxy's pinned docker IP. (Today plain Java logins
  on that port are unchecked, so the private port was the only defence.)
- Paper `bukkit.yml` `connection-throttle: -1`: every proxied player arrives from one IP.
- **Velocity, `player-info-forwarding-mode: none`.** Paper sees the name the proxy sends and
  derives the offline UUID from it, which is exactly the browser account's UUID. So the proxy
  only has to send the **panel username** and the player is the same person with no data
  migration.
- **Our Velocity plugin `mc-link`** (new, `proxy-plugin/`), on `GameProfileRequestEvent` /
  `LoginEvent`:
  1. Java: Velocity has verified the Mojang account (online-mode). Bedrock: Floodgate has
     verified the Xbox account; detect it with `FloodgateApi.isFloodgatePlayer` and key on the
     XUID, never on the name prefix. Deny in `LoginEvent` (after verification); rewrite in
     `GameProfileRequestEvent` registered `PostOrder.LAST` so Floodgate cannot overwrite it.
  2. Ask the panel `POST /internal/link/resolve {kind: java|bedrock, id, name}` (shared
     secret, docker network only).
  3. Linked to an active panel account: rewrite the game profile to `{name: panel username,
     uuid: offline UUID of it}`. With forwarding none no skin data reaches Paper, so Java and
     Bedrock players show default skins (a skin plugin can fix that later).
  4. Not linked: deny with a 6-character code (10 min, single use):
     "Link this account at minecraft.mncoleman.com/profile with code K7Q2XM".
  5. Panel account disabled/deleted: deny.
  6. A panel account already online (browser) cannot join twice: Paper's duplicate-login
     kick handles it (newest wins), same as today.
- **Panel**: Profile tab gets "Java & Bedrock": server address, how to join, a box for the
  link code, the linked accounts (Java name / Gamertag, last seen) with Unlink. Table
  `game_links(kind, external_id, external_name, user_id, created_at, last_seen_at)`, unique
  on (kind, external_id); one Java + one Bedrock per account.
- **Distant Horizons**: install the "LOD Server Support" Paper plugin (mc26.3 build) so DH
  clients get far terrain from the server instead of only what they load. Optional: DH works
  client-only without it. Pre-generate homeland and middleearth with Chunky first.
- **Easy install for Java players**: a Modrinth modpack (`.mrpack`, Fabric 26.3 + Sodium +
  Iris + Distant Horizons + one light shader pack) served from the panel, imported in one
  click by the Modrinth App or Prism Launcher. Server address pre-filled.
- **Bedrock**: Geyser + Floodgate on the proxy (Geyser emulates a 26.3 client; Bedrock
  26.40-26.71 supported). Consoles need a third-party DNS/launcher trick to add servers;
  Windows/iOS/Android add the address directly.

## Infrastructure

- New container `mc-proxy` (a Velocity build pinned to one that supports 26.3, reportedly 4.2+, + Geyser + Floodgate + mc-link), `--memory=1g`,
  ports `0.0.0.0:25565/tcp` and `0.0.0.0:19132/udp`.
- Oracle Cloud security list + host firewall: open 25565/tcp and 19132/udp. (Security list is
  in the OCI console: Matthew, unless an API key is configured.)
- DNS: `play.minecraft.mncoleman.com` A record to the box (grey cloud, not proxied: Cloudflare
  does not proxy raw TCP/UDP on the free plan). Plus an SRV record so players type just the
  hostname.

## Not changing

Browser client, EaglerJwtAuth, nginx, the game server's mods/plugins, server view-distance
(separate decision: memory is near the 10 GB limit).

## Risks

- A bug in mc-link lets someone in as another player. Mitigation: deny by default, unit-test
  resolve, panel endpoint only on the docker network with a secret, Paper port never public.
- Floodgate on the proxy only (not on Paper) means Paper sees Bedrock players as plain Java
  players: fine for us (no Bedrock forms needed).
- Mod versions for 26.3 are young (Sodium 0.9.x, DH 3.3.0, LOD Server Support beta).

## Build order

1. Panel: table, `/internal/link/resolve`, Profile UI, codes. 2. mc-link Velocity plugin.
3. mc-proxy container, firewall, DNS; test Java link + join + same inventory. 4. Geyser +
Floodgate; test Bedrock. 5. LOD Server Support + Chunky pre-gen. 6. Modpack + panel download.
