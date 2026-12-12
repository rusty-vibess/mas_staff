#!/usr/bin/env bash
set -Eeuo pipefail

if [[ -z "${MODULE:-}" ]]; then
  printf 'Error: set MODULE to a package directory (e.g. turtlebot3 or utils/RMW_zenoh).\n' >&2
  exit 1
fi

if [[ ! "$MODULE" =~ ^(utils/)?[a-zA-Z0-9_-]+$ || "$MODULE" == scripts || "$MODULE" == tmp || "$MODULE" == docs || "$MODULE" == utils || ! -d "$MODULE" || -L "$MODULE" ]]; then
  printf "Error: '%s' is not an exportable package directory.\n" "$MODULE" >&2
  exit 1
fi

name=${MODULE##*/}
parent=.
config=.env
stem="$name-v"
tar_options=(--exclude=.DS_Store --exclude='._*' --exclude=__MACOSX --exclude=__pycache__ --exclude=.pytest_cache --exclude='*.pyc')
if [[ "$MODULE" == utils/* ]]; then
  [[ ! -L utils ]] || { echo 'Cannot export from a symlinked utils directory.' >&2; exit 1; }
  parent=utils
  config=.env.example
  stem="util-$name-"
  tar_options+=(--exclude=.env)
fi
if [[ ! -f "$MODULE/$config" || -L "$MODULE/$config" ]]; then
  printf 'Error: %s/%s must be a regular file defining PACKAGE_VERSION.\n' "$MODULE" "$config" >&2
  exit 1
fi
version="$(awk -F= '$1 == "PACKAGE_VERSION" { print $2 }' "$MODULE/$config")"
if [[ ! "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  printf 'Error: invalid or missing PACKAGE_VERSION in %s/%s.\n' "$MODULE" "$config" >&2
  exit 1
fi

archive="tmp/pkg-exports/$stem$version.tar.gz"
if [[ ${1:-} == --archive-name ]]; then
  printf '%s\n' "${archive##*/}"
  exit 0
fi
mkdir -p tmp/pkg-exports
stage="$(mktemp -d "tmp/pkg-exports/.$name.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
temporary_archive="$stage/package.tar.gz"
if [[ "$MODULE" == turtlebot3 ]]; then
  cp -RP "$MODULE" "$stage/"
  cp utils/RMW_zenoh/scripts/zenoh_router.sh "$stage/router"
  mv -f "$stage/router" "$stage/$MODULE/bringup/scripts/zenoh_router.sh"
  parent=$stage
fi
COPYFILE_DISABLE=1 tar --format=ustar --no-xattrs --no-acls "${tar_options[@]}" -czf "$temporary_archive" -C "$parent" -- "$name"

if ! tar -xOzf "$temporary_archive" -- "$name/$config" | awk '
  /^[[:space:]]*(export[[:space:]]+)?REMOTE_FILE_EXCHANGE_API_KEY[[:space:]]*=/ {
    sub(/^[^=]*=/, "")
    sub(/[[:space:]]+#.*$/, "")
    gsub(/^[[:space:]]+|[[:space:]]+$/, "")
    if ($0 != "" && $0 != "\"\"" && $0 != "\047\047") exit 1
  }
'; then
  printf 'Error: the package must contain %s/%s with REMOTE_FILE_EXCHANGE_API_KEY blank.\n' "$name" "$config" >&2
  exit 1
fi

mv -- "$temporary_archive" "$archive"
printf '\033[36m==>\033[0m Exported %s\n' "$archive"
