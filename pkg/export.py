"""Assemble complete package snapshots for the checkout and release archives."""

import argparse
import os
import re
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

from .manifest import NAME, Manifest, read_manifest
from .update.install import lock, replace_contents


EXPORTS = Path("tmp/pkg-exports")
IGNORE = shutil.ignore_patterns(".DS_Store", "._*", "__MACOSX", "__pycache__", ".pytest_cache", "*.pyc")


def package(source: Path) -> Manifest:
    if (source.parent not in (Path("."), Path("utils")) or source.parent.is_symlink()
            or not NAME.fullmatch(source.name) or source.name in {"scripts", "pkg", "tmp", "docs", "utils"}
            or source.is_symlink() or not source.is_dir()):
        raise ValueError(f"Invalid package directory: {source}")

    manifest = read_manifest(source)
    if source.name != manifest.name:
        raise ValueError(f"PACKAGE_NAME must match {source.name}")

    if source.parent == Path("utils") and manifest.utilities:
        raise ValueError(f"Utilities cannot bundle other utilities: {source}")

    return manifest


def archive_name(source: Path) -> str:
    manifest = package(source)
    stem = f"util-{manifest.name}-" if source.parent == Path("utils") else f"{manifest.name}-v"

    return f"{stem}{manifest.version}.tar.gz"


def check_config(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file at {path}")

    for line in path.read_text().splitlines():
        key = re.match(r"\s*(?:export\s+)?REMOTE_FILE_EXCHANGE_API_KEY\s*=(.*)", line)
        if key and not re.fullmatch(r"""(?:''|"")?\s*(?:#.*)?""", key[1].strip()):
            raise ValueError(f"Export requires REMOTE_FILE_EXCHANGE_API_KEY blank in {path}")


def assemble(source: Path, destination: Path) -> None:
    manifest = package(source)
    utility = source.parent == Path("utils")

    def ignored(directory, names):
        excluded = IGNORE(directory, names)
        if utility:
            excluded.add(".env")

        if Path(directory) == source:
            excluded.update(("utils", "pkg"))

        if Path(directory) == source / "make":
            excluded.add("repo.mk")

        return excluded

    shutil.copytree(source, destination, symlinks=True, ignore=ignored)
    for member in destination.rglob("*"):
        if member.is_symlink():
            raise ValueError(f"Package contains a symlink: {member.relative_to(destination)}")

    check_config(destination / (".env.example" if utility else ".env"))
    tools = Path(__file__).parent
    runtime = destination / "pkg"
    runtime.mkdir()
    for filename in ("manifest.py", "catalogue.py"):
        shutil.copy2(tools / filename, runtime)

    shutil.copytree(tools / "update", runtime / "update", ignore=IGNORE)
    if manifest.utilities or (source / "make/repo.mk").is_file():
        assemble_utilities(manifest, destination / "utils")


def assemble_utilities(manifest: Manifest, destination: Path) -> None:
    destination.mkdir()
    for name in manifest.utilities:
        assemble(Path("utils") / name, destination / name)


def refresh_utilities(source: Path) -> None:
    manifest = package(source)
    destination = source / "utils"
    if not (source / "make/repo.mk").is_file() or destination.is_symlink():
        raise ValueError(f"Expected checkout utility directory at {destination}")

    destination.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=EXPORTS) as work:
        incoming = Path(work) / "incoming"
        assemble_utilities(manifest, incoming)
        descriptor = lock(destination, exclusive=True)
        try:
            # preserve the directory mounted by compose
            replace_contents(destination, incoming, Path(work) / "previous")
        finally:
            os.close(descriptor)


def export(source: Path, destination: Path) -> Path:
    archive = destination / archive_name(source)
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination) as work:
        root = Path(work) / source.name
        assemble(source, root)
        temporary = Path(work) / archive.name
        with tarfile.open(temporary, "w:gz", format=tarfile.USTAR_FORMAT) as output:
            output.add(root, arcname=source.name)

        temporary.replace(archive)

    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-utils", action="store_true")
    options = parser.parse_args()
    source = Path(os.environ.get("MODULE", ""))
    if options.refresh_utils:
        EXPORTS.mkdir(parents=True, exist_ok=True)
        refresh_utilities(source)
    else:
        archive = export(source, EXPORTS)
        print(f"\033[36m==>\033[0m Exported {archive}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, shutil.Error, tarfile.TarError) as error:
        sys.exit(str(error))
