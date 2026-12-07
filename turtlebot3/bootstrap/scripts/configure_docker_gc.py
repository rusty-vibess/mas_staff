"""Install the TurtleBot build-cache policy before bootstrap flashes OpenCR."""

import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


RULE = {"all": True, "maxUsedSpace": "2GB"}


def merge_policy(config):
    gc = config
    for key in ("builder", "gc"):
        if not isinstance(gc, dict):
            raise ValueError("Expected objects in the Docker builder configuration")
        gc = gc.setdefault(key, {})
    if not isinstance(gc, dict):
        raise ValueError("Expected an object for builder.gc")
    policies = gc.setdefault("policy", [])
    if not isinstance(policies, list):
        raise ValueError("Expected a list for builder.gc.policy")
    changed = gc.get("enabled") is not True or RULE not in policies
    gc["enabled"] = True
    if RULE not in policies:
        policies.append(RULE)
    return changed


def apply_config(path, systemd):
    try:
        config = json.loads(path.read_bytes())
        previous = path.stat()
    except FileNotFoundError:
        config = {}
        previous = None

    enable = ["systemctl", "enable", "--now", "docker"]
    if not merge_policy(config):
        subprocess.run(["dockerd", "--validate", "--config-file", path], check=True)
        if systemd:
            subprocess.run(enable, check=True)
        return

    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        candidate = Path(directory) / "daemon.json"
        backup = Path(directory) / "previous.json"
        candidate.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        subprocess.run(["dockerd", "--validate", "--config-file", candidate], check=True)
        if previous is not None:
            os.link(path, backup)
            os.chown(candidate, previous.st_uid, previous.st_gid)
            candidate.chmod(stat.S_IMODE(previous.st_mode))
        else:
            candidate.chmod(0o644)

        active = systemd and subprocess.run(
            ["systemctl", "is-active", "--quiet", "docker"]
        ).returncode == 0
        candidate.replace(path)
        try:
            if active:
                subprocess.run(["systemctl", "restart", "docker"], check=True)
            if systemd:
                subprocess.run(enable, check=True)
        except (OSError, subprocess.CalledProcessError):
            if previous is None:
                path.unlink()
            else:
                backup.replace(path)
            if active:
                subprocess.run(["systemctl", "restart", "docker"], check=True)
            raise


def configure(path, systemd):
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Serialise bootstrap reruns through activation and rollback, even on first install.
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        apply_config(path, systemd)
    finally:
        os.close(directory)


if __name__ == "__main__":
    try:
        configure(Path("/etc/docker/daemon.json"), Path("/run/systemd/system").is_dir())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Docker GC setup failed: {error}")
