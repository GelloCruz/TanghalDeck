import _paths  # noqa: F401
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "hulma"))
import hulma_ai_suite as suite


class SceneAwarePlanTests(unittest.TestCase):
    def test_uses_scene_description_for_title_and_emotion(self):
        clips = [{"start": 0, "end": 8, "speed": 1}]
        cards = [{"clip_index": 0, "description": "A choir singing on a church stage",
                  "actions": ["singing"], "objects": ["choir"], "setting": "church stage",
                  "highlight_score": 80, "confidence": "high"}]
        plan = suite.build_editorial_plan(cards, clips)
        item = plan["clips"][0]
        self.assertEqual(item["emotion"], "Worshipful")
        self.assertIn("Singing", item["title"])
        self.assertEqual(item["source"], "scene analysis")

    def test_scene_based_transition_uses_adjacent_scene_context(self):
        clips = [{"start": 0, "end": 5}, {"start": 0, "end": 5}, {"start": 0, "end": 5}]
        cards = [
            {"clip_index": 0, "description": "Quiet people praying", "actions": ["praying"], "objects": [], "setting": "church"},
            {"clip_index": 1, "description": "A joyful crowd cheering and dancing", "actions": ["cheering", "dancing"], "objects": ["crowd"], "setting": "hall"},
            {"clip_index": 2, "description": "People walking away", "actions": ["walking"]},
        ]
        plan = suite.build_editorial_plan(cards, clips)
        self.assertEqual(plan["clips"][1]["transition"], "fade")
        self.assertIn("Reflective", plan["clips"][1]["transition_reason"])

    def test_filename_is_not_used_as_title_source(self):
        plan = suite.build_editorial_plan([], [{"path": "birthday_party_final.mp4", "start": 0, "end": 4}])
        self.assertEqual(plan["clips"][0]["title"], "")
        self.assertEqual(plan["clips"][0]["source"], "fallback")

    def test_unknown_scene_has_neutral_emotion(self):
        plan = suite.build_editorial_plan([{"clip_index": 0, "description": "A person standing"}], [{"start": 0, "end": 4}])
        self.assertEqual(plan["clips"][0]["emotion"], "Neutral")

    def test_pacing_recommendation_does_not_mutate_clip(self):
        clip = {"start": 0, "end": 10, "speed": 1}
        suite.build_editorial_plan([], [clip], pacing="Fast")
        self.assertEqual(clip["end"], 10)

    def test_missing_media_is_reported(self):
        report = suite.final_review([{"path": "/not/a/real/file.mp4", "start": 0, "end": 3}], [], [])
        self.assertFalse(report["ok"])
        self.assertTrue(any("missing" in issue for issue in report["issues"]))

    def test_valid_media_path_passes_file_check(self):
        report = suite.final_review([{"path": __file__, "start": 0, "end": 3}], [], [])
        self.assertTrue(report["ok"])

    def test_invalid_clip_timing_is_reported(self):
        report = suite.final_review([{"path": __file__, "start": 5, "end": 2}], [], [])
        self.assertFalse(report["ok"])

    def test_zero_duration_layer_is_a_note(self):
        report = suite.final_review([{"path": __file__, "start": 0, "end": 3}], [{"dur": 0}], [])
        self.assertTrue(report["ok"])
        self.assertTrue(report["notes"])

    def test_transition_is_grounded_in_scene_tone(self):
        clips = [{"start": 0, "end": 4}, {"start": 0, "end": 4}, {"start": 0, "end": 4}]
        cards = [
            {"clip_index": 0, "description": "A quiet reflective prayer", "actions": ["praying"]},
            {"clip_index": 1, "description": "A quiet reflective moment", "actions": ["reflecting"]},
            {"clip_index": 2, "description": "A group in a room", "actions": []},
        ]
        plan = suite.build_editorial_plan(cards, clips)
        self.assertEqual(plan["clips"][1]["transition"], "")


if __name__ == "__main__":
    unittest.main()
