# Changelog

## `turtlebot3 v1.5.1`

- Enable automatic updates on new standalone installations. Set `AUTO_UPDATE=false` in `.env` to opt out. Upgrades preserve existing settings.
- Show the installed version and auto-update setting with `make` or `make help` without checking for updates.

## `turtlebot3 v1.5.0`

- Bundle RMW_zenoh 1.1.0 with bringup 1.4.0 and bootstrap 1.0.3.
- Move package versions into `manifest.conf` and publish available releases in `releases.json`.
- Show available updates in Make. Use `make update` for one module or `make update-all` for the package and its utilities.
- Preserve local `.env` settings and keep a backup when updating. Automatic updates are opt-in with `AUTO_UPDATE=true`.
- Install 1.5.0 manually on [robots running 1.4.0](README.md#moving-from-turtlebot-140) to enable future updates.

## `RMW_zenoh v1.1.0`

- Update the router independently with `make update MODULE=RMW_zenoh` from a standalone or bundled installation.
- Keep workstation settings in `.env` and record the utility version in `manifest.conf`.

## `turtlebot3 v1.3.0`

- Ship bringup 1.3.0 with H.264 camera streaming and bootstrap 1.0.2.
- Publish the package and versioned ARM64 images together. Robots download images from GitHub or build locally.

## `turtlebot3 v1.1.1`

- Export portable archives without platform-specific metadata.

## `turtlebot3 v1.1.0`

- Renamed the TurtleBot package directory to `turtlebot3/`.
- Added TurtleBot bootstrapping and bringup documentation and updated the README.
- Renamed the `.env` setting `TB_WATCHDOG` to `CMD_VEL_GUARD` and aligned the guard's code and node names.
- Split the Humble and Jazzy Compose services around shared ROS settings; the Make commands remain unchanged.
- Added `make shell-jazzy` and `make shell-humble` to open a shell in a running or temporary robot container.
- Added a root `make pkg` command to export versioned package archives.
- Renamed `TURTLEBOT_VERSION` to `PACKAGE_VERSION` for package exports.
- Added `BRINGUP_VERSION` as an informational version for the bringup component.
- Automatically remove unused, untagged TurtleBot images after a successful build.
- Grouped the command guards and managed gateway under `workspace/services/`.
- Handle managed routes that have already been removed when their leases expire.
- Updated bootstrap to v1.0.1 for the snapshot naming and OpenCR flash record path changes; dependency and firmware pins are unchanged.
