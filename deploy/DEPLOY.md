# Production operations log

This file records how the production server is different from a new
installation, and how to deploy to it. For a new installation, use `README.md`.

The production server runs other services. Do not restart Docker or Caddy.
Do not change containers or Caddy site blocks that are not for this project.

## Access

Set these variables on your workstation. The values are in the password manager.

```bash
HOST=ubuntu@<server address>
KEY=<path to the SSH key>
```

The repository is at `/home/ubuntu/minecraft` on the server. It is a copy made
with rsync, not a git clone.

## Rules

1. Whatever runs on the server must be on `main` on GitHub. Push in the same
   piece of work as the deploy. Push a rollback too.
2. A change to `.env` or `docker-compose.yml` needs a recreate, not a restart
   (README section 7.2).
3. Back up a file before you change it on the server. Put the date in the name.

## Deploy

Add the version to the top of `auth/VERSION` first, and commit it with the
change. The version is the date plus the number of the deploy that day, starting
at 1 (`2026.12.30.8`). Give one short, plain-English line for each thing players
will notice. The panel shows the version at the bottom left, and these lines when
you point at it.

```bash
V=auth/VERSION; D=$(date +%Y.%m.%d); O=$(head -1 $V)
[ "${O%.*}" = "$D" ] && N=$((${O##*.} + 1)) || N=1
printf '%s\n- %s\n\n%s\n' "$D.$N" "What changed, in one line." "$(cat $V)" > $V
```

Send the repository (not data, secrets or build output):

```bash
rsync -avz --delete \
  --exclude data --exclude node_modules --exclude .env --exclude .git \
  --exclude target --exclude '.m2*' --exclude '.claude' \
  -e "ssh -i \"$KEY\"" ./ "$HOST:/home/ubuntu/minecraft/"
```

`--exclude data` also excludes `server26/data` and `server/data`.

Then do the step for the part that changed (README section 7.1). The mc-auth
command on production:

```bash
ssh -i "$KEY" "$HOST" 'cd /home/ubuntu/minecraft/auth && \
  docker build -t mc-auth:latest . && \
  docker run --rm mc-auth:latest bun build src/index.ts --target bun --outfile /dev/null && \
  docker rm -f mc-auth && docker run -d --name mc-auth --restart unless-stopped --memory=512m --cpus=1.0 \
    --user 1001:1001 --security-opt no-new-privileges:true --cap-drop ALL \
    --network server_default -p 127.0.0.1:7900:7900 --env-file .env \
    -e RCON_HOST=mc-eagler -e RCON_PORT=25575 \
    -e CLIENTS_DIR=/clients -e GAMEDATA_DIR=/gamedata -e PRESENCE_PORT=25580 \
    -v mc_auth_data:/data -v /home/ubuntu/minecraft/clients:/clients:ro \
    -v /home/ubuntu/minecraft/server/data:/gamedata \
    -v /home/ubuntu/minecraft/server26/data:/gamedata26 mc-auth:latest'
```

The `bun build` step stops the deploy if the image has an import or syntax error.

## Differences from a new installation

| Item | Production |
| --- | --- |
| Network `server_default` | Owned by the stopped 1.8 compose project (`server/`). Do not run `docker compose down` there. |
| Forwarding secret | `server26/data/eagler_forwarding.secret` is a copy of the 1.8 secret. A copy is also in `/home/ubuntu/minecraft/.mc-fwd-secret`. |
| Cloudflare | Proxies `minecraft.mncoleman.com`. The Caddy global options have `trusted_proxies` (Cloudflare ranges) and `client_ip_headers CF-Connecting-IP`. Free plan: request bodies are limited to 100 MB, so larger world uploads fail. |
| Game socket | `play.minecraft.mncoleman.com`, DNS only (since 2026-11-18). Cloudflare closed long sockets and kicked all players at the same time. |
| Caddy | The site blocks for both hosts are in `/etc/caddy/Caddyfile`. Backups are next to it. |
| 1.8 server | Stopped. See "1.8 server" below. |

## 26 server notes

### Performance

2026-11-21: 3 CPUs, 6 GB, 4 GB heap. Chunk send rate 150 (backup:
`config/paper-global.yml.bak-20261121`). Before the change: 20 TPS, about 7 ms per tick.

### Guns (QualityArmory)

- GitHub release files have no CORS headers, so the browser cannot download
  the default pack. mc-auth serves `clients/26/packs/qualityarmory.zip` at
  `/26/packs/` (signed-in users only).
- The pack is `QualityArmory-21.zip` from the
  `ZombieStriker/QualityArmory-Resourcepack` release `latest`.
