import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("config-snapshot.py")


class ConfigSnapshotTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "temporary home"
        self.home.mkdir()
        self.config = self.home / ".config" / "editor settings.json"
        self.config.parent.mkdir()
        self.config.write_bytes(b'{"before": true}\n')
        self.config.chmod(0o640)
        self.name = str(self.config.relative_to(self.home))
        self.absent = self.home / ".config" / "new config.lua"

    def run_snapshot(self, *args, success=True):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout.strip()

    def test_backup_preview_restore_and_undo(self):
        snapshot = Path(
            self.run_snapshot(
                "backup", self.name, str(self.absent.relative_to(self.home))
            )
        )
        self.assertEqual(stat.S_IMODE(snapshot.stat().st_mode), 0o700)
        self.config.write_bytes(b'{"after": true}\n')
        self.config.chmod(0o600)
        self.absent.write_bytes(b"return {}")

        before_preview = set(snapshot.parent.iterdir())
        self.assertIn(f"Remove {self.absent}", self.run_snapshot("restore", snapshot))
        self.assertEqual(set(snapshot.parent.iterdir()), before_preview)
        self.assertEqual(self.config.read_bytes(), b'{"after": true}\n')
        self.assertTrue(self.absent.is_file())

        applied = self.run_snapshot("restore", snapshot, "--apply")
        safety = Path(applied.splitlines()[0].removeprefix("Pre-restore snapshot: "))
        self.assertEqual(self.config.read_bytes(), b'{"before": true}\n')
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o640)
        self.assertFalse(self.absent.exists())

        self.run_snapshot("restore", safety, "--apply")
        self.assertEqual(self.config.read_bytes(), b'{"after": true}\n')
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o600)
        self.assertEqual(self.absent.read_bytes(), b"return {}")

    def test_corrupt_backup_changes_no_live_file(self):
        snapshot = Path(self.run_snapshot("backup", self.name))
        (snapshot / "files" / self.name).write_bytes(b"bad")
        self.config.write_bytes(b"keep this")
        self.run_snapshot("restore", snapshot, "--apply", success=False)
        self.assertEqual(self.config.read_bytes(), b"keep this")
        self.assertEqual(list(snapshot.parent.iterdir()), [snapshot])

    def test_rejects_outside_and_symlink_paths(self):
        outside = self.home.parent / "outside"
        outside.mkdir()
        sensitive = outside / "secret"
        sensitive.write_bytes(b"do not copy")
        alias = self.home / "alias"
        alias.symlink_to(outside, target_is_directory=True)
        for invalid in ("../outside/secret", str(sensitive), "alias/secret"):
            with self.subTest(path=invalid):
                self.run_snapshot("backup", invalid, success=False)
        self.assertFalse((self.home / ".local").exists())
        self.assertEqual(sensitive.read_bytes(), b"do not copy")

    def test_refuses_symlink_inserted_after_backup(self):
        snapshot = Path(self.run_snapshot("backup", self.name))
        outside = self.home.parent / "outside"
        outside.write_bytes(b"untouched")
        self.config.unlink()
        self.config.symlink_to(outside)
        self.run_snapshot("restore", snapshot, "--apply", success=False)
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(outside.read_bytes(), b"untouched")

    def test_rejects_escape_in_manifest(self):
        snapshot = Path(self.run_snapshot("backup", self.name))
        manifest = snapshot / "manifest.json"
        contents = json.loads(manifest.read_text())
        contents["files"][0]["path"] = "../outside"
        manifest.write_text(json.dumps(contents))
        self.run_snapshot("restore", snapshot, "--apply", success=False)
        self.assertEqual(self.config.read_bytes(), b'{"before": true}\n')


if __name__ == "__main__":
    unittest.main()
