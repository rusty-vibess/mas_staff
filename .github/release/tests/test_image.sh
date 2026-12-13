#!/usr/bin/env bash
set -Eeuo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p bin turtlebot3 tmp/image-exports runner
export PATH="$work/bin:$PATH" GH_REPO=owner/repo RELEASE_TAG=turtlebot3-v1.3.0 RUNNER_TEMP="$work/runner"
export LOG="$work/log" INVENTORY="$work/releases" BLOB="$work/blob"
printf 'PACKAGE_VERSION=1.3.0\nBRINGUP_VERSION=1.2.0\n' > turtlebot3/manifest.conf
printf 'existing image bytes' > "$BLOB"
digest="sha256:$(sha256sum "$BLOB" | cut -d' ' -f1)"
cat > bin/gh <<'MOCK'
#!/usr/bin/env bash
set -eu
echo "$*" >> "$LOG"
case "$1 $2" in
  'api --paginate') [[ "${FAIL_LOOKUP:-0}" == 0 ]] && cat "$INVENTORY" ;;
  'release download')
    [[ "${FAIL_COPY:-0}" == 0 ]] || exit 1
    cp "$BLOB" "$7/$5" ;;
  'release upload') test -s "$4" ;;
esac
MOCK
cat > bin/make <<'MOCK'
#!/usr/bin/env bash
set -eu
echo built > "../tmp/image-exports/turtlebot3-bringup-$DISTRO-docker-image-v1.2.0-arm64.tar.gz"
MOCK
printf '#!/bin/bash\necho "$*" >> "$LOG"\n' > bin/docker
chmod +x bin/*
image() { bash "$root/.github/release/image.sh"; }

for DISTRO in jazzy humble; do
  export DISTRO
  archive="turtlebot3-bringup-$DISTRO-docker-image-v1.2.0-arm64.tar.gz"
  : > "$INVENTORY"
  image
  grep -Fq "build tb-ros-$DISTRO" "$LOG"
  : > "$LOG"
  printf 'turtlebot3-v1.2.0\tuploaded\t%s\n' "$digest" > "$INVENTORY"
  image
  cmp "$BLOB" "$RUNNER_TEMP/$archive"
  grep -Fq "release upload $RELEASE_TAG $RUNNER_TEMP/$archive" "$LOG"
  if grep -Fq ' build ' "$LOG"; then exit 1; fi
  printf '%s\tuploaded\t%s\n' "$RELEASE_TAG" "$digest" >> "$INVENTORY"
  : > "$LOG"
  image
  if grep -Fq 'release ' "$LOG"; then exit 1; fi
done

printf 'turtlebot3-v1.2.0\tuploaded\t%s\n' "$digest" > "$INVENTORY"
if FAIL_LOOKUP=1 image || FAIL_COPY=1 image; then exit 1; fi
printf altered >> "$BLOB"
if image; then exit 1; fi
