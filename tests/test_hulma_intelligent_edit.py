import _paths  # noqa: F401
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hulma"))
import hulma_intelligent_edit as edit


def card(start, end, score, role=1):
    return {"start": start, "end": end, "representative_time": (start + end) / 2,
            "highlight_score": score, "confidence": "high", "suggested_position": role,
            "description": f"Moment {start}", "actions": [], "objects": []}


def test_first_cut_prefers_highlight_and_preserves_story_order():
    cards = [card(0, 5, 20, 1), card(5, 10, 95, 2), card(10, 15, 45, 3), card(15, 20, 90, 4)]
    plan = edit.recommend_first_cut(cards, target_seconds=15)
    assert plan["cards"]
    assert [c["suggested_position"] for c in plan["cards"]] == sorted(c["suggested_position"] for c in plan["cards"])
    assert any(c["highlight_score"] >= 90 for c in plan["cards"])


def test_empty_plan_is_safe():
    plan = edit.recommend_first_cut([], target_seconds=30)
    assert plan["cards"] == []
    assert plan["estimated_seconds"] == 0


def test_plan_contains_reviewable_transition_recommendations():
    plan = edit.recommend_first_cut([card(0, 4, 80), card(4, 8, 70, 2)], target_seconds=20)
    assert plan["cards"][0]["transition_in"] == "fade"
    if len(plan["cards"]) > 1:
        assert plan["cards"][1]["transition_in"] == "fade"
