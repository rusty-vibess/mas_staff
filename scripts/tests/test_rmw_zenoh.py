"""Exercise installation and selection for machines with multiple ROS distributions."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "utils/RMW_zenoh/scripts"))
import workstation


class InstallTests(unittest.TestCase):
    def test_independent_installs(self):
        for available in ({"humble"}, {"jazzy"}, {"humble", "jazzy"}, set()):
            with self.subTest(available=available):
                installed = set()
                attempts = []
                records = []

                def command(args, **kwargs):
                    if "apt-get" in args and "install" in args:
                        distro = args[-1].split("-")[1]
                        attempts.append(distro)
                        if distro in available:
                            installed.add(distro)
                    elif "-D" in args:
                        records.append(kwargs["input"].splitlines())

                with patch.object(workstation, "find_router", installed.__contains__), \
                        patch.object(Path, "is_file", return_value=True), \
                        patch("subprocess.run", side_effect=command):
                    if available:
                        workstation.install()
                        self.assertEqual(set(records[0]), available)
                    else:
                        with self.assertRaisesRegex(ValueError, "Install ROS 2"):
                            workstation.install()

                self.assertEqual(attempts, ["jazzy", "humble"])

    def test_existing_router_with_unwritable_record(self):
        with patch.object(workstation, "find_router", return_value=True), \
                patch("subprocess.run", side_effect=PermissionError) as command:
            workstation.install()
            self.assertEqual(command.call_count, 1)


class RunTests(unittest.TestCase):
    def test_distro_selection(self):
        for active, explicit, record, available, expected in (
            ("jazzy", "humble", "jazzy", ("humble", "jazzy"), "humble"),
            ("humble", "", "jazzy", ("humble", "jazzy"), "humble"),
            ("", "", "humble\njazzy", ("humble", "jazzy"), "jazzy"),
            ("", "", "jazzy", ("humble",), "humble"),
            ("", "", "", ("jazzy",), "jazzy"),
            ("", "jazzy", "humble", ("humble",), None),
        ):
            with self.subTest(active=active, explicit=explicit, record=record), \
                    patch.dict(os.environ, {"ROS_DISTRO": active, "DISTRO": explicit}, clear=True), \
                    patch.object(Path, "read_text", return_value=record), \
                    patch.object(workstation, "endpoints", return_value=["tcp/robot:7447"]), \
                    patch.object(workstation, "find_router", side_effect=lambda d: (
                        workstation.ROS_ROOT / d / workstation.ROUTER if d in available else None)), \
                    patch("os.execvpe") as execute:
                if expected:
                    workstation.run()
                    self.assertEqual(execute.call_args.args[1][-1], str(workstation.ROS_ROOT / expected / workstation.ROUTER))
                else:
                    with self.assertRaisesRegex(ValueError, "jazzy"):
                        workstation.run()

    def test_target_validation(self):
        for targets, port in (("", "7447"), ("robot,", "7447"), ("999.0.0.1", "7447"),
                              ("robot", "0"), ("robot", "65536"), ("robot;host", "7447")):
            with self.subTest(targets=targets, port=port), \
                    patch.object(Path, "read_text", return_value=f"ZENOH_TARGETS={targets}\nZENOH_PORT={port}"), \
                    self.assertRaises(ValueError):
                workstation.endpoints()


if __name__ == "__main__":
    unittest.main()
