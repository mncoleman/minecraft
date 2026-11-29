# Legacy 1.8 server

Paper 1.12.2 server for the Eaglercraft 1.8 clients (`clients/wasm/`,
`clients/js/`). The production server stopped it in November 2026. A new
installation does not need it. See the main `README.md` for the 26 server.

## Components

| Item | Value |
| --- | --- |
| Container | `mc-eagler`, image `itzg/minecraft-server:java17` |
| Limits | 2 CPU, 5 GB memory, 3 GB heap |
| Game port | `127.0.0.1:25569` (Caddy `@ws` block) |
| Plugins | EaglerXServer 1.1.1, ViaVersion, ViaBackwards, ViaRewind, ViaRewind-Legacy-Support, SkinsRestorer, Multiverse-Core 2.5.0, WorldEdit 6.1.9, WorldGuard 6.2.2, LuckPerms 5.5.55 |
| Custom plugins | EaglerJwtAuth (`bash plugin/build.sh`), ClaudeBuild (`bash build-plugin/build.sh`) |

The Via plugins change the 1.12.2 protocol to 1.8 for the Eaglercraft client.

## Installation

1. Install the 26 server first (main `README.md`, section 5).
2. The `server_default` network exists from step 5.7. Tell Compose to use it.
   Add this to the end of `docker-compose.yml`:

   ```yaml
   networks:
     default:
       name: server_default
       external: true
   ```
3. Make `server/.env` from `.env.example`. Use the same `MC_JWT_SECRET` and
   `MC_PRESENCE_TOKEN` as the 26 server. Make a new `RCON_PASSWORD`.
4. Download the plugins, build the custom plugins and start:

   ```bash
   cd server
   bash scripts/fetch-plugins.sh
   bash ../plugin/build.sh
   bash ../build-plugin/build.sh
   docker compose up -d
   ```

5. After the first start, edit `data/plugins/EaglercraftXServer/`:
   - `listener.yml`: `forward_ip: true`, `forward_ip_header: 'X-Forwarded-For'`,
     `forward_secret: true`, `require_tls: false`.
   - `settings.yml`: `enable_authentication_events: true`.
   - Copy `server26/data/eagler_forwarding.secret` to `data/`, so both servers
     use the same proxy secret.
6. In `data/plugins/Multiverse-Core/config.yml`, set `enforce-gamemode: false`.
7. Run `docker compose restart`.
8. In `auth/.env`, set `SERVER18_ENABLED=true` and `RCON_PASSWORD`. Recreate mc-auth.
9. Keep the `@ws` block in the Caddyfile.
10. Change `wss://minecraft.mncoleman.com/` to your panel host in
    `clients/wasm/index.html`, `clients/js/index.html` and `clients/index.html`.
    Do not run `clients/stage-clients.sh`. It removes these edits.

On the production server, this compose project owns `server_default`. There,
stop the server with `docker compose stop`, not `down`. `down` removes the
network that the other containers use.
