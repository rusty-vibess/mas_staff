import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from configure_docker_gc import configure


RULE = {"all": True, "maxUsedSpace": "2GB"}
ENABLE = ["systemctl", "enable", "--now", "docker"]
RESTART = ["systemctl", "restart", "docker"]


class DockerGCTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "daemon.json"
        self.active = False
        self.fail_once = None
        self.commands = []
        mock_run = patch("configure_docker_gc.subprocess.run", side_effect=self.run_command)
        mock_run.start()
        self.addCleanup(mock_run.stop)

    def run_command(self, args, check=False):
        self.commands.append(args)
        if args[0] == "dockerd":
            self.assertEqual(args[:3], ["dockerd", "--validate", "--config-file"])
            candidate = json.loads(Path(args[3]).read_bytes())
            self.assertIn(RULE, candidate["builder"]["gc"]["policy"])
            if "invalid-directive" in candidate:
                raise subprocess.CalledProcessError(1, args)
        elif args == ["systemctl", "is-active", "--quiet", "docker"]:
            return subprocess.CompletedProcess(args, 0 if self.active else 3)
        elif args not in (ENABLE, RESTART):
            self.fail(f"Unexpected command {args}")
        if args == self.fail_once:
            self.fail_once = None
            self.assertTrue(check)
            raise subprocess.CalledProcessError(1, args)
        return subprocess.CompletedProcess(args, 0)

    def test_fresh_install_starts_inactive_docker(self):
        configure(self.path, True)
        expected = {"builder": {"gc": {"enabled": True, "policy": [RULE]}}}
        self.assertEqual(json.loads(self.path.read_bytes()), expected)
        self.assertEqual(self.commands[-1], ENABLE)
        self.assertNotIn(RESTART, self.commands)

    def test_merge_and_idempotent_rerun(self):
        self.active = True
        older_rule = {"maxUsedSpace": "512MB", "filter": ["type=source.local"]}
        config = {
            "log-driver": "local",
            "builder": {"gc": {"enabled": False, "policy": [older_rule]}},
        }
        self.path.write_text(json.dumps(config))
        self.path.chmod(0o600)
        configure(self.path, True)
        config["builder"]["gc"].update(enabled=True, policy=[older_rule, RULE])
        self.assertEqual(json.loads(self.path.read_bytes()), config)
        self.assertEqual(self.commands.count(RESTART), 1)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        before = self.path.stat()
        self.commands.clear()
        configure(self.path, True)
        self.assertEqual(self.path.stat().st_ino, before.st_ino)
        self.assertEqual(self.path.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertNotIn(RESTART, self.commands)

    def test_invalid_config_does_not_touch_live_file_or_service(self):
        for original in (b"{", b'{"builder":{"gc":{"policy":{}}}}',
                         b'{"invalid-directive":true}'):
            with self.subTest(original=original):
                self.path.write_bytes(original)
                with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                    configure(self.path, True)
                self.assertEqual(self.path.read_bytes(), original)
                self.assertFalse(any(args[0] == "systemctl" for args in self.commands))

    def test_failed_restart_restores_previous_config_and_recovers_service(self):
        original = b'{ "debug": false }\n'
        self.path.write_bytes(original)
        self.active = True
        self.fail_once = RESTART
        with self.assertRaises(subprocess.CalledProcessError):
            configure(self.path, True)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.commands[-2:], [RESTART, RESTART])

    def test_failed_first_start_restores_absence(self):
        self.fail_once = ENABLE
        with self.assertRaises(subprocess.CalledProcessError):
            configure(self.path, True)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
