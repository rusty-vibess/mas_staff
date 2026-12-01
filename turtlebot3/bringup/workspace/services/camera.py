"""Launch the upstream video encoder with the robot's camera settings."""

import os

from launch.conditions import IfCondition
from launch.substitutions import EnvironmentVariable
from launch_ros.actions import Node

from workspace.robot_config import robot_name


def camera_actions(context):
    if not IfCondition(EnvironmentVariable("USE_CAMERA", default_value="false")).evaluate(context):
        return []

    try:
        width, height = map(int, os.environ.get("CAMERA_RESOLUTION", "1080x720").split("x"))
        fps = int(os.environ.get("CAMERA_FPS", "24"))
        bitrate = int(os.environ.get("CAMERA_BITRATE_BPS", "5000000"))
    except ValueError as error:
        raise ValueError(
            "Use WIDTHxHEIGHT for CAMERA_RESOLUTION and integers for CAMERA_FPS and CAMERA_BITRATE_BPS"
        ) from error

    return [
        Node(
            package="ros_video_encoder",
            executable="encoder",
            namespace=f"/{robot_name()}",
            parameters=[{"width": width, "height": height, "fps": fps, "bitrate_bps": bitrate}],
            output="screen",
        )
    ]
