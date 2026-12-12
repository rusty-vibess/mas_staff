"""Install and run the workstation's ROS Zenoh router."""

import ipaddress
import json
import os
import re
import subprocess
import sys
from pathlib import Path


DISTROS = ("jazzy", "humble")
ROS_ROOT = Path("/opt/ros")
RECORD = Path("/etc/mas_staff/rmw_zenoh.distros")
LAUNCHER = Path(__file__).with_name("zenoh_router.sh").resolve()
ROUTER = Path("lib/rmw_zenoh_cpp/rmw_zenohd")


def find_router(distro):
    prefixes = [ROS_ROOT / distro]
    if distro == os.environ.get("ROS_DISTRO"):
        overlays = os.environ.get("AMENT_PREFIX_PATH", "").split(os.pathsep)
        prefixes = [Path(path) for path in overlays if path] + prefixes

    for prefix in prefixes:
        router = prefix / ROUTER
        if router.is_file() and os.access(router, os.X_OK):
            return router

    return None


def install():
    sudo = [] if os.geteuid() == 0 else ["sudo"]
    usable = []
    refreshed = False
    for distro in DISTROS:
        if not find_router(distro):
            sourced = distro == os.environ.get("ROS_DISTRO") and os.environ.get("AMENT_PREFIX_PATH")
            if not sourced and not (ROS_ROOT / distro / "setup.bash").is_file():
                print(f"{distro}: ROS installation missing")
                continue

            package = f"ros-{distro}-rmw-zenoh-cpp"
            try:
                if not refreshed:
                    refreshed = True
                    subprocess.run([*sudo, "apt-get", "update"], check=False)

                subprocess.run([*sudo, "apt-get", "install", "-y", package], check=False)
            except OSError as error:
                print(error, file=sys.stderr)

            if not find_router(distro):
                print(f"{distro}: {package} unavailable", file=sys.stderr)
                continue

        usable.append(distro)
        print(f"{distro}: router available")

    if not usable:
        raise ValueError("Install ROS 2 Humble or Jazzy and check its apt repository, then run make install.")

    try:
        subprocess.run([*sudo, "install", "-D", "-m", "0644", "/dev/stdin", str(RECORD)],
                       input="\n".join(usable) + "\n", text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        print(f"Could not write {RECORD}. make run will discover installed routers.", file=sys.stderr)


def endpoint(host, port):
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        label = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
        if (len(host) > 253 or re.fullmatch(r"[0-9.]+", host)
                or not re.fullmatch(rf"{label}(?:\.{label})*\.?", host)):
            raise ValueError(f"Invalid robot address in .env: {host!r}") from None
    else:
        if address.version == 6:
            if "%" in host:
                raise ValueError("Use an IPv6 address without a zone ID in .env.")

            host = f"[{address}]"

    return f"tcp/{host}:{port}"


def endpoints():
    config = {}
    for line in Path(".env").read_text().splitlines():
        key, _, value = line.partition("#")[0].partition("=")
        config[key.strip()] = value.strip()

    targets = config.get("ZENOH_TARGETS", "")
    port = config.get("ZENOH_PORT", "")
    if not targets:
        raise ValueError("Set ZENOH_TARGETS in .env, e.g. ZENOH_TARGETS=192.168.0.111,192.168.0.112")

    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ValueError("Set ZENOH_PORT in .env to a port between 1 and 65535.")

    return [endpoint(host.strip(), int(port)) for host in targets.split(",")]


def run():
    targets = endpoints()
    active = os.environ.get("ROS_DISTRO")
    explicit = os.environ.get("DISTRO")
    try:
        recorded = RECORD.read_text().splitlines()
    except (OSError, UnicodeError):
        recorded = []

    preferred = [d for d in DISTROS if d in recorded]
    candidates = [explicit] if explicit else [active, *preferred, *DISTROS]
    router = None
    for distro in dict.fromkeys(candidates):
        if distro in DISTROS:
            router = find_router(distro)
            if router:
                break

    if router is None:
        requested = explicit or "Jazzy or Humble"
        raise ValueError(f"No usable router for {requested}. Run make install.")

    env = os.environ.copy()
    overrides = env.get("ZENOH_CONFIG_OVERRIDE", "").rstrip(";")
    connect = "connect/endpoints=" + json.dumps(targets)
    env["ZENOH_CONFIG_OVERRIDE"] = ";".join(filter(None, [overrides, connect]))
    print(f"{distro}: {', '.join(targets)}", flush=True)
    args = ["bash", str(LAUNCHER), str(router)]
    if distro != active or str(router.parents[2]) not in env.get("AMENT_PREFIX_PATH", "").split(os.pathsep):
        if active and distro != active:
            # start the other distribution without the active overlay
            for key in ("ROS_DISTRO", "ROS_VERSION", "ROS_PYTHON_VERSION", "AMENT_PREFIX_PATH",
                        "CMAKE_PREFIX_PATH", "COLCON_PREFIX_PATH", "LD_LIBRARY_PATH", "PYTHONPATH"):
                env.pop(key, None)

            env["PATH"] = os.defpath

        setup = ROS_ROOT / distro / "setup.bash"
        args = ["bash", "-c", 'source "$1" && shift && exec "$@"', "router", str(setup), *args]

    os.execvpe("bash", args, env)


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["install"]:
            install()
        elif sys.argv[1:] == ["run"]:
            run()
        else:
            sys.exit("Use make install or make run.")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
