import os
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, ttk
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer


@unittest.skipUnless(sys.platform.startswith("linux") and os.environ.get("DISPLAY"), "requires a Linux graphical display")
class LinuxFileDialogThemeTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"No usable graphical display: {error}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        ship_viewer.apply_dark_theme(self.root)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        (Path(self.directory.name) / "example-folder").mkdir()
        (Path(self.directory.name) / "example.json").write_text("{}", encoding="utf-8")

    def assert_dialog_colors(self, open_dialog):
        observed = []
        entries = []
        tk_app = self.root.tk

        def inspect_dialog():
            try:
                pending = ["."]
                while pending:
                    widget = pending.pop()
                    pending.extend(tk_app.splitlist(tk_app.call("winfo", "children", widget)))
                    widget_class = tk_app.call("winfo", "class", widget)
                    if widget_class == "TEntry":
                        entries.append(widget)
                    if widget_class != "Canvas":
                        continue
                    items = tk_app.splitlist(tk_app.call(widget, "find", "all"))
                    text_items = [item for item in items if tk_app.call(widget, "type", item) == "text"]
                    if text_items:
                        observed.append((
                            tk_app.call(widget, "cget", "-background"),
                            tk_app.call(widget, "itemcget", text_items[0], "-fill"),
                        ))
            finally:
                tk_app.call("set", "::tk::Priv(selectFilePath)", "")

        self.root.after(750, inspect_dialog)
        open_dialog(parent=self.root, initialdir=self.directory.name)
        self.assertTrue(observed, "File dialog's list canvas was not found")
        tk_major = int(str(tk_app.call("package", "provide", "Tk")).split(".")[0])
        if tk_major >= 9:
            self.assertEqual(observed[0], ("#1e1e1e", "#e6e6e6"))
        else:
            # Tk 8.6 hard-codes the icon canvas as white with black text.
            self.assertIn(observed[0], (("#1e1e1e", "#e6e6e6"), ("white", "black")))
        self.assertTrue(entries, "File dialog's entry field was not found")
        style = ttk.Style(self.root)
        for state in ((), ("focus",), ("readonly",), ("disabled",)):
            self.assertEqual(style.lookup("TEntry", "fieldbackground", state), "#2a2a2a")
        self.assertEqual(style.lookup("TEntry", "foreground", ("focus",)), "#e6e6e6")
        self.assertEqual(style.lookup("TEntry", "selectbackground"), "#365f42")

    def test_directory_dialog(self):
        self.assert_dialog_colors(filedialog.askdirectory)

    def test_open_file_dialog(self):
        self.assert_dialog_colors(filedialog.askopenfilename)

    def test_save_file_dialog(self):
        self.assert_dialog_colors(filedialog.asksaveasfilename)


if __name__ == "__main__":
    unittest.main()
