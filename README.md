# MAS Staff

Staff tooling for the UCL Real-World Multi-Agent Systems labs. The repository contains separately versioned packages for preparing and running the lab hardware.

## Packages

| Package | Purpose |
| --- | --- |
| [`turtlebot3/`](turtlebot3/) | TurtleBot3 host setup, OpenCR firmware, and containerised ROS 2 bringup. |
| [`utils/RMW_zenoh/`](utils/RMW_zenoh/) | Workstation Zenoh router for one or more robots on Humble or Jazzy. |

## Repository structure

```text
mas_staff/
├── README.md
├── docs/
│   ├── bootstrapping.md     # Prepare a new TurtleBot
│   └── bringup.md          # Run and check the robot
└── turtlebot3/
    ├── README.md           # Package overview and commands
    ├── .env                # Robot-specific configuration
    ├── Makefile            # Package commands
    ├── bootstrap/          # Host setup, firmware and version checks
    └── bringup/            # Docker, ROS launch and support services
```

## Getting a package

**Use a tagged [GitHub Release](https://github.com/rusty-vibess/mas_staff/releases) for lab deployment, not a clone of `main`.** Download the versioned `.tar.gz` asset for the package you need (for example, TurtleBot), extract it onto the target device, and follow its own README.

This gives every robot a known package version and avoids deploying whatever happens to be under development.

To create a package archive locally, run `make pkg MODULE=turtlebot3` from the repository root. `MODULE` names a top-level package directory whose `.env` defines `PACKAGE_VERSION`. The archive is written to `tmp/pkg-exports/`. For TurtleBot commands, enter the extracted `turtlebot3/` directory and run `make` to see the available targets.

For a utility, run `make pkg MODULE=utils/RMW_zenoh`. Every versioned release includes `util-<MODULE_NAME>-<VERSION>.tar.gz` for each directory under `utils/`, using `PACKAGE_VERSION` from its shipped `.env.example`.

To bundle utilities with a package, set `PACKAGE_UTILS="RMW_zenoh, another_util"` in the package's `.env`. Use a comma and a space between names. The exporter copies each whole utility from the checkout into the package's `utils/` directory using the same contents as its standalone archive. GitHub Releases use the same exporter.

To release TurtleBot3, merge the changes into main and publish a GitHub Release tagged `turtlebot3-v<PACKAGE_VERSION>` at that commit. Actions creates the package archive and attaches Jazzy and Humble ARM64 archives. Bump `BRINGUP_VERSION` for new image contents. A package that retains that version reuses the published image bytes.

The stable download URL is `releases/download/turtlebot3-latest/turtlebot3-latest.tar.gz`. Its release page links to the newest stable package with all three assets. Prereleases also receive the three assets.

For example, to download and extract the latest TurtleBot3 package directly onto the robot, connect to it over SSH and run:

```bash
curl -fL https://github.com/rusty-vibess/mas_staff/releases/download/turtlebot3-latest/turtlebot3-latest.tar.gz -o turtlebot3-latest.tar.gz
tar -xzf turtlebot3-latest.tar.gz
cd turtlebot3
```

## Documentation

- [TurtleBot package overview](turtlebot3/README.md) — structure, configuration and commands.
- [Bootstrapping](docs/bootstrapping.md) — preparing a TurtleBot from a fresh SD card.
- [Bringup](docs/bringup.md) — starting, checking and stopping a robot.
