#!/usr/bin/env bash
set -Eeuo pipefail

version_pattern='[0-9]+\.[0-9]+\.[0-9]+'
module=
if [[ "$RELEASE_TAG" =~ ^([a-zA-Z0-9_-]+)-v($version_pattern)$ ]]; then
  module=${BASH_REMATCH[1]}
elif [[ ! "$RELEASE_TAG" =~ ^([a-zA-Z0-9_-]+-)?v?$version_pattern([-+][a-zA-Z0-9.+-]+)?$ ]]; then
  exit 0
fi
package_archive="$RELEASE_TAG.tar.gz"
repo="repos/$GH_REPO"
if [[ "$module" == turtlebot3 ]]; then
  source turtlebot3/.env
  [[ "$RELEASE_TAG" == "turtlebot3-v$PACKAGE_VERSION" && "$BRINGUP_VERSION" =~ ^$version_pattern$ ]] || {
    echo 'Release tag or bringup version does not match the package configuration.' >&2
    exit 1
  }
fi

# distinguish failed API requests from empty search results
releases=$(gh api --paginate "$repo/releases?per_page=100" | jq -se 'add | map(select(.draft == false))')
assets=$(jq -er --arg tag "$RELEASE_TAG" 'first(.[] | select(.tag_name == $tag)) | .assets | map(select(.state == "uploaded" and .size > 0))' <<< "$releases")

has_asset() {
  jq -e --arg name "$1" 'any(.[]; .name == $name)' <<< "$assets" > /dev/null
}

image_archive() {
  printf 'turtlebot3-bringup-%s-docker-image-v%s-arm64.tar.gz' "$1" "$2"
}

prepare_package() {
  local util archive
  if [[ "$module" == turtlebot3 ]] && ! has_asset "$package_archive"; then
    make pkg MODULE=turtlebot3
    gh release upload "$RELEASE_TAG" "tmp/pkg-exports/$package_archive"
  fi
  for util in utils/*; do
    [[ -d "$util" ]] || continue
    archive=$(MODULE="$util" bash "$(dirname "${BASH_SOURCE[0]}")/pkg_export.sh" --archive-name)
    if ! has_asset "$archive"; then
      make pkg MODULE="$util"
      gh release upload "$RELEASE_TAG" "tmp/pkg-exports/$archive" --clobber
    fi
  done
  # only primary packages have a latest alias
  if [[ "$module" != turtlebot3 ]] && ! has_asset "$package_archive"; then module=; fi
  echo "module=$module" >> "$GITHUB_OUTPUT"
}

publish_image() {
  local archive source tag digest file checksum
  archive=$(image_archive "$DISTRO" "$BRINGUP_VERSION")
  if has_asset "$archive"; then return 0; fi
  source=$(jq -r --arg name "$archive" '
    first(.[] | select(.tag_name | test("^turtlebot3-v[0-9]+\\.[0-9]+\\.[0-9]+$")) |
      .tag_name as $tag | .assets[] | select(.name == $name) |
      [$tag, .digest, .state] | @tsv)' <<< "$releases")
  if [[ -n "$source" ]]; then
    local state
    IFS=$'\t' read -r tag digest state <<< "$source"
    [[ "$state" == uploaded && "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || {
      echo "Cannot verify existing asset $archive from $tag" >&2
      return 1
    }
    gh release download "$tag" --pattern "$archive" --dir "$RUNNER_TEMP" || return 1
    file="$RUNNER_TEMP/$archive"
    checksum=$(sha256sum "$file")
    [[ "sha256:${checksum%% *}" == "$digest" ]] || { echo "SHA-256 mismatch for $archive" >&2; return 1; }
  else
    (cd turtlebot3 && docker compose --env-file .env -f bringup/docker-compose.yaml build "tb-ros-$DISTRO" && make export-image DISTRO="$DISTRO")
    file="tmp/image-exports/$archive"
  fi
  gh release upload "$RELEASE_TAG" "$file"
}

promote_latest() {
  local alias="$module-latest" stable tag versions env_file bringup commit package_digest alias_digest
  if [[ "$module" == turtlebot3 ]]; then
    has_asset "$package_archive" || { echo "Missing $package_archive" >&2; return 1; }
    has_asset "$(image_archive jazzy "$BRINGUP_VERSION")" && has_asset "$(image_archive humble "$BRINGUP_VERSION")" || {
      echo "Incomplete release $RELEASE_TAG" >&2
      return 1
    }
  fi
  stable=$(jq -r --arg tag "$RELEASE_TAG" '.[] | select(.tag_name == $tag) | .prerelease == false' <<< "$releases")
  [[ "$stable" == true ]] || return 0

  package_digest=$(jq -r --arg name "$package_archive" '.[] | select(.name == $name) | .digest' <<< "$assets")
  versions=$(jq -r --arg pattern "^$module-v($version_pattern)$" '.[] | select(.prerelease == false) | .tag_name | select(test($pattern))' <<< "$releases" | sort -Vr)
  while IFS= read -r tag; do
    [[ "$tag" != "$RELEASE_TAG" ]] || break
    # other packages retain their highest stable version rule
    [[ "$module" == turtlebot3 ]] || return 0
    assets=$(jq -c --arg tag "$tag" '.[] | select(.tag_name == $tag) | .assets | map(select(.state == "uploaded" and .size > 0))' <<< "$releases")
    has_asset "$tag.tar.gz" || continue
    env_file=$(gh api -H 'Accept: application/vnd.github.raw+json' "$repo/contents/turtlebot3/.env?ref=$tag")
    bringup=$(awk -F= '$1=="BRINGUP_VERSION" {print $2}' <<< "$env_file")
    if has_asset "$(image_archive jazzy "$bringup")" && has_asset "$(image_archive humble "$bringup")"; then return 0; fi
  done <<< "$versions"

  commit=$(gh api "$repo/commits/$RELEASE_TAG" --jq .sha)
  if ! jq -e --arg tag "$alias" 'any(.[]; .tag_name == $tag)' <<< "$releases" > /dev/null; then
    gh release create "$alias" --target "$commit" --title "$module latest ($RELEASE_TAG)" --notes "$RELEASE_TAG" --latest=false
  fi
  alias_digest=$(jq -r --arg alias "$alias" '.[] | select(.tag_name == $alias) | .assets[] |
    select(.name == ($alias + ".tar.gz") and .state == "uploaded") | .digest' <<< "$releases")
  if [[ ! "$package_digest" =~ ^sha256:[0-9a-f]{64}$ || "$alias_digest" != "$package_digest" ]]; then
    gh release download "$RELEASE_TAG" --pattern "$package_archive" --dir "$RUNNER_TEMP"
    mv "$RUNNER_TEMP/$package_archive" "$RUNNER_TEMP/$alias.tar.gz"
    gh release upload "$alias" "$RUNNER_TEMP/$alias.tar.gz" --clobber
  fi
  gh api --method PATCH "$repo/git/refs/tags/$alias" -f sha="$commit" -F force=true > /dev/null
  gh release edit "$alias" --title "$module latest ($RELEASE_TAG)" --notes "Current $module package: [$RELEASE_TAG](https://github.com/$GH_REPO/releases/tag/$RELEASE_TAG)." --latest=false
}

case "$1" in
  package) prepare_package ;;
  image) publish_image ;;
  latest) promote_latest ;;
  *) exit 2 ;;
esac
