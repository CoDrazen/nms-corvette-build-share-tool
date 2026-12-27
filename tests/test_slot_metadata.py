import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer


class FakeVariable:
    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value


class FakeCombo:
    def __init__(self, selected=0):
        self.values = []
        self.selected = selected

    def __setitem__(self, name, value):
        if name != "values":
            raise KeyError(name)
        self.values = value

    def current(self, index=None):
        if index is not None:
            self.selected = index
        return self.selected


class FakeTab:
    def __init__(self, folder, slots, selected=0):
        self.save_folder = FakeVariable(folder)
        self._slots = slots
        self.slot_combo = FakeCombo(selected)
        self.scheduled = []

    def after(self, delay, callback):
        self.scheduled.append(callback)


class SlotMetadataTests(unittest.TestCase):
    def test_parse_named_and_unnamed_saves(self):
        self.assertEqual(
            ship_viewer.parse_slot_metadata("  Difficulty: Normal\n  SaveName: Main_Progress\n"),
            {"difficulty": "Normal", "save_name": "Main_Progress"},
        )
        self.assertEqual(ship_viewer.parse_slot_metadata("  SaveName: \n  Difficulty: Normal\n"),
                         {"difficulty": "Normal"})
        self.assertEqual(ship_viewer.parse_slot_metadata("Difficulty: Unknown\nSaveName: \n"), {})

    def test_labels_keep_slot_and_incomplete_warning(self):
        self.assertEqual(ship_viewer.slot_display_label({"slot": 1, "both": True}), "Slot 1")
        self.assertEqual(ship_viewer.slot_display_label({"slot": 1, "both": True,
                                                        "save_name": "Main_Progress", "difficulty": "Normal"}),
                         "Slot 1: Main_Progress (Normal)")
        self.assertEqual(ship_viewer.slot_display_label({"slot": 2, "both": False, "difficulty": "Normal"}),
                         "Slot 2 (Normal) (incomplete)")

    def test_metadata_is_bounded_and_on_single_line(self):
        metadata = ship_viewer.parse_slot_metadata("SaveName: " + "A" * 100 + "\nDifficulty: Normal\n")
        self.assertEqual(len(metadata["save_name"]), 80)

    def test_metadata_updates_without_changing_selected_slot(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "save2.hg").write_bytes(b"first")
            Path(folder, "save4.hg").write_bytes(b"second")
            slots = [{"slot": 1, "restore_file": "save2.hg", "both": True},
                     {"slot": 2, "restore_file": "save4.hg", "both": True}]
            tab = FakeTab(folder, slots, selected=1)
            loader = ship_viewer.SlotMetadataLoader(tab)
            with mock.patch.object(ship_viewer, "_run_libnom", return_value="SaveName: Example\nDifficulty: Normal"):
                loader.request(folder, slots)
                worker = loader._worker
                if worker:
                    worker.join(3)
                loader._poll()
            self.assertEqual(tab.slot_combo.selected, 1)
            self.assertEqual(tab.slot_combo.values, ["Slot 1: Example (Normal)", "Slot 2: Example (Normal)"])
            self.assertFalse(loader._polling)

    def test_missing_restore_point_and_timeout_do_not_break_slots(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "save2.hg").write_bytes(b"save")
            slots = [{"slot": 1, "restore_file": "save2.hg", "both": True},
                     {"slot": 2, "restore_file": "save4.hg", "both": False}]
            tab = FakeTab(folder, slots)
            loader = ship_viewer.SlotMetadataLoader(tab)
            with mock.patch.object(ship_viewer, "_run_libnom", side_effect=subprocess.TimeoutExpired("test", 45)) as run:
                loader.request(folder, slots)
                worker = loader._worker
                if worker:
                    worker.join(3)
                loader._poll()
            self.assertEqual(run.call_count, 1)
            self.assertNotIn("difficulty", slots[0])
            self.assertNotIn("difficulty", slots[1])
            self.assertFalse(loader._polling)

    def test_folder_change_discards_old_results(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            Path(first, "save2.hg").write_bytes(b"first")
            Path(second, "save2.hg").write_bytes(b"second")
            old_slots = [{"slot": 1, "restore_file": "save2.hg", "both": True}]
            new_slots = [{"slot": 1, "restore_file": "save2.hg", "both": True}]
            tab = FakeTab(first, old_slots)
            loader = ship_viewer.SlotMetadataLoader(tab)
            started, release = threading.Event(), threading.Event()

            def analyze(args, timeout):
                if os.path.dirname(args[-1]) == first:
                    started.set()
                    self.assertTrue(release.wait(3))
                    return "SaveName: Old"
                return "SaveName: New"

            with mock.patch.object(ship_viewer, "_run_libnom", side_effect=analyze):
                loader.request(first, old_slots)
                self.assertTrue(started.wait(3))
                tab.save_folder.value = second
                tab._slots = new_slots
                loader.request(second, new_slots)
                release.set()
                worker = loader._worker
                if worker:
                    worker.join(3)
                loader._poll()
            self.assertEqual(tab.slot_combo.values, ["Slot 1: New"])
            self.assertNotIn("save_name", old_slots[0])

    def test_changed_restore_point_discards_result(self):
        with tempfile.TemporaryDirectory() as folder:
            save = Path(folder, "save2.hg")
            save.write_bytes(b"before")
            slots = [{"slot": 1, "restore_file": "save2.hg", "both": True}]
            tab = FakeTab(folder, slots)
            loader = ship_viewer.SlotMetadataLoader(tab)

            def analyze(args, timeout):
                save.write_bytes(b"changed-content")
                return "SaveName: Old"

            with mock.patch.object(ship_viewer, "_run_libnom", side_effect=analyze):
                loader.request(folder, slots)
                worker = loader._worker
                if worker:
                    worker.join(3)
                loader._poll()
            self.assertNotIn("save_name", slots[0])


if __name__ == "__main__":
    unittest.main()
