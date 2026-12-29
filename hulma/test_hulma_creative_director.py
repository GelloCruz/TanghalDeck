import numpy as np
from hulma import hulma_creative_director as director


def media(name, value=1.0, duration=12.0):
    rate = 2
    count = int(duration * rate)
    return {
        "name": name, "path": "/tmp/" + name + ".mp4", "dur": duration,
        "rate": rate, "default": duration,
        "motion": np.full(count, 8.0 * value),
        "sharp": np.full(count, 7.0 * value),
        "luma": np.full(count, 120.0),
        "spread": np.full(count, 45.0),
        "env": np.full(int(duration * 20), .08),
        "rgb": np.full((count, 3), 120.0),
    }


def test_build_plan_uses_multiple_unique_assets_and_is_bounded():
    a, b, c = media("venue_wide"), media("speaker_people", .8), media("hands_detail", 1.2)
    plan = director.build_plan([a, b, c], target_seconds=20, style="Cinematic", max_shot=4)
    assert plan["cards"]
    assert plan["asset_count"] >= 2
    assert plan["estimated_seconds"] <= 24
    assert len({card["path"] for card in plan["cards"]}) == plan["asset_count"]


def test_empty_assets_returns_empty_plan():
    plan = director.build_plan([], target_seconds=30)
    assert plan["cards"] == []
    assert plan["asset_count"] == 0


def test_planner_does_not_mutate_media():
    source = media("one")
    before = set(source)
    director.build_plan([source], target_seconds=8)
    assert set(source) == before
