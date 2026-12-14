#!/usr/bin/env bash
set -Eeuo pipefail

source turtlebot3/manifest.conf
[[ "$DISTRO" == humble || "$DISTRO" == jazzy ]]
[[ "$RELEASE_TAG" == "turtlebot3-v$PACKAGE_VERSION" && "$BRINGUP_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
archive="turtlebot3-bringup-$DISTRO-docker-image-v$BRINGUP_VERSION-arm64.tar.gz"

# list only matching image assets, including those uploaded by an earlier attempt
images=$(gh api --paginate "repos/$GH_REPO/releases?per_page=100" --jq "
  .[] | select(.draft == false and (.tag_name | test(\"^turtlebot3-v[0-9]+[.][0-9]+[.][0-9]+$\"))) |
  .tag_name as \$tag | .assets[] | select(.name == \"$archive\" and .size > 0) |
  [\$tag, .state, .digest] | @tsv")
if grep -Fq "$RELEASE_TAG"$'\tuploaded\t' <<< "$images"; then exit 0; fi

if [[ -n "$images" ]]; then
  IFS=$'\t' read -r tag state digest <<< "$images"
  [[ "$state" == uploaded && "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || {
    echo "Cannot verify existing asset $archive from $tag" >&2
    exit 1
  }
  gh release download "$tag" --pattern "$archive" --dir "$RUNNER_TEMP"
  file="$RUNNER_TEMP/$archive"
  checksum=$(sha256sum "$file")
  [[ "sha256:${checksum%% *}" == "$digest" ]] || { echo "SHA-256 mismatch for $archive" >&2; exit 1; }
else
  (
    cd turtlebot3
    docker compose --env-file .env -f bringup/docker-compose.yaml build "tb-ros-$DISTRO"
    make export-image DISTRO="$DISTRO"
  )
  file="tmp/image-exports/$archive"
fi
gh release upload "$RELEASE_TAG" "$file"
