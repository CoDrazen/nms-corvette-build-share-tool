import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import microsoft_save_safety as safety
import microsoft_transaction_registry as registry


class MicrosoftRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = safety._native_path(self.temp.name)
        self.source = self.root / "save"
        self.source.mkdir()
        (self.source / "data").write_bytes(b"original")
        self.backup = safety.verified_backup(self.source, self.root / "workspace-one")
        self.registry = self.root / "app-data" / "transactions"

    def test_reservation_survives_workspace_change_and_blocks_second_writer(self):
        registry.reserve(self.registry, self.source, self.backup)
        records = registry.list_records(self.registry)
        self.assertEqual(records[0]["backup"], str(self.backup))
        second = safety.verified_backup(self.source, self.root / "workspace-two")
        with self.assertRaisesRegex(safety.SaveSafetyError, "already pending"):
            registry.reserve(self.registry, self.source, second)
        with self.assertRaisesRegex(safety.SaveSafetyError, "still running"):
            registry.recover_registered(self.registry, self.source, self.backup, lambda: None)
        registry.recover_registered(self.registry, self.source, self.backup, lambda: None, allow_own_process=True)
        self.assertEqual(registry.list_records(self.registry), [])

    def test_journal_must_be_recovered_before_release(self):
        registry.reserve(self.registry, self.source, self.backup)
        (self.source / "data").write_bytes(b"modified")
        journal = {"format": 1, "source": str(self.source), "operations": [
            {"path": "data", "new": hashlib.sha256(b"modified").hexdigest()}]}
        (self.backup / "transaction.json").write_text(json.dumps(journal), encoding="utf-8")
        with self.assertRaisesRegex(safety.SaveSafetyError, "requires recovery"):
            registry.release(self.registry, self.source, self.backup)
        registry.recover_registered(self.registry, self.source, self.backup, lambda: None, allow_own_process=True)
        self.assertEqual((self.source / "data").read_bytes(), b"original")
        self.assertEqual(registry.list_records(self.registry), [])

    def test_corrupt_record_fails_closed(self):
        path = registry.reserve(self.registry, self.source, self.backup)
        path.write_bytes(b"{")
        with self.assertRaisesRegex(safety.SaveSafetyError, "Cannot inspect"):
            registry.list_records(self.registry)
        with self.assertRaisesRegex(safety.SaveSafetyError, "already pending"):
            registry.reserve(self.registry, self.source, self.backup)


if __name__ == "__main__":
    unittest.main()
