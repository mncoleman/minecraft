#!/usr/bin/env bash
# Apply this project's settings to a fresh 26.x server.
#
#   bash scripts/configure.sh prepare
#       Run BEFORE the first start. Copies the BlueMap configs and the server
#       icon into data/. (BlueMap must not start with its default configs.)
#
#   bash scripts/configure.sh apply <panel-host>
#       Run AFTER the first start, with the server STOPPED (plugins can write
#       their configs on shutdown). <panel-host> is the panel host name, for
#       example minecraft.example.com. Edits the generated plugin configs.
#
#   bash scripts/configure.sh rcon
#       Run after `apply`, with the server running. Sets permissions and game
#       rules over RCON.
#
# All commands are safe to run again. Run them from the server26/ directory.
# Set DATA=<dir> to work on a different data directory (used for tests).
set -euo pipefail
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
cd "$(dirname "$0")/.."

DATA="${DATA:-$PWD/data}"
CONTAINER="${CONTAINER:-mc-eagler26}"
SUDO="${SUDO-sudo}"

# The game runs as uid 1001. Give it the files (skipped in tests: SUDO= as non-root).
own() { if [ -n "$SUDO" ] || [ "$(id -u)" = 0 ]; then $SUDO chown -R 1001:1001 "$@"; fi; }

