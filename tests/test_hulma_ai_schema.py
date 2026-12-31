import _paths  # noqa: F401
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hulma"))
import hulma_ai_schema as schema


def test_valid_plan_is_normalized():
    result = schema.validate_plan([
        {"do": "title", "value": "Church Anniversary"},
        {"do": "highlights", "value": "30"},
        {"do": "transition", "value": "fade"},
    ])
    assert result[1]["value"] == 30


def test_unknown_operation_is_rejected():
    try:
        schema.validate_plan([{"do": "run_shell", "value": "format c:"}])
    except schema.PlanError:
        return
    raise AssertionError("Unknown operations must be rejected")


def test_oversized_title_is_rejected():
    try:
        schema.validate_plan([{"do": "title", "value": "x" * 181}])
    except schema.PlanError:
        return
    raise AssertionError("Oversized titles must be rejected")


def test_wrong_schema_version_is_rejected():
    try:
        schema.validate_plan({"schema_version": 999, "steps": []})
    except schema.PlanError:
        return
    raise AssertionError("Unknown schema versions must be rejected")
