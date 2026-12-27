import os
import ctypes
import ctypes.util
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer


def x11_icon_present(window_id):
    x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x11.XInternAtom.restype = ctypes.c_ulong
    x11.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint)]
    x11.XGetWindowProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long, ctypes.c_long, ctypes.c_int, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p)]
    x11.XFree.argtypes = [ctypes.c_void_p]
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    display = x11.XOpenDisplay(None)
    if not display:
        raise RuntimeError("Cannot connect to X11")
    try:
        atom = x11.XInternAtom(display, b"_NET_WM_ICON", 0)
        current = window_id
        for _ in range(3):
            actual_type = ctypes.c_ulong()
            actual_format = ctypes.c_int()
            count = ctypes.c_ulong()
            remaining = ctypes.c_ulong()
            value = ctypes.c_void_p()
            status = x11.XGetWindowProperty(display, current, atom, 0, 1, 0, 0, ctypes.byref(actual_type), ctypes.byref(actual_format), ctypes.byref(count), ctypes.byref(remaining), ctypes.byref(value))
            if value.value:
                x11.XFree(value)
            if status == 0 and actual_type.value and count.value:
                return True
            root = ctypes.c_ulong()
            parent = ctypes.c_ulong()
            children = ctypes.c_void_p()
            child_count = ctypes.c_uint()
            if not x11.XQueryTree(display, current, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(children), ctypes.byref(child_count)):
                return False
            if children.value:
                x11.XFree(children)
            if not parent.value or parent.value == root.value:
                return False
            current = parent.value
        return False
    finally:
        x11.XCloseDisplay(display)


@unittest.skipUnless(sys.platform.startswith("linux") and os.environ.get("DISPLAY"), "requires a Linux graphical display")
class LinuxIconTests(unittest.TestCase):
    def test_galaxy_icon_is_set_as_the_default(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"No usable graphical display: {error}")
        self.addCleanup(root.destroy)
        root.withdraw()
        with mock.patch.object(root, "iconphoto", wraps=root.iconphoto) as set_icon:
            images = ship_viewer.apply_app_icon(root)
        self.assertEqual(len(images), 1)
        self.assertEqual((images[0].width(), images[0].height()), (256, 256))
        set_icon.assert_called_once_with(True, images[0])

    def test_directory_dialog_publishes_an_icon_to_x11(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"No usable graphical display: {error}")
        self.addCleanup(root.destroy)
        images = ship_viewer.apply_app_icon(root)
        self.assertTrue(images)
        root.update()
        found = []

        def inspect():
            try:
                for child in root.tk.splitlist(root.tk.call("winfo", "children", ".")):
                    if root.tk.call("winfo", "class", child) == "TkChooseDir":
                        window_id = int(root.tk.call("winfo", "id", child), 0)
                        found.append(x11_icon_present(window_id))
            finally:
                root.tk.call("set", "::tk::Priv(selectFilePath)", "")

        root.after(750, inspect)
        with tempfile.TemporaryDirectory() as folder:
            filedialog.askdirectory(parent=root, initialdir=folder)
        self.assertEqual(found, [True], "Directory dialog did not publish its icon to X11")


if __name__ == "__main__":
    unittest.main()
