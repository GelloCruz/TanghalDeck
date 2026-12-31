import _paths  # noqa: F401
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hulma"))
import os
import tempfile
import unittest
from pathlib import Path
import hulma_master_director as md


class MasterDirectorTests(unittest.TestCase):
    def test_export_profiles_are_complete(self):
        self.assertEqual(set(md.EXPORT_PROFILES), {
            "YouTube 16:9", "Shorts / Reels 9:16", "Square Social 1:1", "Portrait Social 4:5"})
        self.assertEqual(md.EXPORT_PROFILES["Shorts / Reels 9:16"]["aspect_index"], 1)

    def test_project_report_flags_missing_media_and_invalid_timing(self):
        report = md.project_report([{"path": "/missing/file.mp4", "start": 4, "end": 2}], [], [])
        self.assertGreaterEqual(len(report["issues"]), 2)

    def test_version_snapshot_and_restore_keep_safety_copy(self):
        with tempfile.TemporaryDirectory() as d:
            project = Path(d) / "demo.hulma"
            project.write_text("current", encoding="utf-8")
            snapshot = md.save_version(project)
            project.write_text("changed", encoding="utf-8")
            md.restore_version(snapshot, project)
            self.assertEqual(project.read_text(encoding="utf-8"), "current")
            self.assertTrue(list(Path(d).glob("demo_before_restore_*.hulma")))

    def test_list_versions_empty_without_project(self):
        self.assertEqual(md.list_versions(""), [])


if __name__ == "__main__":
    unittest.main()
