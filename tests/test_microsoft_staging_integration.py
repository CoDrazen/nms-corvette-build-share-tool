"""Opt-in converter test; private copied Microsoft fixtures only."""

import copy
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import microsoft_save_backend as backend
import microsoft_save_safety as safety
import ship_viewer as app


@unittest.skipUnless(os.environ.get("NMS_MS_BASELINE") and os.environ.get("NMS_MS_APP_HELPER"),
                     "private Microsoft fixture and helper were not provided")
class MicrosoftStagingIntegrationTests(unittest.TestCase):
    def test_staged_import_and_transaction_use_only_disposable_copies(self):
        baseline = Path(os.environ["NMS_MS_BASELINE"]).resolve()
        allowed = (PROJECT / "test-saves" / "microsoft-real").resolve()
        if baseline.parent != allowed:
            self.fail("Fixture must be a private project test copy, never a live save")
        helper_path = Path(os.environ["NMS_MS_APP_HELPER"]).resolve()
        command = ["dotnet", str(helper_path)] if helper_path.suffix.lower() == ".dll" else [str(helper_path)]
        helper = backend.MicrosoftHelper(command)
        with tempfile.TemporaryDirectory(prefix="m-", dir=PROJECT) as temporary:
            temp = safety._native_path(temporary)
            source = temp / "source"
            source.mkdir()
            for kind in ("xgs", "wgs"):
                shutil.copytree(safety._native_path(baseline / kind), source / kind)
            account = next(p.name for p in (source / "xgs").iterdir() if p.is_dir())
            pair = backend.resolve_pair(source / "wgs" / account)
            initial = safety.snapshot(pair.root, pair.subtrees)
            root = helper.read(pair.wgs, 3)
            bases = app.find_player_ship_bases(root)
            self.assertGreaterEqual(len(bases), 2)
            objects = copy.deepcopy(app.get_base_objects(bases[0]))
            parent, key = app.get_base_objects_ref(bases[1])
            parent[key] = objects
            physical = app.deep_get(root, ["BaseContext", "PlayerStateData", "PersistentPlayerBases"])
            base_index = next(i for i, item in enumerate(physical) if item is bases[1])
            stage, prepared, expected = backend.prepare_import(pair, 2, root, base_index, helper, temp / "w", initial)
            changes = sorted(p for p in set(initial) | set(expected) if initial.get(p) != expected.get(p))
            index = next(p for p in changes if p.endswith("/containers.index"))
            backup = safety.verified_backup(pair.root, temp / "b", pair.subtrees)
            safety.apply_prepared(pair.root, prepared, backup, changes, index, lambda: None, temp / "r", expected)
            self.assertEqual(safety.snapshot(pair.root, pair.subtrees), expected)
            self.assertEqual(safety.snapshot(backup / "files", pair.subtrees), initial)
            self.assertEqual(helper.read(pair.wgs, 2), root)
            self.assertEqual(helper.read(pair.wgs, 3), root)
            self.assertTrue(stage.is_dir())
            backend.discard_stage(stage, temp / "w")
            self.assertFalse(stage.exists())


if __name__ == "__main__":
    unittest.main()
