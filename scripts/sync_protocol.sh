#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="$ROOT_DIR/custom_components/junteks_kg_f"
DST_DIR="$ROOT_DIR/mqtt_bridge/junteks_kg_f_mqtt"
FILES=("const.py" "protocol.py")

if [[ "${1:-}" == "--check" ]]; then
  for f in "${FILES[@]}"; do
    if ! diff -u "$SRC_DIR/$f" "$DST_DIR/$f"; then
      echo "ERROR: $f differs between custom_components and mqtt_bridge!"
      echo "Run ./scripts/sync_protocol.sh to sync."
      exit 1
    fi
  done
  echo "OK: const.py and protocol.py are in sync."
  exit 0
fi

for f in "${FILES[@]}"; do
  cp "$SRC_DIR/$f" "$DST_DIR/$f"
  echo "Synced $f -> mqtt_bridge/junteks_kg_f_mqtt/$f"
done
