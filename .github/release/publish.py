"""Publish versioned archives and advance the stable download and catalogue."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from pkg.catalogue import Catalogue, newer, read_catalogue, validate
from pkg.export import EXPORTS, archive_name, export
from pkg.manifest import VERSION, read_manifest


STABLE = "turtlebot3-latest"
CATALOGUE = "releases.json"


def gh(*args: str) -> str:
    return subprocess.check_output(["gh", *args], text=True).strip()


def assets(release: dict) -> dict:
    return {item["name"]: item for item in release.get("assets", [])
            if item["state"] == "uploaded" and item["size"] > 0}


def download(tag: str, asset: dict) -> Path:
    directory = Path(os.environ["RUNNER_TEMP"])
    gh("release", "download", tag, "--pattern", asset["name"], "--dir", str(directory))
    path = directory / asset["name"]
    if "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() != asset["digest"]:
        raise ValueError(f"SHA-256 mismatch for {path.name}")

    return path


def prepare(tag: str, paths: list[Path], uploaded: dict) -> None:
    for source in paths:
        if archive_name(source) not in uploaded:
            gh("release", "upload", tag, str(export(source, EXPORTS)), "--clobber")


def promote(repo: str, tag: str, module: str, archive: dict, releases: dict) -> None:
    alias = f"{module}-latest"
    commit = gh("api", f"{repo}/commits/{tag}", "--jq", ".sha")
    if alias not in releases:
        gh("release", "create", alias, "--target", commit, "--title", alias, "--notes", tag, "--latest=false")

    filename = f"{alias}.tar.gz"
    previous = assets(releases.get(alias, {})).get(filename)
    if not previous or previous["digest"] != archive["digest"]:
        path = download(tag, archive)
        gh("release", "upload", alias, str(path.rename(path.with_name(filename))), "--clobber")

    gh("api", "--method", "PATCH", f"{repo}/git/refs/tags/{alias}", "-f", f"sha={commit}", "-F", "force=true")
    url = archive["browser_download_url"].split("/download/")[0]
    gh("release", "edit", alias, "--title", f"{module} latest ({tag})",
       "--notes", f"Current {module} package: [{tag}]({url}/tag/{tag}).", "--latest=false")


def publish_catalogue(repo: str, catalogue: Catalogue, previous: dict) -> None:
    # upload first so an interrupted transfer leaves the published catalogue usable
    path = Path(os.environ["RUNNER_TEMP"]) / "releases.next.json"
    path.write_text(json.dumps(validate(catalogue), indent=2, sort_keys=True) + "\n")
    gh("release", "upload", STABLE, str(path), "--clobber")
    release = json.loads(gh("api", f"{repo}/releases/tags/{STABLE}"))
    candidate = assets(release)[path.name]
    if candidate["digest"] != "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError("Published catalogue digest mismatch")

    def rename(asset: dict, name: str) -> None:
        gh("api", "--method", "PATCH", f"{repo}/releases/assets/{asset['id']}", "-f", f"name={name}")

    current = previous.get(CATALOGUE)
    if current:
        if "releases.previous.json" in previous:
            gh("release", "delete-asset", STABLE, "releases.previous.json", "--yes")

        rename(current, "releases.previous.json")

    try:
        rename(candidate, CATALOGUE)
    except subprocess.CalledProcessError:
        if current:
            rename(current, CATALOGUE)

        raise


def latest(repo: str, tag: str, module: str, paths: list[Path], releases: dict) -> None:
    release = releases[tag]
    if release["prerelease"]:
        return

    uploaded = assets(release)
    if module == "turtlebot3":
        version = read_manifest(Path(module)).bringup_version
        for distro in ("jazzy", "humble"):
            if f"turtlebot3-bringup-{distro}-docker-image-v{version}-arm64.tar.gz" not in uploaded:
                raise ValueError(f"Incomplete release {tag}")

    previous = assets(releases.get(STABLE, {}))
    existing = previous.get(CATALOGUE) or previous.get("releases.previous.json")
    if not existing and module != "turtlebot3":
        return

    catalogue = read_catalogue(download(STABLE, existing).read_bytes()) if existing else {}
    additions = {}
    for source in paths:
        manifest = read_manifest(source)
        archive = uploaded[archive_name(source)]
        old = catalogue.get(manifest.name)
        if old and not newer(manifest.version, old["version"]):
            continue

        additions[manifest.name] = {
            "version": manifest.version, "url": archive["browser_download_url"],
            "sha256": (archive.get("digest") or "").removeprefix("sha256:"),
        }

    if additions or CATALOGUE not in previous:
        validate(catalogue | additions)
        if module in additions:
            promote(repo, tag, module, uploaded[f"{tag}.tar.gz"], releases)

        publish_catalogue(repo, catalogue | additions, previous)


def main(action: str) -> None:
    tag = os.environ["RELEASE_TAG"]
    if not re.fullmatch(rf"([\w-]+-)?v?{VERSION.pattern}([-+][a-zA-Z0-9.+-]+)?", tag):
        return

    repo = "repos/" + os.environ["GH_REPO"]
    pages = json.loads(gh("api", "--paginate", "--slurp", f"{repo}/releases?per_page=100"))
    releases = {item["tag_name"]: item for page in pages for item in page if not item["draft"]}
    uploaded = assets(releases[tag])
    paths = sorted(path for path in Path("utils").glob("*") if path.is_dir())
    module = ""
    primary = re.fullmatch(rf"([a-zA-Z0-9_-]+)-v{VERSION.pattern}", tag)
    if primary and (primary[1] == "turtlebot3" or f"{tag}.tar.gz" in uploaded):
        module = primary[1]
        if archive_name(Path(module)) != f"{tag}.tar.gz":
            raise ValueError(f"Release tag {tag} does not match manifest.conf")

        paths.insert(0, Path(module))

    if action == "package":
        prepare(tag, paths, uploaded)
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            print(f"module={module}", file=output)
    elif action == "latest":
        latest(repo, tag, module, paths, releases)
    else:
        raise ValueError(f"Unknown action: {action}")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Release publication failed: {error}")
