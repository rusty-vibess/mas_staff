#!/usr/bin/env bash
set -Eeuo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
export EXPORTER="$root/scripts/pkg_export.sh"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p bin turtlebot3 tmp/image-exports runner
export PATH="$work/bin:$PATH" GH_REPO=owner/repo RELEASE_TAG=turtlebot3-v1.3.0 RUNNER_TEMP="$work/runner"
export GITHUB_OUTPUT="$work/output" LOG="$work/log" INVENTORY="$work/releases" BLOB="$work/blob"
printf 'PACKAGE_VERSION=1.3.0\nBRINGUP_VERSION=1.2.0\n' > turtlebot3/.env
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
  'api -H') echo BRINGUP_VERSION=1.2.0 ;;
  'api repos/'*) echo commit ;;
  'release upload') test -s "$4" ;;
esac
MOCK
cat > bin/make <<'MOCK'
#!/usr/bin/env bash
set -eu
echo "$*" >> "$LOG"
case "$1" in
  pkg) MODULE=${2#MODULE=} bash "$EXPORTER" ;;
  export-image) echo built > "../tmp/image-exports/turtlebot3-bringup-$DISTRO-docker-image-v1.2.0-arm64.tar.gz" ;;
esac
MOCK
printf '#!/bin/bash\necho "$*" >> "$LOG"\n' > bin/docker
chmod +x bin/*
release() { bash "$root/scripts/package_release.sh" "$1"; }
record() {
  local tag=$1 prerelease=$2
  shift 2
  jq -n --arg tag "$tag" --argjson pre "$prerelease" --arg digest "$digest" \
    '{tag_name:$tag, draft:false, prerelease:$pre, assets:($ARGS.positional | map({name:.,state:"uploaded",size:20,digest:$digest}))}' --args "$@"
}
jazzy=turtlebot3-bringup-jazzy-docker-image-v1.2.0-arm64.tar.gz
humble=turtlebot3-bringup-humble-docker-image-v1.2.0-arm64.tar.gz
package="$RELEASE_TAG.tar.gz"
record "$RELEASE_TAG" false | jq -s . > "$INVENTORY"
release package
grep -Fxq "release upload $RELEASE_TAG tmp/pkg-exports/$package" "$LOG"
if RELEASE_TAG=turtlebot3-v1.4.0 release package; then exit 1; fi
for DISTRO in jazzy humble; do
  export DISTRO
  release image
  grep -Fq "build tb-ros-$DISTRO" "$LOG"
done

{ record "$RELEASE_TAG" false "$package"; record turtlebot3-v1.2.0 false "$jazzy" "$humble"; } | jq -s . > "$INVENTORY"
: > "$LOG"
for DISTRO in jazzy humble; do
  release image
  cmp "$BLOB" "$RUNNER_TEMP/turtlebot3-bringup-$DISTRO-docker-image-v1.2.0-arm64.tar.gz"
done
if grep -Fq ' build ' "$LOG"; then exit 1; fi
if FAIL_LOOKUP=1 release image || FAIL_COPY=1 release image; then exit 1; fi
printf altered >> "$BLOB"
if release image; then exit 1; fi
if release latest; then exit 1; fi
if grep -Fq 'git/refs/tags/' "$LOG"; then exit 1; fi

complete() { record "$RELEASE_TAG" "$1" "$package" "$jazzy" "$humble"; }
complete true | jq -s . > "$INVENTORY"
: > "$LOG"
release package
release image
release latest
if grep -Eq 'release (upload|create)| build ' "$LOG"; then exit 1; fi
# a newer incomplete release cannot block the completed stable one
{ complete false; record turtlebot3-v2.0.0 false turtlebot3-v2.0.0.tar.gz "$jazzy"; } | jq -s . > "$INVENTORY"
release latest
grep -Fq 'git/refs/tags/turtlebot3-latest' "$LOG"
: > "$LOG"
{ complete false; record turtlebot3-v2.0.0 false turtlebot3-v2.0.0.tar.gz "$jazzy" "$humble"; } | jq -s . > "$INVENTORY"
release latest
if grep -Fq 'git/refs/tags/' "$LOG"; then exit 1; fi
record other-v3.0.0 false other-v3.0.0.tar.gz | jq -s . > "$INVENTORY"
RELEASE_TAG=other-v3.0.0 release latest
grep -Fq 'git/refs/tags/other-latest' "$LOG"

mkdir -p utils/one utils/two
echo PACKAGE_VERSION=1.0.0 > utils/one/.env.example
echo PACKAGE_VERSION=2.3.4 > utils/two/.env.example
echo 'ZENOH_TARGETS=private' > utils/two/.env
first=util-one-1.0.0.tar.gz
second=util-two-2.3.4.tar.gz
printf 'PACKAGE_UTILS="one, two"\n' >> turtlebot3/.env
record "$RELEASE_TAG" false | jq -s . > "$INVENTORY"
release package
for util in one two; do
  tar -xOzf "tmp/pkg-exports/$package" "turtlebot3/utils/$util/.env.example" | cmp - "utils/$util/.env.example"
done
for RELEASE_TAG in turtlebot3-v1.3.0 one-v1.0.0 v2.0.0-rc.1; do
  record "$RELEASE_TAG" true "$package" | jq -s . > "$INVENTORY"
  : > "$LOG"
  release package
  if [[ "$RELEASE_TAG" != turtlebot3-* ]]; then
    [[ "$(tail -1 "$GITHUB_OUTPUT")" == module= ]]
  fi
  for archive in "$first" "$second"; do
    grep -Fq "release upload $RELEASE_TAG tmp/pkg-exports/$archive" "$LOG"
  done
  record "$RELEASE_TAG" true "$first" "$package" | jq -s . > "$INVENTORY"
  : > "$LOG"
  release package
  grep -Fq "release upload $RELEASE_TAG tmp/pkg-exports/$second" "$LOG"
  if grep -Fq "$first" "$LOG"; then exit 1; fi
  tar -xOzf "tmp/pkg-exports/$second" two/.env.example | grep -Fxq PACKAGE_VERSION=2.3.4
  if tar -tzf "tmp/pkg-exports/$second" | grep -Fxq two/.env; then exit 1; fi
  record "$RELEASE_TAG" true "$first" "$second" "$package" | jq -s . > "$INVENTORY"
  : > "$LOG"
  release package
  if grep -Fq 'release upload' "$LOG"; then exit 1; fi
done
