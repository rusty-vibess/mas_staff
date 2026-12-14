# MAS Zenoh router

Run one router on the workstation to reach all the Pis in your group. Start each Pi with its usual TurtleBot bringup command.

1. Extract the utility archive, enter `RMW_zenoh/` and run `make install`. This creates `.env` and installs the Zenoh dependency for each available ROS 2 Humble or Jazzy installation.
2. Edit `.env`. For two Pis, set `ZENOH_TARGETS=192.168.0.111,192.168.0.112`, substituting their addresses. Set `ZENOH_PORT` to the TCP port shared by those routers (default 7447).
3. Run `make run` and keep the terminal open. Ctrl-C stops the router. To select a distribution explicitly, use `make run DISTRO=humble` or `make run DISTRO=jazzy`.

In a second terminal, source the matching ROS installation, set `RMW_IMPLEMENTATION=rmw_zenoh_cpp` and export your group's `ROS_DOMAIN_ID`. Run `ros2 topic list` and check for both robot namespaces.

## Standalone updates

Stop the router before running `make check-update` and `make update MODULE=RMW_zenoh`. The updater verifies the release, preserves local `.env` settings and keeps one backup in `../.RMW_zenoh.previous/`. `manifest.conf` identifies the installed version.

Set `AUTO_UPDATE=true` in `.env` to apply eligible updates automatically. The default is `false`. For bundled copies, the parent package also supports `make update-all`.

Stop the router and run `make rollback` to restore the last backup offline. This discards the current installation, consumes the backup and sets `AUTO_UPDATE=false`. For an independently updated bundled router, `make rollback MODULE=RMW_zenoh` from the parent package also disables automatic updates in the parent.

## Dev notes

- **Routing.** Each Pi starts a router before its drivers. The workstation router connects to the Pi addresses in `ZENOH_TARGETS` on `ZENOH_PORT`. ROS nodes on each machine connect to their local router as peers.
- **Discovery.** Humble and Jazzy disable multicast scouting. We keep that default and use the configured Pi addresses. Look for `scouting.multicast.enabled` in the router and session config files under `$(ros2 pkg prefix --share rmw_zenoh_cpp)/config/`.
- **Queue tuning.** Edit `router_profile` in `scripts/zenoh_router.sh`. Pi and workstation routers use 16 KiB batches, one batch in the normal-data queue, a 100 µs wait for space before dropping droppable traffic, and a 15 ms deadline for fragmented messages. These settings apply only to the router process.
