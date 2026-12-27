from pathlib import Path
import subprocess
import sys
import unittest


PROJECT = Path(__file__).resolve().parents[1]
WINDOWS_PYTHON = PROJECT / "python" / "Windows" / "python.exe"


@unittest.skipUnless(sys.platform == "win32" and WINDOWS_PYTHON.is_file(), "bundled Windows Python unavailable")
class PortableEntrypointTests(unittest.TestCase):
    def test_isolated_python_can_import_app_modules(self):
        result = subprocess.run(
            [str(WINDOWS_PYTHON), "-B", "-c", "import runpy; runpy.run_path('ship_viewer.py', run_name='portable_check')"],
            cwd=PROJECT, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
