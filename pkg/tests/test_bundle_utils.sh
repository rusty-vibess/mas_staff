#!/usr/bin/env bash
set -Eeuo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
repo="$work/source checkout"
mkdir -p "$repo/turtlebot3/bringup/scripts" "$repo/utils/second" "$work/bin" "$work/standalone"
cd "$repo"
cp -R "$root/pkg" .
cp "$root/Makefile" .
cp "$root/turtlebot3/Makefile" turtlebot3/
cp -R "$root/turtlebot3/make" turtlebot3/
cp -R "$root/utils/RMW_zenoh" utils/
printf 'PACKAGE_NAME=RMW_zenoh\nPACKAGE_VERSION=1.0.0\n' > utils/RMW_zenoh/manifest.conf
declare_utils() {
  printf 'PACKAGE_NAME=turtlebot3\nPACKAGE_VERSION=1.2.3\nPACKAGE_UTILS="%s"\nBOOTSTRAP_VERSION=1.0.3\nBRINGUP_VERSION=1.4.0\n' "$1" > turtlebot3/manifest.conf
}
declare_utils 'RMW_zenoh, second'
printf 'PACKAGE_NAME=second\nPACKAGE_VERSION=2.0.1\n' > utils/second/manifest.conf
touch turtlebot3/.env utils/second/.env.example
echo private > utils/second/.env
echo original > utils/second/content
echo stale > utils/second/old
archive=tmp/pkg-exports/turtlebot3-v1.2.3.tar.gz

# exercise the real bringup targets without starting hardware
export USE_CAMERA=false
printf 'exit 0\n' > turtlebot3/bringup/scripts/build_image.sh
cat > "$work/bin/docker" <<'SH'
#!/usr/bin/env bash
set -eu
case " $* " in
  *' run '*) bash utils/RMW_zenoh/scripts/zenoh_router.sh true ;;
esac
SH
chmod +x "$work/bin/docker"
export PATH="$work/bin:$PATH"
make -C turtlebot3 tb-humble
cmp utils/second/content turtlebot3/utils/second/content
[[ ! -e turtlebot3/utils/second/.env ]]

echo updated > utils/second/content
mv utils/second/old utils/second/new
make -C turtlebot3 tb-jazzy
cmp utils/second/content turtlebot3/utils/second/content
[[ -f turtlebot3/utils/second/new && ! -e turtlebot3/utils/second/old ]]

# release builds must use the sources even if the checkout copy is stale
echo release > utils/second/content
make pkg MODULE=turtlebot3
tar -xzf "$archive" -C "$work/standalone"
pkg="$work/standalone/turtlebot3"
[[ ! -e "$pkg/make/repo.mk" && ! -e "$pkg/utils/second/.env" ]]
cmp "$pkg/utils/second/content" utils/second/content
make pkg MODULE=utils/RMW_zenoh
tar -xzf tmp/pkg-exports/util-RMW_zenoh-1.0.0.tar.gz -C "$work/standalone"
diff -r "$work/standalone/RMW_zenoh" "$pkg/utils/RMW_zenoh"
make -C "$pkg" tb-jazzy
make -C "$pkg" tb-humble

# a broken declaration must preserve the last usable copy and archive
cp "$archive" "$work/saved.tar.gz"
for declaration in 'RMW_zenoh, missing' '../second' 'RMW_zenoh,,second'; do
  declare_utils "$declaration"
  if make -C turtlebot3 bundle-utils || make pkg MODULE=turtlebot3; then exit 1; fi
  cmp "$archive" "$work/saved.tar.gz"
  grep -Fxq updated turtlebot3/utils/second/content
done

declare_utils ''
make -C turtlebot3 bundle-utils
[[ -d turtlebot3/utils && ! -e turtlebot3/utils/RMW_zenoh && ! -e turtlebot3/utils/second ]]
mkdir -p unrelated/utils
printf 'PACKAGE_NAME=unrelated\nPACKAGE_VERSION=1.0.0\n' > unrelated/manifest.conf
touch unrelated/utils/owned
if MODULE=unrelated python3 -m pkg.export --refresh-utils; then exit 1; fi
[[ -f unrelated/utils/owned ]]
echo 'Checkout refresh and standalone utility bundle checks passed.'
