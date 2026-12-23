#!/bin/sh
# Build (and optionally flash) the IN-18 clock firmware with arduino-cli (esp32 core 3.x).
#   sh firmware/IN18Clock/build.sh [VERSION_DIR] [PORT]
#   PORT, e.g. COM5 or /dev/ttyACM0: also uploads.
#   VERSION_DIR: take the wiring table from VERSION_DIR/firmware/display_map.h (another board version, path relative
#   to the repo root or absolute). Without it the display_map.h next to the sketch is used (KiCadPro10 board).
set -e
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VER=""; PORT=""
for a in "$@"; do
  case "$a" in COM*|/dev/*) PORT="$a" ;; /*|?:*) VER="$a" ;; *) VER="$ROOT/$a" ;; esac
done
cd "$(dirname "$0")"
if [ -n "$VER" ]; then cp "$VER/firmware/display_map.h" display_map.h; fi   # cathode / bit map of exactly that PCB
FQBN="esp32:esp32:esp32c3:CDCOnBoot=cdc,PartitionScheme=min_spiffs"   # two 1.9 MB app slots (OTA)
arduino-cli compile --fqbn "$FQBN" --output-dir build .
if [ -n "$PORT" ]; then
  arduino-cli upload --fqbn "$FQBN" -p "$PORT" --input-dir build .
fi
