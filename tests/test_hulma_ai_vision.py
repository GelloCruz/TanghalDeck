import _paths  # noqa: F401
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hulma"))

import hulma_ai_vision as vision


def test_parse_structured_scene_description():
    result = vision._parse_description('''```json
    {"description":"A speaker at a lectern.","people":["one speaker"],
     "objects":["lectern","microphone"],"actions":["speaking"],
     "setting":"Indoor stage","visual_notes":"Warm lighting","confidence":"high"}
    ```''')
    assert result["description"] == "A speaker at a lectern."
    assert result["people"] == ["one speaker"]
    assert result["confidence"] == "high"


def test_invalid_confidence_is_downgraded():
    result = vision._parse_description('{"description":"A room", "confidence":"certain"}')
    assert result["confidence"] == "low"


def test_model_selection_requires_vision_model():
    assert vision.choose_model(["qwen3.5:4b", "qwen2.5vl:3b"]) == "qwen2.5vl:3b"


def test_text_only_model_is_not_accepted():
    try:
        vision.choose_model(["qwen3.5:4b"])
    except Exception as exc:
        assert "ollama pull qwen2.5vl:3b" in str(exc)
    else:
        raise AssertionError("A text-only model must not be selected for image understanding")


def test_parse_truncated_qwen_json_salvages_scene_fields():
    raw = (
        '{"description":"A group of people are standing around a cart.",'
        '"people":["A man wearing a red shirt","A man wearing a white shirt",'
        '"A man wearing a black shirt"'
    )
    result = vision._parse_description(raw)
    assert result["description"] == "A group of people are standing around a cart."
    assert result["people"] == [
        "A man wearing a red shirt",
        "A man wearing a white shirt",
        "A man wearing a black shirt",
    ]


def test_parse_truncated_response_with_only_people_generates_description():
    result = vision._parse_description(
        '{"people":["A person in a red shirt","A person in a white shirt"'
    )
    assert "A person in a red shirt" in result["description"]
    assert len(result["people"]) == 2
