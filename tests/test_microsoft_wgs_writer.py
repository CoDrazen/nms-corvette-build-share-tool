import os
from pathlib import Path
import subprocess
import unittest


PROJECT = Path(__file__).resolve().parents[1]
WRITER = os.environ.get("NMS_WGS_TEST_WRITER", "")
FIXTURE = os.environ.get("NMS_WGS_TEST_FIXTURE", "")


@unittest.skipUnless(WRITER and FIXTURE, "requires the experimental writer and a disposable WGS fixture")
class MicrosoftWgsWriterGuardTests(unittest.TestCase):
    def run_writer(self, fixture, payload="[]", restore_state=False):
        writer = str(Path(WRITER).resolve())
        command = (["dotnet", writer] if writer.lower().endswith(".dll") else [writer])
        args = [*command, str(fixture), "3", "0"]
        if restore_state:
            args.extend(["--restore-state", "0"])
        return subprocess.run(args, cwd=PROJECT, input=payload,
                              capture_output=True, text=True, timeout=30)

    def test_refuses_baseline_and_paths_outside_test_area(self):
        baseline = PROJECT / "test-saves" / "microsoft-real" / "two-slot-latest-baseline" / "wgs"
        for path in (baseline, PROJECT.parent, Path(FIXTURE).resolve().parent):
            for restore_state in (False, True):
                result = self.run_writer(path, '[{"ObjectID":"test"}]', restore_state=restore_state)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("disposable", result.stderr)

    def test_refuses_empty_and_malformed_builds(self):
        fixture = Path(FIXTURE).resolve()
        before = {p.relative_to(fixture): (p.stat().st_size, p.stat().st_mtime_ns)
                  for p in fixture.rglob("*") if p.is_file()}
        for payload in ("[]", "[1]", "not json"):
            result = self.run_writer(fixture, payload)
            self.assertNotEqual(result.returncode, 0)
        for payload in ("{}", "[]", "not json"):
            result = self.run_writer(fixture, payload, restore_state=True)
            self.assertNotEqual(result.returncode, 0)
        after = {p.relative_to(fixture): (p.stat().st_size, p.stat().st_mtime_ns)
                 for p in fixture.rglob("*") if p.is_file()}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
