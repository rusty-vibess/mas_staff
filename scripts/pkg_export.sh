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

write_tar() {
  COPYFILE_DISABLE=1 tar --format=ustar --no-xattrs --no-acls "${tar_options[@]}" "$@"
}

check_blank_key() {
  awk '/^[[:space:]]*(export[[:space:]]+)?REMOTE_FILE_EXCHANGE_API_KEY[[:space:]]*=/ {
    sub(/^[^=]*=/, "")
    sub(/[[:space:]]+#.*$/, "")
    gsub(/^[[:space:]]+|[[:space:]]+$/, "")
    if ($0 != "" && $0 != "\"\"" && $0 != "\047\047") exit 1
  }' || {
    printf 'Error: the package must contain %s/%s with REMOTE_FILE_EXCHANGE_API_KEY blank.\n' "$name" "$config" >&2
    return 1
  }
}

if [[ ${1:-} == --copy-into && "$MODULE" == utils/* ]]; then
  write_tar -cf - -C "$parent" -- "$name" | tar -xf - -C "${2:?missing utility destination}"
  check_blank_key < "$2/$name/$config"
  exit 0
fi
mkdir -p tmp/pkg-exports
stage="$(mktemp -d "tmp/pkg-exports/.$name.XXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
temporary_archive="$stage/package.tar.gz"
scripts_dir=$(dirname -- "${BASH_SOURCE[0]}")
utils_setting='^[[:space:]]*(export[[:space:]]+)?PACKAGE_UTILS='
if [[ "$parent" == . ]] && { [[ -f "$MODULE/make/repo.mk" ]] || grep -Eq "$utils_setting" "$MODULE/$config"; }; then
  if [[ ${1:-} == --refresh-utils ]]; then
    python3 "$scripts_dir/bundle_utils.py" "$MODULE" "$stage" "$MODULE/utils"
    exit 0
  fi
  write_tar --exclude="$name/utils" --exclude="$name/make/repo.mk" -cf - -- "$name" | tar -xf - -C "$stage"
  python3 "$scripts_dir/bundle_utils.py" "$stage/$name" "$stage" "$stage/$name/utils"
  parent=$stage
elif [[ ${1:-} == --refresh-utils ]]; then
  printf 'Error: %s does not declare bundled utilities.\n' "$MODULE" >&2
  exit 1
fi
write_tar -czf "$temporary_archive" -C "$parent" -- "$name"
tar -xOzf "$temporary_archive" -- "$name/$config" | check_blank_key

mv -- "$temporary_archive" "$archive"
printf '\033[36m==>\033[0m Exported %s\n' "$archive"
