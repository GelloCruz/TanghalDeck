import _paths  # noqa: F401
import os
import sys

ROOT = os.path.dirname(os.path.dirname(__file__))
HULMA = os.path.join(ROOT, "hulma")
if HULMA not in sys.path:
    sys.path.insert(0, HULMA)

import hulma_autonomous_director as director


def media(path, duration=12):
    return {"path": path, "name": os.path.basename(path), "dur": duration,
            "default": duration, "rate": 1, "source": "", "motion": None}


def test_plan_uses_unique_media_assets_and_adds_editable_titles():
    assets = [media("/tmp/church_wide.mp4"), media("/tmp/choir_close.mp4")]
    plan = director.build_plan(assets, 20, "Cinematic")
    assert plan["cards"]
    assert plan["asset_count"] == 2
    assert all("director_title" in card for card in plan["cards"])
    assert plan["cards"][0]["scene_boundary"] is True


def test_plan_has_audio_cue_recommendations_not_fake_media():
    plan = director.build_plan([media("/tmp/event.mp4")], 10, "Cinematic")
    assert len(plan["audio_cues"]) == 4
    assert all(isinstance(cue, str) and cue for cue in plan["audio_cues"])
    assert all("path" not in cue for cue in plan["audio_cues"])


def test_duplicate_media_paths_are_not_counted_twice():
    plan = director.build_plan([media("/tmp/same.mp4"), media("/tmp/same.mp4")], 12, "Cinematic")
    assert plan["asset_count"] == 1
