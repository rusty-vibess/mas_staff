"""Exercise the bringup gate in a real ROS launch loop without robot hardware."""

import os
import sys
import unittest
from unittest.mock import Mock, patch

from launch import LaunchService
from launch.actions import ExecuteProcess, OpaqueFunction, TimerAction

from workspace.utils.launch import robot_launch_description


class ZenohLaunchTests(unittest.TestCase):
    def run_bringup(self, rmw, router_script="", driver_actions=()):
        launch_robot = Mock(return_value=list(driver_actions))
        router = ExecuteProcess(cmd=[sys.executable, "-uc", router_script], name="rmw_zenohd")
        with patch.dict(os.environ), patch(
            "workspace.utils.launch.ExecuteProcess", return_value=router
        ) as start_router:
            if rmw is None:
                os.environ.pop("RMW_IMPLEMENTATION", None)
            else:
                os.environ["RMW_IMPLEMENTATION"] = rmw

            service = LaunchService(noninteractive=True)
            service.include_launch_description(robot_launch_description(launch_robot))
            status = service.run()

        return status, launch_robot.call_count, start_router.call_count

    def test_fast_dds_starts_drivers_directly(self):
        for rmw in (None, "rmw_fastrtps_cpp"):
            with self.subTest(rmw=rmw):
                self.assertEqual(self.run_bringup(rmw), (0, 1, 0))

    def test_split_readiness_and_clean_router_shutdown(self):
        script = """
import time
print('Started Zenoh rou', end='')
time.sleep(0.1)
print('ter with id a')
"""

        def survived_router(context):
            self.fail("Bringup kept running after the router closed")

        driver = TimerAction(period=2.0, actions=[OpaqueFunction(function=survived_router)])
        self.assertEqual(self.run_bringup("rmw_zenoh_cpp", script, [driver]), (0, 1, 1))

    def test_router_exits_before_readiness(self):
        script = "import sys; print('Started Zenoh router with id a', file=sys.stderr); sys.exit(2)"
        self.assertEqual(self.run_bringup("rmw_zenoh_cpp", script), (1, 0, 1))

    def test_readiness_timeout_fails_bringup(self):
        script = "import time; print('starting'); time.sleep(25)"
        self.assertEqual(self.run_bringup("rmw_zenoh_cpp", script), (1, 0, 1))

    def test_repeated_readiness_and_router_loss(self):
        script = """
import time
print('Started Zenoh router with id a')
time.sleep(0.1)
print('Started Zenoh router with id a')
raise SystemExit(2)
"""
        self.assertEqual(self.run_bringup("rmw_zenoh_cpp", script), (1, 1, 1))


if __name__ == "__main__":
    unittest.main()
