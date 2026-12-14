"""Metadata shipped with each standalone package."""

import re
from dataclasses import dataclass
from pathlib import Path


NAME = re.compile(r"[a-zA-Z0-9_-]+")
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")


@dataclass(frozen=True)
class Manifest:
    name: str
    version: str
    utilities: tuple[str, ...] = ()
    bootstrap_version: str | None = None
    bringup_version: str | None = None


def read_manifest(root: Path) -> Manifest:
    path = root / "manifest.conf"
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file at {path}")

    fields = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue

        # bash also sources these files, so accept only literal assignments
        match = re.fullmatch(r'([A-Z_]+)=(?:"([\w., -]*)"|([\w.,-]*))\s*(?:#.*)?', line)
        if not match or match[1] in fields:
            raise ValueError(f"Invalid or duplicate assignment at {path}:{number}")

        fields[match[1]] = match[2] if match[2] is not None else match[3]

    name = fields.pop("PACKAGE_NAME", "")
    if not NAME.fullmatch(name):
        raise ValueError(f"Invalid PACKAGE_NAME in {path}")

    utilities = fields.pop("PACKAGE_UTILS", "")
    names = tuple(dict.fromkeys(item.strip() for item in utilities.split(","))) if utilities else ()
    if any(not NAME.fullmatch(item) or item == name for item in names):
        raise ValueError(f"Invalid PACKAGE_UTILS in {path}")

    required = {"PACKAGE_VERSION"}
    if name == "turtlebot3":
        required.update(("BOOTSTRAP_VERSION", "BRINGUP_VERSION"))

    for key in required | fields.keys():
        if key not in {"PACKAGE_VERSION", "BOOTSTRAP_VERSION", "BRINGUP_VERSION"}:
            raise ValueError(f"Unknown manifest field {key} in {path}")

        if not VERSION.fullmatch(fields.get(key, "")):
            raise ValueError(f"Invalid or missing {key} in {path}")

    return Manifest(name, fields["PACKAGE_VERSION"], names,
                    fields.get("BOOTSTRAP_VERSION"), fields.get("BRINGUP_VERSION"))
