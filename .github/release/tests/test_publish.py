"""Exercise the real exporter and release jobs against an in-memory asset list."""

import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish


TAG = "turtlebot3-v1.4.1"
STABLE = publish.STABLE


class Publication(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        env = patch.dict(os.environ, RELEASE_TAG=TAG, GH_REPO="owner/repo",
                         RUNNER_TEMP=folder.name, GITHUB_OUTPUT="output")
        env.start()
        self.addCleanup(env.stop)
        self.releases = {}
        self.blobs = {}
        self.add_release(TAG)
        self.fail_swap = False
        mock = patch.object(publish, "gh", self.gh)
        mock.start()
        self.addCleanup(mock.stop)
        Path("turtlebot3").mkdir()
        Path("turtlebot3/manifest.conf").write_text(
            'PACKAGE_NAME=turtlebot3\nPACKAGE_VERSION=1.4.1\nPACKAGE_UTILS="one"\n'
            'BRINGUP_VERSION=1.4.0\nBOOTSTRAP_VERSION=1.0.3\n')
        Path("turtlebot3/.env").touch()
        Path("utils/one").mkdir(parents=True)
        self.utility("1.0.0")
        Path("utils/one/.env.example").touch()
        Path("utils/one/.env").write_text("private")

    def utility(self, version):
        Path("utils/one/manifest.conf").write_text(f"PACKAGE_NAME=one\nPACKAGE_VERSION={version}\n")

    def add_release(self, tag):
        self.releases[tag] = dict(tag_name=tag, prerelease=False, draft=False, assets=[])

    def upload(self, tag, name, data):
        asset_id = len(self.blobs) + 1
        self.blobs[asset_id] = data
        self.releases[tag]["assets"].append(dict(
            name=name, state="uploaded", size=len(data), id=asset_id,
            digest="sha256:" + hashlib.sha256(data).hexdigest(),
            browser_download_url=f"https://example.org/download/{tag}/{name}"))

    def gh(self, command, action, *args):
        if action == "--paginate":
            return json.dumps([list(self.releases.values())])

        if action == "upload":
            path = Path(args[1])
            self.upload(args[0], path.name, path.read_bytes())
        elif action == "download":
            item = publish.assets(self.releases[args[0]])[args[2]]
            (Path(args[4]) / args[2]).write_bytes(self.blobs[item["id"]])
        elif action == "create":
            self.add_release(args[0])
        elif action == "--method" and "/releases/assets/" in args[1]:
            for asset in self.releases[STABLE]["assets"]:
                if str(asset["id"]) == args[1].split("/")[-1]:
                    if self.fail_swap and asset["name"] == "releases.next.json":
                        raise subprocess.CalledProcessError(1, "gh")

                    asset["name"] = args[-1].removeprefix("name=")
        elif action.endswith("/tags/" + STABLE):
            return json.dumps(self.releases[STABLE])
        elif "/commits/" in action:
            return "commit"
        elif action not in ("edit", "--method", "delete-asset"):
            self.fail((command, action, args))

        return ""

    def catalogue(self):
        asset = publish.assets(self.releases[STABLE])["releases.json"]

        return json.loads(self.blobs[asset["id"]])

    def release(self):
        publish.main("package")
        for distro in ("jazzy", "humble"):
            self.upload(TAG, f"turtlebot3-bringup-{distro}-docker-image-v1.4.0-arm64.tar.gz", b"image")

        publish.main("latest")

    def test_complete_and_repeated(self):
        self.release()
        self.assertEqual(set(self.catalogue()), {"turtlebot3", "one"})
        count = len(self.blobs)
        publish.main("package")
        publish.main("latest")
        self.assertEqual(len(self.blobs), count)
        with tarfile.open("tmp/pkg-exports/" + TAG + ".tar.gz") as archive:
            self.assertIn("turtlebot3/utils/one/manifest.conf", archive.getnames())
            self.assertNotIn("turtlebot3/utils/one/.env", archive.getnames())

    def test_incomplete_and_prerelease(self):
        publish.main("package")
        with self.assertRaises(ValueError):
            publish.main("latest")

        self.releases[TAG]["prerelease"] = True
        self.release()
        self.assertNotIn(STABLE, self.releases)
        os.environ["RELEASE_TAG"] = "turtlebot3-v1.4.2"
        self.add_release("turtlebot3-v1.4.2")
        with self.assertRaises(ValueError):
            publish.main("package")

    def test_independent_utility_and_failed_swap(self):
        self.release()
        original = self.catalogue()
        self.utility("1.0.10")
        os.environ["RELEASE_TAG"] = "v2.0.0"
        self.add_release("v2.0.0")
        publish.main("package")
        self.fail_swap = True
        with self.assertRaises(subprocess.CalledProcessError):
            publish.main("latest")

        self.assertEqual(self.catalogue(), original)
        self.fail_swap = False
        publish.main("latest")
        self.assertEqual(self.catalogue()["one"]["version"], "1.0.10")
        self.assertEqual(self.catalogue()["turtlebot3"], original["turtlebot3"])
        self.utility("1.0.2")
        os.environ["RELEASE_TAG"] = "v3.0.0"
        self.add_release("v3.0.0")
        publish.main("package")
        publish.main("latest")
        self.assertEqual(self.catalogue()["one"]["version"], "1.0.10")


if __name__ == "__main__":
    unittest.main()
