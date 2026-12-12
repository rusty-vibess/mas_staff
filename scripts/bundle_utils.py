"""Populate a package's generated utils directory from local utility exports."""

import fcntl
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path


def utility_names(config):
    for line in reversed(config.read_text().splitlines()):
        setting = re.match(r"\s*(?:export\s+)?PACKAGE_UTILS=(.*)$", line)
        if not setting:
            continue

        words = shlex.split(setting[1], comments=True)
        if not words or words == [""]:
            return []

        if len(words) != 1:
            raise ValueError(f'{config}: quote the utility list, e.g. PACKAGE_UTILS="one, two"')

        names = [name.strip() for name in words[0].split(",")]
        for name in names:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
                raise ValueError(f"{config}: invalid utility name {name!r}")

        return list(dict.fromkeys(names))

    return []


def bundle(package, stage, destination):
    names = utility_names(package / ".env")
    incoming = stage / ".incoming"
    previous = stage / ".previous"
    incoming.mkdir()
    previous.mkdir()
    if destination.is_symlink():
        raise ValueError(f"Expected a package-local directory at {destination}")

    destination.mkdir(exist_ok=True)
    descriptor = os.open(destination, os.O_RDONLY)
    try:
        # keep the directory mounted by Compose in place across checkout refreshes
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        for name in names:
            subprocess.run(["bash", str(Path(__file__).with_name("pkg_export.sh")), "--copy-into", str(incoming)],
                           env={**os.environ, "MODULE": f"utils/{name}"}, check=True)
            for member in (incoming / name).rglob("*"):
                if member.is_symlink():
                    raise ValueError(f"Bundled utilities must contain real files: {member.relative_to(incoming)}")

        installed = []
        try:
            for child in destination.iterdir():
                child.rename(previous / child.name)

            for name in names:
                (incoming / name).rename(destination / name)
                installed.append(name)
        except (OSError, KeyboardInterrupt):
            for name in installed:
                (destination / name).rename(incoming / name)

            for child in previous.iterdir():
                child.rename(destination / child.name)

            raise
    finally:
        os.close(descriptor)


if __name__ == "__main__":
    try:
        bundle(*map(Path, sys.argv[1:]))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
