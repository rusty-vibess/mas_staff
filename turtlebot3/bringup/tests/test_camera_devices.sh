#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."

rpicam-hello() {
  [[ "$*" == '--nopreview --timeout 1000' ]] || return 1
  printf '%s\n' "$PROBE_LOG" >&2
  return "${PROBE_STATUS:-0}"
}
export -f rpicam-hello

# render the same Compose command used to start a robot, without starting containers
compose_config() {
  make --no-print-directory -f - config <<'MAKE'
include make/hardware.mk
config: SHELL := /bin/bash
config:
	@$(COMPOSE_WITH_HARDWARE) config --format json
MAKE
}

export USE_CAMERA= USE_OPENCR
export CAMERA_UNICAM_MEDIA_DEVICE=/dev/media99 CAMERA_ISP_MEDIA_DEVICE=/dev/media98
for boot in '12 3 false' '3 12 true'; do
  read -r unicam isp USE_OPENCR <<< "$boot"
  export PROBE_LOG="Registered camera /base/imx219@10 to Unicam device /dev/media$unicam and ISP device /dev/media$isp"
  config=$(compose_config)
  python3 -c '
import json, sys
for service in json.load(sys.stdin)["services"].values():
    assert service["environment"]["USE_CAMERA"] == "true"
    media = [d["source"] for d in service["devices"] if d["source"].startswith("/dev/media")]
    assert media == sys.argv[1:], media
' "/dev/media$unicam" "/dev/media$isp" <<< "$config"
done

export PROBE_LOG='No cameras available'
for PROBE_STATUS in 0 1; do
  export PROBE_STATUS
  if output=$(compose_config 2>&1); then
    echo "Bringup accepted a missing media pair" >&2
    exit 1
  fi
  [[ "$output" == *'Camera discovery failed'* ]]
done
USE_CAMERA=false compose_config >/dev/null
