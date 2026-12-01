"""Exercise the robot launch file inside each distribution's bringup image."""

import os
from pathlib import Path
from runpy import run_path
import subprocess
import unittest
from unittest.mock import patch

from launch import LaunchContext


class CameraTests(unittest.TestCase):
    def setUp(self):
        distro = os.environ["ROS_DISTRO"]
        launch_dir = Path(__file__).resolve().parents[1] / "workspace/tb/launch"
        self.launch_file = launch_dir / f"tb_{distro}.launch.py"
        self.launch_robot = run_path(str(self.launch_file))["_launch_robot"]
        self.env = {"ROBOT_NAME": "tb_111", "USE_OPENCR": "false"}

    def test_disabled_camera_ignores_bad_settings(self):
        with patch.dict(os.environ, {**self.env, "USE_CAMERA": "false", "CAMERA_FPS": "bad"}):
            with patch("workspace.services.camera.Node") as encoder:
                self.launch_robot(LaunchContext())
                encoder.assert_not_called()

    def test_camera_without_opencr(self):
        cases = [
            ({}, (1080, 720, 24, 5000000)),
            ({"CAMERA_RESOLUTION": "640x480", "CAMERA_FPS": "15", "CAMERA_BITRATE_BPS": "900000"},
             (640, 480, 15, 900000)),
        ]
        for settings, (width, height, fps, bitrate) in cases:
            with self.subTest(settings=settings), patch.dict(
                os.environ, {**self.env, "USE_CAMERA": "true", **settings}, clear=True
            ):
                with patch("workspace.services.camera.Node") as encoder:
                    actions = self.launch_robot(LaunchContext())
                    self.assertIn(encoder.return_value, actions)
                    encoder.assert_called_once_with(
                        package="ros_video_encoder", executable="encoder", namespace="/tb_111",
                        parameters=[{"width": width, "height": height, "fps": fps, "bitrate_bps": bitrate}],
                        output="screen",
                    )

    def test_installed_encoder_starts_without_opencr(self):
        # A zero bitrate makes the real encoder exit before opening the camera.
        result = subprocess.run(
            ["ros2", "launch", "--noninteractive", str(self.launch_file)],
            env={**os.environ, **self.env, "USE_CAMERA": "true", "MANAGED_GATEWAY": "false",
                 "CAMERA_RESOLUTION": "640x480", "CAMERA_FPS": "15", "CAMERA_BITRATE_BPS": "0"},
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=15,
        )
        self.assertIn("bitrate_bps must be between", result.stdout)


if __name__ == "__main__":
    unittest.main()
