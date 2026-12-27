import os
from pathlib import Path
import sys
import struct
import tempfile
import unittest
import uuid
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer


class MicrosoftDetectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.local = Path(self.temp.name)
        self.system = self.local / "Packages" / "HelloGames.NoMansSky_example" / "SystemAppData"

    def test_finds_wgs_and_xgs_accounts_without_modifying_them(self):
        wgs = self.system / "wgs" / "account-one"
        wgs.mkdir(parents=True)
        (wgs / "containers.index").write_bytes(b"test index")
        xgs = self.system / "xgs" / "account-two"
        (xgs / "Slot1Manual").mkdir(parents=True)
        (xgs / "Slot1Manual" / "data").write_bytes(b"test data")
        unrelated = self.system / "xgs" / "unrelated" / "Slot1Auto"
        unrelated.mkdir(parents=True)
        before = sorted(str(p.relative_to(self.local)) for p in self.local.rglob("*"))

        locations = ship_viewer.find_microsoft_save_containers(str(self.local))

        self.assertEqual(locations, [("wgs", str(wgs)), ("xgs", str(xgs))])
        self.assertEqual(before, sorted(str(p.relative_to(self.local)) for p in self.local.rglob("*")))
        self.assertEqual(ship_viewer.microsoft_container_type(str(xgs / "Slot1Manual")), "xgs")

    def test_missing_paths_and_unrelated_packages_are_not_detected(self):
        self.assertEqual(ship_viewer.find_microsoft_save_containers(""), [])
        self.assertEqual(ship_viewer.find_microsoft_save_containers(str(self.local)), [])
        wrong = self.local / "Packages" / "Other.Game" / "SystemAppData" / "wgs" / "account"
        wrong.mkdir(parents=True)
        (wrong / "containers.index").write_bytes(b"index")
        self.assertEqual(ship_viewer.find_microsoft_save_containers(str(self.local)), [])

    def test_folder_guard_warns_for_native_container_only(self):
        container = self.system / "wgs" / "account"
        container.mkdir(parents=True)
        (container / "containers.index").write_bytes(b"index")
        with mock.patch.object(ship_viewer.messagebox, "showwarning") as warning:
            self.assertTrue(ship_viewer.reject_native_microsoft_folder(None, str(container)))
            warning.assert_called_once()
        self.assertFalse(ship_viewer.reject_native_microsoft_folder(None, str(self.local)))

    def test_local_finder_includes_profiles_and_marks_microsoft_unselectable(self):
        nms = self.local / "Roaming" / "HelloGames" / "NMS"
        steam = nms / "st_12345"
        gog = nms / "DefaultUser"
        for path in (steam, gog):
            path.mkdir(parents=True)
            (path / "save2.hg").write_bytes(b"test")
        microsoft = self.system / "wgs" / "account"
        microsoft.mkdir(parents=True)
        (microsoft / "containers.index").write_bytes(b"index")
        ignored = nms / "st_98765"
        ignored.mkdir()
        results = ship_viewer.find_local_save_folders(str(self.local / "Roaming"), str(self.local), system="win32")
        self.assertIn(("Steam", str(steam), True), results)
        self.assertIn(("DefaultUser (GOG or other, experimental)", str(gog), True), results)
        self.assertIn(("Microsoft WGS (not supported yet)", str(microsoft), False), results)
        self.assertEqual(len(results), 3)

    def test_paired_microsoft_account_is_selectable_and_workspace_is_outside_saves(self):
        account = "paired-account"
        wgs = self.system / "wgs" / account
        xgs = self.system / "xgs" / account
        wgs.mkdir(parents=True)
        for name in ("Slot1Auto", "Slot1Manual"):
            folder = xgs / name
            folder.mkdir(parents=True)
            (folder / "data").write_bytes(b"data")
            (folder / "meta").write_bytes(b"meta")

        def wide(value):
            return struct.pack("<I", len(value)) + value.encode("utf-16le")

        names = ["Slot1Auto", "Slot1Manual"]
        content = (struct.pack("<III", 14, len(names), 0) + wide("app")
                   + struct.pack("<qI", 1, 3) + wide("root") + b"\0" * 8)
        for i, name in enumerate(names):
            content += (wide(name) + wide(name) + wide("tag") + struct.pack("<BI", 1, 1)
                        + uuid.UUID(int=i + 1).bytes_le + struct.pack("<qqq", 1, 0, 8))
        (wgs / "containers.index").write_bytes(content)
        original_isfile = os.path.isfile
        with mock.patch.object(ship_viewer.os.path, "isfile",
                               side_effect=lambda path: True if path == ship_viewer.MICROSOFT_HELPER else original_isfile(path)):
            results = ship_viewer.find_local_save_folders(local_app_data=str(self.local), system="win32")
        self.assertIn(("Microsoft XGS (experimental)", str(xgs), True), results)
        self.assertEqual(len(results), 1)
        with mock.patch.object(ship_viewer, "SETTINGS_DIR", str(self.local / "settings")):
            self.assertEqual(ship_viewer.default_workspace_root_for_save(str(xgs)),
                             str(self.local / "settings" / "MicrosoftWorkspace"))

    def test_linux_library_config_finds_nondefault_proton_library(self):
        home = self.local / "home"
        root = home / ".local" / "share" / "Steam"
        (root / "steamapps").mkdir(parents=True)
        library = self.local / "other library"
        profile = (library / "steamapps" / "compatdata" / "275850" / "pfx" / "drive_c" /
                   "users" / "steamuser" / "AppData" / "Roaming" / "HelloGames" / "NMS" / "st_123")
        profile.mkdir(parents=True)
        (profile / "save.hg").write_bytes(b"test")
        default_user = profile.parent / "DefaultUser"
        default_user.mkdir()
        (default_user / "save.hg").write_bytes(b"test")
        (root / "steamapps" / "libraryfolders.vdf").write_text(
            '"libraryfolders" { "1" { "path" "' + str(library).replace('\\', '\\\\') + '" } }',
            encoding="utf-8")
        results = ship_viewer.find_local_save_folders(home=str(home), system="linux")
        self.assertEqual(results, [("Steam", str(profile), True)])


if __name__ == "__main__":
    unittest.main()
