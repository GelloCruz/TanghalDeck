"""Local visual scene understanding for Hulma, powered by Ollama vision models.

Extracts representative full-resolution frames with FFmpeg and asks an installed
multimodal Ollama model to describe visible content. This is optional: the editor's
existing offline measurements continue to work without a vision model.
"""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess

import hulma_ai_runtime as runtime

VISION_MODELS = ("qwen2.5vl:3b", "qwen2.5vl:7b", "llava:7b", "minicpm-v:8b")
SYSTEM_PROMPT = (
    "You are a careful video scene analyst. Describe only what is visibly supported by the frame. "
    "Do not guess identities, exact locations, relationships, or events outside the image. "
    "Return one compact JSON object with keys: description, people, objects, actions, "
    "setting, visual_notes, confidence. people, objects and actions must be short string arrays; "
    "confidence must be low, medium, or high. If uncertain, say so."
)


def choose_model(installed=None):
    """Return a configured or installed vision model, never a text-only model."""
    configured = os.environ.get("HULMA_VISION_MODEL", "").strip()
    if configured:
        return configured
    try:
        installed = installed if installed is not None else runtime.ollama_tags()
    except Exception as exc:
        raise runtime.AIUnavailable(
            "Cannot reach Ollama. Start Ollama, then install a vision model with: "
            "ollama pull qwen2.5vl:3b"
        ) from exc
    normalized = {name.lower() for name in installed}
    for candidate in VISION_MODELS:
        if any(name == candidate.lower() or name.startswith(candidate.lower() + "-") for name in normalized):
            return candidate
    raise runtime.AIUnavailable(
        "No supported vision model is installed. Your text model cannot inspect images. "
        "In PowerShell run: ollama pull qwen2.5vl:3b"
    )


def extract_frame(path, timestamp, max_width=768):
    """Return a JPEG frame as base64, using the bundled imageio-ffmpeg binary."""
    import imageio_ffmpeg
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
               "-ss", f"{max(0.0, float(timestamp)):.3f}", "-i", str(path), "-frames:v", "1",
               "-vf", f"scale='min({int(max_width)},iw)':-2", "-f", "image2pipe", "-vcodec", "mjpeg", "-"]
    result = subprocess.run(command, capture_output=True, timeout=30,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode or not result.stdout:
        raise ValueError("Could not extract a representative frame from the video.")
    return base64.b64encode(result.stdout).decode("ascii")


def _parse_description(content):
    """Parse Ollama vision output, including incomplete Qwen JSON responses."""
    content = (content or "").strip()
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.I | re.S).strip()
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.I).strip()

    decoder = json.JSONDecoder()
    data = None
    try:
        candidate = json.loads(content)
        if isinstance(candidate, dict):
            data = candidate
    except (json.JSONDecodeError, TypeError):
        pass

    if data is None:
        # Find the first complete JSON object even when the model adds a preamble.
        for position, character in enumerate(content):
            if character != "{":
                continue
            try:
                candidate, _ = decoder.raw_decode(content[position:])
            except json.JSONDecodeError:
                continue
            if isinstance(candidate, dict):
                data = candidate
                break

    if data is None:
        # Small local vision models sometimes stop mid-array or omit the final
        # brace. Salvage the fields that were fully generated instead of
        # discarding a useful scene description.
        def read_string(key):
            match = re.search(
                rf'"{re.escape(key)}"\s*:\s*"((?:\\.|[^"\\])*)"',
                content, flags=re.I | re.S
            )
            if not match:
                return ""
            try:
                return json.loads('"' + match.group(1) + '"')
            except (json.JSONDecodeError, TypeError):
                return match.group(1).replace(r'\"', '"').replace(r'\\', '\\')

        def read_array(key):
            match = re.search(
                rf'"{re.escape(key)}"\s*:\s*\[(.*?)(?:\]|$)',
                content, flags=re.I | re.S
            )
            if not match:
                return []
            values = []
            for item in re.finditer(r'"((?:\\.|[^"\\])*)"', match.group(1)):
                try:
                    value = json.loads('"' + item.group(1) + '"')
                except (json.JSONDecodeError, TypeError):
                    value = item.group(1).replace(r'\"', '"').replace(r'\\', '\\')
                if str(value).strip():
                    values.append(str(value).strip()[:120])
                if len(values) >= 8:
                    break
            return values

        data = {
            "description": read_string("description"),
            "people": read_array("people"),
            "objects": read_array("objects"),
            "actions": read_array("actions"),
            "setting": read_string("setting"),
            "visual_notes": read_string("visual_notes"),
            "confidence": read_string("confidence") or "low",
        }
        if not data["description"] and not any(
            data[key] for key in ("people", "objects", "actions", "setting")
        ):
            preview = re.sub(r"\s+", " ", content)[:220]
            raise ValueError(
                "Vision model response could not be read as scene data. "
                f"Response preview: {preview or '(empty)'}"
            )
        if not data["description"]:
            subjects = data["people"][:3]
            things = data["objects"][:3]
            data["description"] = "Scene showing " + (
                ", ".join(subjects) if subjects else ", ".join(things)
            )

    def strings(key):
        value = data.get(key, [])
        if isinstance(value, str):
            value = [value] if value.strip() else []
        if not isinstance(value, list):
            return []
        return [str(item).strip()[:120] for item in value[:8] if str(item).strip()]

    confidence = str(data.get("confidence", "low")).lower()
    if confidence not in ("low", "medium", "high"):
        confidence = "low"
    return {
        "description": str(data.get("description", "No description provided."))[:500],
        "people": strings("people"), "objects": strings("objects"),
        "actions": strings("actions"), "setting": str(data.get("setting", ""))[:200],
        "visual_notes": str(data.get("visual_notes", ""))[:250], "confidence": confidence,
    }


