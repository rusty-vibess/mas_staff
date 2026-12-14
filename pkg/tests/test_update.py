"""Run the public Make interface against locally exported releases."""

import fcntl
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pkg.export import export
from pkg.manifest import read_manifest
from pkg.update.install import install, rollback, unpack


REPO = Path(__file__).resolve().parents[2]
ROBOT = Path("turtlebot3")
UTILITY = Path("utils/RMW_zenoh")
# intercept transport in the child python process, including cache misses
TRANSPORT = """
import os
import urllib.request
from urllib.error import URLError
from pathlib import Path


def fetch(url, timeout):
    if os.environ.get("OFFLINE"):
        raise URLError("offline")

    file = Path(os.environ["RELEASES"]) / url.split("/")[-1]
    if file.name == "releases.json":
        assert timeout == 2

    return file.open("rb")


urllib.request.urlopen = fetch
"""


class Updates(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(work.name)
        self.releases = Path.cwd() / "releases"
        self.root = Path.cwd() / "installed/turtlebot3"
        self.child = self.root / UTILITY
        self.catalogue = {}
        Path("transport").mkdir()
        Path("transport/sitecustomize.py").write_text(TRANSPORT)
        self.env = dict(os.environ, RELEASES=str(self.releases), XDG_CACHE_HOME=work.name,
                        PYTHONPATH=str(Path.cwd() / "transport"), MODULE="")
        self.env.pop("AUTO_UPDATE", None)
        shutil.copytree(REPO / UTILITY, UTILITY, ignore=shutil.ignore_patterns(".env"))
        ROBOT.mkdir()
        for name in (".env", "Makefile"):
            shutil.copy2(REPO / ROBOT / name, ROBOT)

        (ROBOT / "manifest.conf").write_text(
            'PACKAGE_NAME=turtlebot3\nPACKAGE_VERSION=1.4.0\nPACKAGE_UTILS="RMW_zenoh"\n'
            'BOOTSTRAP_VERSION=1.0.3\nBRINGUP_VERSION=1.4.0\n')
        (UTILITY / "manifest.conf").write_text("PACKAGE_NAME=RMW_zenoh\nPACKAGE_VERSION=1.0.0\n")
        shutil.copytree(REPO / ROBOT / "make", ROBOT / "make")
        makefile = ROBOT / "Makefile"
        makefile.write_text(makefile.read_text().replace(
            "##@ Main commands", "##@ Main commands\nprobe: mast-head\n\t@echo Old recipe\n"))
        initial = export(ROBOT, self.releases)
        unpack(initial, self.root.parent, ROBOT.name)
        (self.root / ".env").write_text("ROBOT_NAME=tb_111\n# local\nEXTRA=value\n")
        (self.child / ".env").write_text("ZENOH_TARGETS=192.168.0.111\n")
        (self.root / "obsolete").touch()
        makefile.write_text(makefile.read_text().replace("Old recipe", "New recipe"))
        self.publish(UTILITY, "1.0.1")
        self.publish(ROBOT, "1.4.1")
        self.publish(UTILITY, "1.0.10")

    def publish(self, source, version):
        path = source / "manifest.conf"
        path.write_text(re.sub(r"PACKAGE_VERSION=.*", f"PACKAGE_VERSION={version}", path.read_text()))
        archive = export(source, self.releases)
        self.catalogue[source.name] = dict(
            version=version, url=f"https://example.org/{archive.name}",
            sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
        (self.releases / "releases.json").write_text(json.dumps(self.catalogue))

        return archive

    def make(self, *args, answer="", success=True, **env):
        result = subprocess.run(["make", *args], cwd=self.root, env=self.env | env, input=answer,
                                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=10)
        self.assertEqual(result.returncode == 0, success, result.stdout)

        return result.stdout

    def test_help_skips_updates(self):
        for root in (self.root, self.child):
            for goals in ((), ("help",)):
                with self.subTest(package=root.name, goals=goals):
                    output = self.make("-C", str(root), *goals, AUTO_UPDATE="true")
                    self.assertIn("Usage:", output)
                    self.assertNotIn("Updates available", output)
                    self.assertFalse(Path("mas_staff/releases.json").exists())

        self.assertEqual(read_manifest(self.root).version, "1.4.0")
        self.assertEqual(read_manifest(self.child).version, "1.0.0")

    def test_notice_cache_and_offline(self):
        self.assertIn("Old recipe", self.make("probe", OFFLINE="1"))
        output = self.make("probe")
        self.assertIn("\033[33m!!!\033[0m Updates available", output)
        self.assertIn("\033[36m→\033[0m \033[33m1.0.10\033[0m", output)
        rows = [line for line in re.sub(r"\033\[\d+m", "", output).splitlines() if "→" in line]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].index("→"), rows[1].index("→"))
        self.assertIn("Updates available", self.make("probe", OFFLINE="1"))
        self.assertIn("Old recipe", self.make("probe", AUTO_UPDATE="true", OFFLINE="1"))
        self.assertIn("offline", self.make("check-update", OFFLINE="1", success=False))
        os.utime(Path("mas_staff/releases.json"), (0, 0))
        self.assertNotIn("Updates available", self.make("probe", OFFLINE="1"))
        self.assertEqual(read_manifest(self.root).version, "1.4.0")

    def test_standalone_utility(self):
        archive = self.releases / "util-RMW_zenoh-1.0.1.tar.gz"
        self.root = unpack(archive, Path.cwd() / "utility", "RMW_zenoh")
        self.assertIn("RMW_zenoh", self.make("check-update"))
        self.make("update", "MODULE=RMW_zenoh")
        self.assertEqual(read_manifest(self.root).version, "1.0.10")
        self.assertFalse((self.root / ".env").exists())
        self.assertFalse((self.root / "pkg/export.py").exists())
        self.make("rollback", OFFLINE="1")
        self.assertEqual(read_manifest(self.root).version, "1.0.1")
        self.assertIn("AUTO_UPDATE=false", (self.root / ".env").read_text())
        self.assertIn("ZENOH_PORT=7447", (self.root / ".env").read_text())

    def test_running_recipe_locks_bundle(self):
        makefile = self.root / "Makefile"
        makefile.write_text(makefile.read_text().replace(
            "@echo Old recipe", "@python3 -m pkg.update update-all"))
        self.assertIn("busy", self.make("probe", success=False))

    def test_checkout_bypass(self):
        (self.root / ".git").mkdir()
        self.assertNotIn("Updates available", self.make("probe", AUTO_UPDATE="true"))
        self.make("update-all", success=False)
        self.assertIn("standalone", self.make("rollback", success=False))
        self.assertEqual(read_manifest(self.root).version, "1.4.0")

    def test_update_all(self):
        inode = self.root.stat().st_ino
        self.make("update-all")
        self.assertEqual(inode, self.root.stat().st_ino)
        self.assertEqual(read_manifest(self.root).version, "1.4.1")
        self.assertEqual(read_manifest(self.child).version, "1.0.10")
        self.assertFalse((self.root / "obsolete").exists())
        self.assertTrue((self.root.parent / ".turtlebot3.previous/obsolete").exists())
        settings = (self.root / ".env").read_text()
        self.assertIn("ROBOT_NAME=tb_111\n# local\nEXTRA=value", settings)
        self.assertEqual(settings.count("ROBOT_NAME="), 1)
        self.assertIn("AUTO_UPDATE=true", settings)
        self.assertIn("ZENOH_TARGETS=192.168.0.111", (self.child / ".env").read_text())
        self.assertIn("ZENOH_PORT=7447", (self.child / ".env").read_text())
        self.assertIn("No updates available", self.make("check-update"))

    def test_selection_and_downgrade(self):
        self.make("update", "MODULE=RMW_zenoh")
        self.assertEqual(read_manifest(self.child).version, "1.0.10")
        self.assertEqual(read_manifest(self.root).version, "1.4.0")
        output = self.make("update", answer="1\nn\n", success=False)
        self.assertIn("Downgrade RMW_zenoh", output)
        self.assertEqual(read_manifest(self.child).version, "1.0.10")
        self.assertIn("Manual update required", self.make("probe", AUTO_UPDATE="true"))
        self.make("update", answer="1\ny\n")
        self.assertEqual(read_manifest(self.child).version, "1.0.1")

    def test_automatic(self):
        shutil.copy2(ROBOT / ".env", self.root)
        output = self.make("probe")
        self.assertEqual(output.count("New recipe"), 1)
        self.assertNotIn("Old recipe", output)
        self.assertEqual(read_manifest(self.child).version, "1.0.10")
        output = self.make("help")
        self.assertIn("TurtleBot setup v1.4.1", output)
        self.assertIn("Auto-update: enabled", output)

    def test_auto_update_opt_out(self):
        (self.root / ".env").write_text("AUTO_UPDATE=false\n")
        self.assertIn("Old recipe", self.make("probe"))
        output = self.make("help")
        self.assertIn("TurtleBot setup v1.4.0", output)
        self.assertIn("Auto-update: disabled", output)
        self.assertIn("Auto-update: enabled", self.make("help", AUTO_UPDATE="true"))
        self.assertIn("New recipe", self.make("probe", AUTO_UPDATE="true"))
        self.assertEqual(read_manifest(self.root).version, "1.4.1")
        self.assertIn("Auto-update: disabled", self.make("help"))

    def test_bootstrap_change(self):
        manifest = ROBOT / "manifest.conf"
        manifest.write_text(manifest.read_text().replace("BOOTSTRAP_VERSION=1.0.3", "BOOTSTRAP_VERSION=2.0.0"))
        self.publish(ROBOT, "1.5.0")
        self.assertIn("Manual update required", self.make("probe", AUTO_UPDATE="true"))
        self.assertEqual(read_manifest(self.root).version, "1.4.0")

    def test_busy_and_corrupt(self):
        descriptor = os.open(self.root, os.O_RDONLY)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH)
            self.assertIn("busy", self.make("update-all", success=False))
            self.assertIn("busy", self.make("-C", str(self.child), "update-all", success=False))
            self.assertIn("busy", self.make("rollback", success=False))
        finally:
            os.close(descriptor)

        archive = self.publish(ROBOT, "1.4.2")
        archive.write_bytes(b"corrupt")
        self.assertIn("SHA-256 mismatch", self.make("update-all", success=False))
        self.assertTrue((self.root / "obsolete").exists())

    def test_manual_rollback(self):
        config = self.root / ".env"
        with config.open("a") as settings:
            settings.write('export AUTO_UPDATE="true"\n')

        inode = self.root.stat().st_ino
        self.make("update-all")
        backup = self.root.parent / ".turtlebot3.previous"
        (self.root / "failed").touch()
        self.make("rollback", "help", success=False)
        self.assertIn("1.4.0", self.make("rollback", OFFLINE="1"))
        self.assertEqual(self.root.stat().st_ino, inode)
        self.assertTrue((self.root / "obsolete").exists())
        self.assertFalse((self.root / "failed").exists())
        self.assertFalse(backup.exists())
        self.assertEqual(read_manifest(self.child).version, "1.0.0")
        self.assertIn("ROBOT_NAME=tb_111\n# local\nEXTRA=value", config.read_text())
        self.assertIn("AUTO_UPDATE=false", config.read_text())
        self.assertIn("Old recipe", self.make("probe"))
        self.assertIn("No backup", self.make("rollback", success=False))
        self.make("update-all")
        self.assertEqual(read_manifest(backup).version, "1.4.0")

    def test_bundled_rollback(self):
        with (self.root / ".env").open("a") as settings:
            settings.write("AUTO_UPDATE=true\n")

        self.make("update", "MODULE=RMW_zenoh")
        self.make("rollback", "MODULE=RMW_zenoh", OFFLINE="1")
        self.assertIn("AUTO_UPDATE=false", (self.child / ".env").read_text())
        self.assertIn("ZENOH_TARGETS=192.168.0.111", (self.child / ".env").read_text())
        self.assertIn("Old recipe", self.make("probe"))
        self.assertEqual(read_manifest(self.child).version, "1.0.0")

    def test_rollback_failure_preserves_both_installs(self):
        self.make("update", "MODULE=RMW_zenoh")
        backup = self.child.parent / ".RMW_zenoh.previous"
        configs = {path / ".env": (path / ".env").read_bytes() for path in (self.root, self.child, backup)}
        replace = Path.replace

        def fail_parent(path, target):
            if target == self.root / ".env":
                raise OSError("read-only")

            return replace(path, target)

        with patch.object(Path, "replace", fail_parent), self.assertRaisesRegex(OSError, "read-only"):
            rollback(self.child)

        for path, contents in configs.items():
            self.assertEqual(path.read_bytes(), contents)

        self.assertEqual(read_manifest(self.child).version, "1.0.10")
        self.assertEqual(read_manifest(backup).version, "1.0.0")
        self.make("-C", str(self.child), "rollback")

    def test_invalid_backup(self):
        self.make("update-all")
        backup = self.root.parent / ".turtlebot3.previous"
        (backup / "utils/RMW_zenoh/Makefile").rename(backup / "missing")
        self.assertIn("incomplete package", self.make("rollback", success=False))
        self.assertEqual(read_manifest(self.root).version, "1.4.1")
        self.assertTrue((backup / "obsolete").exists())

    def test_interrupted_restore(self):
        self.make("update-all")
        backup = self.root.parent / ".turtlebot3.previous"
        settings = (backup / ".env").read_bytes()
        rename = Path.rename

        def interrupted(path, destination):
            if path == backup / "manifest.conf":
                raise KeyboardInterrupt

            return rename(path, destination)

        with patch.object(Path, "rename", interrupted), self.assertRaises(KeyboardInterrupt):
            rollback(self.root)

        self.assertEqual(read_manifest(self.root).version, "1.4.1")
        self.assertEqual((backup / ".env").read_bytes(), settings)
        self.make("rollback")

    def test_failed_install(self):
        archive = self.publish(ROBOT, "1.4.2")
        rename = Path.rename

        def interrupted(path, destination):
            if destination == self.root / "manifest.conf" and path.parent.name == "turtlebot3":
                raise OSError("interrupted")

            return rename(path, destination)

        with patch("pkg.update.install.urlopen", return_value=archive.open("rb")), \
                patch.object(Path, "rename", interrupted), self.assertRaisesRegex(OSError, "interrupted"):
            install(self.root, self.catalogue["turtlebot3"])

        self.assertTrue((self.root / "obsolete").exists())
        self.assertEqual(read_manifest(self.root).version, "1.4.0")
        self.make("update-all")

    def test_invalid_archive_paths(self):
        archive = Path("invalid.tar.gz")
        for name in ("../escape", "turtlebot3/../escape", "/absolute", "other/file"):
            with tarfile.open(archive, "w:gz") as output:
                output.addfile(tarfile.TarInfo(name), io.BytesIO())

            with self.assertRaises(ValueError):
                unpack(archive, Path("unpacked"), "turtlebot3")

        with tarfile.open(archive, "w:gz") as output:
            link = tarfile.TarInfo("turtlebot3/link")
            link.type = tarfile.SYMTYPE
            link.linkname = "../escape"
            output.addfile(link)

        with self.assertRaises(ValueError):
            unpack(archive, Path("unpacked"), "turtlebot3")


if __name__ == "__main__":
    unittest.main()
