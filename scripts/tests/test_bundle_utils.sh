#!/usr/bin/env bash
set -Eeuo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
repo="$work/source checkout"
mkdir -p "$repo/scripts" "$repo/turtlebot3/bringup/scripts" "$repo/utils/second" "$work/bin" "$work/standalone"
cd "$repo"
cp "$root"/scripts/{pkg_export.sh,bundle_utils.py} scripts/
cp "$root/Makefile" .
cp "$root/turtlebot3/Makefile" turtlebot3/
cp -R "$root/turtlebot3/make" turtlebot3/
cp -R "$root/utils/RMW_zenoh" utils/
printf 'PACKAGE_VERSION=1.2.3\nPACKAGE_UTILS="RMW_zenoh, second"\n' > turtlebot3/.env
printf 'PACKAGE_VERSION=2.0.1\n' > utils/second/.env.example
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
  printf 'PACKAGE_VERSION=1.2.3\nPACKAGE_UTILS="%s"\n' "$declaration" > turtlebot3/.env
  if make -C turtlebot3 bundle-utils || make pkg MODULE=turtlebot3; then exit 1; fi
  cmp "$archive" "$work/saved.tar.gz"
  grep -Fxq updated turtlebot3/utils/second/content
done

printf 'PACKAGE_VERSION=1.2.3\nPACKAGE_UTILS=""\n' > turtlebot3/.env
make -C turtlebot3 bundle-utils
[[ -d turtlebot3/utils && ! -e turtlebot3/utils/RMW_zenoh && ! -e turtlebot3/utils/second ]]
mkdir -p unrelated/utils
echo PACKAGE_VERSION=1.0.0 > unrelated/.env
touch unrelated/utils/owned
if MODULE=unrelated bash scripts/pkg_export.sh --refresh-utils; then exit 1; fi
[[ -f unrelated/utils/owned ]]
echo 'Checkout refresh and standalone utility bundle checks passed.'
