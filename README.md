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
├── .github/release/        # Publish archives, images and the release catalogue
├── pkg/                    # Package metadata, export and standalone updates
├── utils/                  # Independently versioned utilities
└── turtlebot3/
    ├── README.md           # Package overview and commands
    ├── docs/               # Bootstrapping and bringup guides
    ├── manifest.conf       # Package identity and expected component versions
    ├── .env                # Robot-specific configuration
    ├── Makefile            # Package commands
    ├── bootstrap/          # Host setup, firmware and version checks
    └── bringup/            # Docker, ROS launch and support services
```

## Getting a package

**Use a tagged [GitHub Release](https://github.com/rusty-vibess/mas_staff/releases) for lab deployment, not a clone of `main`.** Download the versioned `.tar.gz` asset for the package you need (for example, TurtleBot), extract it onto the target device, and follow its own README.

This gives every robot a known package version and avoids deploying whatever happens to be under development.

## Export and release

Use Python 3.10 or newer. Run `make pkg MODULE=turtlebot3` or `make pkg MODULE=utils/RMW_zenoh` from the repository root. The exporter writes archives to `tmp/pkg-exports/` and includes the standalone update commands in each package.

Set `PACKAGE_NAME` to the module directory name and `PACKAGE_VERSION` to its release version in `manifest.conf`. Set `PACKAGE_UTILS="RMW_zenoh, another_util"` to bundle utilities. The exporter assembles each utility from `utils/` with its manifest and `.env.example`, excluding local `.env` files. Bump the utility version when its contents change and the parent version when shipping a new bundle.

To release TurtleBot3, merge the changes into main and publish a GitHub Release tagged `turtlebot3-v<PACKAGE_VERSION>` at that commit. Actions creates the package archive and attaches Jazzy and Humble ARM64 archives. Bump `BRINGUP_VERSION` for new image contents. A package that retains that version reuses the published image bytes.

The stable download URL is `releases/download/turtlebot3-latest/turtlebot3-latest.tar.gz`. Its release page links to the newest stable package with all three assets. Prereleases also receive the three assets.

The first complete stable TurtleBot release using manifests initialises [releases.json](https://github.com/rusty-vibess/mas_staff/releases/download/turtlebot3-latest/releases.json). Each entry identifies the highest available stable version, its versioned archive URL and SHA-256 digest. Versioned releases also attach `util-<NAME>-<VERSION>.tar.gz` for each utility. Publishing a stable utility release can advance its catalogue entry independently.

To download and extract the TurtleBot3 package directly onto the robot, connect to it over SSH and run. Set `VERSION` to `latest` or a specific release version (e.g. `v1.5.1`).

```bash
VERSION=latest

curl -fLO "https://github.com/rusty-vibess/mas_staff/releases/download/turtlebot3-${VERSION}/turtlebot3-${VERSION}.tar.gz" &&
tar -xzf "turtlebot3-${VERSION}.tar.gz" &&
cd turtlebot3
```

## Moving from TurtleBot 1.4.0

Stop bringup and extract the first updater-enabled release into a fresh directory. Transfer your robot settings into the new `.env` and copy any utility settings to their corresponding `.env` files. Leave `PACKAGE_VERSION`, `PACKAGE_UTILS`, `BRINGUP_VERSION` and `BOOTSTRAP_VERSION` in the new manifest. Run `make check` and `make check-update` in the new directory. Keep the previous installation until bringup succeeds.

## Documentation

- [TurtleBot package overview](turtlebot3/README.md) — structure, configuration and commands.
- [Bootstrapping](turtlebot3/docs/bootstrapping.md) — preparing a TurtleBot from a fresh SD card.
- [Bringup](turtlebot3/docs/bringup.md) — starting, checking and stopping a robot.
