import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock
import uuid


PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import microsoft_save_backend as backend
import microsoft_save_safety as safety


def wide(value):
    return struct.pack("<I", len(value)) + value.encode("utf-16le")


def make_index(names):
    header = (struct.pack("<III", 14, len(names), 0) + wide("app")
              + struct.pack("<qI", 1, 3) + wide("root") + b"\0" * 8)
    entries = [wide(name) + wide(name) + wide("tag") + struct.pack("<BI", 1, 1)
               + uuid.UUID(int=i + 1).bytes_le + struct.pack("<qqq", 1, 0, 100)
               for i, name in enumerate(names)]
    return header + b"".join(entries)


class MicrosoftSaveBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "SystemAppData"
        self.xgs = self.root / "xgs" / "test-account"
        self.wgs = self.root / "wgs" / "test-account"
        self.xgs.mkdir(parents=True)
        self.wgs.mkdir(parents=True)
        (self.wgs / "containers.index").write_bytes(make_index(["Slot1Auto", "Slot1Manual", "Slot2Manual"]))
        for name in ("Slot1Auto", "Slot1Manual", "Slot2Manual"):
            folder = self.xgs / name
            folder.mkdir()
            (folder / "data").write_bytes(b"data")
            (folder / "meta").write_bytes(b"meta")

    def test_resolves_either_container_and_lists_complete_and_incomplete_slots(self):
        xgs = backend.resolve_pair(self.xgs)
        wgs = backend.resolve_pair(self.wgs)
        self.assertEqual(xgs, wgs)
        slots = backend.list_slots(xgs)
        self.assertEqual([(s["slot"], s["both"]) for s in slots], [(1, True), (2, False)])
        self.assertEqual(xgs.subtrees, ["xgs/test-account", "wgs/test-account"])

    def test_missing_paired_container_is_rejected(self):
        (self.wgs / "containers.index").unlink()
        with self.assertRaisesRegex(safety.SaveSafetyError, "index"):
            backend.resolve_pair(self.xgs)

    def test_does_not_accept_arbitrary_parent_or_individual_slot(self):
        for folder in (self.root, self.xgs / "Slot1Auto"):
            with self.subTest(folder=folder), self.assertRaises(safety.SaveSafetyError):
                backend.resolve_pair(folder)

    def test_failed_preparation_removes_only_its_own_stage(self):
        pair = backend.resolve_pair(self.xgs)
        work = Path(self.temp.name) / "work"
        work.mkdir()
        keep = work / "keep.txt"
        keep.write_text("keep", encoding="utf-8")
        with mock.patch.object(safety, "snapshot", return_value={"expected": "hash"}), \
             mock.patch.object(backend, "_prepare_import_stage", side_effect=RuntimeError("failed")):
            with self.assertRaisesRegex(RuntimeError, "failed"):
                backend.prepare_import(pair, 1, {}, 0, object(), work, {"expected": "hash"})
        self.assertEqual([p.name for p in work.iterdir()], ["keep.txt"])
        with self.assertRaises(safety.SaveSafetyError):
            backend.discard_stage(work, work.parent)


if __name__ == "__main__":
    unittest.main()
