# MAS Zenoh router

Run one router on the workstation to reach all the Pis in your group. Start each Pi with its usual TurtleBot bringup command.

1. Extract the utility archive, enter `RMW_zenoh/` and run `make install`. This creates `.env` and installs the Zenoh dependency for each available ROS 2 Humble or Jazzy installation.
2. Edit `.env`. For two Pis, set `ZENOH_TARGETS=192.168.0.111,192.168.0.112`, substituting their addresses. Set `ZENOH_PORT` to the TCP port shared by those routers (default 7447).
3. Run `make run` and keep the terminal open. Ctrl-C stops the router. To select a distribution explicitly, use `make run DISTRO=humble` or `make run DISTRO=jazzy`.

In a second terminal, source the matching ROS installation, set `RMW_IMPLEMENTATION=rmw_zenoh_cpp` and export your group's `ROS_DOMAIN_ID`. Run `ros2 topic list` and check for both robot namespaces.
