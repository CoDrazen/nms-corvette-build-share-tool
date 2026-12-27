"""Opt-in integration checks using a private, disposable Microsoft save copy."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ship_viewer


FIXTURE = os.environ.get("NMS_WGS_TEST_FIXTURE", "")
READER = os.environ.get("NMS_WGS_TEST_READER", "")
PROJECT = Path(__file__).resolve().parents[1]
TEST_ROOT = PROJECT / "test-saves"
EXPORTER = PROJECT / "experiments" / "microsoft-wgs-reader" / "export_test_build.py"


def reader_command():
    return ["dotnet", READER] if READER.lower().endswith(".dll") else [READER]


def content_snapshot(folder):
    return {
        str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in folder.rglob("*") if path.is_file()
    }


@unittest.skipUnless(FIXTURE and READER, "requires a private WGS fixture and experimental reader")
class MicrosoftWgsReaderTests(unittest.TestCase):
    def test_describe_returns_existing_paths_inside_container(self):
        fixture = Path(FIXTURE).resolve()
        before = content_snapshot(fixture)
        result = subprocess.run([*reader_command(), "describe", str(fixture), "3"],
                                capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        description = json.loads(result.stdout)
        self.assertEqual(description["collection_index"], 3)
        for name in ("data", "meta"):
            path = (fixture / description[name]).resolve()
            self.assertTrue(path.is_relative_to(fixture))
            self.assertTrue(path.is_file())
        self.assertEqual(content_snapshot(fixture), before)

    def test_list_read_and_build_export_do_not_modify_container(self):
        with tempfile.TemporaryDirectory(prefix="nms-wgs-test-") as temporary:
            copied = Path(temporary) / "copied-wgs"
            shutil.copytree(FIXTURE, copied)
            before = content_snapshot(copied)

            def run_reader(*args):
                return subprocess.run([*reader_command(), *map(str, args)],
                                      capture_output=True, encoding="utf-8", timeout=90)

            result = run_reader("list", copied)
            self.assertEqual(result.returncode, 0, result.stderr)
            slots = json.loads(result.stdout)
            self.assertTrue(any(slot["slot"] == 2 and slot["kind"] == "manual" for slot in slots))
            slot = next(slot for slot in slots if slot["slot"] == 2 and slot["kind"] == "manual")

            result = run_reader("read", copied, slot["collection_index"])
            self.assertEqual(result.returncode, 0, result.stderr)
            root = json.loads(result.stdout)
            bases = ship_viewer.find_player_ship_bases(root)
            self.assertTrue(bases)
            objects = ship_viewer.get_base_objects(bases[0])
            self.assertTrue(objects)
            wrapper = ship_viewer.build_wrapper(objects, "WGS test build", "")
            exported = Path(temporary) / "build.json"
            exported.write_text(json.dumps(wrapper, ensure_ascii=False), encoding="utf-8")
            imported, metadata = ship_viewer.parse_build_file(str(exported))
            self.assertEqual(imported, objects)
            self.assertEqual(metadata["format"], ship_viewer.BUILD_FORMAT)
            self.assertEqual(content_snapshot(copied), before)

    def test_missing_wgs_index_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="nms-wgs-invalid-") as temporary:
            result = subprocess.run([*reader_command(), "list", temporary],
                                    capture_output=True, encoding="utf-8", timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout.strip())

    def test_missing_slot_is_rejected_without_changes(self):
        with tempfile.TemporaryDirectory(prefix="nms-wgs-test-") as temporary:
            copied = Path(temporary) / "copied-wgs"
            shutil.copytree(FIXTURE, copied)
            before = content_snapshot(copied)
            result = subprocess.run([*reader_command(), "read", str(copied), "999"],
                                    capture_output=True, encoding="utf-8", timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout.strip())
            self.assertEqual(content_snapshot(copied), before)

    def test_invalid_index_is_rejected_without_changes(self):
        with tempfile.TemporaryDirectory(prefix="nms-wgs-invalid-") as temporary:
            copied = Path(temporary) / "copied-wgs"
            shutil.copytree(FIXTURE, copied)
            (copied / "containers.index").write_bytes(b"not a valid index")
            before = content_snapshot(copied)
            result = subprocess.run([*reader_command(), "list", str(copied)],
                                    capture_output=True, encoding="utf-8", timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout.strip())
            self.assertEqual(content_snapshot(copied), before)

    def test_experimental_export_command_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory(prefix="wgs-export-test-", dir=TEST_ROOT) as temporary:
            root = Path(temporary)
            copied = root / "copied-wgs"
            shutil.copytree(FIXTURE, copied)
            before = content_snapshot(copied)
            output = root / "export" / "build.json"
            command = [sys.executable, str(EXPORTER), "--reader", READER,
                       "--fixture", str(copied), "--slot-index", "3",
                       "--base-index", "0", "--output", str(output)]
            result = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
            objects, metadata = ship_viewer.parse_build_file(str(output))
            self.assertTrue(objects)
            self.assertEqual(metadata["format"], ship_viewer.BUILD_FORMAT)
            exported_hash = hashlib.sha256(output.read_bytes()).hexdigest()
            again = subprocess.run(command, capture_output=True, encoding="utf-8", timeout=30)
            self.assertNotEqual(again.returncode, 0)
            self.assertEqual(hashlib.sha256(output.read_bytes()).hexdigest(), exported_hash)
            self.assertEqual(content_snapshot(copied), before)

    def test_experimental_export_rejects_paths_outside_test_area(self):
        with tempfile.TemporaryDirectory(prefix="wgs-outside-") as temporary:
            result = subprocess.run([sys.executable, str(EXPORTER), "--reader", READER,
                                     "--fixture", temporary, "--slot-index", "3",
                                     "--base-index", "0", "--output", str(Path(temporary) / "build.json")],
                                    capture_output=True, encoding="utf-8", timeout=30)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((Path(temporary) / "build.json").exists())


if __name__ == "__main__":
    unittest.main()
