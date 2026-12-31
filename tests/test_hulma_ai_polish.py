import _paths  # noqa: F401
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "hulma"))
import hulma_ai_polish


def scene(start, end, description, actions=(), objects=(), setting="", score=70):
    return {"start": start, "end": end, "description": description,
            "actions": list(actions), "objects": list(objects), "setting": setting,
            "highlight_score": score, "path": "misleading_filename_do_not_use.mp4"}


def test_editorial_plan_uses_scene_content_not_filename():
    cards = [scene(0, 5, "Wide shot of a congregation inside a church", ["gathering"], ["congregation"]),
             scene(5, 9, "People singing with raised hands during worship", ["singing", "raising hands"], ["microphone"])]
    rows = hulma_ai_polish.suggest_polish(cards)["clips"]
    assert rows[0]["role"] == "Establishing scene"
    assert rows[1]["emotion"] == "worshipful"
    assert "misleading" not in rows[0]["title"].lower()
    assert rows[1]["title"]


def test_reflective_and_energetic_scenes_get_different_transition_logic():
    cards = [scene(0, 4, "Quiet close-up of a person listening thoughtfully", ["listening"], ["face"]),
             scene(4, 8, "Energetic group dancing and cheering", ["dancing", "cheering"], ["crowd"])]
    rows = hulma_ai_polish.suggest_polish(cards)["clips"]
    assert rows[0]["emotion"] == "reflective"
    assert rows[1]["emotion"] == "celebratory"
    assert rows[1]["transition"] == "fade"
    assert "reflective" in rows[1]["transition_reason"].lower()


def test_pacing_uses_scene_emotion_and_does_not_mutate_source_ranges():
    reflective = scene(0, 10, "Quiet reflective close-up", ["listening"], ["face"])
    energetic = scene(10, 20, "Energetic group dancing", ["dancing"], ["crowd"])
    plan = hulma_ai_polish.suggest_polish([reflective, energetic], "Balanced")
    slow, fast = plan["clips"]
    assert fast["target_duration"] < slow["target_duration"]
    assert fast["pacing_reason"] == "Tighten high-energy or high-interest action"
    assert reflective["start"] == 0 and energetic["end"] == 20


def test_unknown_scene_does_not_invent_emotional_tone_or_title():
    card = scene(0, 5, "An indistinct scene with limited visual information", [], [], "")
    row = hulma_ai_polish.suggest_polish([card])["clips"][0]
    assert row["emotion"] == "neutral / unclear"
    assert row["title"] == ""
    assert row["role"] == "Opening context"


def test_approved_scene_pacing_trim_is_centered_and_can_be_disabled():
    card = scene(0, 10, "Energetic group dancing", ["dancing"], ["crowd"])
    card["representative_time"] = 5
    card["target_duration"] = 4
    trimmed = hulma_ai_polish.apply_pacing_range(card, enabled=True)
    untouched = hulma_ai_polish.apply_pacing_range(card, enabled=False)
    assert trimmed["end"] - trimmed["start"] == 4
    assert trimmed["start"] == 3 and trimmed["end"] == 7
    assert untouched["start"] == 0 and untouched["end"] == 10
