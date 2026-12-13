#!/usr/bin/env bash
set -Eeuo pipefail

service="${1:-}"
case "$service" in
  tb-ros-jazzy|tb-ros-humble) image="turtlebot3-bringup-${service#tb-ros-}:latest" ;;
  *) printf 'Choose DISTRO=jazzy or DISTRO=humble.\n' >&2; exit 1 ;;
esac
source ./manifest.conf

is_pi_image() {
  local platform
  platform="$(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$1" 2>/dev/null)" &&
    [[ "$platform" == linux/arm64 ]]
}

export_image() (
  if ! is_pi_image "$image"; then
    printf 'Expected a local linux/arm64 image for %s.\n' "$image" >&2
    exit 1
  fi
  output_dir=../tmp/image-exports
  mkdir -p -- "$output_dir"
  temporary_archive="$(mktemp "$output_dir/.$archive.XXXXXX")"
  trap 'rm -f -- "$temporary_archive"' EXIT
  docker image tag "$image" "$versioned_image"
  docker image save "$versioned_image" | gzip > "$temporary_archive"
  mv -- "$temporary_archive" "$output_dir/$archive"
  printf 'Exported %s\n' "$output_dir/$archive"
)

load_archive() {
  docker image load --platform linux/arm64 --input "$work_dir/$archive" &&
    is_pi_image "$versioned_image" && docker image tag "$versioned_image" "$image"
}

fetch_github_image() (
  work_dir="$(mktemp -d /tmp/turtlebot-image.XXXXXX)" || return 1
  trap 'rm -rf -- "$work_dir"' EXIT
  url="https://github.com/rusty-vibess/mas_staff/releases/download/turtlebot3-v$PACKAGE_VERSION/$archive"
  printf 'Downloading %s from GitHub Releases.\n' "$archive"
  curl --disable --proto '=https' --proto-redir '=https' --location --fail --show-error \
    --connect-timeout 10 --speed-limit 1024 --speed-time 30 --output "$work_dir/$archive" "$url" &&
    load_archive
)

version_pattern='^[0-9]+\.[0-9]+\.[0-9]+$'
if [[ "${BRINGUP_VERSION:-}" =~ $version_pattern ]]; then
  versioned_image="${image%:*}:${BRINGUP_VERSION}-arm64"
  archive="${image%:*}-docker-image-v${BRINGUP_VERSION}-arm64.tar.gz"
  if [[ "${2:-}" == --export ]]; then
    export_image
    exit
  fi

  if is_pi_image "$versioned_image" && docker image tag "$versioned_image" "$image"; then
    printf 'Using local image %s\n' "$versioned_image"
    exit 0
  fi
  if [[ "${PACKAGE_VERSION:-}" =~ $version_pattern ]] && fetch_github_image; then
    printf 'Loaded %s from GitHub Releases.\n' "$archive"
    exit 0
  fi
  printf 'GitHub release image unavailable.\n' >&2
elif [[ "${2:-}" == --export ]]; then
  printf 'Set a valid BRINGUP_VERSION in manifest.conf to export images.\n' >&2
  exit 1
fi

printf 'Building %s locally.\n' "$service"
docker compose --env-file .env -f bringup/docker-compose.yaml build "$service"
if [[ "${BRINGUP_VERSION:-}" =~ $version_pattern ]] && is_pi_image "$image"; then
  docker image tag "$image" "$versioned_image"
fi
# avoid image bloat by pruning via container LABEL
docker image prune --force --filter 'label=uk.ac.ucl.mas-staff.package=turtlebot3'
