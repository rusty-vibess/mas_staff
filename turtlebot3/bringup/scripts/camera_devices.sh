#!/usr/bin/env bash

# libcamera reports the media pair for this boot on stderr
if ! probe=$(LIBCAMERA_LOG_LEVELS=RPI:INFO rpicam-hello --nopreview --timeout 1000 2>&1); then
  printf 'Camera discovery failed (rpicam-hello): %s\n' "$probe" >&2
  exit 1
fi

registration='Registered camera [^[:space:]]+ to Unicam device (/dev/media[0-9]+) and ISP device (/dev/media[0-9]+)([[:space:]]|$)'
if [[ ! $probe =~ $registration ]]; then
  printf 'Camera discovery failed: rpicam-hello did not report a Unicam and ISP media pair.\n' >&2
  exit 1
fi

devices=(
  '${CAMERA_DEVICE:-/dev/video0}'
  "${BASH_REMATCH[1]}"
  "${BASH_REMATCH[2]}"
  /dev/dma_heap
)

# The Pi 4 kernel exposes the sensor, ISP and encoder names through V4L2 sysfs.
for node in /sys/class/video4linux/*; do
  [[ -r "$node/name" ]] && IFS= read -r name < "$node/name" || continue
  case "$name" in
    'imx219 '*|bcm2835-isp-*|bcm2835-codec-encode)
      devices+=("/dev/${node##*/}")
      ;;
  esac
done

device_list=$(printf '"%s",' "${devices[@]}")
printf '{"services":{"tb-ros-humble":{"devices":[%s]},"tb-ros-jazzy":{"devices":[%s]}}}\n' \
  "${device_list%,}" "${device_list%,}"