def describe_frame(image_b64, model=None, timestamp=0, timeout=150):
    model = model or choose_model()
    base = (os.environ.get("HULMA_OLLAMA_URL") or runtime.DEFAULT_OLLAMA_URL).rstrip("/")
    result = runtime._request(base + "/api/chat", {
        "model": model, "stream": False,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": f"Analyze this representative video frame at {timestamp:.2f} seconds.",
                      "images": [image_b64]}],
        "options": {"temperature": 0.1},
    }, timeout=timeout)
    content = result.get("message", {}).get("content", "")
    if not content:
        raise runtime.AIUnavailable("The vision model returned an empty description.")
    return _parse_description(content)


def understand_scenes(media_path, report, model=None, max_scenes=8, progress=None):
    """Describe representative frames for each scene; does not alter editor state."""
    model = model or choose_model()
    scenes = report.get("scenes", [])[:max(1, int(max_scenes))]
    enriched = []
    for index, scene in enumerate(scenes, 1):
        timestamp = (float(scene["start"]) + float(scene["end"])) / 2.0
        if progress:
            progress(index, len(scenes), timestamp)
        encoded = extract_frame(media_path, timestamp)
        description = describe_frame(encoded, model=model, timestamp=timestamp)
        enriched.append({**scene, "representative_time": round(timestamp, 2), **description})
    return {**report, "scenes": enriched, "analysis_type": "offline measurements + local vision model",
            "vision_model": model, "scene_descriptions": len(enriched),
            "limitations": "Descriptions are model interpretations of one representative frame per scene; verify uncertain details against the footage."}


def format_understanding(report):
    lines = [f"AI SCENE UNDERSTANDING · {report.get('file', 'Video')} · {report.get('vision_model', 'local vision')}"]
    for scene in report.get("scenes", []):
        lines.append(f"Scene {scene.get('scene')} · {scene.get('start', 0):.1f}–{scene.get('end', 0):.1f}s")
        lines.append(f"  {scene.get('description', 'No description')}")
        if scene.get("people"):
            lines.append("  People: " + ", ".join(scene["people"]))
        if scene.get("objects"):
            lines.append("  Objects: " + ", ".join(scene["objects"]))
        if scene.get("actions"):
            lines.append("  Actions: " + ", ".join(scene["actions"]))
        if scene.get("setting"):
            lines.append("  Setting: " + scene["setting"])
        lines.append(f"  Confidence: {scene.get('confidence', 'low')}")
    lines.append("Review descriptions before using them to make editorial decisions.")
    return lines
