#!/usr/bin/env bash
set -eo pipefail

apt-get update
apt-get install -y --no-install-recommends cmake curl \
    "ros-${ROS_DISTRO}-ament-cmake" "ros-${ROS_DISTRO}-ffmpeg-image-transport-msgs"

# pin both robot images to the same encoder revision
revision=174ea20abcb231bd93fd57c01bf0ebfaa5d929e0
mkdir /tmp/encoded_ros_video
curl -fsSL --retry 3 "https://codeload.github.com/rusty-vibess/encoded_ros_video/tar.gz/$revision" \
    | tar -xz --strip-components=1 -C /tmp/encoded_ros_video

source "/opt/ros/$ROS_DISTRO/setup.bash"
# only the encoder runs onboard
cmake -S /tmp/encoded_ros_video/encoding -B /tmp/build-encoder \
    -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DCMAKE_INSTALL_PREFIX="/opt/ros/$ROS_DISTRO"
cmake --build /tmp/build-encoder --parallel 2
# stage the encoder under its ROS prefix for the final image to copy
DESTDIR=/tmp/encoder-install cmake --install /tmp/build-encoder
