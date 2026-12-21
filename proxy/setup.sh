#!/usr/bin/env bash
# Prepare proxy/data on the box: pinned jars (sha256-checked), config, mc-link build.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p data/plugins
fetch() { # sha256 file url
  if [ -f "$2" ] && echo "$1  $2" | sha256sum -c --quiet 2>/dev/null; then return; fi
  curl -fsSL -o "$2.tmp" "$3"; echo "$1  $2.tmp" | sha256sum -c --quiet; mv "$2.tmp" "$2"
}
fetch b42e65870c967e066c4ec464fcebfa115658facb676e0cce6077116b094e0b78 data/velocity.jar \
  https://fill-data.papermc.io/v1/objects/b42e65870c967e066c4ec464fcebfa115658facb676e0cce6077116b094e0b78/velocity-4.4.1-1.jar
fetch ce1efd10f96eac888749f424b2b349625368fcf501558e2667e707041e1871df data/plugins/Geyser-Velocity.jar \
  https://download.geysermc.org/v2/projects/geyser/versions/2.12.2/builds/1348/downloads/velocity
fetch 6f07bb5e0c7ba31c91cc24e7bbf83b1b6b48105fd23ac54f7b5190edd7720113 data/plugins/floodgate-velocity.jar \
  https://download.geysermc.org/v2/projects/floodgate/versions/2.2.5/builds/143/downloads/velocity
cp velocity.toml data/velocity.toml
[ -f data/forwarding.secret ] || head -c 24 /dev/urandom | base64 > data/forwarding.secret
# mc-link
M2="$HOME/.m2-mc-proxy"; mkdir -p "$M2"
docker run --rm -v "$PWD/plugin":/work -w /work -v "$M2":/root/.m2 maven:3.9-eclipse-temurin-25 mvn -q -e -DskipTests clean package
cp plugin/target/mc-link.jar data/plugins/mc-link.jar
sudo chown -R 1001:1001 data
echo "proxy ready"