case "${1:-}" in
prepare)
  $SUDO mkdir -p "$DATA/plugins/BlueMap/maps"
  for f in bluemap/*.conf; do
    if [ -e "$DATA/plugins/BlueMap/$(basename "$f")" ]; then
      echo "keep   plugins/BlueMap/$(basename "$f") (already there)"
    else
      $SUDO cp "$f" "$DATA/plugins/BlueMap/" && echo "copied plugins/BlueMap/$(basename "$f")"
    fi
  done
  [ -e "$DATA/server-icon.png" ] || $SUDO cp server-icon.png "$DATA/server-icon.png"
  own "$DATA"
  echo "Done. Start the server: docker compose up -d"
  ;;

apply)
  HOST="${2:?usage: configure.sh apply <panel-host>, for example minecraft.example.com}"
  if [ "${DATA}" = "$PWD/data" ] && docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "$CONTAINER"; then
    echo "Stop the server first: docker compose stop" >&2; exit 1
  fi
  for f in plugins/EaglercraftXServer/listener.yml plugins/EaglercraftXServer/settings.yml \
           plugins/EaglercraftXServer/pause_menu.yml config/paper-global.yml \
           plugins/Multiverse-Core/config.yml plugins/QualityArmory/config.yml; do
    $SUDO test -f "$DATA/$f" || { echo "Missing $DATA/$f. Start the server once first." >&2; exit 1; }
  done

  # Each edit sets one key to one value and keeps the line's indent. A key that
  # is not found exactly once stops the script, so a changed plugin is noticed.
  $SUDO python3 -I - "$DATA" "$HOST" <<'EOF'
import sys, os, re, glob
data, host = sys.argv[1], sys.argv[2]

def edit(rel, changes, multi=False):
    path = os.path.join(data, rel)
    lines = open(path, encoding="utf-8").read().split("\n")
    for key, old, new in changes:
        pat = re.compile(r"^(\s*)" + re.escape(key) + r":(\s.*)?$")
        hits = [i for i, l in enumerate(lines) if pat.match(l)
                and (old is None or l.split(":", 1)[1].strip() in (old, new))]
        if not multi and len(hits) != 1:
            sys.exit("%s: expected one '%s:' line, found %d" % (rel, key, len(hits)))
        for i in hits:
            indent = pat.match(lines[i]).group(1)
            lines[i] = "%s%s: %s" % (indent, key, new)
            # Drop a nested block under the key (QualityArmory's per-version pack list).
            while i + 1 < len(lines) and lines[i + 1].startswith(indent + "  ") and lines[i + 1].strip():
                del lines[i + 1]
    open(path, "w", encoding="utf-8").write("\n".join(lines))
    print("edited", rel)

E = "plugins/EaglercraftXServer/"
# The reverse proxy ends TLS and sends the real IP plus the forwarding secret.
edit(E + "listener.yml", [
    ("forward_ip", None, "true"),
    ("forward_ip_header", None, "'X-Forwarded-For'"),
    ("forward_secret", None, "true"),
    ("require_tls", None, "false"),
])
# Authentication events are necessary for EaglerJwtAuth. Voice chat is on.
edit(E + "settings.yml", [
    ("enable_authentication_events", None, "true"),
    ("enable_voice_service", None, "true"),
])
# Pause menu: "Server Info" opens the panel, "Discord" opens the map.
edit(E + "pause_menu.yml", [
    ("enable_custom_pause_menu", None, "true"),
    ("button_text", "'Server Info'", "'Panel'"),
    ("button_mode_open_new_tab", None, "true"),
    ("server_info_embed_url", None, "'https://%s/'" % host),
    ("button_mode_embed_file", None, "false"),
    ("button_text", "'Discord'", "'Map'"),
    ("button_url", None, "'https://%s/map'" % host),
    ("icon_background_pause", None, "''"),
    ("icon_background_all", None, "''"),
])
# Send chunks faster (default 75).
edit("config/paper-global.yml", [("player-max-chunk-send-rate", None, "150.0")])
# Do not force each world's game mode when a player changes world.
edit("plugins/Multiverse-Core/config.yml", [("enforce-gamemode", None, "false")])
# The server sends the gun pack (with its SHA-1), not QualityArmory. No shop
# (there is no economy plugin). Visible tracers.
edit("plugins/QualityArmory/config.yml", [
    ("useDefaultResourcepack", None, "false"),
    ("BulletTrailsSpacing", None, "0.3"),
    ("forceParticleRendering", None, "true"),
    ("enableShop", None, "false"),
    ("DefaultResourcepackOverride", None, "true"),
    ("DefaultResourcepack", None, "https://%s/26/packs/qualityarmory.zip" % host),
])
# REDSTONE particles do not exist on 26.x and show no trail. Use yellow DUST.
guns = sorted(glob.glob(os.path.join(data, "plugins/QualityArmory/newGuns/*.yml")))
for g in guns:
    rel = os.path.relpath(g, data)
    edit(rel, [
        ("bullet_particle", "REDSTONE", "DUST"),
        ("bullet_particleR", None, "1"),
        ("bullet_particleG", None, "0.85"),
        ("bullet_particleB", None, "0.1"),
    ], multi=True)
print("guns:", len(guns))
EOF
  # The reverse proxy sends this secret in X-Eagler-Secret. Make one if missing.
  if ! $SUDO test -s "$DATA/eagler_forwarding.secret"; then
    openssl rand -hex 24 | $SUDO tee "$DATA/eagler_forwarding.secret" >/dev/null
    echo "made eagler_forwarding.secret"
  fi
  own "$DATA/plugins" "$DATA/config" "$DATA/eagler_forwarding.secret"

  echo "Done. Start the server: docker compose up -d. Then run: bash scripts/configure.sh rcon"
  ;;

rcon)
  rcon() { echo "rcon: $*"; docker exec "$CONTAINER" rcon-cli "$@"; }
  # QualityArmory permissions default to op. Let all players shoot and craft.
  rcon lp group default permission set qualityarmory.default true
  rcon lp group default permission set qualityarmory.craftgun true
  # Game rules for the lobby world. Set the same rules in each new world.
  rcon execute in minecraft:overworld run gamerule keep_inventory true
  rcon execute in minecraft:overworld run gamerule players_sleeping_percentage 1
  echo "Done."
  ;;

*)
  awk 'NR>1 && /^set -euo/ {exit} NR>1 {sub(/^# ?/, ""); print}' "$SELF"
  exit 1
  ;;
esac
