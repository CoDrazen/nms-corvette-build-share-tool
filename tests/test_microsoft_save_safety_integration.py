"""Opt-in tests against private copied fixtures; never point these at live saves."""

import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import microsoft_save_safety as safety


@unittest.skipUnless(os.environ.get("NMS_MS_BASELINE") and os.environ.get("NMS_MS_PREPARED"),
                     "private Microsoft fixture paths were not provided")
class MicrosoftSafetyIntegrationTests(unittest.TestCase):
    def setUp(self):
        base = Path(os.environ["NMS_MS_BASELINE"]).resolve()
        prepared = Path(os.environ["NMS_MS_PREPARED"]).resolve()
        allowed = (PROJECT / "test-saves" / "microsoft-real").resolve()
        if base.parent != allowed or prepared.parent != allowed:
            self.fail("Fixtures must be private project test copies, never live saves")
        self.temp = tempfile.TemporaryDirectory(prefix="nms-ms-safety-", dir=PROJECT)
        self.addCleanup(self.temp.cleanup)
        self.root = safety._native_path(self.temp.name)
        self.source, self.prepared = self.root / "source", self.root / "prepared"
        self.source.mkdir()
        self.prepared.mkdir()
        for kind in ("xgs", "wgs"):
            shutil.copytree(safety._native_path(base / kind), self.source / kind)
            shutil.copytree(safety._native_path(prepared / kind), self.prepared / kind)
        accounts = [p.name for p in (self.source / "xgs").iterdir() if p.is_dir()]
        self.assertEqual(len(accounts), 1)
        self.subtrees = [f"xgs/{accounts[0]}", f"wgs/{accounts[0]}"]
        self.before = safety.snapshot(self.source, self.subtrees)
        self.after = safety.snapshot(self.prepared, self.subtrees)
        self.backup = safety.verified_backup(self.source, self.root / "backups", self.subtrees)
        self.changes = sorted(p for p in set(self.before) | set(self.after)
                              if self.before.get(p) != self.after.get(p))
        indices = [p for p in self.changes if p.endswith("/containers.index")]
        self.assertEqual((len(self.changes), len(indices)), (11, 1))
        self.index = indices[0]

    def test_real_fixture_update(self):
        safety.apply_prepared(self.source, self.prepared, self.backup,
                              self.changes, self.index, lambda: None, self.root / "registry", self.after)
        self.assertEqual(safety.snapshot(self.source, self.subtrees), self.after)
        self.assertEqual(safety.snapshot(self.backup / "files", self.subtrees), self.before)

    def test_real_fixture_rolls_back_before_index_write(self):
        original = safety._write_durable

        def fail_index(path, content, create_only=False):
            if path == self.source / Path(self.index):
                raise OSError("injected failure")
            return original(path, content, create_only=create_only)

        with mock.patch.object(safety, "_write_durable", side_effect=fail_index):
            with self.assertRaisesRegex(OSError, "injected"):
                safety.apply_prepared(self.source, self.prepared, self.backup,
                                      self.changes, self.index, lambda: None, self.root / "registry", self.after)
        self.assertEqual(safety.snapshot(self.source, self.subtrees), self.before)


if __name__ == "__main__":
    unittest.main()
