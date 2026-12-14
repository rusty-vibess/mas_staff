"""Discover stable releases from an exported package's Make targets."""

import fcntl
import os
import shlex
import sys
import tarfile
import tempfile
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from ..catalogue import Catalogue, newer, read_catalogue
from ..manifest import Manifest, read_manifest
from .install import ASSIGNMENT, ManualUpdateRequired, install, lock, rollback


CATALOGUE_URL = "https://github.com/rusty-vibess/mas_staff/releases/download/turtlebot3-latest/releases.json"
YELLOW = "\033[33m"
CYAN = "\033[36m"
RESET = "\033[0m"


def available(refresh: bool) -> Catalogue:
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mas_staff/releases.json"
    if not refresh:
        try:
            if 0 <= time.time() - cache.stat().st_mtime < 300:
                return read_catalogue(cache.read_bytes())
        except (OSError, ValueError):
            pass

    with urlopen(CATALOGUE_URL, timeout=2) as response:
        data = response.read(1024 * 1024)

    catalogue = read_catalogue(data)
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache.parent) as work:
            temporary = Path(work) / cache.name
            temporary.write_bytes(data)
            temporary.replace(cache)
    except OSError:
        # read-only installations can still use a fresh catalogue
        pass

    return catalogue


def discover(root: Path) -> dict[Path, Manifest]:
    package = read_manifest(root)
    installed = {root: package}
    for name in package.utilities:
        directory = root / "utils" / name
        if directory.is_symlink() or directory.parent.is_symlink():
            raise ValueError(f"Invalid utility directory: {directory}")

        utility = read_manifest(directory)
        if utility.name != name:
            raise ValueError(f"Expected {name} in {directory}")

        installed[directory] = utility

    return installed


def pending(root: Path, catalogue: Catalogue) -> dict[Path, Manifest]:
    return {path: module for path, module in discover(root).items()
            if module.name in catalogue and newer(catalogue[module.name]["version"], module.version)}


def notice(updates: dict[Path, Manifest], catalogue: Catalogue) -> None:
    names = max(len(module.name) for module in updates.values())
    versions = max(len(module.version) for module in updates.values())
    print(f"\n{YELLOW}!!!{RESET} Updates available")
    for module in updates.values():
        version = catalogue[module.name]["version"]
        print(f"    {module.name:<{names}}    {module.version:>{versions}} "
              f"{CYAN}→{RESET} {YELLOW}{version}{RESET}")

    print(f"\nRun {YELLOW}make update{RESET} or {YELLOW}make update-all{RESET}.\n")


def run_make(descriptor: int) -> None:
    # keep the shared lock for the lifetime of the recipe, including docker run
    fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
    os.set_inheritable(descriptor, True)
    sys.stdout.flush()
    make = os.environ.get("MAKE", "make")
    goals = os.environ.get("DISPLAY_GOALS", "help").split()
    os.execvp(make, [make, "--no-print-directory", "PKG_INNER=1", *goals])


def select(updates: dict[Path, Manifest]) -> Path:
    choices = {module.name: path for path, module in updates.items()}
    name = os.environ.get("MODULE")
    if not name:
        for number, module in enumerate(choices, 1):
            print(f"{number}. {module}")

        name = input("Select a module: ").strip()
        if name.isdecimal() and 1 <= int(name) <= len(choices):
            name = list(choices)[int(name) - 1]

    if name not in choices:
        raise ValueError(f"No available update for {name}")

    return choices[name]


def update_all(root: Path, updates: dict[Path, Manifest], catalogue: Catalogue) -> None:
    if root in updates:
        install(root, catalogue[updates[root].name])
        updates = pending(root, catalogue)

    for path, module in updates.items():
        install(path, catalogue[module.name])


def automatic(root: Path) -> bool:
    config = root / ".env"
    value = "false"
    if config.is_file():
        for line in config.read_text().splitlines():
            match = ASSIGNMENT.match(line)
            if match and match[1] == "AUTO_UPDATE":
                value = " ".join(shlex.split(line[match.end():], comments=True))

    return os.environ.get("AUTO_UPDATE", value) == "true"


def main(action: str) -> None:
    root = Path.cwd()
    descriptor = lock(root, exclusive=action in ("update", "update-all", "rollback"))
    if any((directory / ".git").exists() for directory in (root, *root.parents)):
        if action == "run":
            run_make(descriptor)

        raise ValueError("Updates are only available in standalone installations")

    if action == "rollback":
        if os.environ.get("MODULE"):
            root = select(discover(root))

        rollback(root)

        return

    try:
        catalogue = available(refresh=action != "run")
    except (OSError, ValueError, HTTPException):
        if action == "run":
            run_make(descriptor)

        raise

    updates = pending(root, catalogue)
    if updates:
        notice(updates, catalogue)
    elif action != "run":
        print("No updates available.")

    if action == "run":
        if updates and automatic(root):
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("Installation is in use. Automatic updates deferred.")
            else:
                try:
                    update_all(root, pending(root, catalogue), catalogue)
                except ManualUpdateRequired as reason:
                    print(f"Manual update required. {reason}")
                except (URLError, HTTPException, ConnectionError, TimeoutError) as error:
                    print(f"Automatic update deferred. {error}")

        run_make(descriptor)
    elif action == "update" and updates:
        path = select(updates)
        install(path, catalogue[updates[path].name])
    elif action == "update-all" and updates:
        update_all(root, updates, catalogue)


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (OSError, ValueError, HTTPException, EOFError, tarfile.TarError, ManualUpdateRequired) as error:
        sys.exit(f"Update failed: {error}")
