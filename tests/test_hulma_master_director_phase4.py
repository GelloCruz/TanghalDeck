import _paths  # noqa: F401
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hulma"))
import hulma_master_director as director


class Editor:
    def __init__(self):
        self.clips = []
        self.layers = []
        self.sounds = []
        self.scenes = []


def clip(name, start=0, end=5, speed=1, motion=None, luma=None):
    import numpy as np
    return {
        "path": f"/not-required/{name}.mp4", "start": start, "end": end, "speed": speed,
        "media": {"name": name, "rate": 1,
                  "motion": np.asarray(motion, dtype=float) if motion is not None else None,
                  "luma": np.asarray(luma, dtype=float) if luma is not None else None},
    }


def test_empty_project_returns_actionable_blueprint():
    report = director.build_director_blueprint(Editor())
    assert report["beats"] == []
    assert report["arc"] == "No story arc yet"
    assert any("Add video clips" in item for item in report["recommendations"])


def test_story_beats_use_timeline_order_and_playback_duration():
    ed = Editor()
    ed.clips = [clip("opening", 0, 8, 2, [3] * 8), clip("peak", 1, 7, 1, [25] * 8), clip("ending", 0, 4, 1)]
    report = director.build_director_blueprint(ed)
    assert [x["name"] for x in report["beats"]] == ["opening", "peak", "ending"]
    assert [x["duration"] for x in report["beats"]] == [4.0, 6.0, 4.0]
    assert report["beats"][1]["energy"] == "High"
    assert report["timeline_seconds"] == 14.0


def test_audio_lane_coverage_and_tail_are_reported():
    ed = Editor()
    ed.clips = [clip("main", 0, 20)]
    ed.sounds = [
        {"kind": "music", "at": 0, "dur": 16, "speed": 1},
        {"kind": "voice", "at": 3, "dur": 5, "speed": 1},
        {"kind": "sfx", "at": 19, "dur": 4, "speed": 1},
    ]
    report = director.build_director_blueprint(ed)
    assert report["audio"]["music"]["count"] == 1
    assert report["audio"]["voice"]["coverage_end"] == 8
    assert report["project_seconds"] == 23
    assert any("extend about 3.0s" in x for x in report["recommendations"])
    assert any("Music ends before" in x for x in report["recommendations"])


def test_report_is_non_destructive():
    ed = Editor()
    ed.clips = [clip("one"), clip("two")]
    ed.scenes = [{"name": "Opening", "at": 0}]
    before = repr((ed.clips, ed.layers, ed.sounds, ed.scenes))
    director.build_director_blueprint(ed)
    assert repr((ed.clips, ed.layers, ed.sounds, ed.scenes)) == before


def test_scene_marker_recommendation_only_when_many_clips_without_markers():
    ed = Editor()
    ed.clips = [clip(str(i)) for i in range(4)]
    report = director.build_director_blueprint(ed)
    assert any("No named scene markers" in x for x in report["recommendations"])
    ed.scenes = [{"name": "Act 1", "at": 0}]
    report = director.build_director_blueprint(ed)
    assert not any("No named scene markers" in x for x in report["recommendations"])
