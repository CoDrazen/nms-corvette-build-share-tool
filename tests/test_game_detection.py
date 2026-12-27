import os
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer


class WindowsGameDetectionTests(unittest.TestCase):
    def test_matches_game_but_not_app_name(self):
        app = '"NMS Corvette Build Share Tool.exe","1","Console","1","10 K"\n'
        game = '"NMS.exe","2","Console","1","20 K"\n'
        with mock.patch.object(ship_viewer.subprocess, "check_output", return_value=app):
            self.assertIs(ship_viewer._windows_game_process_status("tasklist"), False)
        with mock.patch.object(ship_viewer.subprocess, "check_output", return_value=app + game):
            self.assertIs(ship_viewer._windows_game_process_status("tasklist"), True)

    def test_errors_and_unexpected_output_are_unknown(self):
        for output in ("", "Access denied", '"not a process"'):
            with self.subTest(output=output), mock.patch.object(ship_viewer.subprocess, "check_output", return_value=output):
                self.assertIsNone(ship_viewer._windows_game_process_status("tasklist"))
        with mock.patch.object(ship_viewer.subprocess, "check_output", side_effect=OSError("unavailable")):
            self.assertIsNone(ship_viewer._windows_game_process_status("tasklist"))


class LinuxGameDetectionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.proc = Path(self.directory.name)

    def add_process(self, pid, name, arguments):
        directory = self.proc / str(pid)
        directory.mkdir()
        (directory / "comm").write_text(name + "\n", encoding="utf-8")
        (directory / "cmdline").write_bytes(b"\0".join(arg.encode() for arg in arguments) + b"\0")

    def test_detects_game_name_and_proton_argument(self):
        self.add_process(1, "python3", ["python3", "ship_viewer.py"])
        self.assertIs(ship_viewer._linux_game_process_status(str(self.proc)), False)
        self.add_process(2, "NMS.exe", ["NMS.exe"])
        self.assertIs(ship_viewer._linux_game_process_status(str(self.proc)), True)

    def test_detects_windows_path_under_wine(self):
        self.add_process(1, "wine64-preloade", ["wine64", r"C:\Games\NMS.exe"])
        self.assertIs(ship_viewer._linux_game_process_status(str(self.proc)), True)

    def test_inaccessible_process_or_proc_is_unknown(self):
        self.assertIsNone(ship_viewer._linux_game_process_status(str(self.proc / "missing")))
        self.add_process(1, "python3", ["python3"])
        real_open = open

        def deny_cmdline(path, *args, **kwargs):
            if os.fspath(path).endswith("cmdline"):
                raise PermissionError("not readable")
            return real_open(path, *args, **kwargs)

        with mock.patch("builtins.open", side_effect=deny_cmdline):
            self.assertIsNone(ship_viewer._linux_game_process_status(str(self.proc)))

    def test_disappearing_process_does_not_break_check(self):
        self.add_process(1, "python3", ["python3"])
        (self.proc / "2").mkdir()
        self.assertIs(ship_viewer._linux_game_process_status(str(self.proc)), False)

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux /proc")
    def test_detects_a_real_process_with_game_name(self):
        code = "import ctypes,time; ctypes.CDLL(None).prctl(15,b'NMS.exe',0,0,0); print('ready',flush=True); time.sleep(20)"
        process = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(process.stdout.readline().strip(), "ready")
            self.assertIs(ship_viewer._linux_game_process_status(), True)
        finally:
            process.terminate()
            process.wait(timeout=5)
            process.stdout.close()


class SafetyGateTests(unittest.TestCase):
    def test_wsl_requires_both_checks_to_be_clear(self):
        outcomes = (
            (False, False, False),
            (True, None, True),
            (None, True, True),
            (False, None, None),
            (None, False, None),
        )
        with mock.patch.object(ship_viewer.os, "name", "posix"), \
             mock.patch.object(ship_viewer.sys, "platform", "linux"), \
             mock.patch.object(ship_viewer, "_is_wsl", return_value=True), \
             mock.patch.object(ship_viewer.shutil, "which", return_value="tasklist.exe"):
            for linux, windows, expected in outcomes:
                with self.subTest(linux=linux, windows=windows), \
                     mock.patch.object(ship_viewer, "_linux_game_process_status", return_value=linux), \
                     mock.patch.object(ship_viewer, "_windows_game_process_status", return_value=windows):
                    self.assertIs(ship_viewer.is_nms_running(), expected)

    def test_import_requires_a_verified_stopped_game(self):
        for status in (True, None):
            with self.subTest(status=status), mock.patch.object(ship_viewer, "is_nms_running", return_value=status):
                with self.assertRaises(RuntimeError):
                    ship_viewer.require_game_stopped()
        with mock.patch.object(ship_viewer, "is_nms_running", return_value=False):
            self.assertIsNone(ship_viewer.require_game_stopped())

    def test_unknown_wsl_status_is_not_treated_as_native_linux(self):
        with mock.patch.object(ship_viewer.os, "name", "posix"), \
             mock.patch.object(ship_viewer.sys, "platform", "linux"), \
             mock.patch.object(ship_viewer, "_is_wsl", return_value=None), \
             mock.patch.object(ship_viewer, "_linux_game_process_status", return_value=False):
            self.assertIsNone(ship_viewer.is_nms_running())

    def test_conversion_warns_when_check_is_unknown(self):
        with mock.patch.object(ship_viewer, "is_nms_running", return_value=None), \
             mock.patch.object(ship_viewer.messagebox, "askokcancel", return_value=False) as dialog:
            self.assertFalse(ship_viewer.pre_convert_warning_gate(None))
            self.assertIn("could not check", dialog.call_args.args[1])

    def test_conversion_instructions_ask_for_a_fresh_restore_point(self):
        with mock.patch.object(ship_viewer, "is_nms_running", return_value=False), \
             mock.patch.object(ship_viewer.messagebox, "askokcancel", return_value=True) as dialog:
            self.assertTrue(ship_viewer.pre_convert_warning_gate(None))
            message = dialog.call_args.args[1]
            self.assertIn("fresh restore point", message)
            self.assertIn("fully close the game", message)


if __name__ == "__main__":
    unittest.main()
