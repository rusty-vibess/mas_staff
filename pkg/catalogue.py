"""Stable releases keyed by the package name in each manifest."""

import json
import re
from typing import TypedDict
from urllib.parse import urlsplit

from .manifest import NAME, VERSION


class Release(TypedDict):
    version: str
    url: str
    sha256: str


Catalogue = dict[str, Release]


def newer(candidate: str, installed: str) -> bool:
    return tuple(map(int, candidate.split("."))) > tuple(map(int, installed.split(".")))


def validate(catalogue: Catalogue) -> Catalogue:
    if not isinstance(catalogue, dict) or not catalogue:
        raise ValueError("Expected a non-empty release catalogue")

    for name, entry in catalogue.items():
        if not NAME.fullmatch(name) or not isinstance(entry, dict):
            raise ValueError("Invalid release entry")

        if not all(isinstance(entry.get(key), str) for key in ("version", "url", "sha256")):
            raise ValueError(f"Incomplete release for {name}")

        url = urlsplit(entry["url"])
        if (not VERSION.fullmatch(entry["version"]) or not re.fullmatch("[a-f0-9]{64}", entry["sha256"])
                or url.scheme != "https" or not url.hostname):
            raise ValueError(f"Invalid release for {name}")

    return catalogue


def read_catalogue(data: bytes) -> Catalogue:
    return validate(json.loads(data))
