import importlib.util
from pathlib import Path
import struct
import unittest
import uuid


SCRIPT = Path(__file__).resolve().parents[1] / "microsoft_wgs_index.py"
SPEC = importlib.util.spec_from_file_location("wgs_index_research", SCRIPT)
index = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(index)


def wide(value):
    return struct.pack("<I", len(value)) + value.encode("utf-16le")


def entry(name, state, modified, size=100, etag="cloud-tag", directory=1):
    return (wide(name) + wide(name) + wide(etag) + struct.pack("<BI", 1, state)
            + uuid.UUID(int=directory).bytes_le + struct.pack("<qqq", modified, 0, size))


def fixture(flags, slots, timestamp=10):
    return (struct.pack("<III", 14, len(slots), 0) + wide("app")
            + struct.pack("<qI", timestamp, flags) + wide("root") + b"\0" * 8
            + b"".join(slots))


class WgsIndexResearchTests(unittest.TestCase):
    def setUp(self):
        self.before = fixture(3, [entry("Slot1Auto", 1, 100), entry("Slot2Auto", 1, 100, directory=2)])
        self.after = fixture(2, [entry("Slot1Auto", 1, 999), entry("Slot2Auto", 2, 200, 250, directory=2)], 11)

    def test_preserves_unedited_bytes_and_edited_state(self):
        result = index.preserve_unedited_entries(self.before, self.after, {"Slot2Auto"})
        original, actual = index.parse_index(self.before), index.parse_index(result)
        a, b = original["entries"]["Slot1Auto"]["span"]
        c, d = actual["entries"]["Slot1Auto"]["span"]
        self.assertEqual(self.before[a:b], result[c:d])
        self.assertEqual(actual["flags"], 2)
        self.assertEqual(actual["entries"]["Slot2Auto"]["state"], 2)
        self.assertEqual(actual["entries"]["Slot2Auto"]["size"], 250)

    def test_rejects_cloud_tag_or_identity_changes(self):
        bad = fixture(2, [entry("Slot1Auto", 1, 100), entry("Slot2Auto", 2, 200, etag="other", directory=2)], 11)
        with self.assertRaises(index.IndexFormatError):
            index.preserve_unedited_entries(self.before, bad, {"Slot2Auto"})

    def test_rejects_wrong_sync_state(self):
        bad = fixture(3, [entry("Slot1Auto", 1, 100), entry("Slot2Auto", 2, 200, directory=2)], 11)
        with self.assertRaises(index.IndexFormatError):
            index.preserve_unedited_entries(self.before, bad, {"Slot2Auto"})

    def test_rejects_truncated_or_duplicate_data(self):
        with self.assertRaises(index.IndexFormatError):
            index.parse_index(self.before[:-1])
        with self.assertRaises(index.IndexFormatError):
            index.parse_index(fixture(3, [entry("Slot1Auto", 1, 1), entry("Slot1Auto", 1, 1)]))


if __name__ == "__main__":
    unittest.main()
