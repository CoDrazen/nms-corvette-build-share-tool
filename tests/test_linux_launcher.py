import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform.startswith("linux"), "requires a Linux shell")
class LinuxLauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ("run.sh", "run_debug.sh"):
            shutil.copyfile(PROJECT / name, self.root / name)
            (self.root / name).chmod(0o755)
        self.mockbin = self.root / "mockbin"
        self.mockbin.mkdir()
        self.python = self.mockbin / "python3"
        self.python.write_text(
            '#!/bin/sh\nif [ "$1" = "-c" ]; then exit 0; fi\n'
            'printf "debug=%s args=%s\\n" "${NMS_CORVETTE_DEBUG_PAIRING-unset}" "$*"\n',
            encoding="utf-8",
        )
        self.python.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.mockbin) + os.pathsep + os.environ.get("PATH", ""))
        self.env.pop("NMS_CORVETTE_DEBUG_PAIRING", None)

    def add_dependencies(self):
        libs = self.root / "libNOM" / "Linux"
        (libs / "icu").mkdir(parents=True)
        converter = libs / "libNOM.io.cli.linux-x64"
        converter.write_text("test", encoding="utf-8")
        converter.chmod(0o755)
        for name in ("libicudata.so.70", "libicui18n.so.70", "libicuuc.so.70"):
            (libs / "icu" / name).write_text("test", encoding="utf-8")

    def test_missing_converter_explains_setup(self):
        result = subprocess.run(["/bin/sh", str(self.root / "run.sh")], env=self.env,
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("converter missing", result.stderr)
        self.assertIn("README.md", result.stderr)

    def test_system_python_fallback_and_debug_environment(self):
        self.add_dependencies()
        for script, expected in (("run.sh", "unset"), ("run_debug.sh", "1")):
            result = subprocess.run(["/bin/sh", str(self.root / script), "--example"],
                                    env=self.env, capture_output=True, text=True, check=True)
            self.assertIn(f"debug={expected}", result.stdout)
            self.assertIn("--example", result.stdout)


if __name__ == "__main__":
    unittest.main()
