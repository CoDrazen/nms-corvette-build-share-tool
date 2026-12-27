import os
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def destroy_root(root):
    for timer in root.tk.splitlist(root.tk.call("after", "info")):
        root.after_cancel(timer)
    root.destroy()


@unittest.skipUnless(os.name == "nt" or (sys.platform.startswith("linux") and os.environ.get("DISPLAY")), "requires a graphical display")
class WorkflowUiTests(unittest.TestCase):
    def test_slot_metadata_updates_both_tabs_without_changing_selection(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(ship_viewer, "load_app_settings", return_value={}):
            for name in ("save.hg", "save2.hg", "save3.hg", "save4.hg"):
                Path(folder, name).write_bytes(b"test save")
            root = ship_viewer.App()
            try:
                with mock.patch.object(ship_viewer, "_run_libnom", return_value="SaveName: Example\nDifficulty: Normal"):
                    for tab in (root.export_tab, root.import_tab):
                        tab.save_folder.set(folder)
                        tab._populate_slots(folder)
                        tab.slot_combo.current(1)
                        tab.on_slot_changed()
                    deadline = time.monotonic() + 3
                    while time.monotonic() < deadline:
                        root.update()
                        if all(not tab._slot_metadata_loader._polling for tab in (root.export_tab, root.import_tab)):
                            break
                        time.sleep(0.01)
                    for tab in (root.export_tab, root.import_tab):
                        self.assertEqual(tab.slot_combo.current(), 1)
                        self.assertEqual(tab._selected_slot["slot"], 2)
                        self.assertEqual(tab.slot_label_var.get(), "Slot 2: Example (Normal)")
                        self.assertFalse(tab._slot_metadata_loader._polling)
            finally:
                destroy_root(root)

    def test_selected_tab_retains_padding_and_has_distinct_color(self):
        root = tk.Tk()
        try:
            ship_viewer.apply_dark_theme(root)
            style = ttk.Style(root)
            normal_padding = root.tk.splitlist(style.lookup("TNotebook.Tab", "padding"))
            selected_padding = root.tk.splitlist(style.lookup("TNotebook.Tab", "padding", ("selected",)))
            self.assertEqual(normal_padding, selected_padding)
            self.assertNotEqual(
                style.lookup("TNotebook.Tab", "background"),
                style.lookup("TNotebook.Tab", "background", ("selected",)),
            )
        finally:
            destroy_root(root)

    def test_unverified_dialog_defaults_to_cancel_and_respects_buttons(self):
        root = tk.Tk()
        try:
            for button_text, expected in (("Cancel", False), ("Continue anyway", True)):
                seen = []

                def interact():
                    dialog = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
                    buttons = {child.cget("text"): child for child in descendants(dialog) if isinstance(child, ttk.Button)}
                    seen.append(str(buttons["Cancel"].cget("default")))
                    buttons[button_text].invoke()

                root.after(300, interact)
                self.assertIs(ship_viewer.confirm_unverified_corvette(root, "Import"), expected)
                self.assertEqual(seen, ["active"])
        finally:
            destroy_root(root)

    def test_workflow_guidance_and_buttons_fit(self):
        with mock.patch.object(ship_viewer, "load_app_settings", return_value={}):
            root = ship_viewer.App()
        try:
            root.geometry("1024x760")
            notebook = next(child for child in root.winfo_children() if isinstance(child, ttk.Notebook))
            for tab, button_name, expected in (
                (root.export_tab, "export_btn", "Export: Save a Corvette build"),
                (root.import_tab, "import_btn", "The target save must already contain a Corvette"),
            ):
                notebook.select(tab)
                root.update()
                texts = [child.cget("text") for child in descendants(tab) if isinstance(child, ttk.Label)]
                self.assertTrue(any(expected in text for text in texts))
                self.assertTrue(any("Workspace: backups" in text for text in texts))
                if sys.platform.startswith("linux"):
                    self.assertTrue(any("paste a path in the Selection field" in text for text in texts))
                else:
                    self.assertFalse(any("paste a path in the Selection field" in text for text in texts))
                for label in (child for child in descendants(tab) if isinstance(child, ttk.Label) and child.cget("text") and child.winfo_ismapped()):
                    self.assertGreaterEqual(label.winfo_width(), label.winfo_reqwidth(), label.cget("text"))
                for widget in (tab.choose_folder_btn, tab.convert_btn, getattr(tab, button_name)):
                    self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth(), widget.cget("text"))
                    self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(), root.winfo_rootx() + root.winfo_width())
        finally:
            destroy_root(root)

    def test_long_paths_and_technical_details_keep_controls_usable(self):
        with mock.patch.object(ship_viewer, "load_app_settings", return_value={}):
            root = ship_viewer.App()
        try:
            root.geometry("1024x760")
            notebook = next(child for child in root.winfo_children() if isinstance(child, ttk.Notebook))
            for tab, button_name in ((root.export_tab, "export_btn"), (root.import_tab, "import_btn")):
                notebook.select(tab)
                tab.save_folder_display.set("A long save location " * 10)
                tab.workspace_root_display.set("A long workspace location " * 10)
                root.update()
                paths = [child for child in descendants(tab) if isinstance(child, ttk.Label) and child.cget("textvariable") in (str(tab.save_folder_display), str(tab.workspace_root_display))]
                self.assertEqual(len(paths), 2)
                for label in paths:
                    self.assertGreater(label.winfo_width(), 80)
                for widget in (tab.choose_folder_btn, tab.choose_workspace_btn, tab.default_workspace_btn, tab.convert_btn, getattr(tab, button_name)):
                    self.assertGreaterEqual(widget.winfo_width(), widget.winfo_reqwidth(), widget.cget("text"))
                    self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(), root.winfo_rootx() + root.winfo_width())
                tab.show_details_var.set(True)
                tab._toggle_details()
                root.update()
                self.assertTrue(tab.details_frame.winfo_ismapped())
                self.assertGreater(tab.details_frame.winfo_height(), 80)
                tab.show_details_var.set(False)
                tab._toggle_details()
        finally:
            destroy_root(root)

    def test_local_finder_in_both_tabs_and_native_selection_is_blocked(self):
        with mock.patch.object(ship_viewer, "load_app_settings", return_value={}):
            root = ship_viewer.App()
        try:
            root.geometry("1024x760")
            notebook = next(child for child in root.winfo_children() if isinstance(child, ttk.Notebook))
            for tab in (root.export_tab, root.import_tab):
                notebook.select(tab)
                root.update()
                finders = [child for child in descendants(tab) if isinstance(child, ttk.Button)
                           and child.cget("text") == "Find Local Saves"]
                self.assertEqual(len(finders), 1)
                self.assertLessEqual(finders[0].winfo_rootx() + finders[0].winfo_width(),
                                     root.winfo_rootx() + root.winfo_width())
                with mock.patch.object(ship_viewer, "choose_local_save_folder", return_value="") as show:
                    finders[0].invoke()
                    show.assert_called_once_with(tab)
                with mock.patch.object(ship_viewer.filedialog, "askdirectory", return_value="native"):
                    with mock.patch.object(ship_viewer, "reject_native_microsoft_folder", return_value=True):
                        with mock.patch.object(ship_viewer, "ensure_tool_dirs_for_save") as ensure:
                            tab.choose_folder()
                            ensure.assert_not_called()
                self.assertEqual(tab.save_folder.get(), "")
        finally:
            destroy_root(root)

    def test_local_finder_only_returns_selectable_save(self):
        root = tk.Tk()
        ship_viewer.apply_dark_theme(root)
        root.geometry("1000x700+50+50")
        root.update()
        locations = [("Microsoft WGS (not supported yet)", "microsoft", False),
                     ("Steam", "steam", True)]
        try:
            def interact():
                dialog = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
                self.assertEqual(dialog.cget("background"), "#1e1e1e")
                listing = next(child for child in descendants(dialog) if isinstance(child, ttk.Treeview))
                self.assertEqual(listing.cget("style"), "SaveFinder.Treeview")
                self.assertEqual(ttk.Style(root).lookup("SaveFinder.Treeview", "background"), "#282d2b")
                self.assertLessEqual(abs((dialog.winfo_rootx() + dialog.winfo_width() // 2)
                                         - (root.winfo_rootx() + root.winfo_width() // 2)), 10)
                self.assertLessEqual(abs((dialog.winfo_rooty() + dialog.winfo_height() // 2)
                                         - (root.winfo_rooty() + root.winfo_height() // 2)), 35)
                use = next(child for child in descendants(dialog) if isinstance(child, ttk.Button)
                           and child.cget("text") == "Use Selected")
                path_field = next(child for child in descendants(dialog) if isinstance(child, tk.Entry))
                for control in (use, path_field):
                    self.assertTrue(control.winfo_ismapped())
                    self.assertLessEqual(control.winfo_rooty() + control.winfo_height(),
                                         dialog.winfo_rooty() + dialog.winfo_height())
                self.assertIn("disabled", use.state())
                listing.selection_set("0")
                root.update()
                self.assertIn("disabled", use.state())
                use.invoke()
                self.assertTrue(dialog.winfo_exists())
                listing.selection_set("1")
                root.update()
                self.assertNotIn("disabled", use.state())
                use.invoke()

            with mock.patch.object(ship_viewer, "find_local_save_folders", return_value=locations):
                with mock.patch.object(ship_viewer, "apply_app_icon", return_value=()) as icon:
                    root.after(300, interact)
                    self.assertEqual(ship_viewer.choose_local_save_folder(root), "steam")
                    icon.assert_called_once()
        finally:
            destroy_root(root)


if __name__ == "__main__":
    unittest.main()
