#!/usr/bin/env bash
# Build Mythos (Allomancy + Lord of the Rings) for Paper 26.x (Java 25) in a
# throwaway Maven container against paper-api from repo.papermc.io, run the unit
# tests, then drop the jar into the 26 server's plugins folder.
# A server restart is needed to load a new jar.
#
#   bash mythos-plugin-26/build.sh               build, test, install
#   bash mythos-plugin-26/build.sh --no-install  build and test only (target/mythos.jar)
set -euo pipefail
cd "$(dirname "$0")"

OUT="../server26/data/plugins"

# Compile against the BetterModel jar the server runs (Shadewing's dragon model).
mkdir -p lib
BM=$(ls "$OUT"/bettermodel-*.jar 2>/dev/null | head -1 || true)
[ -n "$BM" ] && cp "$BM" lib/bettermodel.jar
[ -f lib/bettermodel.jar ] || { echo "Put the BetterModel jar in $OUT first"; exit 1; }

M2="$HOME/.m2-mc26"
mkdir -p "$M2"
docker run --rm -v "$PWD":/work -w /work -v "$M2":/root/.m2 \
  maven:3.9-eclipse-temurin-25 mvn -q -e clean package

if [ "${1:-}" = "--no-install" ]; then
  echo "Built -> $PWD/target/mythos.jar (not installed)"
  exit 0
fi

sudo mkdir -p "$OUT"
# Write a new file and rename it over the old one: a running server keeps reading
# its open copy (an in-place cp would change the jar under its class loader).
sudo cp target/mythos.jar "$OUT/.mythos.jar.new"
sudo chown 1001:1001 "$OUT/.mythos.jar.new"
sudo mv -f "$OUT/.mythos.jar.new" "$OUT/mythos.jar"
echo "Built -> $OUT/mythos.jar"
