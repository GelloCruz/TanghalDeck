import _paths  # noqa: F401
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hulma"))
import hulma_ai_runtime as runtime
import hulma_generation as generation
import hulma_hardware


def test_choose_text_model_prefers_qwen_and_ignores_vision():
    assert runtime.choose_text_model(["qwen2.5vl:3b", "qwen3.5:4b"]) == "qwen3.5:4b"


def test_choose_text_model_falls_back_to_installed_text_model():
    assert runtime.choose_text_model(["llama3.2:3b"]) == "llama3.2:3b"


def test_choose_text_model_fails_when_only_vision_model_installed():
    try:
        runtime.choose_text_model(["qwen2.5vl:3b"])
    except runtime.AIUnavailable:
        return
    raise AssertionError("Vision model must not be selected as text model")


def test_prepare_workflow_inserts_positive_prompt_and_image():
    graph = {
        "1": {"class_type": "CLIPTextEncode", "_meta": {"title": "Positive Prompt"}, "inputs": {"text": "old"}},
        "2": {"class_type": "CLIPTextEncode", "_meta": {"title": "Negative Prompt"}, "inputs": {"text": "negative"}},
        "3": {"class_type": "LoadImage", "inputs": {"image": "old.png"}},
    }
    result = generation.prepare_workflow(graph, "A cinematic worship scene", "source.png")
    assert result["1"]["inputs"]["text"] == "A cinematic worship scene"
    assert result["2"]["inputs"]["text"] == "negative"
    assert result["3"]["inputs"]["image"] == "source.png"
    assert graph["1"]["inputs"]["text"] == "old"  # input is not mutated


def test_prepare_workflow_rejects_workflow_without_text_encoder():
    try:
        generation.prepare_workflow({"1": {"class_type": "KSampler", "inputs": {}}}, "prompt")
    except generation.GenerationError:
        return
    raise AssertionError("A workflow without prompt node must be rejected")


def test_load_workflow_rejects_non_api_format(tmp_path):
    path = tmp_path / "workflow.json"
    path.write_text(json.dumps({"nodes": [], "links": []}), encoding="utf-8")
    try:
        generation.load_workflow(path)
    except generation.GenerationError:
        return
    raise AssertionError("UI workflow JSON must be API format")


def test_hardware_detection_is_safe_and_has_expected_fields():
    info = hulma_hardware.detect()
    assert "cpu" in info and "gpus" in info and "ram_total_mb" in info
    assert hulma_hardware.model_recommendations(info)
