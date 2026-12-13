#!/usr/bin/env bash
set -Eeuo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/turtlebot3" "$work/bin"
cd "$work/turtlebot3"
printf 'PACKAGE_VERSION=1.3.0\nBRINGUP_VERSION=1.2.0\n' > manifest.conf
printf 'PACKAGE_VERSION=0.0.1\nBRINGUP_VERSION=0.0.1\n' > .env
export PATH="$work/bin:$PATH" LOG="$work/log" LOADED="$work/loaded"
cat > "$work/bin/curl" <<'MOCK'
#!/usr/bin/env bash
set -eu
echo "$*" >> "$LOG"
[[ " $* " == *' --location '* && " $* " != *' --header '* ]]
[[ "$RESULT" != missing ]] || exit 22
echo "$RESULT" > "${@: -2:1}"
MOCK
cat > "$work/bin/docker" <<'MOCK'
#!/usr/bin/env bash
set -eu
echo "$*" >> "$LOG"
case "$1 $2" in
  'image inspect')
    if [[ "${@: -1}" == *:latest ]]; then echo linux/arm64
    else [[ -f "$LOADED" ]] && cat "$LOADED"; fi ;;
  'image load')
    case "$(< "${@: -1}")" in
      good) echo linux/arm64 > "$LOADED" ;;
      wrong-platform) echo linux/amd64 > "$LOADED" ;;
      wrong-tag) exit 0 ;;
      *) exit 1 ;;
    esac ;;
  'image save') echo 'image archive' ;;
  'compose --env-file') [[ "${FAIL_BUILD:-0}" == 0 ]] ;;
esac
MOCK
chmod +x "$work/bin/"*
builder="$root/bringup/scripts/build_image.sh"
for distro in jazzy humble; do
  export LOADED="$work/$distro-cache"
  archive="turtlebot3-bringup-$distro-docker-image-v1.2.0-arm64.tar.gz"
  image="turtlebot3-bringup-$distro:1.2.0-arm64"
  : > "$LOG"
  RESULT=good bash "$builder" "tb-ros-$distro"
  grep -Fq "https://github.com/rusty-vibess/mas_staff/releases/download/turtlebot3-v1.3.0/$archive" "$LOG"
  grep -Fxq "image tag $image turtlebot3-bringup-$distro:latest" "$LOG"
  if grep -Fq ' build ' "$LOG"; then exit 1; fi
  : > "$LOG"
  bash "$builder" "tb-ros-$distro"
  if grep -Eq 'https://| build ' "$LOG"; then exit 1; fi
  bash "$builder" "tb-ros-$distro" --export
  gzip -t "../tmp/image-exports/$archive"
  grep -Fxq "image save $image" "$LOG"
done

for result in missing corrupt wrong-platform wrong-tag; do
  : > "$LOG"
  LOADED="$work/cache-$result" RESULT="$result" bash "$builder" tb-ros-jazzy
  grep -Fxq 'compose --env-file .env -f bringup/docker-compose.yaml build tb-ros-jazzy' "$LOG"
  [[ "$(grep -c 'https://' "$LOG")" == 1 ]]
done
if LOADED="$work/absent" RESULT=missing FAIL_BUILD=1 bash "$builder" tb-ros-jazzy; then exit 1; fi
if bash "$builder" tb-ros- --export; then exit 1; fi
