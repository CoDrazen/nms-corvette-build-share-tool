import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "experiments" / "microsoft-wgs-writer" / "paired_roundtrip_test.py"
if not SCRIPT.is_file():
    raise unittest.SkipTest("optional Microsoft research script is not included in the source checkout")
SPEC = importlib.util.spec_from_file_location("paired_microsoft_research", SCRIPT)
paired = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(paired)


class PairedResearchGuardTests(unittest.TestCase):
    def test_restore_state_serialization_preserves_unicode_and_is_ascii(self):
        state = {"name": "Caf\u00e9 \u2605", "build": [{"name": "\u00c7"}]}
        serialized = paired.serialize_restore_state(state)
        self.assertTrue(serialized.isascii())
        self.assertEqual(json.loads(serialized), state)

    def test_imported_restore_changes_only_a_copy_of_the_target_build(self):
        source = {"BaseType": {"PersistentBaseTypes": "PlayerShipBase"}, "Objects": [{"id": "source"}]}
        target = {"BaseType": {"PersistentBaseTypes": "PlayerShipBase"}, "Objects": [{"id": "old"}]}
        restore = {"BaseContext": {"PlayerStateData": {"PersistentPlayerBases": [source, target]}},
                   "other_progress": {"value": 42}}
        exported = [{"id": "source"}]
        modified = paired.imported_restore_state(restore, 1, exported)
        bases = paired.ship_viewer.find_player_ship_bases(modified)
        self.assertEqual(bases[1]["Objects"], exported)
        self.assertEqual(bases[0]["Objects"], exported)
        self.assertEqual(restore["BaseContext"]["PlayerStateData"]["PersistentPlayerBases"][1]["Objects"],
                         [{"id": "old"}])
        self.assertEqual(modified["other_progress"], restore["other_progress"])
        exported[0]["id"] = "changed later"
        self.assertEqual(bases[1]["Objects"], [{"id": "source"}])

    def test_imported_restore_rejects_missing_target(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            paired.imported_restore_state({}, 1, [{"id": "source"}])

    def test_describe_rejects_paths_outside_container(self):
        with tempfile.TemporaryDirectory() as temporary:
            wgs = Path(temporary) / "wgs"
            wgs.mkdir()
            response = subprocess.CompletedProcess([], 0, stdout=json.dumps(
                {"collection_index": 3, "data": "../outside", "meta": "meta"}))
            with mock.patch.object(paired.subprocess, "run", return_value=response):
                with self.assertRaisesRegex(ValueError, "outside"):
                    paired.described_paths(["reader"], wgs, 3)

    def test_describe_rejects_wrong_slot(self):
        with tempfile.TemporaryDirectory() as temporary:
            response = subprocess.CompletedProcess([], 0, stdout=json.dumps(
                {"collection_index": 2, "data": "data", "meta": "meta"}))
            with mock.patch.object(paired.subprocess, "run", return_value=response):
                with self.assertRaisesRegex(ValueError, "unexpected slot"):
                    paired.described_paths(["reader"], Path(temporary), 3)

    def test_active_corvette_is_rejected(self):
        source, target = {}, {}
        with mock.patch.object(paired.ship_viewer, "find_player_ship_bases", return_value=[source, target]), \
             mock.patch.object(paired.ship_viewer, "find_shipownership_entry_for_base", return_value=({}, 0, "direct")), \
             mock.patch.object(paired.ship_viewer, "corvette_info_from_shipownership_entry", return_value={"seed": "seed"}), \
             mock.patch.object(paired.ship_viewer, "base_matches_active_ship", return_value=(True, None, None, "")):
            with self.assertRaisesRegex(ValueError, "active"):
                paired.checked_bases({}, 0, 1, [{}])

    def test_unknown_active_status_is_rejected(self):
        source, target = {}, {}
        with mock.patch.object(paired.ship_viewer, "find_player_ship_bases", return_value=[source, target]), \
             mock.patch.object(paired.ship_viewer, "find_shipownership_entry_for_base", return_value=({}, 0, "direct")), \
             mock.patch.object(paired.ship_viewer, "corvette_info_from_shipownership_entry", return_value={"seed": "seed"}), \
             mock.patch.object(paired.ship_viewer, "base_matches_active_ship", return_value=(None, None, None, "")):
            with self.assertRaisesRegex(ValueError, "active"):
                paired.checked_bases({}, 0, 1, [{}])

    def test_auto_snapshot_may_differ_but_restore_export_must_match(self):
        source = {"Objects": [{"Timestamp": 1}]}
        target = {"Objects": [{"Timestamp": 2}]}
        root = {"BaseContext": {"PlayerStateData": {"PersistentPlayerBases": [source, target]}}}
        exported = [{"Timestamp": 3}]
        with mock.patch.object(paired.ship_viewer, "find_player_ship_bases", return_value=[source, target]), \
             mock.patch.object(paired.ship_viewer, "find_shipownership_entry_for_base", return_value=({}, 0, "direct")), \
             mock.patch.object(paired.ship_viewer, "corvette_info_from_shipownership_entry", return_value={"seed": "seed"}), \
             mock.patch.object(paired.ship_viewer, "base_matches_active_ship", return_value=(False, None, None, "")):
            with self.assertRaisesRegex(ValueError, "restore point"):
                paired.checked_bases(root, 0, 1, exported)
            _, physical, previous = paired.checked_bases(root, 0, 1, exported, require_source_match=False)
            self.assertEqual(physical, 1)
            self.assertEqual(previous, [{"Timestamp": 2}])

    def test_mismatched_or_missing_pair_is_rejected_without_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            xgs, wgs = root / "xgs", root / "wgs"
            xgs.mkdir()
            wgs.mkdir()
            for name in ("data", "meta"):
                (xgs / name).write_bytes(b"matching")
                (wgs / name).write_bytes(b"matching")
            paths = {name: wgs / name for name in ("data", "meta")}
            paired.require_matching_pair(xgs, paths, "Slot2Manual")
            (xgs / "meta").write_bytes(b"different")
            with self.assertRaisesRegex(ValueError, "meta payloads do not match"):
                paired.require_matching_pair(xgs, paths, "Slot2Manual")
            self.assertEqual((wgs / "meta").read_bytes(), b"matching")
            (xgs / "data").unlink()
            with self.assertRaisesRegex(ValueError, "data payloads do not match"):
                paired.require_matching_pair(xgs, paths, "Slot2Manual")

    def test_symlink_fixture_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "file").write_text("test", encoding="utf-8")
            try:
                os.symlink(root / "file", root / "link")
            except (OSError, NotImplementedError):
                self.skipTest("creating symlinks is unavailable")
            with self.assertRaisesRegex(ValueError, "Linked"):
                paired.reject_links(root)


if __name__ == "__main__":
    unittest.main()
