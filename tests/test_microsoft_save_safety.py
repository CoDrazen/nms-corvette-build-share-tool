import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import microsoft_save_safety as safety
import microsoft_transaction_registry as registry


class MicrosoftSaveSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.registry = self.root / "registry"
        self.live = safety._native_path(self.root / "live")
        self.prepared = safety._native_path(self.root / "prepared")
        for root in (self.live, self.prepared):
            (root / "wgs" / "account").mkdir(parents=True)
            (root / "xgs" / "account").mkdir(parents=True)
            (root / "wgs" / "account" / "containers.index").write_bytes(b"old-index")
            (root / "xgs" / "account" / "data").write_bytes(b"old-data")
        self.index = "wgs/account/containers.index"
        self.data = "xgs/account/data"
        self.added = "wgs/account/newblob"
        (self.prepared / self.index).write_bytes(b"new-index")
        (self.prepared / self.data).write_bytes(b"new-data")
        (self.prepared / self.added).write_bytes(b"new-blob")
        self.backup = safety.verified_backup(self.live, self.root / "backups")
        self.expected = safety.snapshot(self.prepared)

    def apply(self):
        safety.apply_prepared(self.live, self.prepared, self.backup,
                              [self.index, self.data, self.added], self.index, lambda: None, self.registry, self.expected)

    def test_backup_is_complete_and_successful_update_matches_prepared(self):
        self.assertEqual(safety.snapshot(self.backup / "files"), {
            self.data: hashlib.sha256(b"old-data").hexdigest(),
            self.index: hashlib.sha256(b"old-index").hexdigest()})
        self.apply()
        self.assertEqual(safety.snapshot(self.live), safety.snapshot(self.prepared))
        self.assertFalse((self.backup / "transaction.json").exists())

    def test_failure_restores_changed_files_and_removes_own_additions(self):
        original = safety._write_durable

        def failing(path, content, create_only=False):
            if path == self.live / self.index:
                raise OSError("injected index write failure")
            return original(path, content, create_only=create_only)

        with mock.patch.object(safety, "_write_durable", side_effect=failing):
            with self.assertRaisesRegex(OSError, "injected"):
                self.apply()
        self.assertEqual(safety.snapshot(self.live), safety.snapshot(self.backup / "files"))
        self.assertFalse((self.backup / "transaction.json").exists())

    def test_refuses_external_change_before_writing(self):
        (self.live / self.data).write_bytes(b"external")
        with self.assertRaisesRegex(safety.SaveSafetyError, "changed"):
            self.apply()
        self.assertEqual((self.live / self.data).read_bytes(), b"external")
        self.assertEqual((self.live / self.index).read_bytes(), b"old-index")

    def test_incomplete_recovery_does_not_overwrite_external_data(self):
        (self.live / self.data).write_bytes(b"external")
        journal = {"format": 1, "source": str(self.live), "operations": [
            {"path": self.data, "new": hashlib.sha256(b"new-data").hexdigest()}]}
        (self.backup / "transaction.json").write_text(json.dumps(journal), encoding="utf-8")
        with self.assertRaisesRegex(safety.SaveSafetyError, "external"):
            safety.recover(self.live, self.backup, lambda: None)
        self.assertEqual((self.live / self.data).read_bytes(), b"external")
        self.assertTrue((self.backup / "transaction.json").is_file())

    def test_pending_journal_is_recoverable(self):
        (self.live / self.data).write_bytes(b"new-data")
        journal = {"format": 1, "source": str(self.live), "operations": [
            {"path": self.data, "new": hashlib.sha256(b"new-data").hexdigest()}]}
        (self.backup / "transaction.json").write_text(json.dumps(journal), encoding="utf-8")
        self.assertEqual(safety.pending_recoveries(self.root / "backups", self.live), [self.backup])
        with self.assertRaisesRegex(safety.SaveSafetyError, "pending"):
            safety.verified_backup(self.live, self.root / "backups")
        safety.recover(self.live, self.backup, lambda: None)
        self.assertEqual((self.live / self.data).read_bytes(), b"old-data")
        self.assertFalse((self.backup / "transaction.json").exists())

    def test_recovery_stops_if_the_index_changed_externally(self):
        (self.live / self.data).write_bytes(b"new-data")
        (self.live / self.index).write_bytes(b"external-index")
        journal = {"format": 1, "source": str(self.live), "operations": [
            {"path": self.data, "new": hashlib.sha256(b"new-data").hexdigest()},
            {"path": self.index, "new": hashlib.sha256(b"new-index").hexdigest()}]}
        (self.backup / "transaction.json").write_text(json.dumps(journal), encoding="utf-8")
        with self.assertRaisesRegex(safety.SaveSafetyError, "external"):
            safety.recover(self.live, self.backup, lambda: None)
        self.assertEqual((self.live / self.index).read_bytes(), b"external-index")
        self.assertEqual((self.live / self.data).read_bytes(), b"new-data")
        self.assertTrue((self.backup / "transaction.json").is_file())

    def test_recovery_preflights_all_files_before_restoring_index(self):
        (self.live / self.data).write_bytes(b"external-data")
        (self.live / self.index).write_bytes(b"new-index")
        journal = {"format": 1, "source": str(self.live), "operations": [
            {"path": self.data, "new": hashlib.sha256(b"new-data").hexdigest()},
            {"path": self.index, "new": hashlib.sha256(b"new-index").hexdigest()}]}
        (self.backup / "transaction.json").write_text(json.dumps(journal), encoding="utf-8")
        with self.assertRaisesRegex(safety.SaveSafetyError, "external"):
            safety.recover(self.live, self.backup, lambda: None)
        self.assertEqual((self.live / self.index).read_bytes(), b"new-index")
        self.assertEqual((self.live / self.data).read_bytes(), b"external-data")

    def test_success_writes_index_last(self):
        original = safety._write_durable
        written = []

        def record(path, content, create_only=False):
            if self.live in path.parents:
                written.append(path.relative_to(self.live).as_posix())
            return original(path, content, create_only=create_only)

        with mock.patch.object(safety, "_write_durable", side_effect=record):
            self.apply()
        self.assertEqual(written[-1], self.index)

    def test_recovery_does_not_write_if_the_game_starts(self):
        calls = 0

        def check():
            nonlocal calls
            calls += 1
            if calls >= 3:
                raise RuntimeError("game is running")

        with self.assertRaisesRegex(safety.SaveSafetyError, "recovery is incomplete"):
            safety.apply_prepared(self.live, self.prepared, self.backup,
                                  [self.index, self.data, self.added], self.index, check, self.registry, self.expected)
        self.assertEqual((self.live / self.data).read_bytes(), b"new-data")
        self.assertEqual((self.live / self.index).read_bytes(), b"old-index")
        self.assertTrue((self.backup / "transaction.json").exists())
        registry.recover_registered(self.registry, self.live, self.backup, lambda: None, allow_own_process=True)
        self.assertEqual(safety.snapshot(self.live), safety.snapshot(self.backup / "files"))

    def test_unplanned_change_and_traversal_are_rejected(self):
        (self.prepared / self.data).write_bytes(b"old-data")
        with self.assertRaisesRegex(safety.SaveSafetyError, "changed after verification"):
            self.apply()
        with self.assertRaises(safety.SaveSafetyError):
            safety.apply_prepared(self.live, self.prepared, self.backup,
                                  ["../escape", self.index], self.index, lambda: None, self.registry, self.expected)

    def test_backup_tampering_is_detected(self):
        (self.backup / "files" / self.data).write_bytes(b"tampered")
        with self.assertRaisesRegex(safety.SaveSafetyError, "manifest"):
            self.apply()

    def test_backup_cannot_be_inside_the_save(self):
        with self.assertRaisesRegex(safety.SaveSafetyError, "overlap"):
            safety.verified_backup(self.live, self.live / "backup")

    def test_selected_containers_do_not_touch_other_accounts(self):
        other = self.live / "wgs" / "other-account"
        other.mkdir()
        (other / "other-save").write_bytes(b"private")
        subtrees = ["wgs/account", "xgs/account"]
        backup = safety.verified_backup(self.live, self.root / "scoped-backups", subtrees)
        safety.apply_prepared(self.live, self.prepared, backup,
                              [self.index, self.data, self.added], self.index, lambda: None, self.registry, self.expected)
        self.assertEqual((other / "other-save").read_bytes(), b"private")
        self.assertFalse((backup / "files" / "wgs" / "other-account").exists())

    def test_hardlinks_are_rejected(self):
        try:
            (self.live / "hardlink").hardlink_to(self.live / self.data)
        except OSError:
            self.skipTest("hardlinks are unavailable")
        with self.assertRaisesRegex(safety.SaveSafetyError, "Hard-linked"):
            safety.snapshot(self.live)


if __name__ == "__main__":
    unittest.main()