- The server sends the pack with its SHA-1 (`RESOURCE_PACK_SHA1` in
  `server26/docker-compose.yml`). If you change the zip, change the SHA-1 and
  recreate the container.
- `RESOURCE_PACK_ENFORCE` is off (2026-12-04, owner's request). A player who refuses the pack sees guns as crossbows.
- Panel icons are in `clients/26/packs/icons/`. To make them again after a pack change:
  1. Unzip the pack into an empty directory.
  2. Copy `plugins/QualityArmory/{newGuns,ammo,misc,armor}` from the server into a second empty directory.
  3. Run `python3 -I server26/scripts/render-qa-icons.py <pack dir> <yml dir> clients/26/packs/icons` (needs Pillow).
  4. Send the icons to the server.
- Backup of the default QualityArmory config and guns: `/home/ubuntu/qa-backup-20261120.tgz`.
- If full-auto fire stutters, set `forceParticleRendering: false` first.

### Homeland nether (2026-11-27)

Multiverse-NetherPortals links the `homeland` portals to `homeland_nether`.
This applies only to a server that has the `homeland` world. To set it up again,
do these commands one time:

```bash
docker exec mc-eagler26 rcon-cli "mv create homeland_nether nether"
docker exec mc-eagler26 rcon-cli "mvnp link nether homeland homeland_nether"
docker exec mc-eagler26 rcon-cli "mvnp link nether homeland_nether homeland"
docker exec mc-eagler26 rcon-cli "mv modify homeland_nether set difficulty easy"
```

- `homeland_nether` is a Multiverse world only. It is not in the panel, so the
  build tool cannot change it. Use `execute in minecraft:homeland_nether run ...`.
- The blue-ice boat road connects two portals: west (nether x -91, z 68)
  and east (nether x 19, z 28). The overworld portals are at the lodge cave
  (-700, 547) and the War Room (159, 279).
- Keep other overworld portals more than 128 blocks from these two portals.
  If not, players can arrive at the wrong portal.

### BlueMap

- `configure.sh prepare` copies the configs before the first start. Then
  BlueMap does not make default maps, and live player markers stay off.
- mc-auth writes `plugins/BlueMap/maps/<world>.conf`. Do not edit these files.
- The owner accepted the download terms (`accept-download: true`) on 2026-11-17.
- Port 8100 is not published. mc-auth sends `/map/3d/` to it and refuses `live/players*`.
- Monitor `rcon-cli tps` during a full render. `rcon-cli bluemap` shows progress.

### Client

- Source file: `eaglercraft-26.3-fe8f1237.html` (SHA-256 in README section 3).
- `clients/stage-client-26.sh <file> [wss url]` stages it into `clients/26/`. It
  sets the socket URL, separates the storage from the 1.8 client, changes the
  built-in "ArchMC" server entry to "Home26", and splits the file.
- Do not run `clients/stage-clients.sh` (1.8). It removes the edits in the 1.8 clients.

### Mythos (Allomancy + Lord of the Rings)

Repo plugin in `mythos-plugin-26/` (README section 3). Deployed. To update it,
rsync only `mythos-plugin-26/` (never the whole repo), then:

```bash
ssh -i "$KEY" "$HOST" 'cd /home/ubuntu/minecraft && bash mythos-plugin-26/build.sh && docker restart mc-eagler26'
```

Check the log for `Mythos enabled` and run `mythos selftest` over RCON. Auto-Drills
placed by the build tool are plain dispensers: mark each one with
`mythos drill mark <x> <y> <z> <world>` (the chunk must be loaded).

`build.sh` builds and unit-tests in Docker, then copies the jar to
`server26/data/plugins/mythos.jar` (owner 1001). On the first boot the plugin
writes `server26/data/plugins/Mythos/config.yml`. Check the log for the
`Mythos enabled: 26 items, 17/17 recipes` line, then run `mythos selftest` over
RCON (it should say OK). Rollback: `sudo rm server26/data/plugins/mythos.jar`
and `docker restart mc-eagler26`. Player powers, reserves and Ring corruption
live in player data (PersistentDataContainer), so removing the jar keeps them.

## 1.8 server (stopped 2026-11-18)

The 1.8 server is stopped, not deleted. This gave about 3.8 GB of memory.

What was done:

1. `save-all flush` with 0 players, then `cd server && docker compose stop`.
   The `mc-eagler` container stays (status Exited).
2. Backups (root only):
   - `/home/ubuntu/backups/mc18-server-20261118014534.tar.gz` (the full `server/`
     directory). Its SHA-256 is in the `.sha256` file next to it.
   - Panel database: `mc_auth_data:/backup-pre-retire18-20261118.sqlite`.
3. `SERVER18_ENABLED=false` in `auth/.env` hides 1.8 in the panel. Its worlds,
   places and notes stay in the database.

To start it again:

1. `cd /home/ubuntu/minecraft/server && docker compose start`. Wait for "Done".
   - If the container is gone, use `docker compose up -d`.
   - If `server/data` is gone, restore it first:
     `sudo tar xzf /home/ubuntu/backups/mc18-server-20261118014534.tar.gz -C /home/ubuntu/minecraft`.
2. Set `SERVER18_ENABLED=true` in `auth/.env` and recreate mc-auth.
3. Make sure that the home page shows Play 1.8 and that a 1.8 player can join.

## Rollback

| Change | Rollback |
| --- | --- |
| Caddy | Copy the backup to `/etc/caddy/Caddyfile`, then `sudo systemctl reload caddy`. |
| mc-auth | Deploy the previous commit with the command above. |
| 26 server | `cd server26 && docker compose down`. This keeps `server26/data`. Remove `RCON26_PASSWORD` from `auth/.env` and recreate mc-auth to hide 26. |
| Direct game socket | Remove `COOKIE_DOMAIN` and `PLAY26_WS_URL` from `auth/.env`, recreate mc-auth, and set `wss://minecraft.mncoleman.com/26` in `clients/26/index.html`. The `/26` route on the panel host still works. |

## Open worlds (2026-11-30)

Every world is open to every player. On each boot, mc-auth sets
`rg flag -w <world> __global__ passthrough allow` on every registered world, and
new worlds are created with `allow`. The Friends tab and world sharing are gone
from the panel and the MCP tools; everyone sees everyone online. The share and
friend tables and routes still exist but nothing in the UI uses them. To lock
worlds again, change `provisionWorld` and the boot step in `auth/src/worlds.ts`
back to `deny`.

## Builds over the API (2026-11-30)

`builds/minas-tirith/` sends generated builds straight to the ClaudeBuild API
over SSH (`mtapi.py` reads the token and container IP on the server at each
call). The plugin limits each build to 2,000 ops, 200,000 blocks and 1,024
chunks; the client splits batches to fit. Job ids go to `jobs.log` there (not in
git); the plugin keeps only the last 100 undo journals. Pre-generate the area
first (`chunky world <w>`, `chunky center`, `chunky radius`, `chunky start` over
RCON): builds skip ungenerated chunks.

## Voice chat

Audio goes directly between browsers. mc-auth only passes the connection messages and positions.
For players whose network blocks direct connections, it uses Cloudflare's relay.

- Relay key: `minecraft-voice` (Cloudflare dashboard, Realtime, TURN). Set `TURN_KEY_ID` and
  `TURN_KEY_API_TOKEN` in `auth/.env`, then recreate mc-auth. Browsers get only codes that expire in 48 hours.
- 2026-12-22: the two values are not set yet, so voice is direct-only.
- If the relay fails, the log shows `voice relay unavailable` and voice continues without it.
- To turn the relay off, remove the two values and recreate mc-auth.

## mc-proxy (Java and Bedrock players)

See `docs/java-bedrock.md`. Velocity 4.4.1 + Geyser + Floodgate + `mc-link` in front of the
private 26 server, at 172.22.0.10 on `server_default`. Ports 25565/tcp (Java) and 19132/udp
(Bedrock) on `play.minecraft.mncoleman.com`; they must also be open in the Oracle Cloud
security list.

```bash
ssh -i "$KEY" "$HOST" 'cd /home/ubuntu/minecraft/proxy && bash setup.sh && docker compose up -d'
```

- Set `JAVA_PUBLIC=true` in `auth/.env` once the ports are open; until then the Profile card stays hidden.
- `LINK_SECRET` is the same value in `auth/.env` and `proxy/.env`. Without it the panel hides
  the Java/Bedrock card and mc-link denies everyone.
- After the first start: Geyser `auth-type: floodgate`; Floodgate `player-link.enabled: false`
  and `enable-global-linking: false` (linking is ours).
- Game server side: `bukkit.yml` `connection-throttle: -1`, and EaglerJwtAuth `vanilla-gate`
  (`log` until browser logins show `[gate] allow ... (eaglercraft)`, then `enforce`) with
  `proxy-ips: ["172.22.0.10"]`.
- Mod pack: `python3 proxy/modpack/build_mrpack.py clients/java/mncoleman-26.3.mrpack`.
