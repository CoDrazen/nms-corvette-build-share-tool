"""Opt-in Tk workflow test using a private disposable Microsoft fixture."""

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import microsoft_save_backend as backend
import microsoft_save_safety as safety
import ship_viewer as app


@unittest.skipUnless(os.environ.get("NMS_MS_BASELINE"), "private Microsoft fixture was not provided")
class MicrosoftUiIntegrationTests(unittest.TestCase):
    def test_import_tab_on_disposable_copy(self):
        baseline = Path(os.environ["NMS_MS_BASELINE"]).resolve()
        if baseline.parent != (PROJECT / "test-saves" / "microsoft-real").resolve():
            self.fail("Fixture must be a private project test copy, never a live save")
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        root.withdraw()
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory(prefix="m-", dir=PROJECT) as temporary:
            temp = safety._native_path(temporary)
            source = temp / "s"
            source.mkdir()
            for kind in ("xgs", "wgs"):
                shutil.copytree(safety._native_path(baseline / kind), source / kind)
            account = next(p.name for p in (source / "xgs").iterdir() if p.is_dir())
            pair = backend.resolve_pair(source / "xgs" / account)
            before = safety.snapshot(pair.root, pair.subtrees)
            owner = mock.Mock()
            owner.get_workspace_root_override.return_value = str(temp / "workspace")
            owner._critical_microsoft_write = False
            export = app.ExportTab(root, owner)
            self.addCleanup(export.destroy)
            export.set_save_folder(str(pair.xgs))
            export_slot = next(i for i, slot in enumerate(export._slots) if slot["slot"] == 2)
            export.slot_combo.current(export_slot)
            export.on_slot_changed()
            tab = app.ImportTab(root, owner)
            self.addCleanup(tab.destroy)
            tab.set_save_folder(str(pair.xgs))
            self.assertEqual(tab.platform_choice.get(), "Microsoft")
            self.assertEqual(str(tab.platform_combo.cget("state")), "disabled")
            slot_index = next(i for i, slot in enumerate(tab._slots) if slot["slot"] == 2)
            tab.slot_combo.current(slot_index)
            tab.on_slot_changed()

            def wait_for_worker(active_tab):
                deadline = time.monotonic() + 300
                timed_out = []

                def check():
                    if not active_tab._busy:
                        root.quit()
                    elif time.monotonic() > deadline:
                        timed_out.append(True)
                        root.quit()
                    else:
                        root.after(100, check)
                root.after(100, check)
                root.mainloop()
                self.assertFalse(timed_out, "Microsoft UI worker timed out")

            with mock.patch.object(app, "pre_convert_warning_gate", return_value=True), \
                 mock.patch.object(app, "require_game_stopped"), \
                 mock.patch.object(app, "MICROSOFT_REGISTRY", str(temp / "registry")), \
                 mock.patch.object(app.messagebox, "showerror") as error, \
                 mock.patch.object(app.messagebox, "showinfo") as info, \
                 mock.patch.object(app.messagebox, "showwarning") as warning, \
                 mock.patch.object(app.messagebox, "askokcancel", return_value=True):
                export.convert_and_load()
                wait_for_worker(export)
                self.assertGreaterEqual(len(export.ship_bases), 2)
                build = temp / "build.json"
                export.ship_combo.current(0)
                with mock.patch.object(app.simpledialog, "askstring", side_effect=["test", ""]), \
                     mock.patch.object(app.filedialog, "asksaveasfilename", return_value=str(build)):
                    export.export_selected()
                self.assertTrue(build.is_file())
                self.assertEqual(json.loads(build.read_text(encoding="utf-8"))["objects"],
                                 app.get_base_objects(export.ship_bases[0]))
                tab.convert_and_load()
                wait_for_worker(tab)
                self.assertIsInstance(tab.last_loaded_root, dict)
                self.assertGreaterEqual(len(tab.ship_bases), 2)
                tab.ship_combo.current(1)
                with mock.patch.object(app.filedialog, "askopenfilename", return_value=str(build)):
                    tab.import_into_selected()
                    wait_for_worker(tab)
                error.assert_not_called()
                warning.assert_not_called()
                self.assertEqual(info.call_count, 2)
                self.assertFalse(owner._critical_microsoft_write)
                self.assertEqual(list((Path(tab.import_work_dir)).glob("nms-ms-*")), [])
                self.assertNotEqual(safety.snapshot(pair.root, pair.subtrees), before)
                helper = app.microsoft_helper()
                auto, restore = helper.read(pair.wgs, 2), helper.read(pair.wgs, 3)
                self.assertEqual(auto, restore)
                bases = app.find_player_ship_bases(restore)
                self.assertEqual(app.get_base_objects(bases[0]), app.get_base_objects(bases[1]))


if __name__ == "__main__":
    unittest.main()
