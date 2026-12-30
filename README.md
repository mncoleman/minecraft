# Private browser Minecraft server

This repository contains a private Minecraft server that players use in a web
browser. Players sign in to a web panel, then play. They do not need a Minecraft
account or a game installation.

The game client is [Eaglercraft](https://eaglercraft.com/). The server is
[Paper](https://papermc.io/) 26.3 in Docker. A login service (`mc-auth`) controls
access and gives the web panel. A game plugin (`EaglerJwtAuth`) refuses each
connection that does not have a valid login.

This document tells you how to install the full system on a new Linux server.
`deploy/DEPLOY.md` is the operations log of the production server.

## Contents

1. [System overview](#1-system-overview)
2. [Server specifications](#2-server-specifications)
3. [Software versions](#3-software-versions)
4. [Repository layout](#4-repository-layout)
5. [Installation](#5-installation)
6. [Values to change](#6-values-to-change)
7. [Operation](#7-operation)
8. [Optional features](#8-optional-features)
9. [Legacy 1.8 server](#9-legacy-18-server)
10. [Troubleshooting](#10-troubleshooting)

## 1. System overview

```
Browser
  |  HTTPS / WSS
  v
Caddy (TLS, ports 80 and 443)
  |-- WebSocket /26 ----------> mc-eagler26   127.0.0.1:25570  (game)
  |-- all other requests -----> mc-auth       127.0.0.1:7900   (panel, login, client files)

Docker network "server_default":
  mc-auth --RCON 25575--------> mc-eagler26
  mc-auth --HTTP 25580--------> EaglerJwtAuth  (who is online)
  mc-auth --HTTP 25581--------> ClaudeBuild    (build API)
  mc-auth --HTTP 8100---------> BlueMap        (3D map, shown at /map/3d/)
  EaglerJwtAuth --HTTP 7900---> mc-auth        (current user name of an account)
```

| Container | Image | Function |
| --- | --- | --- |
| `mc-eagler26` | `itzg/minecraft-server:java25` | Paper 26.3 game server with the plugins in section 3. |
| `mc-auth` | built from `auth/` (Bun) | Login, web panel, player data (SQLite), client files, RCON control. |

Security model:

1. `mc-auth` signs a JWT after login. The browser keeps it in the `mc_session` cookie.
2. The browser sends the cookie when it opens the game WebSocket.
3. `EaglerJwtAuth` validates the JWT. It sets the in-game name to the account name.
4. A connection without a valid JWT is refused. If no secret is set, all connections are refused.
5. The game port and RCON listen on the loopback address or the Docker network only.

Players do not get an in-game password prompt. If the client name is not the
account name, the plugin kicks the player and shows the correct name.

World access: every world is open to every signed-in player, to visit and to
build. mc-auth creates each world with the WorldGuard flag
`__global__ passthrough allow` and sets it again on every world at each start.
There are no friend lists or world shares. Everyone sees everyone online in the
panel. A world's owner can rename or delete it, and gets world-scoped commands
(game mode, time, weather and others) in that world only.

## 2. Server specifications

Production server:

| Item | Value |
| --- | --- |
| Host | Oracle Cloud Ampere A1 (arm64) |
| CPU | 4 cores |
| Memory | 24 GB |
| Disk | 200 GB |
| Operating system | Ubuntu 24.04 LTS |
| Docker | 29.x with the Compose plugin v5 |
| Reverse proxy | Caddy 2.11 (on the host, not in Docker) |

Container limits (set in `server26/docker-compose.yml` and the `mc-auth` run command):

| Container | CPU | Memory | Java heap |
| --- | --- | --- | --- |
| `mc-eagler26` | 3.0 | 6 GB | 4 GB |
| `mc-auth` | 1.0 | 512 MB | not applicable |

Minimum for a small group: 4 CPU cores and 8 GB of memory. On a smaller server,
decrease `cpus`, `mem_limit`, `MEMORY` and `VIEW_DISTANCE` in
`server26/docker-compose.yml`. Keep `mem_limit` at least 2 GB more than `MEMORY`.

Game settings (in `server26/docker-compose.yml`): creative mode, normal
difficulty, 20 players, view distance 32 (each player picks their own), simulation distance 4, online mode off.

## 3. Software versions

Game server: Paper 26.3 build 249, Java 25. `server26/scripts/fetch-plugins.sh`
downloads each plugin and checks its SHA-256.

| Plugin | Version | Function |
| --- | --- | --- |
| EaglerXPaper | 1.1.1 Stable 2 | Eaglercraft WebSocket protocol. Plugin name: `EaglercraftXServer`. |
| ViaVersion | 5.12.2 | Required by EaglerXPaper. |
| ViaBackwards | 5.12.2 | Required by EaglerXPaper. |
| Multiverse-Core | 5.8.2 | Worlds. The panel controls it over RCON. |
| Multiverse-NetherPortals | 5.1.0 | Links the nether portals of each world to its own nether. |
| WorldEdit | 7.4.6 | World editing. |
| WorldGuard | 7.0.21 | Region protection. |
| LuckPerms | 5.5.71 | Permissions. World owners get commands in their world only. |
| Chunky | 1.5.66 | Generates chunks before players explore. |
| BlueMap | 5.29 | 3D map. Configs in `server26/bluemap/`. |
| QualityArmory | 2.2.1 | Guns. Its resource pack is in `clients/26/packs/`. |
| BlockShips | 0.0.19 | Ships. Needs Mechanism 0.5.0 and DefCoreLib 0.5.0. |
| Windfarer | 8.14.0 | Player-built aircraft and airships. |
| packetevents | 2.14.0 | Packet library for the plugins above. |

Plugins in this repository (built in Docker, no local Java or Maven necessary):

| Plugin | Source | Build | Function |
| --- | --- | --- | --- |
| EaglerJwtAuth | `plugin/` | `bash plugin/build.sh 26` | Login check at the WebSocket handshake. |
| ClaudeBuild | `build-plugin-26/` | `bash build-plugin-26/build.sh` | Build API for the panel and the MCP connector. Also the `/hud` coordinates bar and `/torchbow [bow\|crossbow]` (a bow that places a torch where its arrow lands, 1 torch per shot). |
| Mythos | `mythos-plugin-26/` | `bash mythos-plugin-26/build.sh` | Mistborn Allomancy (metal vials, `/burn`, steel push / iron pull, pewter, tin, brass, zinc, copper, bronze, gold, atium) and Lord of the Rings artefacts (`/lotr list`). Server-side only: vanilla items, particles and effects, no client mod. **Heroes** (`heroes/`): the Quinjet (`/jet ramp\|pack`; BetterModel model from `models/kestrel.py`), Mjolnir (`/hammer` calls back one that was put down), Captain America's Shield, Web Shooter and seven suits with powers (the Falcon has a jetpack and gliding wings). The suit art is made from skins in `models/skins/`, which are not in the repository; the rest is drawn by `models/hero_art.py` into `pack/`, and reaches players through `server26/scripts/merge-packs.py`. Also the **Auto-Drill** (a marked dispenser; craft iron + diamond pickaxe + redstone + dispenser): on a redstone pulse, or every 10 ticks while held powered by a lever, it mines the whitelisted natural stone in front of its face (cobblestone, stone, deepslate, basalt, blackstone, netherrack; never block entities or bedrock, at most once per 4 ticks) into a chest/hopper/dropper behind, below, above or beside it; with no container it drops at the face, with full containers it waits. The mark is stored in the block, so drills survive restarts. Admin: `/allomancy grant <player> mistborn`, `/allomancy give`, `/lotr give`, `/mythos give <item>`, `/mythos drill list\|mark\|unmark\|test <x> <y> <z> <world>` (mark turns a build-tool dispenser into a drill), `/mythos selftest`. Tunables in `server26/data/plugins/Mythos/config.yml`. |

Web panel: Bun 1, Hono, SQLite, Python 3 (map tiles). See `auth/Dockerfile`.

Browser client: Eaglercraft 26.3 (build `fe8f1237`), staged in `clients/26/`.
The original single-file client has the SHA-256
`acc1496a73588730d94b7b27cf01fb317dc2ea7a124dff72f4ed6890ae51a8d3`.

## 4. Repository layout

```
server26/         26.3 game server
  docker-compose.yml      container, limits, game settings
  .env.example            secrets template
  scripts/fetch-plugins.sh  downloads the pinned plugins
  scripts/configure.sh    applies the project settings to a new server
  scripts/render-qa-icons.py  makes the gun icons for the panel
  bluemap/                BlueMap configs
  server-icon.png         server list icon
auth/             mc-auth: login and web panel (Bun, TypeScript)
  src/                    application code
  public/                 login page and static files
  map/                    map tile renderer (Python)
  scripts/                one-time scripts for map data of the production worlds
plugin/           EaglerJwtAuth (Java)
build-plugin-26/  ClaudeBuild for 26.3 (Java)
mythos-plugin-26/ Mythos for 26.3: Allomancy + Lord of the Rings + Auto-Drill (Java)
clients/          browser clients served by mc-auth
  26/                     Eaglercraft 26.3, gun pack and icons
  wasm/, js/, index.html  Eaglercraft 1.8 clients (legacy)
deploy/           Caddyfile.snippet, DEPLOY.md (production operations log)
server/           legacy 1.8 game server (Paper 1.12.2)
build-plugin/     ClaudeBuild for 1.8 (legacy)
docs/history/     old design documents
builds/           generator scripts for large builds (Python, sent to the ClaudeBuild API over SSH)
  minas-tirith/           half-scale Minas Tirith in the world `middleearth` (see the top of plan.py)
```

The repository does not contain secrets, player data or worlds. Each service
reads its secrets from a `.env` file that git ignores.

## 5. Installation

Do the steps in sequence. Each step starts in the repository root. In the examples, `minecraft.example.com` is the panel host and
`play.minecraft.example.com` is the game socket host. Use your own host names.

### 5.1 Prerequisites

- A Linux server (arm64 or x86_64) that agrees with section 2.
- Docker with the Compose plugin.
- Caddy on the host. Other reverse proxies can work if they send the same headers.
- `git`, `openssl`, `python3` and `brotli` on the host.
- Ports 80 and 443 open. Do not open other ports.
- A domain name that you can edit.
- A user with `sudo` who is in the `docker` group. The containers write files as uid 1001.

### 5.2 DNS

Make two A records to the server IP address:

```
minecraft.example.com        A  <server IP>
play.minecraft.example.com   A  <server IP>   (DNS only, not proxied)
```

The second record is necessary only if Cloudflare proxies the first (Cloudflare
closes long game sockets). If you do not use it:

- In step 5.4, use `wss://minecraft.example.com/26`.
- In step 5.10, leave `PLAY26_WS_URL` and `COOKIE_DOMAIN` empty.
- In step 5.11, remove the `play.minecraft.example.com` block.

### 5.3 Get the repository

```bash
git clone https://github.com/<owner>/minecraft.git
cd minecraft
```

### 5.4 Restore the client files

Git does not keep the decompressed `.wasm` files, because `classes.wasm` is
larger than 100 MB. Make them from the committed `.br` files:

```bash
cd clients/26
for f in *.wasm.br; do brotli -d -f -o "${f%.br}" "$f"; touch "$f"; done
cd ../..
```

The `touch` is necessary. `mc-auth` sends a `.br` file only if it is newer than
the file it compresses.

Set the game socket address in the client. Replace the second URL with yours:

```bash
sed -i 's#wss://play.minecraft.mncoleman.com/26#wss://play.minecraft.example.com/26#g' clients/26/index.html
```

### 5.5 Make the secrets

```bash
openssl rand -hex 48   # MC_JWT_SECRET
openssl rand -hex 24   # MC_PRESENCE_TOKEN
openssl rand -hex 24   # RCON_PASSWORD of the 26 server
```

Keep these values in a password manager. Section 7.4 lists where each value goes.

### 5.6 Configure the game server

```bash
cp server26/.env.example server26/.env
```

Put the three values from step 5.5 in `server26/.env`.

Edit `server26/docker-compose.yml`:

1. Set `OPS` to the offline UUID of your in-game name (see section 6).
2. Set `RESOURCE_PACK` to `https://minecraft.example.com/26/packs/qualityarmory.zip`.
3. Set `MOTD` to your server name.

### 5.7 Download and build the plugins

```bash
docker network create server_default      # shared network for mc-auth and the game
bash server26/scripts/fetch-plugins.sh
bash plugin/build.sh 26                   # EaglerJwtAuth
bash build-plugin-26/build.sh             # ClaudeBuild
bash mythos-plugin-26/build.sh            # Mythos (Allomancy + Lord of the Rings)
```

Change `audience` and `kick-message` in `plugin/src/main/resources/config.yml`
to your host name before you build EaglerJwtAuth.

### 5.8 Start the game server

```bash
cd server26
bash scripts/configure.sh prepare         # BlueMap configs and server icon
docker compose up -d
docker compose logs -f                    # wait for "Done", then press Ctrl+C
cd ..
```

The first start makes the plugin configs and the world. mc-auth does not run
yet, so EaglerJwtAuth logs failed user name lookups. You can ignore them.

`server26/bluemap/core.conf` contains `accept-download: true`. With this value,
you accept the Minecraft EULA for the client files that BlueMap downloads. Set it
to `false` if you do not accept it. The 3D map then does not render.

### 5.9 Apply the project settings

Stop the server before you edit its configs. Some plugins write their configs
when they stop.

```bash
cd server26
docker compose stop
bash scripts/configure.sh apply minecraft.example.com
docker compose up -d                      # wait until the container is healthy
bash scripts/configure.sh rcon
cd ..
```

`apply` does these changes:

| File (in `server26/data/`) | Change |
| --- | --- |
| `plugins/EaglercraftXServer/listener.yml` | Use the forwarded IP and secret from the proxy. TLS off. |
| `plugins/EaglercraftXServer/settings.yml` | Authentication events on (necessary for EaglerJwtAuth). EaglerX voice on, but the 26 client has no microphone code: players use the panel's own voice overlay (`auth/public/voice.js`, `auth/src/voice.ts`). |
| `plugins/EaglercraftXServer/pause_menu.yml` | Pause menu buttons open the panel and the map. |
| `config/paper-global.yml` | Chunk send rate 150 (default 75). |
| `plugins/Multiverse-Core/config.yml` | `enforce-gamemode: false`. |
| `plugins/QualityArmory/config.yml` | No shop. Visible tracers. The server sends the gun pack. |
| `plugins/QualityArmory/newGuns/*.yml` | Yellow `DUST` tracers (`REDSTONE` does not show on 26.x). |
| `eagler_forwarding.secret` | Makes the proxy secret if it does not exist. |

`rcon` gives all players the QualityArmory permissions. It sets the
`keep_inventory` and `players_sleeping_percentage 1` game rules in the lobby world.

Make sure that the game port is on the loopback address only:

```bash
ss -tlnp | grep 25570                     # must show 127.0.0.1:25570
```

### 5.10 Configure and start mc-auth

```bash
cd auth
cp .env.example .env
```

Edit `auth/.env`:

1. Set the host names (all values that contain `example.com`).
2. Set `MC_JWT_SECRET` and `MC_PRESENCE_TOKEN`.
3. Set `RCON26_PASSWORD` to the `RCON_PASSWORD` of the game server.
4. Put your email in `ADMIN_EMAILS` and `ALLOWLIST`.
5. Keep `SERVER18_ENABLED=false`.

Build the image and examine it:

```bash
docker build -t mc-auth:latest .
docker run --rm mc-auth:latest bun build src/index.ts --target bun --outfile /dev/null
```

Give the data volume to uid 1001, then start the container:

```bash
docker run --rm -v mc_auth_data:/data alpine chown -R 1001:1001 /data
mkdir -p ../server/data                   # empty mount point for the legacy 1.8 data

docker run -d --name mc-auth --restart unless-stopped \
  --memory=512m --cpus=1.0 \
  --user 1001:1001 --security-opt no-new-privileges:true --cap-drop ALL \
  --network server_default -p 127.0.0.1:7900:7900 \
  --env-file "$PWD/.env" \
  -e CLIENTS_DIR=/clients -e GAMEDATA_DIR=/gamedata -e PRESENCE_PORT=25580 \
  -v mc_auth_data:/data \
  -v "$PWD/../clients:/clients:ro" \
  -v "$PWD/../server/data:/gamedata" \
  -v "$PWD/../server26/data:/gamedata26" \
  mc-auth:latest

docker logs -f mc-auth                    # wait for "mc-auth listening on :7900"
cd ..
```

| Mount | Function |
| --- | --- |
| `mc_auth_data:/data` | SQLite database and map tiles. Back up this volume. |
| `clients:/clients` (read-only) | Browser clients. |
| `server26/data:/gamedata26` | 26 server data: world uploads, BlueMap map configs, gun data. |
| `server/data:/gamedata` | Legacy 1.8 data. Can be empty. |

### 5.11 Configure Caddy

```bash
sed -e "s/minecraft.example.com/minecraft.yourdomain.com/g" \
    -e "s/__MC_FWD_SECRET__/$(sudo cat server26/data/eagler_forwarding.secret)/" \
    deploy/Caddyfile.snippet > /tmp/minecraft.caddy
```

1. Read `/tmp/minecraft.caddy`. Remove the 1.8 `@ws` block if you do not run 1.8.
2. Back up `/etc/caddy/Caddyfile`.
3. Append `/tmp/minecraft.caddy` to `/etc/caddy/Caddyfile`.
4. If Cloudflare proxies the panel host, add the global options from the top of the snippet.
5. Validate and reload:

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
rm /tmp/minecraft.caddy
```

### 5.12 Sign in and test

1. Open `https://minecraft.example.com`. The login page shows.
2. Sign in with the email in `ALLOWLIST`. The first sign-in sets the password
   (12 characters minimum). Only emails in `ALLOWLIST` or `ADMIN_EMAILS` can do this.
3. The Admin tab shows, because your email is in `ADMIN_EMAILS`.
4. Select **Play 26**. The client opens and connects to the server.
5. In a private browser window with no login, try to connect. The server must refuse the connection.

To add players, use **Admin > Invites**.

### 5.13 Generate the world chunks

Generate chunks around spawn one time for each new world:

```bash
docker exec mc-eagler26 rcon-cli -- chunky world <world>
docker exec mc-eagler26 rcon-cli -- chunky center <x> <z>
docker exec mc-eagler26 rcon-cli -- chunky radius 512
docker exec mc-eagler26 rcon-cli -- chunky start
```

A radius of 512 takes approximately 2 minutes. Set the two game rules from step 5.9
in each new world: `execute in minecraft:<world> run gamerule ...`.

## 6. Values to change

These values are specific to the production server. Change them for a new server.

| Value | File | Change to |
| --- | --- | --- |
| Panel host name | `auth/.env` (`PUBLIC_BASE_URL`, `JWT_AUDIENCE`, `COOKIE_DOMAIN`) | Your host name. |
| Game socket URL | `auth/.env` (`PLAY26_WS_URL`), `clients/26/index.html` | Your socket host (step 5.4). |
| JWT audience, kick message | `plugin/src/main/resources/config.yml` | Your host name. Rebuild the plugin. |
| Gun pack URL | `server26/docker-compose.yml` (`RESOURCE_PACK`) | `https://<panel host>/26/packs/qualityarmory.zip`. |
| Operator | `server26/docker-compose.yml` (`OPS`) | Your offline UUID (see below). |
| Server name | `server26/docker-compose.yml` (`MOTD`) | Your server name. |
| Feedback repository | `auth/.env` (`GITHUB_REPO`) | Your repository. |
| Email sender | `auth/.env` (`RESEND_FROM`) | An address on your verified domain. |
| Page titles and brand | `auth/src/layout.ts`, `auth/public/login.html`, `auth/src/mailer.ts`, `auth/src/account.ts`, `auth/src/friends.ts`, `auth/src/invites.ts`, `auth/src/help.ts`, `auth/src/mcp.ts` | Your names. These files contain the production host name in text. |
| Ignored player for notifications | `auth/.env` (`TELEGRAM_NOTIFY_IGNORE`) | Your in-game name. |
| Server icon | `server26/server-icon.png` | A 64 x 64 PNG. |

The offline UUID is a version 3 UUID of `OfflinePlayer:<name>`. Use the name
exactly as in your account. To calculate it:

```bash
python3 -c 'import hashlib,uuid,sys; h=bytearray(hashlib.md5(b"OfflinePlayer:"+sys.argv[1].encode()).digest()); h[6]=h[6]&0x0f|0x30; h[8]=h[8]&0x3f|0x80; print(uuid.UUID(bytes=bytes(h)))' YourName
```

Use a UUID, not a name. With online mode off, a name can resolve to a different UUID.

## 7. Operation

### 7.1 Update the code

| Part | Procedure |
| --- | --- |
| `auth/` | Do the build and the `bun build` check in step 5.10. Run `docker rm -f mc-auth`. Run the `docker run` command in step 5.10. |
| `plugin/`, `build-plugin-26/`, `mythos-plugin-26/` | Run the build script, then `docker restart mc-eagler26`. |
| `clients/` | Copy the files. No restart is necessary. |
| Plugin versions | Change the URL and SHA-256 in `fetch-plugins.sh`, run it, remove the old jar, restart. |

### 7.2 Change configuration

A restart does not load a changed `.env` or `docker-compose.yml`. Recreate the container:

- Game server: `cd server26 && docker compose up -d`.
- mc-auth: `docker rm -f mc-auth`, then the run command in step 5.10.

### 7.3 Back up

Back up these items regularly:

| Item | Contents |
| --- | --- |
| `server26/data/` | Worlds, plugin configs, LuckPerms database. Stop the server or run `save-all flush` first. |
| Volume `mc_auth_data` | Accounts, worlds list, friends, map data. Use `sqlite3 ... "VACUUM INTO '<file>'"` for a safe copy. |
| `auth/.env`, `server26/.env` | Secrets. Keep them in a password manager. |
| `server26/data/eagler_forwarding.secret` | Proxy secret. |

### 7.4 Secrets

| Secret | Where | Must agree with |
| --- | --- | --- |
| `MC_JWT_SECRET` | `server26/.env`, `auth/.env` | All game servers and mc-auth. |
| `MC_PRESENCE_TOKEN` | `server26/.env`, `auth/.env` | All game servers and mc-auth. |
| `RCON_PASSWORD` | `server26/.env` | `RCON26_PASSWORD` in `auth/.env`. |
| Forwarding secret | `server26/data/eagler_forwarding.secret` | `X-Eagler-Secret` in the Caddyfile. |
| ClaudeBuild API token | `server26/data/plugins/ClaudeBuild/config.yml` | The plugin makes it. mc-auth reads it from the mount. |

## 8. Optional features

| Feature | Configuration |
| --- | --- |
| Email (confirmation, password reset, invites) | `RESEND_API_KEY`, `RESEND_FROM`. Without a key, mc-auth only logs the email. |
| Google login | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`. Redirect URI: `https://<panel host>/auth/google/callback`. |
| Telegram login | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`. Set the bot domain with @BotFather. |
| Owner notifications | `TELEGRAM_NOTIFY_BOT_TOKEN`, `TELEGRAM_NOTIFY_CHAT_ID`. Use a second bot. |
| Feedback to GitHub issues | `GITHUB_ISSUES_TOKEN`, `GITHUB_REPO`. Make the labels `panel-feedback`, `feedback`, `enhancement`, `bug`, `complete`, `could-not-fulfil`, `in-progress`. |
| Voice relay | `TURN_KEY_ID`, `TURN_KEY_API_TOKEN` (Cloudflare Realtime TURN key). Without them voice still works, but only between players whose networks allow direct connections. |
| AI MCP connector (Claude, ChatGPT) | Endpoint `https://<panel host>/mcp`. Setup and tokens at `/ai` (`/claude` redirects). |
| Daily logs | `/players/<name>` (`auth/src/daylog.ts`). AIs add bullets with the `daily_log` MCP tool; builds and block counts come from the job records. Days follow `PANEL_TZ` (default `America/Denver`). |
| 3D map | BlueMap. Turn on the map for each world in the panel. mc-auth writes `plugins/BlueMap/maps/<world>.conf`. The Map tab shows render progress for both views: the top-down renderer's queue, and BlueMap's state, which mc-auth reads over RCON (`bluemap`, `bluemap maps`). *Clean view* hides the panel and shows only BlueMap's own controls. |

To update the gun icons after a change to the gun pack, see "Guns" in
`deploy/DEPLOY.md`.

## 9. Legacy 1.8 server

The production server stopped the 1.8 server (Paper 1.12.2, container
`mc-eagler`) in November 2026. Its files stay in `server/`, `build-plugin/` and
`clients/wasm/`, `clients/js/`. It is not necessary for a new installation.

To run it, see `server/README.md`. Then set `SERVER18_ENABLED=true` and
`RCON_PASSWORD` in `auth/.env`, and keep the `@ws` block in the Caddyfile.

## 10. Troubleshooting

| Problem | Cause and fix |
| --- | --- |
| Login works, but the game does not connect. | Make sure `enable_authentication_events: true` in `settings.yml`. Rebuild EaglerJwtAuth and restart. |
| All players are kicked. | The Paper whitelist is on. Set `ENABLE_WHITELIST=FALSE`. The JWT plugin is the only gate. |
| "Set your in-game username to: <name>" | The client name is not the account name. Change it in the client, or in **Edit Profile**. |
| mc-auth cannot connect to RCON. | Both containers must be on `server_default`. `RCON26_PASSWORD` must equal the game `RCON_PASSWORD`. |
| mc-auth cannot write files. | Give `mc_auth_data` and `server26/data` to uid 1001. |
| Players disconnect together after some minutes. | Cloudflare closes long sockets. Use the DNS-only socket host (section 5.2). |
| Guns show as crossbows. | The player refused the resource pack (it is optional, `RESOURCE_PACK_ENFORCE: "FALSE"`). Rejoin and click Yes. |
| Change to `.env` has no effect. | Recreate the container (section 7.2). |
| `.wasm` file not found, or the client does not start. | Do step 5.4 again. |
| The 3D map is black or partly black. | BlueMap is still rendering the world. The status box on the Map tab shows the progress and time left, or the reason: queued behind another world, renderer stopped (`/bluemap start`) or frozen (`/bluemap unfreeze <world>`). |
| A player cannot build in a world. | The world still has `passthrough deny`. Restart mc-auth (it sets `allow` on every world), or run `rg flag -w <world> __global__ passthrough allow`. |

## Credits

[Eaglercraft](https://eaglercraft.com/),
[EaglerXPaper](https://github.com/PlanetDogeCodes/EaglerXPaper),
[EaglerXServer](https://github.com/lax1dude/eaglerxserver),
[ViaVersion](https://github.com/ViaVersion),
[itzg/docker-minecraft-server](https://github.com/itzg/docker-minecraft-server),
[PaperMC](https://papermc.io/), [Multiverse](https://github.com/Multiverse),
[EngineHub](https://enginehub.org/), [LuckPerms](https://luckperms.net/),
[BlueMap](https://bluemap.bluecolored.de/),
[QualityArmory](https://github.com/ZombieStriker/QualityArmory),
[Caddy](https://caddyserver.com/), [Bun](https://bun.sh/), [Hono](https://hono.dev/).
