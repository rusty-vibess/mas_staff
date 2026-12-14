# TurtleBot3

The TurtleBot package provides a repeatable way to prepare a Raspberry Pi-based TurtleBot3 and run its ROS 2 drivers. We keep the host OS light: Docker and basic system tooling live on the Pi, while ROS runs inside a disposable container.

The **TurtleBot** is the robot and its onboard Raspberry Pi; the **remote** is the separate computer used to connect to and control it.

It is designed to work as a standalone, versioned package. Download its `.tar.gz` archive from the corresponding [MAS Staff release](https://github.com/rusty-vibess/mas_staff/releases), rather than deploying the latest development tree.

## Package structure

```bash
turtlebot3/
├── .env                       # Per-robot settings
├── manifest.conf              # Installed package and expected component versions
├── pkg/                       # Update commands in standalone releases
├── Makefile                   # User-facing commands
├── utils/                     # Bundled utilities
├── bootstrap/
│   ├── etc/                   # Dependency definitions and version snapshots
│   ├── scripts/               # Installation, export and validation
│   └── tests/
└── bringup/
    ├── docker-compose.yaml    # Containers and device mappings
    ├── docker/                 # Humble and Jazzy images
    ├── workspace/              # Launch files and optional services
    │   └── services/           # Command guards and managed gateway
    └── tests/
```

## Commands

In a checkout, `make build`, `make tb-*` and `make shell-*` refresh `turtlebot3/utils/` from the utilities named in `PACKAGE_UTILS`. Edit the originals under the repository's `utils/` directory. The standalone TurtleBot archive already contains its own copies.

Run these **from the `turtlebot3/` directory on the robot**:

| Command | Purpose |
| --- | --- |
| `make` | Show the available commands. |
| `make bootstrap` | Install host dependencies and flash OpenCR using the selected bootstrap baseline. |
| `make check` | Check package constraints, the OpenCR flash record and Docker tooling. |
| `make build` | Prepare the Jazzy and Humble images from a versioned local image, GitHub Releases or a local build. |
| `make export-image DISTRO=jazzy` | Export the local Jazzy image as a `.tar.gz`. Use `DISTRO=humble` for Humble. |
| `make tb-jazzy` | Build and run the Jazzy robot drivers. |
| `make tb-humble` | Build and run the Humble robot drivers. |
| `make shell-jazzy` | Open a shell in the Jazzy robot container. |
| `make shell-humble` | Open a shell in the Humble robot container. |
| `make export` | Record a new bootstrap baseline after setting up from the dependency definitions. |

For a new robot, bootstrap it once, log out and back in to activate Docker group membership, and run `make check`. For subsequent lab sessions, use the appropriate `make tb-*` command. Press `Ctrl-C` to stop the running container.

> ⚠️ **ROS 2** is installed in the container, so run `ros2` commands from one of these shells on the TurtleBot. Use the relevant `make shell-*` matching your ROS distribution; type `exit` or `ctrl + d` to leave.

## Standalone updates

Run `make` or `make help` to see the installed version and auto-update setting without checking for or installing updates.

Run `make check-update` to refresh the release catalogue. Ordinary commands cache checks for five minutes and continue when the catalogue is unreachable. A notice shows the installed and available versions.

Stop bringup and close package shells before updating. Use `make update` to choose a module, `make update MODULE=RMW_zenoh` for a specific utility, or `make update-all` to update the package and then check its new utility bundle. A package update installs the complete bundled snapshot. Confirm any utility downgrade explicitly.

Updates preserve existing `.env` values and add new defaults. Other local edits are replaced. The updater keeps the last installation in `../.turtlebot3.previous/`.

New standalone installations apply eligible updates before ordinary Make commands. Set `AUTO_UPDATE=false` in `.env` to receive notices only. Upgrades keep your existing setting.

A change to the expected bootstrap version requires a manual update. Run `make check` afterwards to verify the host dependencies and OpenCR record.

### Rollback

Stop bringup and close package shells. Run `make rollback` to restore the previous package, its bundled utilities and their saved settings offline. This discards the current installation, including edits made since the update. The backup is consumed. The next update creates a new one.

Use `make rollback MODULE=RMW_zenoh` to undo an independent utility update. Rollback sets `AUTO_UPDATE=false` in the restored package and, for a bundled utility, in the parent package too.

Rollback leaves host dependencies and OpenCR firmware unchanged. Run `make check` if the bootstrap version changed. If Make cannot start, move the broken directory aside, rename `../.turtlebot3.previous/` to `turtlebot3` and set `AUTO_UPDATE=false` in its `.env`.

## Configuration

The package root `.env` contains the robot settings. Check it before running anything on a new device:

| Setting | Meaning |
| --- | --- |
| `AUTO_UPDATE` | Automatically install eligible releases. Defaults to `true`. |
| `OPENCR_MODEL`, `OPENCR_PORT` | Burger/Waffle firmware selection and OpenCR serial device. |
| `ROS_DOMAIN_ID` | ROS 2 domain; must agree with the remote. |
| `ROBOT_NAME` | ROS namespace, defaulting to `tb_NO_NAME` (without a leading `/`); give each robot a unique name. |
| `LDS_MODEL`, `LDS_DEVICE` | LiDAR model and serial device. |
| `CMD_VEL_GUARD` | Enable the command-loss safety guard. |
| `MANAGED_GATEWAY` | Enable route registration for remotes using a Docker Desktop VM. |

`manifest.conf` identifies the installed package and the expected bootstrap and bringup versions. The bootstrap scripts honour terminal overrides for `BOOTSTRAP_VERSION`, `OPENCR_MODEL` and `OPENCR_PORT`. Docker Compose reads `.env` for bringup.

### Prebuilt images

The robot looks for a local `turtlebot3-bringup-<distro>:<BRINGUP_VERSION>-arm64` image. On a cache miss it fetches `turtlebot3-bringup-<distro>-docker-image-v<BRINGUP_VERSION>-arm64.tar.gz` from the public `turtlebot3-v<PACKAGE_VERSION>` release. If the download or image verification fails, it builds locally. No credentials are required.

Use `make export-image DISTRO=jazzy` or `DISTRO=humble` to export a local ARM64 image into `../tmp/image-exports/`.

## What runs on the robot?

The selected ROS 2 container starts the TurtleBot3 drivers in `/${ROBOT_NAME}` using host networking and direct access to the OpenCR and LiDAR devices.

- With `CMD_VEL_GUARD=true`, commands pass through `cmd_vel` → `cmd_vel_guarded` before reaching the driver. Invalid commands or a 0.5-second gap in commands result in a zero-velocity command. This is **not** a speed or acceleration limiter.
- With `MANAGED_GATEWAY=true`, the robot also accepts temporary route registrations from a compatible remote-side client. This is useful when the remote's ROS container lives behind a Docker Desktop VM network.

Jazzy uses `geometry_msgs/msg/TwistStamped` for velocity commands; Humble uses `geometry_msgs/msg/Twist`. The remote's publisher must use the corresponding message type.

## Full instructions

The staff repository maintains the detailed [bootstrapping](https://github.com/rusty-vibess/mas_staff/blob/main/docs/bootstrapping.md) and [bringup](https://github.com/rusty-vibess/mas_staff/blob/main/docs/bringup.md) manuals. When using a tagged package, prefer documentation from the matching release/tag over newer instructions on `main`.
