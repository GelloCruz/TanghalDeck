"""Release builds must ship the native VST3 host where the app looks for it."""
import _paths  # noqa: F401
import sys
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packaging"))
import build_windows


class ReleaseBuildTests(unittest.TestCase):
    def test_required_host_without_sdk_fails(self):
        with patch.dict(os.environ, {"VST3_SDK_ROOT": "", "REQUIRE_VST3_HOST": "1"}):
            with self.assertRaises(RuntimeError):
                build_windows.build_native_host()

    def test_local_build_without_sdk_is_allowed(self):
        with patch.dict(os.environ, {"VST3_SDK_ROOT": "", "REQUIRE_VST3_HOST": ""}):
            self.assertFalse(build_windows.build_native_host())

    def test_host_is_staged_in_internal(self):
        with tempfile.TemporaryDirectory() as folder:
            host = Path(folder) / "tanghaldeck_vst3_host.exe"
            host.write_bytes(b"MZ")
            app = Path(folder) / "DisplayControl"
            with patch.object(build_windows, "NATIVE_HOST", host), patch.object(build_windows, "APP_DIST", app):
                build_windows.stage_native_host()
            self.assertTrue((app / "_internal" / host.name).is_file())


if __name__ == "__main__":
    unittest.main()
