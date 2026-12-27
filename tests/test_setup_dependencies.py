import hashlib
import io
import os
from pathlib import Path
import stat
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup_dependencies as setup


class DependencySetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def windows_archive(self):
        path = self.root / "test.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name in setup.PACKAGES["Windows"]["files"]:
                archive.writestr(f"libNOM/Windows/{name}", f"test-{name}")
            archive.writestr("../../outside.txt", "must not be extracted")
        return path

    def linux_archive(self, bad_link=False):
        path = self.root / "test.tar.gz"
        package = setup.PACKAGES["Linux"]
        with tarfile.open(path, "w:gz") as archive:
            for name in package["files"]:
                data = f"test-{name}".encode()
                entry = tarfile.TarInfo(f"libNOM/Linux/{name}")
                entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))
            for name, target in package["links"].items():
                entry = tarfile.TarInfo(f"libNOM/Linux/{name}")
                entry.type = tarfile.SYMTYPE
                entry.linkname = "../../outside" if bad_link else target
                archive.addfile(entry)
        return path

    def trusted(self, system, path):
        package = dict(setup.PACKAGES[system])
        package["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        return mock.patch.dict(setup.PACKAGES, {system: package})

    def test_windows_installs_only_expected_files(self):
        archive = self.windows_archive()
        with self.trusted("Windows", archive):
            target = setup.install_dependencies(archive, self.root, "Windows", "AMD64")
        self.assertEqual((target / "libNOM.io.cli.exe").read_text(), "test-libNOM.io.cli.exe")
        self.assertTrue((target / "MicrosoftSaveHelper.exe").is_file())
        self.assertFalse((self.root / "outside.txt").exists())

    def test_wrong_checksum_does_not_create_destination(self):
        archive = self.windows_archive()
        with self.assertRaisesRegex(ValueError, "checksum"):
            setup.install_dependencies(archive, self.root, "Windows", "AMD64")
        self.assertFalse((self.root / "libNOM").exists())

    def test_existing_installation_is_not_overwritten(self):
        archive = self.windows_archive()
        target = self.root / "libNOM" / "Windows"
        target.mkdir(parents=True)
        marker = target / "keep.txt"
        marker.write_text("keep", encoding="utf-8")
        with self.trusted("Windows", archive), self.assertRaisesRegex(ValueError, "already exists"):
            setup.install_dependencies(archive, self.root, "Windows", "AMD64")
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_unsupported_architecture_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "x86-64"):
            setup.install_dependencies(self.root / "unused", self.root, "Linux", "aarch64")

    @unittest.skipUnless(os.name == "posix", "requires POSIX symbolic links")
    def test_linux_installs_executables_and_relative_icu_links(self):
        archive = self.linux_archive()
        with self.trusted("Linux", archive):
            target = setup.install_dependencies(archive, self.root, "Linux", "x86_64")
        self.assertTrue((target / "icu/libicuuc.so.70").is_symlink())
        self.assertEqual(os.readlink(target / "icu/libicuuc.so.70"), "libicuuc.so.70.1")
        self.assertEqual(stat.S_IMODE((target / "MicrosoftSaveHelper").stat().st_mode), 0o755)

    @unittest.skipUnless(os.name == "posix", "requires POSIX symbolic links")
    def test_linux_rejects_unexpected_link_target(self):
        archive = self.linux_archive(bad_link=True)
        with self.trusted("Linux", archive), self.assertRaisesRegex(ValueError, "symbolic link"):
            setup.install_dependencies(archive, self.root, "Linux", "x86_64")
        self.assertFalse((self.root / "libNOM" / "Linux").exists())


if __name__ == "__main__":
    unittest.main()
