"""Install a verified package snapshot without replacing its working directory."""

import fcntl
import hashlib
import os
import re
import shutil
import tarfile
import tempfile
from pathlib import Path
from urllib.request import urlopen

from ..catalogue import Release, newer
from ..manifest import Manifest, read_manifest


class ManualUpdateRequired(Exception):
    """An unattended update would require a decision from the operator."""


def lock(root: Path, exclusive: bool) -> int:
    # a bundled utility and its parent must share the same lock
    if root.parent.name == "utils" and (root.parent.parent / "manifest.conf").is_file():
        root = root.parent.parent

    descriptor = os.open(root, os.O_RDONLY)
    try:
        mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        fcntl.flock(descriptor, mode | fcntl.LOCK_NB)
    except OSError as error:
        os.close(descriptor)
        raise OSError(f"Installation is busy: {root}") from error

    return descriptor


def replace_contents(root: Path, incoming: Path, previous: Path) -> None:
    previous.mkdir(mode=0o700)
    installed = []
    try:
        for child in list(root.iterdir()):
            child.rename(previous / child.name)

        for child in list(incoming.iterdir()):
            child.rename(root / child.name)
            installed.append(child.name)

    except (OSError, KeyboardInterrupt):
        for name in installed:
            (root / name).rename(incoming / name)

        for child in previous.iterdir():
            child.rename(root / child.name)

        raise


def download(release: Release, archive: Path) -> None:
    checksum = hashlib.sha256()
    with urlopen(release["url"], timeout=30) as response, archive.open("xb") as output:
        while block := response.read(1024 * 1024):
            checksum.update(block)
            output.write(block)

    if checksum.hexdigest() != release["sha256"]:
        raise ValueError("Archive SHA-256 mismatch")


def unpack(archive: Path, destination: Path, name: str) -> Path:
    with tarfile.open(archive, "r:gz") as package:
        for member in package:
            path = Path(member.name)
            if (not path.parts or path.parts[0] != name or ".." in path.parts
                    or not (member.isdir() or member.isfile())):
                raise ValueError(f"Invalid archive member: {member.name}")

            target = destination / path
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(member) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)

            target.chmod(member.mode & 0o777)

    return destination / name


ASSIGNMENT = re.compile(r"\s*(?:export\s+)?([a-zA-Z_][a-zA-Z_0-9]*)\s*=")


def preserve_settings(current: Path, incoming: Path) -> None:
    config = current / ".env"
    if config.is_symlink():
        raise ValueError(f"Expected a regular configuration file: {config}")

    if not config.exists():
        return

    target = incoming / ".env"
    defaults = target if target.is_file() else incoming / ".env.example"
    settings = config.read_text()
    keys = {match[1] for line in settings.splitlines() if (match := ASSIGNMENT.match(line))}
    additions = [line for line in defaults.read_text().splitlines()
                 if (match := ASSIGNMENT.match(line)) and match[1] not in keys]
    if additions:
        settings = settings.rstrip("\n") + "\n" + "\n".join(additions) + "\n"

    target.write_text(settings)
    shutil.copymode(config, target)


def snapshot(root: Path, name: str) -> Manifest:
    manifest = read_manifest(root)
    files = ("Makefile", "pkg/manifest.py", "pkg/catalogue.py", "pkg/update/commands.mk",
             "pkg/update/__main__.py", "pkg/update/install.py")
    if manifest.name != name or not all((root / path).is_file() for path in files):
        raise ValueError(f"Invalid or incomplete package for {name}")

    return manifest


def prepare(root: Path, incoming: Path, current: Manifest, candidate: Manifest) -> None:
    warnings = []
    if current.bootstrap_version != candidate.bootstrap_version:
        warnings.append(f"Bootstrap changes to {candidate.bootstrap_version}. Run make check after installing.")

    preserve_settings(root, incoming)
    for name in candidate.utilities:
        bundled = incoming / "utils" / name
        utility = snapshot(bundled, name)
        installed = root / "utils" / name
        if installed.is_symlink() or installed.parent.is_symlink():
            raise ValueError(f"Invalid utility directory: {installed}")

        if installed.exists():
            version = read_manifest(installed).version
            if newer(version, utility.version):
                warnings.append(f"Downgrade {name} from {version} to {utility.version}.")

            preserve_settings(installed, bundled)

    if warnings:
        reason = " ".join(warnings)
        if os.environ.get("DISPLAY_GOALS") not in ("update", "update-all"):
            raise ManualUpdateRequired(reason)

        if input(f"{reason} Continue? [y/N] ").strip().lower() not in ("y", "yes"):
            raise ManualUpdateRequired("Update cancelled.")


def install(root: Path, release: Release) -> None:
    current = read_manifest(root)
    backup = root.with_name(f".{root.name}.previous")
    with tempfile.TemporaryDirectory(dir=root.parent) as work:
        directory = Path(work)
        archive = directory / "package.tar.gz"
        download(release, archive)
        incoming = unpack(archive, directory / "incoming", current.name)
        candidate = snapshot(incoming, current.name)
        if candidate.version != release["version"] or not newer(candidate.version, current.version):
            raise ValueError(f"Unexpected package or version for {current.name}")

        prepare(root, incoming, current, candidate)
        older = directory / "older"
        if backup.exists():
            if backup.is_symlink() or read_manifest(backup).name != current.name:
                raise ValueError(f"Invalid backup directory: {backup}")

            backup.rename(older)

        try:
            replace_contents(root, incoming, backup)
        except (OSError, KeyboardInterrupt):
            if backup.is_dir() and not any(backup.iterdir()):
                backup.rename(directory / "empty")

            if older.exists() and not backup.exists():
                older.rename(backup)

            raise

    print(f"Installed {candidate.name} {candidate.version}. Backup at {backup}")
